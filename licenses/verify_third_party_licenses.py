#!/usr/bin/env python3
"""Validate the CSP third-party notice archive. Stdlib only; read-only; no network calls.

Default: verify every registered license text against size/SHA-256, non-empty/UTF-8
and content smoke checks; verify each of the 24 bundled pip distributions has a text;
verify the Windows archive-path shortening (old -> new mapping, all old names gone,
all _internal/licenses/... paths within budget), the authored local navigation index,
local Markdown links, and that every official Qt index page href maps to an on-disk
renamed snapshot.

The inventory remains historical reference-sample evidence. Passing this validator is
an engineering integrity/path/navigation check, not a legal opinion, not a final-package
audit and not a statement that the recorded license risks are resolved.

Optional --check-installed reads METADATA from the supplied site-packages roots
(read-only) and checks pip name/version/metadata hashes plus copied license files.
"""
from __future__ import annotations
import argparse, hashlib, html as html_lib, json, re, sys
from pathlib import Path
from urllib.parse import unquote
sys.stdout.reconfigure(encoding="utf-8")

QT_OLD_DIR = "licenses/qt/qtwebengine-3rdparty/"
QT_NEW_DIR = "licenses/qt/qte3p/"
QT_PREFIX = "qtwebengine-3rdparty-"
QT_NEW_PREFIX = "qte3p-"
QT_SLUG_CAP = 51
QT_INDEX = "licenses/qt/qtwebengine-3rdparty-index.html"
LOCAL_INDEX = QT_NEW_DIR + "INDEX.md"
ARCHIVE_STATUS = "已为 Windows 打包缩短归档路径；原始文本字节未改"
MAX_PACKAGED_PATH = 100
PREFERRED_MAX_PACKAGED_PATH = 90
PACKAGE_PREFIX = "_internal/"


def norm_name(s):
    return re.sub(r"[-_.]+", "-", s).lower()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_short_qt_path(original_path):
    """Deterministic rule used for the Qt WebEngine HTML snapshots (also documented in manifest)."""
    if not original_path.startswith(QT_OLD_DIR):
        return None
    old_base = original_path[len(QT_OLD_DIR):]
    if "/" in old_base or not old_base.startswith(QT_PREFIX) or not old_base.endswith(".html"):
        return None
    slug = old_base[len(QT_PREFIX):-len(".html")]
    if len(slug) <= QT_SLUG_CAP:
        short = slug
    else:
        cut = slug.rfind("-", 0, QT_SLUG_CAP + 1)
        short = (slug[:cut] if cut > 0 else slug[:QT_SLUG_CAP]).rstrip("-")
    return f"{QT_NEW_DIR}{QT_NEW_PREFIX}{short}.html"


