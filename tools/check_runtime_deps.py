#!/usr/bin/env python3
"""Read-only dependency self-check for a Convenient Silver Palace source env.

What it checks
--------------
* the installed distributions in this interpreter against requirements.txt
  (PySide6-Essentials / -Addons / -WebEngine / shiboken6 must be one coherent
  Qt 6.12.1 set);
* that the native (default) runtime can actually be imported;
* whether the *optional* local HTML front end (Qt WebEngine + WebChannel) can
  be imported.  Its absence is reported, not treated as a native failure,
  because ``SP_WEB_UI`` is opt-in per process.

It never starts the GUI, the game, a task, a WebEngine browser process, or
reads/writes config.json / gacha history / logs.  Only imports and package
metadata are read.

Usage (from the repository root)::

    python -X utf8 tools/check_runtime_deps.py
    python -X utf8 tools/check_runtime_deps.py --require-web
    python -X utf8 tools/check_runtime_deps.py --json

Exit code: 0 when the native runtime is ready and, if ``--require-web`` was
given, the HTML runtime is ready as well; 1 otherwise.
"""
from __future__ import annotations

import argparse
import importlib
import importlib.metadata as md
import json
import os
import platform
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_REQUIREMENTS = os.path.join(ROOT, "requirements.txt")

# Runtime-only packages: the native Qt Widgets UI works without them, and
# gui/qt_app.py never imports QtWebEngine* unless SP_WEB_UI/CSP_WEB_UI asks
# for a page.
HTML_ONLY = {"pyside6-addons", "pyside6-webengine"}
# vgamepad is a metadata-only pin for source installs: sc/gp.py always puts
# vendor/vgamepad-0.2.0 first on sys.path and imports that vendored copy.
OPTIONAL_PIP = {"vgamepad"}

NATIVE_MODULES = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "cv2",
    "numpy",
    "psutil",
    "PIL",
    "pywinauto",
    "win32api",
    "rapidocr_onnxruntime",
    "onnxruntime",
]
WEB_MODULES = [
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
]

_REQ_RE = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?P<spec>.*)$")
_SPEC_RE = re.compile(r"^(==|>=|<=|~=|!=|>|<)\s*([0-9][0-9A-Za-z.+!-]*)$")


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def release(version: str) -> tuple[int, ...]:
    """Numeric release tuple, enough for the simple specs in requirements."""
    m = re.match(r"^(\d+(?:\.\d+)*)", version.strip())
    if not m:
        return ()
    return tuple(int(x) for x in m.group(1).split("."))


def _pad(a: tuple[int, ...], b: tuple[int, ...]):
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)), b + (0,) * (n - len(b))


def satisfies(version: str, spec: str) -> bool:
    spec = spec.strip()
    if not spec:
        return True
    have = release(version)
    if not have:
        return False
    for clause in spec.split(","):
        m = _SPEC_RE.match(clause.strip())
        if not m:
            return False
        op, wanted_s = m.groups()
        want = release(wanted_s)
        a, b = _pad(have, want)
        if op == "==" and not (a == b):
            return False
        if op == "!=" and not (a != b):
            return False
        if op == ">=" and not (a >= b):
            return False
        if op == "<=" and not (a <= b):
            return False
        if op == ">" and not (a > b):
            return False
        if op == "<" and not (a < b):
            return False
        if op == "~=":
            # Only the common compatible-release form is needed here.
            if not (a >= b and len(have) >= len(want)):
                return False
    return True


def read_requirements(path: str) -> list[tuple[str, str, int]]:
    out = []
    with open(path, encoding="utf-8-sig") as fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.split("#", 1)[0].strip()
            if not line or line.startswith("-"):
                continue
            m = _REQ_RE.match(line)
            if m:
                out.append((m.group("name"), m.group("spec").strip(), lineno))
    return out


def installed_version(name: str):
    try:
        return md.version(name)
    except md.PackageNotFoundError:
        return None


