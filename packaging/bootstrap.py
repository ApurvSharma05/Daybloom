import os
import sys
from pathlib import Path

home = Path(os.environ["WELLBEING_DATA"])
sys.wellbeing_exe = os.environ.pop("WELLBEING_LAUNCHER")
sys.path.insert(0, str(Path(__file__).parent))
try:
    from wellbeing import __main__ as app
    if "--self-test" in sys.argv:
        from wellbeing.server import WEB, FILES
        from wellbeing.widget import (CLOUD_PATH, DARK, LIGHT, render_brand_logo,
                                      render_compact_mascot, render_hero_card)
        from tests.windows_smoke import main
        assert all((WEB / name).stat().st_size for name, _ in FILES.values())
        assert CLOUD_PATH.is_file() and CLOUD_PATH.stat().st_size > 0
        assert render_brand_logo(24).size == (24, 24)
        assert render_hero_card(264, 124, 20, DARK, 110).size == (264, 124)
        assert render_compact_mascot(44, LIGHT).size == (44, 44)
        assert app.autostart_command() == f'"{sys.wellbeing_exe}" --silent'
        assert app.icon_image(False, 2400).size == (64, 64)
        main()
        (home / "verified").touch()
    else:
        app.main()
except Exception:
    import traceback
    (home / "startup.log").write_text(traceback.format_exc(), encoding="utf8")
    sys.exit(1)