_MD_LINK_RE = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def local_markdown_targets(text):
    """Yield relative local link destinations from inline Markdown links (external/scheme/anchor-only skipped)."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)  # inline code samples are not links
    for m in _MD_LINK_RE.finditer(text):
        raw = m.group(1).strip()
        if raw.startswith("<"):
            end = raw.find(">")
            if end <= 0:
                continue
            raw = raw[1:end]
        else:
            raw = raw.split()[0] if raw.split() else ""
        if not raw or raw.startswith("#") or raw.startswith("//") or _SCHEME_RE.match(raw):
            continue
        target = raw.split("#", 1)[0].split("?", 1)[0]
        if not target:
            continue
        yield raw, unquote(target)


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
    ash = m.get("archive_path_shortening")
    if not isinstance(ash, dict):
        errors.append("missing manifest.archive_path_shortening (Windows archive-path shortening record)")
        ash = {}
    elif ash.get("status") != ARCHIVE_STATUS:
        errors.append("manifest.archive_path_shortening.status must carry the path-only scope statement: " + ARCHIVE_STATUS)
    reg = m.get("license_texts", [])
    regpaths = {t["path"] for t in reg}
    if len(regpaths) != len(reg):
        errors.append("duplicate paths in manifest.license_texts")
    qt_moved, other_moved = [], []
    for t in reg:
        p = t["path"]
        if "\\" in p or p.startswith("/") or ".." in p.split("/") or ":" in p:
            errors.append(f"non-normalized archive path: {p}")
        path = root / p
        if not path.is_file(): errors.append(f"missing text: {p}"); continue
        raw = path.read_bytes()
        if len(raw) == 0: errors.append(f"empty text: {p}")
        if len(raw) != t.get("bytes"): errors.append(f"size mismatch: {p} (manifest {t.get('bytes')}, actual {len(raw)})")
        if sha256(path) != t.get("sha256"): errors.append(f"SHA-256 mismatch: {p}")
        if b"\x00" in raw: errors.append(f"NUL byte in text: {p}")
        try: txt = raw.decode("utf-8")
        except UnicodeDecodeError as ex: errors.append(f"not valid UTF-8: {p}: {ex}"); continue
        if "\ufffd" in txt: errors.append(f"replacement character / possible mojibake: {p}")
        if p.lower().endswith((".html", ".htm")):
            low = txt.lower()
            if "</html>" not in low or "<title>" not in low: errors.append(f"HTML looks incomplete: {p}")
            if "page not found" in low[:5000] or "404 not found" in low[:5000]: errors.append(f"HTML looks like an error page: {p}")
            if "qt webengine" not in low: errors.append(f"HTML is not recognized Qt WebEngine docs: {p}")
            mt = re.search(r"<title>(.*?)</title>", txt, re.S)
            decoded_title = html_lib.unescape(mt.group(1).strip()) if mt else ""
            if t.get("original_path") is not None:
                if t.get("official_title") != decoded_title:
                    errors.append(f"official_title does not match the archived HTML <title>: {p}")
        elif p.startswith("licenses/python-packages/") or p.startswith("licenses/python/") or p.startswith("licenses/vendor/"):
            # Plain license originals must contain substantive license language, not an error/redirect page.
            if len(raw) < 300: errors.append(f"suspiciously short plain license text: {p}")
            if txt.lstrip().lower().startswith(("<!doctype html", "<html")): errors.append(f"plain license is unexpectedly HTML: {p}")
            if not re.search(r"copyright|license|permission|public domain|redistribution|warranty", txt, re.I):
                errors.append(f"no recognizable license wording: {p}")
        # ---- archive-path shortening: old -> new mapping / old names absent ----
        old = t.get("original_path")
        if old is not None:
            if old == p: errors.append(f"original_path equals path for relocated text: {p}")
            if (root / old).exists(): errors.append(f"old long archive path still exists on disk: {old}")
            if t.get("original_filename") != old.rsplit("/", 1)[-1]:
                errors.append(f"original_filename does not match original_path for: {p}")
            if old.startswith(QT_OLD_DIR) or p.startswith(QT_NEW_DIR):
                exp = expected_short_qt_path(old)
                if exp != p:
                    errors.append(f"Qt renaming rule mismatch: {old} -> expected {exp}, manifest has {p}")
                if not t.get("official_title"):
                    errors.append(f"renamed Qt snapshot lacks official_title: {p}")
                if t.get("url") != "https://doc.qt.io/qtwebengine/" + old.rsplit("/", 1)[-1]:
                    errors.append(f"Qt original source URL not preserved for: {p}")
                qt_moved.append(t)
            else:
                other_moved.append(t)
        elif p.startswith(QT_NEW_DIR) or p.startswith(QT_OLD_DIR):
            errors.append(f"relocated Qt snapshot lacks original_path/original_filename/official_title mapping: {p}")

    # ---- generic registration / unexpected file checks ----
    allowed_aux = {"licenses/manifest.json", "licenses/SOURCES.md", "licenses/README.md", "licenses/verify_third_party_licenses.py", LOCAL_INDEX}
    for sub in ("licenses/qt", "licenses/python", "licenses/vendor", "licenses/python-packages"):
        base = root / sub
        if not base.is_dir(): errors.append(f"missing directory: {sub}"); continue
        for f in base.rglob("*"):
            if f.is_file():
                rp = f.relative_to(root).as_posix()
                if rp not in regpaths and rp not in allowed_aux: errors.append(f"unregistered raw file under {sub}: {rp}")
    ldir = root / "licenses"
    if ldir.is_dir():
        for f in ldir.rglob("*"):
            if f.is_file():
                rp = f.relative_to(root).as_posix()
                if rp not in regpaths and rp not in allowed_aux: errors.append(f"unexpected unregistered file under licenses/: {rp}")
    else:
        errors.append("missing directory: licenses")

    # ---- Qt WebEngine archive shape ----
    docs = sorted((root / QT_NEW_DIR).glob("*.html")) if (root / QT_NEW_DIR).is_dir() else []
    if len(docs) != 126: errors.append(f"expected 126 Qt WebEngine third-party HTML pages under {QT_NEW_DIR}, found {len(docs)}")
    if (root / QT_OLD_DIR).exists(): errors.append(f"legacy long-name directory still present: {QT_OLD_DIR}")
    if len(qt_moved) != 126: errors.append(f"expected 126 Qt WebEngine snapshots with old->new mapping, found {len(qt_moved)}")
    if len(other_moved) != 5: errors.append(f"expected 5 other relocated long-path plain texts, found {len(other_moved)}")
    if len({t["original_path"] for t in qt_moved + other_moved}) != len(qt_moved) + len(other_moved):
        errors.append("duplicate original_path in relocation mapping")
    if isinstance(ash, dict) and ash:
        if ash.get("renamed_count") != len(qt_moved) + len(other_moved): errors.append("manifest archive_path_shortening.renamed_count disagrees with per-entry mapping")
        if ash.get("renamed_count_qt_html") != len(qt_moved): errors.append("manifest archive_path_shortening.renamed_count_qt_html disagrees with per-entry mapping")
        if ash.get("renamed_count_other_plain_text") != len(other_moved): errors.append("manifest archive_path_shortening.renamed_count_other_plain_text disagrees with per-entry mapping")
        qinfo = ash.get("qt_webengine_snapshots", {})
        if qinfo.get("count") != len(qt_moved): errors.append("manifest archive_path_shortening.qt_webengine_snapshots.count disagrees")
        if qinfo.get("max_slug_length") != QT_SLUG_CAP: errors.append("manifest archive_path_shortening.qt_webengine_snapshots.max_slug_length disagrees with validator rule")
        actual_trunc = sum(1 for t in qt_moved if len(t["original_filename"]) > len(QT_PREFIX) + QT_SLUG_CAP + len(".html"))
        if qinfo.get("slugs_truncated_count") != actual_trunc: errors.append("manifest archive_path_shortening slugs_truncated_count disagrees with mapping")
        listed_trunc = {x.get("path") for x in qinfo.get("slugs_truncated", [])}
        expected_trunc = {t["path"] for t in qt_moved if len(t["original_filename"]) > len(QT_PREFIX) + QT_SLUG_CAP + len(".html")}
        if listed_trunc != expected_trunc: errors.append("manifest archive_path_shortening.slugs_truncated list is incomplete/inconsistent")
        listed_other = {(x.get("original_path"), x.get("path")) for x in ash.get("other_relocations", {}).get("entries", [])}
        if listed_other != {(t["original_path"], t["path"]) for t in other_moved}: errors.append("manifest archive_path_shortening.other_relocations entries disagree with per-entry mapping")
        if ash.get("official_index_snapshot", {}).get("path") != QT_INDEX or ash.get("official_index_snapshot", {}).get("renamed") is not False or ash.get("official_index_snapshot", {}).get("content_modified") is not False:
            errors.append("manifest archive_path_shortening.official_index_snapshot must record the unmodified, unrenamed official index")
        if ash.get("local_navigation_index", {}).get("path") != LOCAL_INDEX: errors.append("manifest archive_path_shortening.local_navigation_index.path disagrees")

    # ---- packaged path length budget (all registered texts) ----
    before_pack, after_pack = [], []
    for t in reg:
        p = t["path"]
        old = t.get("original_path", p)
        base = p.rsplit("/", 1)[-1]
        # length relative to the package root (_internal/) and relative to _internal/licenses/
        after_pack.append((len(PACKAGE_PREFIX + p), len(p[len("licenses/"):]), len(base), p))
        before_pack.append((len(PACKAGE_PREFIX + old), len(old[len("licenses/"):]), len(old.rsplit("/", 1)[-1]), old))
        if len(PACKAGE_PREFIX + p) > MAX_PACKAGED_PATH:
            errors.append(f"packaged archive path exceeds {MAX_PACKAGED_PATH} chars ({len(PACKAGE_PREFIX + p)}): _internal/{p}")
    after_sorted = sorted(after_pack, reverse=True)
    before_sorted = sorted(before_pack, reverse=True)
    max_before_full = before_sorted[0] if before_sorted else (0, 0, 0, "")
    max_before_base = max(before_pack, key=lambda x: (x[2], x[0])) if before_pack else (0, 0, 0, "")
    max_after_full = after_sorted[0] if after_sorted else (0, 0, 0, "")
    max_after_base = max(after_pack, key=lambda x: (x[2], x[0])) if after_pack else (0, 0, 0, "")
    if isinstance(ash, dict) and ash:
        rep = ash.get("path_length_report", {})
        bef, aft = rep.get("before", {}), rep.get("after", {})
        if bef.get("max_internal_relative") != max_before_full[0]: errors.append("manifest path_length_report.before.max_internal_relative disagrees with measured mapping")
        if aft.get("max_internal_relative") != max_after_full[0]: errors.append("manifest path_length_report.after.max_internal_relative disagrees with archive")
        if aft.get("max_basename") != max_after_base[2]: errors.append("manifest path_length_report.after.max_basename disagrees with archive")
        if aft.get("over_90") != sum(1 for x in after_pack if x[0] > 90) or aft.get("over_100") != sum(1 for x in after_pack if x[0] > 100):
            errors.append("manifest path_length_report.after threshold counts disagree with archive")
    if max_after_full and max_after_full[0] >= PREFERRED_MAX_PACKAGED_PATH:
        notes.append(f"WARN longest _internal/<path> is {max_after_full[0]} chars (preferred < {PREFERRED_MAX_PACKAGED_PATH}); hard limit {MAX_PACKAGED_PATH} still met")

    # ---- authored local navigation index coverage and local Markdown links ----
    li_path = root / LOCAL_INDEX
    if not li_path.is_file():
        errors.append(f"missing local navigation index: {LOCAL_INDEX}")
    else:
        li_text = li_path.read_text(encoding="utf-8")
        html_targets = []
        for raw, target in local_markdown_targets(li_text):
            if target.lower().split("#", 1)[0].endswith((".html", ".htm")):
                dest = (li_path.parent / target).resolve()
                try:
                    html_targets.append(dest.relative_to(root).as_posix())
                except ValueError:
                    errors.append(f"local index links outside root: {raw}")
        expected_html = {t["path"] for t in qt_moved} | {QT_INDEX}
        if set(html_targets) != expected_html:
            miss = sorted(expected_html - set(html_targets)); extra = sorted(set(html_targets) - expected_html)
            errors.append(f"local index HTML-link coverage mismatch (missing={miss[:5]}, unexpected={extra[:5]})")
        if len(html_targets) != len(expected_html):
            errors.append(f"local index should link each of the 126 snapshots plus the official index exactly once (found {len(html_targets)} links)")
        notes.append(f"local navigation index: {len(html_targets)} HTML links = 126 renamed official snapshots + unmodified official index")
    md_total = 0
    for rel, required in (("THIRD_PARTY_NOTICES.md", True), ("licenses/SOURCES.md", True), (LOCAL_INDEX, True), ("docs/CREDITS.md", False)):
        doc = root / rel
        if not doc.is_file():
            if required: errors.append(f"missing Markdown document for link check: {rel}")
            continue
        n = 0
        for raw, target in local_markdown_targets(doc.read_text(encoding="utf-8")):
            if not (doc.parent / target).exists():
                errors.append(f"broken local Markdown link in {rel}: {raw}")
            n += 1
        md_total += n
        notes.append(f"local Markdown links checked in {rel}: {n}")
    notes.append(f"local Markdown links checked in total: {md_total} broken: 0" if not any("broken local Markdown link" in e for e in errors) else f"local Markdown links checked in total: {md_total} (see errors)")

    # ---- official Qt index: original relative hrefs must map onto renamed on-disk pages ----
    official = root / QT_INDEX
    if not official.is_file():
        errors.append(f"missing official Qt index snapshot: {QT_INDEX}")
    else:
        itxt = official.read_bytes().decode("utf-8")
        ihrefs = re.findall(r'href="([^"]+)"', itxt)
        page_hrefs = {h for h in ihrefs if h.startswith(QT_PREFIX) and h.endswith(".html")}
        orig_to_path = {t["original_filename"]: t["path"] for t in qt_moved}
        missing = sorted(set(orig_to_path) - page_hrefs)
        unknown = sorted(page_hrefs - set(orig_to_path))
        if missing: errors.append(f"official Qt index no longer references {len(missing)} mapped original filename(s): {missing[:5]}")
        if unknown: errors.append(f"official Qt index references unexpected third-party page href(s): {unknown[:5]}")
        for orig in sorted(page_hrefs & set(orig_to_path)):
            tpath = root / orig_to_path[orig]
            if not tpath.is_file(): errors.append(f"official index href {orig} maps to missing renamed file {orig_to_path[orig]}")
        for orig, newrel in orig_to_path.items():
            if newrel.rsplit("/", 1)[-1] == orig:
                errors.append(f"renamed page kept its original basename unexpectedly: {orig}")
        notes.append(f"official Qt index snapshot preserved verbatim (relative hrefs not rewritten): {len(page_hrefs)} distinct third-party page hrefs, {len(page_hrefs & set(orig_to_path))} mapped old->new to existing renamed snapshots")

    # ---- pip component coverage ----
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
    # Renamed Qt index + 126 docs are a collection referenced at directory/local-index level in notices; allow those.
    for p in regpaths - referenced:
        if not (p.startswith(QT_NEW_DIR) or p == QT_INDEX):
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

    # ---- summary ----
    plain = [t for t in reg if not t["path"].lower().endswith((".html", ".htm"))]
    htmls = [t for t in reg if t["path"].lower().endswith((".html", ".htm"))]
    print(f"root={root}")
    print(f"pip components={len(comps)}; other bundled software groups={len(m.get('other_bundled_software', []))}; recorded gaps={len(m.get('known_gaps_and_manual_review', []))}")
    print(f"raw text files={len(reg)} (plain/non-HTML={len(plain)}, official HTML pages={len(htmls)}); Qt WebEngine third-party pages={len(docs)}; total bytes={sum(t.get('bytes',0) for t in reg)}")
    print(f"archive path shortening: relocated={len(qt_moved) + len(other_moved)} (Qt HTML snapshots={len(qt_moved)}, other plain texts={len(other_moved)}); truncated Qt slugs={sum(1 for t in qt_moved if len(t['original_filename']) > len(QT_PREFIX) + QT_SLUG_CAP + len('.html'))}")
    if after_pack:
        print(f"packaged archive path lengths: registered={len(after_pack)}; longest _internal/<path>={max_after_full[0]} chars (was {max_before_full[0]}); longest path relative to _internal/licenses/={max_after_full[1]} chars (was {max_before_full[1]}); longest basename={max_after_base[2]} chars (was {max_before_base[2]})")
        print(f"entries with _internal/<path> > 100 chars: {sum(1 for x in after_pack if x[0] > 100)} (was {sum(1 for x in before_pack if x[0] > 100)}); >= 90 chars: {sum(1 for x in after_pack if x[0] >= 90)} (was {sum(1 for x in before_pack if x[0] >= 90)})")
        print("archive path length Top 15 (longest first): full=_internal/<path> chars | rel_to__internal/licenses chars | basename chars | _internal/<path>")
        for full, rel, base, p in after_sorted[:15]:
            print(f"  {full:3d} | {rel:3d} | {base:3d} | _internal/{p}")
        print("basename length Top 10 (longest first): basename chars | full chars | basename")
        for full, rel, base, p in sorted(after_pack, key=lambda x: (-x[2], -x[0], x[3]))[:10]:
            print(f"  {base:3d} | {full:3d} | {p.rsplit('/', 1)[-1]}")
    for n in notes: print("INFO", n)
    if errors:
        print(f"FAILED: {len(errors)} issue(s)")
        for e in errors: print(" -", e)
        return 1
    print("OK: manifest hashes, referenced texts, non-empty/UTF-8/content smoke checks, component coverage, archive-path shortening mapping and length budget, local navigation index, local Markdown links and official Qt index old->new mapping all passed.")
    print("This validates archive evidence integrity, path/navigation consistency only; it does not audit the final optimized package, decide legal sufficiency or resolve the recorded gaps/risks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
