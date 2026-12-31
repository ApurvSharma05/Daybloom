import os
import sys
from pathlib import Path

home = Path(os.environ["WELLBEING_DATA"])
sys.wellbeing_exe = os.environ.pop("WELLBEING_LAUNCHER")
sys.path.insert(0, str(Path(__file__).parent))
try:
    from wellbeing import __main__ as app
    if "--self-test" in sys.argv:
        from wellbeing.companion import _identity
        from wellbeing.server import WEB, FILES
        from wellbeing.widget import DARK, render_hero_card
        from wellbeing import widget_themes
        from tests.windows_smoke import main
        assert all((WEB / name).stat().st_size for name, _ in FILES.values())
        assert (WEB / "cloud.png").stat().st_size > 0
        assert widget_themes.read(widget_themes.CATALOG, "glass")["glass"]
        assert render_hero_card(264, 124, 20, dict(DARK, glass=True)).size == (264, 124)
        assert app.autostart_command() == f'"{sys.wellbeing_exe}" --silent'
        assert app.icon_image(False, 2400).size == (64, 64)
        assert _identity("127.0.0.1")[1]
        main()
        (home / "verified").touch()
    else:
        app.main()
except Exception:
    import traceback
    (home / "startup.log").write_text(traceback.format_exc(), encoding="utf8")
    sys.exit(1)
