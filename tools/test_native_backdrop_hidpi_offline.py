# -*- coding: utf-8 -*-
"""High-DPI / window-resize probe for the native picture backdrop.

Parent run: python -X utf8 tools/test_native_backdrop_hidpi_offline.py
It spawns an offscreen Qt child at QT_SCALE_FACTOR 1.25 / 1.5 / 2.0.  Each
child builds the real default-native MainWindow against a TemporaryDirectory
config and a synthetic picture, checks painted output + physical grab size +
resize behavior, and prints one JSON line.  No real config/UI is touched.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCALES = ("1.25", "1.5", "2.0")


def _child() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["SP_GUI_TEST"] = "1"
    os.environ["SP_NO_HOTKEY"] = "1"
    for name in ("SP_WEB_UI", "CSP_WEB_UI", "SP_UI_LANG"):
        os.environ.pop(name, None)
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    from PIL import Image, ImageDraw
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    from sc import config, i18n
    app = QApplication.instance() or QApplication([])
    i18n.set_language("zh")
    tmp = tempfile.TemporaryDirectory(prefix="csp_native_backdrop_hidpi_")
    config.PATH = os.path.join(tmp.name, "config.json")
    cfg = config.load()
    cfg["ui"]["preview_ms"] = 600000
    cfg["ui"]["theme"] = "dark"
    config.save(cfg)
    from gui import qt_app, qt_theme

    def pump(sec):
        end = time.time() + sec
        while time.time() < end:
            app.processEvents()
            time.sleep(0.004)

    def grab(w):
        app.processEvents()
        return w.grab().toImage()

    def stats(a, b, step=5):
        total = changed = 0
        sum_abs = 0.0
        maxd = 0
        for y in range(0, a.height(), step):
            for x in range(0, a.width(), step):
                ca, cb = a.pixelColor(x, y), b.pixelColor(x, y)
                dr, dg, db = abs(ca.red() - cb.red()), abs(ca.green() - cb.green()), abs(ca.blue() - cb.blue())
                d = max(dr, dg, db)
                total += 1
                sum_abs += (dr + dg + db) / 3.0
                maxd = max(maxd, d)
                if d >= 2:
                    changed += 1
        return {"total": total, "changed": changed, "fraction": changed / max(1, total),
                "mean_abs": sum_abs / max(1, total), "max": maxd}

    w = qt_app.MainWindow()
    for name in ("t_status", "t_preview", "t_sched", "t_logs"):
        t = getattr(w, name, None)
        if t is not None:
            t.stop()
    w.show()
    pump(0.15)
    scale = float(os.environ.get("QT_SCALE_FACTOR", "1"))
    dpr = float(w.devicePixelRatioF())
    assert abs(dpr - scale) < 0.03, (dpr, scale)
    assert not w.native_backdrop.is_active()
    assert w.styleSheet() == qt_theme.DARK_QSS
    base = grab(w)
    base_logical = (base.width(), base.height())
    # Synthetic bright multi-hue picture, drawn as a local file.
    image = Path(tmp.name) / "hidpi_synthetic.png"
    iw, ih = 2400, 1500
    im = Image.new("RGB", (iw, ih), (240, 220, 60))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, iw // 2, ih // 2), fill=(230, 70, 60))
    d.rectangle((iw // 2, ih // 2, iw, ih), fill=(40, 160, 220))
    d.rectangle((iw // 2, 0, iw, ih // 2), fill=(245, 240, 230))
    im.save(image, format="PNG")
    im.close()
    p = w.native_appearance_panel
    p.path_edit.setText(str(image))
    p._on_path_committed()
    end = time.time() + 8
    while w.native_backdrop.is_loading() and time.time() < end:
        app.processEvents()
        time.sleep(0.005)
    pump(0.2)
    assert w.native_backdrop.is_active(), w.native_backdrop.last_error()
    svc = w.native_backdrop
    asset = svc.visible_runtime().asset
    assert asset.width == 2400 and asset.height == 1500  # source <=4096, no needless downscale
    assert w._native_backdrop_style_on
    active = grab(w)
    st = stats(base, active)
    assert st["fraction"] > 0.08, st
    assert st["mean_abs"] > 1.0, st
    assert st["max"] >= 8, st
    phys = (active.width(), active.height())
    logical = (w.width(), w.height())
    assert phys == (round(logical[0] * scale), round(logical[1] * scale)), (phys, logical, scale)
    assert abs(float(active.devicePixelRatio()) - scale) < 0.03
    # Window resize: logical size changes, physical grab scales with DPR, and
    # the already-decoded asset is reused without another decode.
    w.resize(900, 600)
    pump(0.2)
    resized = grab(w)
    assert (w.width(), w.height()) == (900, 600)
    assert (resized.width(), resized.height()) == (round(900 * scale), round(600 * scale)), (resized.width(), resized.height(), scale)
    assert svc.is_active() and not svc.is_loading()
    assert svc.cache_info()["misses"] == 1 and svc.cache_info()["entries"] == 1
    assert isinstance(svc.visible_runtime().asset, type(asset))
    assert w.styleSheet() == qt_theme.qss_for_native_backdrop("dark", 0.9)
    # Light theme switch at this DPR still renders without re-decode.
    w._theme_controller.set_theme("light")
    pump(0.2)
    light = grab(w)
    assert w.styleSheet() == qt_theme.qss_for_native_backdrop("light", 0.9)
    assert svc.cache_info()["misses"] == 1 and svc.is_active()
    assert light.width() == round(900 * scale)
    res = {"scale": scale, "dpr": dpr, "logical": logical, "physical": phys, "baseline_qimage": base_logical,
           "diff": st, "asset": [asset.width, asset.height], "logical_resized": [900, 600],
           "physical_resized": [resized.width(), resized.height()], "light_physical": [light.width(), light.height()],
           "cache": svc.cache_info()}
    w.close()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    pump(0.05)
    print("HIDPI_CHILD " + json.dumps(res, ensure_ascii=False), flush=True)
    return 0


def _parent() -> int:
    ok = 0
    for scale in SCALES:
        env = os.environ.copy()
        env["QT_QPA_PLATFORM"] = "offscreen"
        env["QT_SCALE_FACTOR"] = scale
        env["SP_GUI_TEST"] = "1"
        env["SP_NO_HOTKEY"] = "1"
        for name in ("SP_WEB_UI", "CSP_WEB_UI", "SP_UI_LANG"):
            env.pop(name, None)
        cp = subprocess.run([sys.executable, "-X", "utf8", os.path.abspath(__file__), "--child"],
                            cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=90)
        line = next((ln for ln in cp.stdout.splitlines() if ln.startswith("HIDPI_CHILD ")), "")
        if cp.returncode != 0 or not line:
            sys.stderr.write("[scale %s] FAILED exit=%s\nSTDOUT:\n%s\nSTDERR:\n%s\n" %
                             (scale, cp.returncode, cp.stdout[-3000:], cp.stderr[-4000:]))
            return 1
        payload = json.loads(line[len("HIDPI_CHILD "):])
        print("[scale %s] OK logical=%s physical=%s resized=%s light=%s changed=%.1f%% mean_abs=%.2f max=%d misses=%d" % (
            scale, payload["logical"], payload["physical"], payload["physical_resized"], payload["light_physical"],
            100 * payload["diff"]["fraction"], payload["diff"]["mean_abs"], payload["diff"]["max"], payload["cache"]["misses"]))
        ok += 1
    print("test_native_backdrop_hidpi_offline OK (%d/3 scales)" % ok)
    return 0


if __name__ == "__main__":
    if "--child" in sys.argv:
        raise SystemExit(_child())
    raise SystemExit(_parent())
