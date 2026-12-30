"""Convenient Silver Palace (CSP) —— EXE 入口（PyInstaller）。

CSP 是 PC 版《白银之城》的每日任务与采集自动化助手（v1.4.2）。

冻结后 gui.qt_app 里的 ROOT 会是 _internal 目录（PyInstaller 的 sys._MEIPASS），
data / templates / vendor / gui/assets / routes / logs / shots / config.json 都在它下面。

额外参数：`--selftest` 不启动界面，只做一次冻结环境自检并把结果写到 logs/exe_selftest.txt。
"""
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:
    sys.path.insert(0, _here)

from gui.qt_app import main  # noqa: E402


def _selftest() -> int:
    import importlib
    import time
    import traceback

    # 冻结后资源在 _internal（sys._MEIPASS）；开发模式脚本就在项目根目录
    root = getattr(sys, "_MEIPASS", None) or _here
    lines = ["CSP Convenient Silver Palace v1.4.2",
             f"frozen={getattr(sys, 'frozen', False)} root={root}",
             f"meipass={getattr(sys, '_MEIPASS', '')}"]
    mods = ["sc.w32", "sc.game", "sc.vision", "sc.actions", "sc.screens", "sc.uikit", "sc.live",
            "sc.fightdsl", "sc.gp", "sc.macro", "sc.mapsite", "sc.padnav", "sc.record", "sc.config",
            "sc.stop", "sc.hotkey", "sc.i18n", "sc.i18n_catalog", "sc.game_lang",
            "sc.routelib", "sc.worldmap", "sc.logbus", "gui.qt_i18n",
            "tasks.daily", "tasks.gacha", "tasks.todo", "tasks.training", "tasks.roaming",
            "tasks.teleport", "tasks.game_settings", "tasks.autofight", "tasks.gather",
            "tasks.gather_route", "tasks.gift", "tasks.gucia", "tasks.estate", "tasks.launch",
            "tasks.launch_task", "tasks.combat", "tasks.combat_oksp", "tasks.vine",
            "tasks.coffee", "tasks.hotel", "tasks.hub", "tasks.rewards", "tasks.runner",
            "sc.shots_cleanup", "sc.route_schema", "sc.pickup_evidence", "sc.route_session",
            "sc.input_lease", "tasks.gather_v2_engine"]
    for m in mods:
        try:
            importlib.import_module(m)
            lines.append(f"OK   {m}")
        except Exception as e:  # noqa: BLE001
            lines.append(f"FAIL {m}: {e}")
            lines.append(traceback.format_exc(limit=3))
    # data/gacha_history.json is a per-user archive created on first refresh;
    # it is intentionally NOT shipped in the public package.  Do not require it.
    for rel in ["data/map.webp", "data/map_points.json", "data/gacha_icons.json",
                "data/fight_strategy.txt", "templates",
                "vendor/vgamepad-0.2.0", "vendor/oksp_ref", "gui/assets/bg.png",
                "gui/assets/app.ico", "gui/assets/app_256.png", "gui/assets/check.png",
                "gui/assets/chevron.png", "gui/assets/gacha", "routes/mistletoe_bridgehead.json"]:
        lines.append(("OK   " if os.path.exists(os.path.join(root, rel)) else "MISS ") + rel)
    try:
        import cv2
        lines.append("cv2 " + cv2.__version__)
    except Exception as e:  # noqa: BLE001
        lines.append("FAIL cv2 " + repr(e))
    try:
        import numpy as np
        from sc.vision import Ocr
        t0 = time.time()
        o = Ocr()
        res = o.read(np.zeros((80, 320, 3), np.uint8))
        lines.append(f"ocr engine ok ({time.time() - t0:.1f}s) -> {len(res)}")
    except Exception as e:  # noqa: BLE001
        lines.append("FAIL ocr " + repr(e))
        lines.append(traceback.format_exc(limit=5))
    try:
        from tasks import gacha
        lines.append(f"gacha records: {len(gacha.load_history().get('records', []))}")
    except Exception as e:  # noqa: BLE001
        lines.append("FAIL gacha " + repr(e))
    try:
        from tasks.todo import parse_roaming
        d = parse_roaming([("进度1/1", 1.0, (481, 328, 93, 31)), ("领取1次房产证券", 1.0, (511, 271, 149, 24)),
                           ("+30", 1.0, (1072, 295, 44, 27)), ("领取", 1.0, (1236, 295, 59, 33))])
        lines.append(f"todo parse: {d['tasks']}")
    except Exception as e:  # noqa: BLE001
        lines.append("FAIL todo " + repr(e))
    try:
        from sc import i18n, game_lang, routelib
        rs = routelib.list_routes()
        i18n.set_language("en")
        lines.append("i18n en ready=" + i18n.tr("就绪") + " / zh=" + str(i18n.resolve_language("zh")))
        lines.append("window title en=" + i18n.tr("Convenient Silver Palace · 每日助手"))
        lines.append("game_lang en->zh=" + game_lang.canonicalize_text("Claim All"))
        i18n.set_language("zh")
        lines.append("routes: " + ", ".join(f"{r['id']}({len(r['waypoints'])} waypoints)" for r in rs))
        lines.append("route summary: " + (routelib.route_summary(rs[0], "zh") if rs else "NONE"))
    except Exception as e:  # noqa: BLE001
        lines.append("FAIL routes/i18n " + repr(e))
        lines.append(traceback.format_exc(limit=4))
    out = os.path.join(root, "logs", "exe_selftest.txt")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    try:
        print("\n".join(lines))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    main()
