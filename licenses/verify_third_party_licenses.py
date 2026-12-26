#!/usr/bin/env python3
"""Validate CSP's third-party notice inventory. Stdlib only; makes no network calls.

Default: verify every manifest text against size/SHA-256 and basic integrity, and
ensure each of the 24 bundled pip distributions has at least one text entry.

Optional --check-installed reads METADATA from the supplied site-packages roots
(read-only) and checks pip name/version/metadata hashes plus copied license files.

This is an engineering evidence check, not a legal-compliance certification.
"""
from __future__ import annotations
import argparse, hashlib, json, re, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")

def norm_name(s):
    return re.sub(r"[-_.]+", "-", s).lower()

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def parse_args():
    here = Path(__file__).resolve().parent
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", type=Path, default=here.parent, help="repository or unpacked _internal root (default: script parent's parent)")
    p.add_argument("--check-installed", action="store_true", help="also compare against installed distributions/METADATA (read-only)")
    p.add_argument("--site-packages", action="append", type=Path, default=[], help="site-packages to inspect; repeat for global and venv; required with --check-installed")
    return p.parse_args()

def main():
    a = parse_args()
    root = a.root.resolve()
    mpath = root / "licenses" / "manifest.json"
    errors, notes = [], []
    if not mpath.is_file():
        print(f"ERROR missing manifest: {mpath}"); return 2
    m = json.loads(mpath.read_text(encoding="utf-8"))
    if not (root / "THIRD_PARTY_NOTICES.md").is_file(): errors.append("missing root THIRD_PARTY_NOTICES.md")
    reg = m.get("license_texts", [])
    regpaths = {t["path"] for t in reg}
    if len(regpaths) != len(reg):
        errors.append("duplicate paths in manifest.license_texts")
    for t in reg:
        path = root / t["path"]
        if not path.is_file(): errors.append(f"missing text: {t['path']}"); continue
        raw = path.read_bytes()
        if len(raw) == 0: errors.append(f"empty text: {t['path']}")
        if len(raw) != t.get("bytes"): errors.append(f"size mismatch: {t['path']} (manifest {t.get('bytes')}, actual {len(raw)})")
        if sha256(path) != t.get("sha256"): errors.append(f"SHA-256 mismatch: {t['path']}")
        if b"\x00" in raw: errors.append(f"NUL byte in text: {t['path']}")
        try: txt = raw.decode("utf-8")
        except UnicodeDecodeError as ex: errors.append(f"not valid UTF-8: {t['path']}: {ex}"); continue
        if "\ufffd" in txt: errors.append(f"replacement character / possible mojibake: {t['path']}")
        if t["path"].lower().endswith((".html", ".htm")):
            low = txt.lower()
            if "</html>" not in low or "<title>" not in low: errors.append(f"HTML looks incomplete: {t['path']}")
            if "page not found" in low[:5000] or "404 not found" in low[:5000]: errors.append(f"HTML looks like an error page: {t['path']}")
            if "qt webengine" not in low: errors.append(f"HTML is not recognized Qt WebEngine docs: {t['path']}")
        elif t["path"].startswith("licenses/python-packages/") or t["path"].startswith("licenses/python/") or t["path"].startswith("licenses/vendor/"):
            # Plain license originals must contain substantive license language, not an error/redirect page.
            if len(raw) < 300: errors.append(f"suspiciously short plain license text: {t['path']}")
            if txt.lstrip().lower().startswith(("<!doctype html", "<html")): errors.append(f"plain license is unexpectedly HTML: {t['path']}")
            if not re.search(r"copyright|license|permission|public domain|redistribution|warranty", txt, re.I):
                errors.append(f"no recognizable license wording: {t['path']}")
    # Any raw text file under known text directories must be registered.
    allowed_aux = {"licenses/manifest.json", "licenses/SOURCES.md", "licenses/README.md", "licenses/verify_third_party_licenses.py"}
    for sub in ("licenses/qt", "licenses/python", "licenses/vendor", "licenses/python-packages"):
        base = root / sub
        if not base.is_dir(): errors.append(f"missing directory: {sub}"); continue
        for f in base.rglob("*"):
            if f.is_file():
                rp = f.relative_to(root).as_posix()
                if rp not in regpaths: errors.append(f"unregistered raw file under {sub}: {rp}")
    for f in (root / "licenses").rglob("*"):
        if f.is_file():
            rp = f.relative_to(root).as_posix()
            if rp not in regpaths and rp not in allowed_aux: errors.append(f"unexpected unregistered file under licenses/: {rp}")
    docs = list((root / "licenses/qt/qtwebengine-3rdparty").glob("*.html")) if (root / "licenses/qt/qtwebengine-3rdparty").is_dir() else []
    if len(docs) != 126: errors.append(f"expected 126 Qt WebEngine third-party HTML pages, found {len(docs)}")
    comps = m.get("pip_components", [])
    if len(comps) != 24: errors.append(f"expected 24 primary pip components, found {len(comps)}")
    seen_ids = set()
    for c in comps:
        cid = c["id"]
        if cid in seen_ids: errors.append(f"duplicate component id: {cid}")
        seen_ids.add(cid)
        ts = c.get("license_texts", [])
        if not ts: errors.append(f"pip component has no license text entry: {cid}")
        for rel in ts:
            if rel not in regpaths: errors.append(f"{cid} references unregistered text: {rel}")
        if c.get("metadata_sha256") not in [t.get("sha256") for t in reg] and len(c.get("metadata_sha256", "")) != 64:
            errors.append(f"{cid} metadata SHA-256 is malformed")
    # Every raw file registered separately from component mapping (except shared Qt pages) is expected to be referenced.
    referenced = {p for c in comps for p in c.get("license_texts", [])}
    referenced |= {p for o in m.get("other_bundled_software", []) for p in o.get("license_texts", [])}
    # Qt WebEngine index + 126 docs are a collection referenced at directory/index level in notices; allow those.
    for p in regpaths - referenced:
        if not (p.startswith("licenses/qt/qtwebengine-3rdparty/") or p == "licenses/qt/qtwebengine-3rdparty-index.html"):
            errors.append(f"registered text not referenced by any component: {p}")
    if a.check_installed:
        if not a.site_packages: errors.append("--check-installed requires at least one --site-packages")
        installed = {}
        from email.parser import BytesParser
        for sp in a.site_packages:
            sp = sp.resolve()
            if not sp.is_dir(): errors.append(f"site-packages not found: {sp}"); continue
            for d in sorted(sp.glob("*.dist-info")):
                mp = d / "METADATA"
                if not mp.is_file(): continue
                raw = mp.read_bytes(); msg = BytesParser().parsebytes(raw)
                key = (norm_name(msg.get("Name", "")), msg.get("Version", ""))
                installed[key] = (d, hashlib.sha256(raw).hexdigest())
        if not installed: errors.append("no installed distributions found in supplied roots")
        for c in comps:
            key = (norm_name(c["name"]), c["version"])
            if key not in installed:
                errors.append(f"installed distribution missing/incompatible: {c['name']} {c['version']}")
            else:
                d, mh = installed[key]
                if mh != c.get("metadata_sha256"):
                    errors.append(f"installed METADATA hash differs for {c['name']} {c['version']}: {d}")
            # Byte-compare installed originals recorded for texts copied from wheels.
            own_texts = [t for t in reg if t["path"].startswith(f"licenses/python-packages/{c['id']}/") and t.get("installed_relative")]
            for t in own_texts:
                candidates = [sp / t["installed_relative"] for sp in a.site_packages if (sp / t["installed_relative"]).is_file()]
                if not candidates:
                    errors.append(f"installed original not found for comparison: {t['installed_relative']}"); continue
                if not any(sha256(x) == t["sha256"] for x in candidates):
                    errors.append(f"installed original differs from committed text: {t['path']}")
        notes.append(f"installed metadata checked for {len(comps)} distributions across {len(a.site_packages)} site-packages root(s)")
    # summary
    plain = [t for t in reg if not t["path"].lower().endswith((".html", ".htm"))]
    html = [t for t in reg if t["path"].lower().endswith((".html", ".htm"))]
    print(f"root={root}")
    print(f"pip components={len(comps)}; other bundled software groups={len(m.get('other_bundled_software', []))}; recorded gaps={len(m.get('known_gaps_and_manual_review', []))}")
    print(f"raw text files={len(reg)} (plain/non-HTML={len(plain)}, official HTML pages={len(html)}); Qt WebEngine third-party pages={len(docs)}; total bytes={sum(t.get('bytes',0) for t in reg)}")
    for n in notes: print("INFO", n)
    if errors:
        print(f"FAILED: {len(errors)} issue(s)")
        for e in errors: print(" -", e)
        return 1
    print("OK: manifest hashes, referenced texts, non-empty/UTF-8/content smoke checks, component coverage and inventory structure passed.")
    print("This validates internal evidence integrity only; it does not decide legal sufficiency or resolve the recorded gaps.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
