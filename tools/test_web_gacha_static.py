"""Static guardrails for the HTML gacha page (pure Python, no WebEngine).

    python tools/test_web_gacha_static.py

Checks the strict offline CSP surface, the absence of inline script/style or
remote references, the local zh/en dictionary coverage of every data-i18n key
and JS t() key, and the whitelisted bridge/host contract.
"""
from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
WEB = os.path.join(ROOT, "web")
CHECKS = []


def check(cond, name, detail=""):
    if not cond:
        raise AssertionError(f"FAIL {name}: {detail}")
    CHECKS.append(name)
    print("  ok  " + name)


def read(name):
    with open(name, encoding="utf-8") as fh:
        return fh.read()


def main():
    html = read(os.path.join(WEB, "gacha.html"))
    css = read(os.path.join(WEB, "gacha.css"))
    js = read(os.path.join(WEB, "gacha.js"))
    bridge = read(os.path.join(ROOT, "gui", "web_gacha_bridge.py"))
    host = read(os.path.join(ROOT, "gui", "web_gacha_host.py"))

    # ------------------------------------------------------------------ CSP surface
    csp = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'none'; object-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'"
    check('http-equiv="Content-Security-Policy"' in html and f'content="{csp}"' in html, "strict CSP meta tag exactly as researched")
    check("unsafe-inline" not in html + css + js and "unsafe-eval" not in html + css + js, "no CSP relaxations in page sources")
    for name, text in (("gacha.html", html), ("gacha.css", css), ("gacha.js", js)):
        check(not re.search(r"https?://|wss?://|//cdn|@import\s", text), f"{name}: no remote URL / protocol-relative / @import")
        check(not re.search(r"\binnerHTML\b|document\.write|\beval\s*\(|new\s+Function\s*\(", text), f"{name}: no HTML string injection or dynamic code")
    check("url(" not in css, "gacha.css: no url() fetches (system fonts + CSS gradients only)")
    check("font-face" not in css, "gacha.css: no bundled/remote @font-face")
    # scripts: only local external scripts, empty bodies
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", html, flags=re.I | re.S)
    check([s[0].strip() for s in scripts] == ['src="csp_theme.js"', 'src="backdrop.js" defer', 'src="qwebchannel.js" defer', 'src="gacha.js" defer'], "only four local deferred scripts (shared theme + backdrop runtime + channel + page)", str(scripts))
    check(all(not s[1].strip() for s in scripts), "no inline script bodies")
    check(not re.search(r"<style\b", html, flags=re.I), "no inline <style> block")
    check(not re.search(r"\sstyle\s*=", html, flags=re.I), "no inline style attributes in markup")
    check(not re.search(r"\son[a-z]+\s*=", html, flags=re.I), "no inline event-handler attributes")
    links = re.findall(r"<link\b[^>]*>", html)
    check(links == ['<link rel="icon" href="data:,">', '<link rel="stylesheet" href="gacha.css">', '<link rel="stylesheet" href="backdrop.css">', '<link rel="stylesheet" href="csp_theme.css">', '<link rel="stylesheet" href="csp_theme_light_gacha.css">'], "only local stylesheets (page + shared backdrop + theme + light override) + data: favicon", str(links))
    check("src=\"http" not in html and "href=\"http" not in html, "no remote src/href")
    check("csp_bridge.js" not in html and "logs.js" not in html, "gacha page does not depend on logs-only assets")
    # CSSOM is used for bar geometry; the only inline styles in JS are CSSOM property setters
    check("style.setProperty(" in js and "setAttribute('style'" not in js and 'setAttribute("style"' not in js, "bar geometry is set through CSSOM custom properties only")
    check("textContent" in js and "createElement" in js and "createDocumentFragment" in js, "DOM is built with createElement/textContent/fragments")

    # ------------------------------------------------------------------ i18n dictionary
    m = re.search(r"var I18N = (\{[\s\S]*?\n  \});", js)
    check(m is not None, "I18N dictionary block found")
    block = m.group(1)
    zh_block = block.split("    zh: {", 1)[1].split("    },\n    en: {", 1)[0]
    en_block = block.split("    en: {", 1)[1]
    key_re = re.compile(r"^\s{6}([A-Za-z0-9_]+):", re.M)
    zh_keys = set(key_re.findall(zh_block))
    en_keys = set(key_re.findall(en_block))
    check(len(zh_keys) >= 120, "zh dictionary is substantial", str(len(zh_keys)))
    check(zh_keys == en_keys, "zh and en dictionaries have identical key sets",
          f"zh-only={sorted(zh_keys - en_keys)} en-only={sorted(en_keys - zh_keys)}")
    used_static = set(re.findall(r'data-i18n(?:-aria)?="([^"]+)"', html))
    used_js = set(re.findall(r"\bt\('([A-Za-z0-9_]+)'", js))
    # error keys are built as 'err_' + code; take the codes from the dictionary itself
    err_codes = {k[4:] for k in zh_keys if k.startswith("err_")}
    missing_static = sorted(k for k in used_static if k not in zh_keys)
    missing_js = sorted(k for k in used_js if k not in zh_keys)
    check(not missing_static, "every data-i18n / data-i18n-aria key exists in the dictionary", str(missing_static))
    check(not missing_js, "every literal t('key') exists in the dictionary", str(missing_js))
    for code in ("invalid_argument", "history_unavailable", "history_invalid", "refresh_unavailable",
                 "refresh_failed", "export_failed", "import_failed", "import_invalid_json",
                 "import_invalid_encoding", "import_unreadable", "import_invalid_shape",
                 "import_too_large", "import_too_many", "import_save_failed", "timeout",
                 "transport_error", "internal_error"):
        check(code in err_codes, f"localized error copy exists: {code}")
    # key structural hooks the harness relies on
    for token in ("cspGacha", "gacha_updated", "get_snapshot", "get_view", "export_history", "import_history"):
        check(token in js, f"page uses bridge contract token: {token}")
    for token in ('id="newChip"', 'id="goldLanes"', 'id="haloList"', 'id="recordsBody"', 'id="toast"',
                  'role="tablist"', 'aria-live="polite"', 'role="tooltip"', 'class="skip-link"'):
        check(token in html, f"a11y/structure hook present: {token}")
    check("prefers-reduced-motion" in css, "reduced-motion media query present")
    check(":focus-visible" in css, "visible keyboard focus styling present")

    # ------------------------------------------------------------------ bridge + host contract
    from gui.web_gacha_bridge import (  # noqa: E402
        CAPABILITIES, EXPORT_FORMATS, POOLS, POOL_FILTERS, RANGE_FILTERS, GachaWebBridge, NativeGachaController,
    )
    check(POOLS == ("限时剧目", "限时独白", "固定剧目", "固定独白"), "pool enum matches production BANNERS", str(POOLS))
    check(POOL_FILTERS == ("all",) + POOLS, "pool filter enum = all + 4 pools")
    check(RANGE_FILTERS == ("180", "all"), "range enum is only 180 / all")
    check(EXPORT_FORMATS == ("json", "csv"), "export format enum json/csv")
    check("gacha.refresh" in CAPABILITIES and "gacha.import" in CAPABILITIES, "capabilities advertised")
    mo = GachaWebBridge(NativeGachaController()).metaObject()
    names = {bytes(mo.method(i).methodSignature()).decode("ascii").split("(")[0] for i in range(mo.methodOffset(), mo.methodCount())}
    check(names == {"get_snapshot", "get_view", "refresh", "export_history", "import_history", "gacha_updated"},
          "bridge exposes only its five whitelisted slots + one signal", str(names))
    check("notify_updated" in bridge and '@Slot' not in bridge.split("def notify_updated", 1)[1].split("def ", 1)[0], "notify_updated is host-only (not a slot)")
    check("MainWindow" not in re.sub(r'"""[\s\S]*?"""', "", bridge.split("class GachaWebBridge", 1)[1].split("class NativeDialogs", 1)[0]),
          "bridge slots never reference MainWindow")
    for slot_line in ("@Slot(result=\"QVariant\")", "@Slot(\"QVariant\", \"QVariant\", result=\"QVariant\")", "@Slot(\"QVariant\", result=\"QVariant\")"):
        check(slot_line in bridge, "slot signature present: " + slot_line)
    check('registerObject(OBJECT_NAME, bridge)' in host and 'OBJECT_NAME = "cspGacha"' in host, "host registers the single cspGacha object")
    check('GACHA_WEB_FILES = {\n    "gacha.html": "text/html; charset=utf-8",\n    "gacha.css": "text/css; charset=utf-8",\n    "gacha.js": "text/javascript; charset=utf-8",\n    "qwebchannel.js": "text/javascript; charset=utf-8",\n    "backdrop.css": "text/css; charset=utf-8",\n    "backdrop.js": "text/javascript; charset=utf-8",\n}' in host,
          "host whitelist base is exactly the six gacha assets (four page assets + shared backdrop runtime)")
    check('GACHA_WEB_FILES.update(theme_files("gacha"))' in host,
          "host whitelist adds shared theme + gacha light override via theme_files('gacha')")
    check("NoPersistentCookies" in host and "LocalContentCanAccessRemoteUrls" in host and "downloadRequested" in host, "host applies the production security profile")
    print(f"\nALL OK ({len(CHECKS)} static checks)")


if __name__ == "__main__":
    main()