def try_import(module: str):
    try:
        mod = importlib.import_module(module)
        return True, getattr(mod, "__version__", "") or "", ""
    except Exception as exc:  # noqa: BLE001 - report any import/DLL failure
        return False, "", "%s: %s" % (type(exc).__name__, exc)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Read-only CSP runtime dependency self-check")
    ap.add_argument("--require-web", action="store_true",
                    help="also require the optional HTML front end to be usable")
    ap.add_argument("--requirements", default=DEFAULT_REQUIREMENTS,
                    help="requirements file to compare against (default: repository requirements.txt)")
    ap.add_argument("--json", action="store_true", help="print one JSON document only")
    args = ap.parse_args(argv)

    errors: list[str] = []
    web_errors: list[str] = []
    warnings: list[str] = []
    reqs = []
    installed = {}
    dist_status = {}

    for name, spec, lineno in read_requirements(args.requirements):
        key = normalize(name)
        have = installed_version(name)
        installed[key] = have
        ok = have is not None and satisfies(have, spec)
        if ok:
            status = "ok"
        elif have is None:
            status = "missing"
        else:
            status = "mismatch"
        dist_status[key] = {"name": name, "spec": spec, "installed": have, "status": status, "line": lineno}
        reqs.append(dist_status[key])
        if status == "ok":
            continue
        detail = "%s%s: %s" % (name, spec, "not installed" if have is None else "installed %s" % have)
        if key in HTML_ONLY:
            web_errors.append(detail)
        elif key in OPTIONAL_PIP:
            warnings.append(detail + " (optional pip metadata; runtime uses vendored copy)")
        else:
            errors.append(detail)

    # shiboken6 is pulled transitively by PySide6-Essentials; it is not a
    # separate line in requirements.txt but must match exactly.
    py_version = "%d.%d.%d" % sys.version_info[:3]
    result = {
        "project_root": ROOT,
        "python": {"version": py_version, "implementation": platform.python_implementation(),
                   "bits": 64 if sys.maxsize > 2**32 else 32, "executable": sys.executable,
                   "prefix": sys.prefix, "base_prefix": sys.base_prefix,
                   "in_venv": sys.prefix != sys.base_prefix},
        "requirements": args.requirements,
        "distributions": reqs,
        "modules": {},
        "versions": {},
        "warnings": warnings,
        "errors": errors,
        "web_errors": web_errors,
    }
    if sys.version_info[:2] != (3, 12) or sys.maxsize <= 2**32:
        warnings.append("tested source runtime is 64-bit CPython 3.12 (found %s, %d-bit)" %
                        (py_version, result["python"]["bits"]))

    ess = installed.get("pyside6-essentials")
    shib = installed_version("shiboken6")
    result["versions"]["shiboken6"] = shib
    if ess is not None:
        if shib is None:
            errors.append("shiboken6 is not installed (PySide6-Essentials requires the same version)")
        elif release(shib) != release(ess):
            errors.append("shiboken6 %s does not match PySide6-Essentials %s" % (shib, ess))

    # Native imports.
    native_imports_ok = True
    for mod in NATIVE_MODULES:
        ok, ver, err = try_import(mod)
        result["modules"][mod] = {"ok": ok, "version": ver, "error": err}
        if not ok:
            native_imports_ok = False
            errors.append("cannot import %s (%s)" % (mod, err))
    if "cv2" in sys.modules:
        result["versions"]["cv2.__version__"] = getattr(sys.modules["cv2"], "__version__", "")
        try:
            result["versions"]["cv2.__file__"] = getattr(sys.modules["cv2"], "__file__", "")
        except Exception:  # noqa: BLE001
            pass
    if "numpy" in sys.modules:
        result["versions"]["numpy.__version__"] = getattr(sys.modules["numpy"], "__version__", "")
    if "onnxruntime" in sys.modules:
        result["versions"]["onnxruntime.__version__"] = getattr(sys.modules["onnxruntime"], "__version__", "")
    if "PIL" in sys.modules:
        result["versions"]["PIL.__version__"] = getattr(sys.modules["PIL"], "__version__", "")
    if "PySide6.QtCore" in sys.modules:
        from PySide6.QtCore import qVersion  # noqa: PLC0415
        result["versions"]["PySide6.QtCore.qVersion"] = qVersion()
        try:
            import PySide6  # noqa: PLC0415
            result["versions"]["PySide6.__version__"] = getattr(PySide6, "__version__", "")
        except Exception as exc:  # noqa: BLE001
            errors.append("cannot import PySide6 (%s: %s)" % (type(exc).__name__, exc))
        if ess is not None and release(qVersion()) != release(ess):
            errors.append("Qt runtime qVersion %s does not match PySide6-Essentials %s" % (qVersion(), ess))

    # Several OpenCV wheels writing into one site-packages/cv2 is a common
    # source of "which cv2 am I actually running" drift.
    opencv_dists = []
    for dist_name in ("opencv-python", "opencv-contrib-python", "opencv-python-headless", "opencv-contrib-python-headless"):
        v = installed_version(dist_name)
        if v is not None:
            opencv_dists.append("%s %s" % (dist_name, v))
    result["versions"]["opencv_distributions"] = opencv_dists
    if len(opencv_dists) > 1:
        warnings.append("multiple OpenCV distributions are visible to this interpreter: " + ", ".join(opencv_dists))

    # HTML/WebEngine imports: only attempt when the wheels are present, so a
    # native-only environment gets a clean "unavailable" instead of noise.
    html_dists_ok = all(dist_status.get(k, {}).get("status") == "ok" for k in HTML_ONLY)
    html_imports_ok = False
    if html_dists_ok:
        html_imports_ok = True
        for mod in WEB_MODULES:
            ok, ver, err = try_import(mod)
            result["modules"][mod] = {"ok": ok, "version": ver, "error": err}
            if not ok:
                html_imports_ok = False
                web_errors.append("cannot import %s (%s)" % (mod, err))
    web_ready = bool(html_dists_ok and html_imports_ok and not web_errors)
    native_ready = bool(native_imports_ok and not errors)
    result["native_ready"] = native_ready
    result["html_ready"] = web_ready
    result["require_web"] = bool(args.require_web)
    result["ok"] = bool(native_ready and (web_ready or not args.require_web))

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        print("CSP runtime dependency self-check (read-only; no GUI/game/WebEngine process started)")
        print("  project : %s" % ROOT)
        print("  python  : %s (%s, %d-bit)  %s" % (
            py_version, platform.python_implementation(), result["python"]["bits"], sys.executable))
        print("  env     : %s" % ("isolated venv" if result["python"]["in_venv"] else "base interpreter (not a venv)"))
        print("  requires: %s" % args.requirements)
        print("\n[requirements.txt vs installed distributions]")
        for r in reqs:
            label = {"ok": "OK", "missing": "MISSING", "mismatch": "MISMATCH"}[r["status"]]
            have = r["installed"] if r["installed"] is not None else "-"
            note = ""
            k = normalize(r["name"])
            if k in HTML_ONLY:
                note = "  (optional at runtime: HTML only)"
            elif k in OPTIONAL_PIP:
                note = "  (optional pip metadata; runtime imports vendored copy)"
            print("  %-8s %-30s installed=%-12s %s%s" % (label, r["name"] + r["spec"], have, r.get("detail", ""), note))
        if shib is not None and ess is not None:
            print("  %-8s %-30s installed=%-12s (must match PySide6-Essentials)" % (
                "OK" if release(shib) == release(ess) else "MISMATCH", "shiboken6==" + ess, shib))
        print("\n[native (default) runtime imports]")
        for mod in NATIVE_MODULES:
            m = result["modules"][mod]
            print("  %-4s %-26s %s" % ("OK" if m["ok"] else "FAIL", mod, m["version"] if m["ok"] else m["error"]))
        if result["versions"].get("PySide6.QtCore.qVersion"):
            print("  Qt runtime qVersion=%s  PySide6.__version__=%s  cv2=%s  numpy=%s" % (
                result["versions"].get("PySide6.QtCore.qVersion"),
                result["versions"].get("PySide6.__version__", "?"),
                result["versions"].get("cv2.__version__", "?"),
                result["versions"].get("numpy.__version__", "?")))
        print("\n[optional local HTML front end (Qt WebEngine + WebChannel)]")
        if web_ready:
            print("  OK   available; SP_WEB_UI is still opt-in per process (default: native Qt Widgets)")
        else:
            for why in web_errors:
                print("  UNAVAILABLE %s" % why)
            print("  -> native UI remains the supported default; set SP_WEB_UI only in an env that passes --require-web")
        if warnings:
            print("\n[warnings]")
            for w in warnings:
                print("  WARN %s" % w)
        print("\nRESULT: native=%s html=%s%s -> %s" % (
            "READY" if native_ready else "NOT READY",
            "READY" if web_ready else "UNAVAILABLE",
            " (required)" if args.require_web else " (optional)",
            "PASS" if result["ok"] else "FAIL"))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
