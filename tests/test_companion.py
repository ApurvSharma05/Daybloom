import base64
import http.client
import json
import socket
import ssl
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from tests.test_app import Base
from wellbeing.companion import Companion, _identity, _server, _tls_context, private_address, snapshot


class CompanionTests(Base):
    def add_sample(self):
        midnight = datetime.combine(datetime.now().date(), datetime.min.time()).timestamp()
        self.store.add(midnight, midnight + 60, "Browser", "Private window title", "private.example", 0)

    def test_snapshot_only_contains_totals_and_app_names(self):
        self.add_sample()
        data = snapshot(self.store)
        self.assertEqual(data["today_seconds"], 60)
        self.assertEqual(data["apps"], [{"name": "Browser", "seconds": 60}])
        self.assertNotIn("Private window title", json.dumps(data))
        self.assertNotIn("private.example", json.dumps(data))

    def test_companion_requires_token_and_only_serves_summary(self):
        token = "pairing-token-for-test"
        certificate, key = _identity("127.0.0.1")
        server_tls = _tls_context(certificate, key)
        ca = ssl.DER_cert_to_PEM_cert(base64.b64decode(certificate))
        client_tls = ssl.create_default_context(cadata=ca)
        with _server("127.0.0.1", 0, self.store, server_tls, token) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                conn = http.client.HTTPSConnection("127.0.0.1", server.server_port, context=client_tls, timeout=4)
                with closing(conn):
                    for path, headers, expected in (("/summary", {}, 401),
                                                    ("/summary", {"Authorization": "Bearer " + token}, 200),
                                                    ("/api/export", {"Authorization": "Bearer " + token}, 404)):
                        conn.request("GET", path, headers=headers)
                        with conn.getresponse() as response:
                            self.assertEqual(response.status, expected)
                            body = response.read()
                            if expected == 200:
                                self.assertEqual(json.loads(body)["type"], "wellbeing-pc-summary")
            finally:
                server.shutdown()
                thread.join(timeout=4)

    def test_only_private_network_addresses_can_be_shared(self):
        self.assertTrue(private_address("192.168.1.5"))
        self.assertFalse(private_address("127.0.0.1"))
        self.assertFalse(private_address("203.0.113.10"))

    def test_pairing_survives_restart_and_network_loss_until_stopped(self):
        host = "127.0.0.1"
        path = Path(self.dir.name) / "companion.json"
        with socket.socket() as probe:
            probe.bind((host, 0))
            port = probe.getsockname()[1]
        with (patch("wellbeing.companion.PORT", port),
              patch("wellbeing.companion.private_address", side_effect=lambda address: address == host),
              patch("wellbeing.companion.local_addresses", return_value=[host]) as addresses):
            first = Companion(self.store, path)
            with closing(first):
                first.start(host)
                pairing = first.pairing()
                self.assertNotIn("private_key", pairing)

            with closing(Companion(self.store, path)) as restarted:
                self.assertEqual(restarted.pairing(), pairing)
                addresses.return_value = []
                restarted.watch()
                self.assertFalse(restarted.status()["listening"])
                addresses.return_value = [host]
                restarted.reconnect()
                self.assertTrue(restarted.status()["listening"])

                addresses.return_value = []
                restarted.reconnect()
                self.assertFalse(restarted.status()["listening"])
                addresses.return_value = [host]
                restarted.reconnect()
                client_tls = ssl.create_default_context(
                    cadata=ssl.DER_cert_to_PEM_cert(base64.b64decode(pairing["certificate"])))
                with closing(http.client.HTTPSConnection(host, pairing["port"], context=client_tls, timeout=4)) as conn:
                    conn.request("GET", "/summary", headers={"Authorization": "Bearer " + pairing["token"]})
                    with conn.getresponse() as response:
                        self.assertEqual(response.status, 200)
                        response.read()
                restarted.stop()

            self.assertFalse(path.exists())
            with closing(Companion(self.store, path)) as revoked:
                revoked.reconnect()
                self.assertFalse(revoked.status()["listening"])
                with self.assertRaises(ValueError):
                    revoked.pairing()
