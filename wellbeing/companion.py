"""Opt-in LAN endpoint for paired Android devices. The dashboard stays on loopback."""
import base64
import ipaddress
import json
import logging
import os
import secrets
import socket
import ssl
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from .storage import summary


PORT = 8766
PRIVATE_NETWORKS = tuple(map(ipaddress.IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def private_address(address):
    return any(ipaddress.IPv4Address(address) in network for network in PRIVATE_NETWORKS)


def local_addresses():
    try:
        records = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return []
    return sorted({record[4][0] for record in records if private_address(record[4][0])})


def snapshot(store):
    week = summary(store, "week")
    today, yesterday = week["days"][-1], week["days"][-2]
    return {
        "type": "wellbeing-pc-summary", "version": 1, "date": today["date"],
        "today_seconds": round(today["seconds"]), "yesterday_seconds": round(yesterday["seconds"]),
        "week_seconds": round(week["total"]),
        "apps": [{"name": name[:200], "seconds": round(seconds)} for name, seconds in today["apps"][:3]],
    }


def _identity(address):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Wellbeing PC Companion")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=10)).not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.IPv4Address(address))]), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    certificate = base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode("ascii")
    private_key = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode("ascii")
    return certificate, private_key


def _tls_context(certificate, private_key):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    with TemporaryDirectory(prefix="wellbeing-tls-") as temp:
        cert_file, key_file = Path(temp) / "cert.pem", Path(temp) / "key.pem"
        cert_file.write_text(ssl.DER_cert_to_PEM_cert(base64.b64decode(certificate, validate=True)), encoding="ascii")
        key_file.write_text(private_key, encoding="ascii")
        context.load_cert_chain(cert_file, key_file)
    return context


def _server(address, port, store, tls, token):
    expected = ("Bearer " + token).encode("ascii")

    class Handler(BaseHTTPRequestHandler):
        timeout = 4

        def log_message(self, *_):
            pass

        def do_GET(self):
            if self.path != "/summary":
                return self._reply(404)
            auth = self.headers.get_all("Authorization", [])
            if len(auth) != 1 or not secrets.compare_digest(auth[0].encode("latin1"), expected):
                return self._reply(401)
            self._reply(200, json.dumps(snapshot(store)).encode("utf-8"))

        def _reply(self, code, body=b""):
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

    class Server(ThreadingHTTPServer):
        allow_reuse_address = False
        daemon_threads = False

        def get_request(self):
            client, peer = super().get_request()
            try:
                client.settimeout(4)
                return tls.wrap_socket(client, server_side=True, do_handshake_on_connect=False), peer
            except OSError:
                client.close()
                raise

    return Server((address, port), Handler)


class Companion:
    def __init__(self, store, path=None):
        self.store = store
        self.path = path
        self.lock = threading.Lock()
        self.server = None
        self.details = None
        self.done = threading.Event()
        self.monitor = None
        if path is not None:
            try:
                details = json.loads(path.read_text(encoding="utf-8"))
                if (not private_address(details["host"]) or len(details["token"]) != 43
                        or not details["token"].isascii() or not isinstance(details["private_key"], str)):
                    raise ValueError("Invalid saved Android pairing")
                self.tls = _tls_context(details["certificate"], details["private_key"])
                self.details = details
            except FileNotFoundError:
                pass
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                logging.warning("Could not load Android pairing. Start sharing to pair again.")

    def watch(self):
        if self.path is not None:
            self.monitor = threading.Thread(target=self._watch, name="Wellbeing companion monitor", daemon=True)
            self.monitor.start()

    def _watch(self):
        while not self.done.is_set():
            self.reconnect()
            self.done.wait(5)

    def reconnect(self):
        with self.lock:
            if self.details is None:
                return
            if self.details["host"] not in local_addresses():
                self._close_listener()
            elif self.server is None:
                try:
                    self._listen(self.details, self.tls)
                except OSError:
                    # The adapter or port may still be coming back after sign-in or sleep.
                    pass

    def status(self):
        with self.lock:
            return {"addresses": local_addresses(), "host": self.details["host"] if self.details else None,
                    "listening": self.server is not None}

    def _listen(self, details, tls):
        server = _server(details["host"], PORT, self.store, tls, details["token"])
        thread = threading.Thread(target=server.serve_forever, name="Wellbeing Android companion", daemon=True)
        try:
            thread.start()
        except RuntimeError:
            server.server_close()
            raise
        self.server = server

    def _save(self, details):
        if self.path is None:
            return
        file = NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent, delete=False)
        temp_path = Path(file.name)
        try:
            with file:
                json.dump(details, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp_path, self.path)
        finally:
            temp_path.unlink(missing_ok=True)

    def start(self, address):
        if not isinstance(address, str) or address not in local_addresses():
            raise ValueError("Choose a private network address on this PC.")
        with self.lock:
            if self.details is not None:
                raise ValueError("Stop sharing before switching addresses.")
            certificate, private_key = _identity(address)
            details = {"host": address, "certificate": certificate, "private_key": private_key,
                       "token": secrets.token_urlsafe(32)}
            tls = _tls_context(certificate, private_key)
            self._listen(details, tls)
            try:
                self._save(details)
            except OSError:
                self._close_listener()
                raise
            self.details, self.tls = details, tls

    def pairing(self):
        with self.lock:
            if self.details is None:
                raise ValueError("Start sharing first.")
            return {"type": "wellbeing-pc-pairing", "version": 1, "port": PORT,
                    **{key: self.details[key] for key in ("host", "certificate", "token")}}

    def _close_listener(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def stop(self):
        with self.lock:
            if self.path is not None:
                self.path.unlink(missing_ok=True)
            self.details = None
            self._close_listener()

    def close(self):
        self.done.set()
        if self.monitor is not None:
            self.monitor.join()
        with self.lock:
            self._close_listener()
