#!/usr/bin/env python3
"""Validate CSP's third-party inventory and license-text archive (schema 3).

Default mode is stdlib-only, read-only and offline. It checks:
  * every registered license text for normalized path, size, SHA-256, UTF-8,
    non-empty/non-NUL/no-replacement-character and content smoke checks;
  * Windows archive-path shortening (126 relocated Qt WebEngine pages + 5 plain
    texts), the authored local navigation index, local Markdown links and the
    unmodified official Qt index -> on-disk snapshot mapping;
  * the 30-distribution venv-clean inventory recorded in the manifest:
    14 on-disk byte-matched runtime distributions, 9 environment-only runtime
    candidates whose possible PYZ embedding is not independently proven, and
    7 environment-only build/install tools;
  * component coverage and stable final-package runtime facts (196 attributed
    wheel files, 21 hash-pinned CPython runtime files, 14 MSVC copies, exact
    16-file vendor set). PyInstaller-generated base_library.zip has no fixed
    hash: it is verified structurally because every rebuild may change it.

Optional read-only checks:
  --check-installed --site-packages <Lib/site-packages> [--site-packages ...]
      compares all 30 METADATA hashes and every recorded installed license
      original byte-for-byte with the supplied environment.
  --package-root <ConvenientSilverPalace root>
      re-hashes the stable, self-contained runtime facts recorded in the
      manifest: all attributed wheel files, hash-pinned CPython/MSVC/non-pip
      bundled files, generated base_library.zip structurally (present,
      non-empty, PK ZIP header, readable non-empty valid ZIP), and the exact
      vendor payload (5 OK-SP runtime data files + 11 vgamepad runtime files).
      It checks launcher presence only. Whole-package totals, whole-tree
      digests, launcher hashes and base_library.zip hashes are intentionally
      NOT asserted: rebuilding embedded notices/licenses changes them, so they
      live in external release evidence rather than in a self-referential manifest.

Passing is an engineering evidence-consistency check only. It is not a legal
opinion, not a compliance certificate and does not resolve recorded rights,
source-offer, relinking, model-weight or game-asset risks.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html as html_lib
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from email.parser import BytesParser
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
STATUSES = ("on_disk_exact_match", "environment_only_runtime_candidate", "environment_only_build_tool")
EXPECTED_COUNTS = {"on_disk_exact_match": 14, "environment_only_runtime_candidate": 9, "environment_only_build_tool": 7}


def norm_name(s):
    return re.sub(r"[-_.]+", "-", s).lower()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_short_qt_path(original_path):
    """Deterministic rule used for the Qt WebEngine HTML snapshots."""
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
    """Yield relative local link destinations from inline Markdown links."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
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
    p.add_argument("--root", type=Path, default=here.parent,
                   help="repository or unpacked _internal root (default: script parent's parent)")
    p.add_argument("--check-installed", action="store_true",
                   help="also compare all 30 distributions and installed license originals (read-only)")
    p.add_argument("--site-packages", action="append", type=Path, default=[],
                   help="site-packages to inspect; required with --check-installed")
    p.add_argument("--package-root", type=Path, default=None,
                   help="also re-hash stable runtime files and the exact 16-file vendor payload in a packaged tree (read-only; no whole-tree digest)")
    return p.parse_args()


def validate_archive(root, m, errors, notes):
    """Checks requiring only the archive tree and manifest."""
    reg = m.get("license_texts", [])
    if not isinstance(reg, list) or not reg:
        errors.append("manifest.license_texts must be a non-empty list")
        return [], [], []
    regpaths = {t.get("path") for t in reg}
    if len(regpaths) != len(reg):
        errors.append("duplicate paths in manifest.license_texts")
    ash = m.get("archive_path_shortening")
    if not isinstance(ash, dict):
        errors.append("missing manifest.archive_path_shortening (Windows archive-path shortening record)")
        ash = {}
    elif ash.get("status") != ARCHIVE_STATUS:
        errors.append("manifest.archive_path_shortening.status must carry the path-only scope statement: " + ARCHIVE_STATUS)

    qt_moved, other_moved = [], []
    for t in reg:
        p = t.get("path", "")
        if "\\" in p or p.startswith("/") or ".." in p.split("/") or ":" in p:
            errors.append(f"non-normalized archive path: {p}")
            continue
        path = root / p
        if not path.is_file():
            errors.append(f"missing text: {p}")
            continue
        raw = path.read_bytes()
        if len(raw) == 0:
            errors.append(f"empty text: {p}")
        if len(raw) != t.get("bytes"):
            errors.append(f"size mismatch: {p} (manifest {t.get('bytes')}, actual {len(raw)})")
        if sha256(path) != t.get("sha256"):
            errors.append(f"SHA-256 mismatch: {p}")
        if b"\x00" in raw:
            errors.append(f"NUL byte in text: {p}")
        try:
            txt = raw.decode("utf-8")
        except UnicodeDecodeError as ex:
            errors.append(f"not valid UTF-8: {p}: {ex}")
            continue
        if "\ufffd" in txt:
            errors.append(f"replacement character / possible mojibake: {p}")
        if p.lower().endswith((".html", ".htm")):
            low = txt.lower()
            if "</html>" not in low or "<title>" not in low:
                errors.append(f"HTML looks incomplete: {p}")
            if "page not found" in low[:5000] or "404 not found" in low[:5000]:
                errors.append(f"HTML looks like an error page: {p}")
            if "qt webengine" not in low:
                errors.append(f"HTML is not recognized Qt WebEngine docs: {p}")
            mt = re.search(r"<title>(.*?)</title>", txt, re.S)
            decoded_title = html_lib.unescape(mt.group(1).strip()) if mt else ""
            if t.get("original_path") is not None and t.get("official_title") != decoded_title:
                errors.append(f"official_title does not match the archived HTML <title>: {p}")
        else:
            if len(raw) < 300 and not p.endswith("packaging-26.4/LICENSE"):
                # short license notices can be below 300 bytes; only fail if they also lack license wording below
                if not re.search(r"copyright|license|permission", txt, re.I):
                    errors.append(f"suspiciously short plain license text: {p}")
            if txt.lstrip().lower().startswith(("<!doctype html", "<html")):
                errors.append(f"plain license is unexpectedly HTML: {p}")
            if not re.search(r"copyright|license|permission|public domain|redistribution|warranty", txt, re.I):
                errors.append(f"no recognizable license wording: {p}")
        old = t.get("original_path")
        if old is not None:
            if old == p:
                errors.append(f"original_path equals path for relocated text: {p}")
            if (root / old).exists():
                errors.append(f"old long archive path still exists on disk: {old}")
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

    allowed_aux = {"licenses/manifest.json", "licenses/SOURCES.md", "licenses/README.md",
                   "licenses/verify_third_party_licenses.py", LOCAL_INDEX}
    for sub in ("licenses/qt", "licenses/python", "licenses/vendor", "licenses/python-packages"):
        base = root / sub
        if not base.is_dir():
            errors.append(f"missing directory: {sub}")
            continue
        for f in base.rglob("*"):
            if f.is_file():
                rp = f.relative_to(root).as_posix()
                if rp not in regpaths and rp not in allowed_aux:
                    errors.append(f"unregistered raw file under {sub}: {rp}")
    ldir = root / "licenses"
    if ldir.is_dir():
        for f in ldir.rglob("*"):
            if f.is_file():
                rp = f.relative_to(root).as_posix()
                if rp not in regpaths and rp not in allowed_aux:
                    errors.append(f"unexpected unregistered file under licenses/: {rp}")
    else:
        errors.append("missing directory: licenses")

    docs = sorted((root / QT_NEW_DIR).glob("*.html")) if (root / QT_NEW_DIR).is_dir() else []
    if len(docs) != 126:
        errors.append(f"expected 126 Qt WebEngine third-party HTML pages under {QT_NEW_DIR}, found {len(docs)}")
    if (root / QT_OLD_DIR).exists():
        errors.append(f"legacy long-name directory still present: {QT_OLD_DIR}")
    if len(qt_moved) != 126:
        errors.append(f"expected 126 Qt WebEngine snapshots with old->new mapping, found {len(qt_moved)}")
    if len(other_moved) != 5:
        errors.append(f"expected 5 other relocated long-path plain texts, found {len(other_moved)}")
    if len({t["original_path"] for t in qt_moved + other_moved}) != len(qt_moved) + len(other_moved):
        errors.append("duplicate original_path in relocation mapping")
    if ash:
        if ash.get("renamed_count") != len(qt_moved) + len(other_moved):
            errors.append("manifest archive_path_shortening.renamed_count disagrees with per-entry mapping")
        if ash.get("renamed_count_qt_html") != len(qt_moved):
            errors.append("manifest archive_path_shortening.renamed_count_qt_html disagrees with per-entry mapping")
        if ash.get("renamed_count_other_plain_text") != len(other_moved):
            errors.append("manifest archive_path_shortening.renamed_count_other_plain_text disagrees with per-entry mapping")
        qinfo = ash.get("qt_webengine_snapshots", {})
        if qinfo.get("count") != len(qt_moved):
            errors.append("manifest archive_path_shortening.qt_webengine_snapshots.count disagrees")
        if qinfo.get("max_slug_length") != QT_SLUG_CAP:
            errors.append("manifest archive_path_shortening.qt_webengine_snapshots.max_slug_length disagrees with validator rule")
        actual_trunc = sum(1 for t in qt_moved if len(t["original_filename"]) > len(QT_PREFIX) + QT_SLUG_CAP + len(".html"))
        if qinfo.get("slugs_truncated_count") != actual_trunc:
            errors.append("manifest archive_path_shortening.slugs_truncated_count disagrees with mapping")
        listed_trunc = {x.get("path") for x in qinfo.get("slugs_truncated", [])}
        expected_trunc = {t["path"] for t in qt_moved if len(t["original_filename"]) > len(QT_PREFIX) + QT_SLUG_CAP + len(".html")}
        if listed_trunc != expected_trunc:
            errors.append("manifest archive_path_shortening.slugs_truncated list is incomplete/inconsistent")
        listed_other = {(x.get("original_path"), x.get("path")) for x in ash.get("other_relocations", {}).get("entries", [])}
        if listed_other != {(t["original_path"], t["path"]) for t in other_moved}:
            errors.append("manifest archive_path_shortening.other_relocations entries disagree with per-entry mapping")
        if ash.get("official_index_snapshot", {}).get("path") != QT_INDEX or ash.get("official_index_snapshot", {}).get("renamed") is not False or ash.get("official_index_snapshot", {}).get("content_modified") is not False:
            errors.append("manifest archive_path_shortening.official_index_snapshot must record the unmodified, unrenamed official index")
        if (root / QT_INDEX).is_file() and ash.get("official_index_snapshot", {}).get("sha256") != sha256(root / QT_INDEX):
            errors.append("manifest archive_path_shortening.official_index_snapshot.sha256 disagrees with archive")
        if ash.get("local_navigation_index", {}).get("path") != LOCAL_INDEX:
            errors.append("manifest archive_path_shortening.local_navigation_index.path disagrees")

    before_pack, after_pack = [], []
    for t in reg:
        p = t["path"]
        old = t.get("original_path", p)
        base = p.rsplit("/", 1)[-1]
        after_pack.append((len(PACKAGE_PREFIX + p), len(p[len("licenses/"):]), len(base), p))
        before_pack.append((len(PACKAGE_PREFIX + old), len(old[len("licenses/"):]), len(old.rsplit("/", 1)[-1]), old))
        if len(PACKAGE_PREFIX + p) > MAX_PACKAGED_PATH:
            errors.append(f"packaged archive path exceeds {MAX_PACKAGED_PATH} chars ({len(PACKAGE_PREFIX + p)}): _internal/{p}")
    after_sorted = sorted(after_pack, reverse=True)
    max_after_full = after_sorted[0] if after_sorted else (0, 0, 0, "")
    max_after_base = max(after_pack, key=lambda x: (x[2], x[0])) if after_pack else (0, 0, 0, "")
    if ash:
        rep = ash.get("path_length_report", {})
        aft, bef = rep.get("after", {}), rep.get("before", {})
        measured = {
            "registered_texts": len(after_pack),
            "max_internal_relative": max_after_full[0],
            "min_internal_relative": min(x[0] for x in after_pack) if after_pack else 0,
            "max_basename": max_after_base[2],
            "over_80": sum(1 for x in after_pack if x[0] > 80),
            "over_90": sum(1 for x in after_pack if x[0] > 90),
            "over_100": sum(1 for x in after_pack if x[0] > 100),
        }
        for k, v in measured.items():
            if aft.get(k) != v:
                errors.append(f"manifest path_length_report.after.{k} disagrees with archive (manifest {aft.get(k)}, actual {v})")
        if bef.get("registered_texts") != 185 or bef.get("max_internal_relative") != 208:
            errors.append("manifest path_length_report.before should preserve the historical 185-entry / max-208 measurement")
    if max_after_full and max_after_full[0] >= PREFERRED_MAX_PACKAGED_PATH:
        notes.append(f"WARN longest _internal/<path> is {max_after_full[0]} chars (preferred < {PREFERRED_MAX_PACKAGED_PATH}); hard limit {MAX_PACKAGED_PATH} still met")

    # authored local navigation index and local Markdown links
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
            miss = sorted(expected_html - set(html_targets))
            extra = sorted(set(html_targets) - expected_html)
            errors.append(f"local index HTML-link coverage mismatch (missing={miss[:5]}, unexpected={extra[:5]})")
        if len(html_targets) != len(expected_html):
            errors.append(f"local index should link each of the 126 snapshots plus the official index exactly once (found {len(html_targets)} links)")
        notes.append(f"local navigation index: {len(html_targets)} HTML links = 126 renamed official snapshots + unmodified official index")
    md_total = 0
    for rel, required in (("THIRD_PARTY_NOTICES.md", True), ("licenses/SOURCES.md", True), (LOCAL_INDEX, True), ("docs/CREDITS.md", False)):
        doc = root / rel
        if not doc.is_file():
            if required:
                errors.append(f"missing Markdown document for link check: {rel}")
            continue
        n = 0
        for raw, target in local_markdown_targets(doc.read_text(encoding="utf-8")):
            if not (doc.parent / target).exists():
                errors.append(f"broken local Markdown link in {rel}: {raw}")
            n += 1
        md_total += n
        notes.append(f"local Markdown links checked in {rel}: {n}")
    notes.append(f"local Markdown links checked in total: {md_total}")

    # official Qt index must map all hrefs to relocated pages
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
        if missing:
            errors.append(f"official Qt index no longer references {len(missing)} mapped original filename(s): {missing[:5]}")
        if unknown:
            errors.append(f"official Qt index references unexpected third-party page href(s): {unknown[:5]}")
        for orig in sorted(page_hrefs & set(orig_to_path)):
            if not (root / orig_to_path[orig]).is_file():
                errors.append(f"official index href {orig} maps to missing renamed file {orig_to_path[orig]}")
        for orig, newrel in orig_to_path.items():
            if newrel.rsplit("/", 1)[-1] == orig:
                errors.append(f"renamed page kept its original basename unexpectedly: {orig}")
        notes.append(f"official Qt index snapshot preserved verbatim: {len(page_hrefs)} distinct third-party page hrefs, {len(page_hrefs & set(orig_to_path))} mapped old->new to existing renamed snapshots")
    return reg, regpaths, qt_moved


def validate_components(m, regpaths, errors, notes):
    comps = m.get("pip_components", [])
    if len(comps) != 30:
        errors.append(f"expected 30 venv-clean distributions, found {len(comps)}")
    counts = Counter()
    seen_ids, seen_keys = set(), set()
    for c in comps:
        cid = c.get("id")
        if cid in seen_ids:
            errors.append(f"duplicate component id: {cid}")
        seen_ids.add(cid)
        status = c.get("delivery_status")
        if status not in STATUSES:
            errors.append(f"unknown delivery_status for {cid}: {status}")
        counts[status] += 1
        key = (norm_name(c.get("name", "")), str(c.get("version")))
        if key in seen_keys:
            errors.append(f"duplicate name/version component: {key}")
        seen_keys.add(key)
        if not re.fullmatch(r"[0-9a-f]{64}", c.get("metadata_sha256", "")):
            errors.append(f"{cid} metadata_sha256 is malformed")
        ts = c.get("license_texts", [])
        if not ts:
            errors.append(f"pip component has no license text entry: {cid}")
        for rel in ts:
            if rel not in regpaths:
                errors.append(f"{cid} references unregistered text: {rel}")
        if status == "on_disk_exact_match":
            if not isinstance(c.get("candidate_matched_file_count"), int) or c["candidate_matched_file_count"] <= 0:
                errors.append(f"{cid} is on_disk_exact_match but has no positive candidate_matched_file_count")
            if not isinstance(c.get("candidate_matched_bytes"), int) or c["candidate_matched_bytes"] <= 0:
                errors.append(f"{cid} is on_disk_exact_match but has no positive candidate_matched_bytes")
        else:
            if "candidate_matched_file_count" in c:
                errors.append(f"{cid} is environment-only and must not claim candidate_matched_file_count")
            if "none" not in c.get("candidate_on_disk_evidence", "").lower():
                errors.append(f"{cid} is environment-only and must record that no distinct packaged file was proven")
    for status, expected in EXPECTED_COUNTS.items():
        if counts.get(status, 0) != expected:
            errors.append(f"delivery status {status}: expected {expected}, found {counts.get(status, 0)}")
    scope = m.get("audit_scope", {})
    for k, status in (("on_disk_exact_match_count", "on_disk_exact_match"),
                      ("environment_only_runtime_candidate_count", "environment_only_runtime_candidate"),
                      ("environment_only_build_tool_count", "environment_only_build_tool")):
        if scope.get(k) != counts.get(status, 0):
            errors.append(f"audit_scope.{k} disagrees with components ({scope.get(k)} vs {counts.get(status, 0)})")
    if scope.get("site_packages_distribution_count") != len(comps):
        errors.append("audit_scope.site_packages_distribution_count disagrees with components")

    # every registered original must be referenced by a component or other-bundled group,
    # except the captured Qt WebEngine 126-page collection + its official index.
    referenced = {p for c in comps for p in c.get("license_texts", [])}
    referenced |= {p for o in m.get("other_bundled_software", []) for p in o.get("license_texts", [])}
    referenced |= {p for o in m.get("reference_only_materials_not_bundled", []) for p in o.get("license_texts", [])}
    for p in regpaths - referenced:
        if not (p.startswith(QT_NEW_DIR) or p == QT_INDEX):
            errors.append(f"registered text not referenced by any component: {p}")

    inv = m.get("package_inventory", {})
    attribution = inv.get("wheel_file_attribution", {})
    by_dist = attribution.get("by_distribution", {})
    exact = [c for c in comps if c.get("delivery_status") == "on_disk_exact_match"]
    if attribution.get("matched_distribution_count") != len(exact):
        errors.append("wheel_file_attribution.matched_distribution_count disagrees with on_disk components")
    measured_files = sum(v.get("file_count", 0) for v in by_dist.values())
    measured_bytes = sum(v.get("bytes", 0) for v in by_dist.values())
    if attribution.get("matched_file_count") != measured_files or measured_files != 196:
        errors.append(f"wheel_file_attribution.matched_file_count expected 196, manifest {attribution.get('matched_file_count')}, by_distribution {measured_files}")
    if attribution.get("matched_bytes") != measured_bytes:
        errors.append("wheel_file_attribution.matched_bytes disagrees with by_distribution")
    for c in exact:
        did = c["installed_dist_info"]
        row = by_dist.get(did)
        if row is None:
            errors.append(f"missing wheel file attribution row for {did}")
            continue
        if c.get("candidate_matched_file_count") != row.get("file_count") or c.get("candidate_matched_bytes") != row.get("bytes"):
            errors.append(f"{did} matched counts disagree with wheel_file_attribution")
        if row.get("file_count") != len(row.get("files", [])):
            errors.append(f"{did} file_count disagrees with files list")
        if row.get("bytes") != sum(f.get("bytes", 0) for f in row.get("files", [])):
            errors.append(f"{did} bytes disagree with files list")
    if set(by_dist) != {c["installed_dist_info"] for c in exact}:
        errors.append("wheel_file_attribution rows do not equal the on-disk exact-match distributions")
    env_runtime = {c["id"] for c in comps if c.get("delivery_status") == "environment_only_runtime_candidate"}
    build_tools = {c["id"] for c in comps if c.get("delivery_status") == "environment_only_build_tool"}
    if set(inv.get("environment_only_runtime_candidate_distribution_ids", [])) != env_runtime:
        errors.append("inventory environment-only runtime-candidate ids disagree with components")
    if set(inv.get("build_toolchain_environment_distribution_ids", [])) != build_tools:
        errors.append("inventory build-toolchain ids disagree with components")
    vendor = inv.get("vendor_runtime_payload", {})
    if vendor.get("file_count") != 16 or vendor.get("vgamepad_file_count") != 11 or vendor.get("oksp_file_count") != 5:
        errors.append("vendor_runtime_payload must record the verified final v1 payload of 16 = 11 vgamepad + 5 OK-SP runtime files")
    for key, expected in (("vgamepad_files", 11), ("oksp_files", 5)):
        rows = vendor.get(key, [])
        if len(rows) != expected:
            errors.append(f"vendor_runtime_payload.{key} must list {expected} files")
    if sum(f.get("bytes", 0) for f in vendor.get("vgamepad_files", [])) + sum(f.get("bytes", 0) for f in vendor.get("oksp_files", [])) != vendor.get("bytes"):
        errors.append("vendor_runtime_payload.bytes disagrees with listed vendor files")
    for o in m.get("other_bundled_software", []):
        for rel in o.get("license_texts", []):
            if rel not in regpaths:
                errors.append(f"other group {o.get('id')} references unregistered text: {rel}")
        if o.get("id") in ("vgamepad-vendored-source", "oksp-ref") and o.get("delivery_status") != "bundled_in_v1_verified":
            errors.append(f"{o.get('id')} must record the verified final v1 bundled status")
    for o in m.get("reference_only_materials_not_bundled", []):
        if o.get("bundled_in_v1") is not False:
            errors.append(f"reference-only material {o.get('id')} must be marked bundled_in_v1=false")
        for rel in o.get("license_texts", []):
            if rel not in regpaths:
                errors.append(f"reference-only group {o.get('id')} references unregistered text: {rel}")
    # PyInstaller's generated base_library.zip must be structural, never hash-pinned.
    py_runtime = next((o for o in m.get("other_bundled_software", []) if o.get("id") == "python-runtime"), None)
    if py_runtime is not None:
        stable_paths = {f.get("path") for f in py_runtime.get("bundle_files", [])}
        generated = py_runtime.get("generated_runtime_artifacts", [])
        if "base_library.zip" in stable_paths:
            errors.append("python-runtime.bundle_files must not hash-pin generated base_library.zip")
        if len(stable_paths) != 21 or py_runtime.get("evidence_count") != 21:
            errors.append("python-runtime must hash-pin exactly 21 stable files; base_library.zip is generated")
        if [g.get("path") for g in generated] != ["base_library.zip"]:
            errors.append("python-runtime.generated_runtime_artifacts must list base_library.zip exactly once")
        if any("sha256" in g or "bytes" in g for g in generated):
            errors.append("generated base_library.zip entry must not contain fixed bytes or sha256")
        cls = inv.get("classified_runtime_files", {})
        if cls.get("cpython_runtime_files") != 22 or cls.get("cpython_stable_hash_pinned_files") != 21 or cls.get("pyinstaller_generated_runtime_artifacts") != 1:
            errors.append("classified_runtime_files must record 22 CPython files = 21 hash-pinned + 1 generated base_library.zip")
    notes.append(f"pip components by delivery: " + ", ".join(f"{k}={counts.get(k, 0)}" for k in STATUSES))
    return comps


def check_installed(comps, reg, site_packages, errors, notes):
    if not site_packages:
        errors.append("--check-installed requires at least one --site-packages")
        return
    installed = {}
    sp_roots = []
    for sp in site_packages:
        sp = sp.resolve()
        if not sp.is_dir():
            errors.append(f"site-packages not found: {sp}")
            continue
        sp_roots.append(sp)
        for d in sorted(sp.glob("*.dist-info")):
            mp = d / "METADATA"
            if not mp.is_file():
                continue
            raw = mp.read_bytes()
            msg = BytesParser().parsebytes(raw)
            key = (norm_name(msg.get("Name", "")), msg.get("Version", ""))
            installed[key] = (d, hashlib.sha256(raw).hexdigest())
    if not installed:
        errors.append("no installed distributions found in supplied roots")
        return
    matched = 0
    for c in comps:
        key = (norm_name(c["name"]), c["version"])
        if key not in installed:
            errors.append(f"installed distribution missing/incompatible: {c['name']} {c['version']}")
            continue
        matched += 1
        d, mh = installed[key]
        if mh != c.get("metadata_sha256"):
            errors.append(f"installed METADATA hash differs for {c['name']} {c['version']}: {d}")
    originals = 0
    for t in reg:
        rels = []
        if t.get("installed_relative"):
            rels.append(t["installed_relative"])
        rels.extend(t.get("installed_relatives", []))
        for rel in rels:
            originals += 1
            candidates = [sp / rel for sp in sp_roots if (sp / rel).is_file()]
            if not candidates:
                errors.append(f"installed original not found for comparison: {rel}")
                continue
            if not any(sha256(x) == t["sha256"] for x in candidates):
                errors.append(f"installed original differs from committed text: {t['path']} <- {rel}")
    if len(installed) != len(comps):
        errors.append(f"supplied environment exposes {len(installed)} distributions, manifest lists {len(comps)}")
    notes.append(f"installed metadata checked: {matched}/{len(comps)} distributions; installed license originals checked: {originals} relative paths across {len(sp_roots)} site-packages root(s)")


def validate_generated_archive(path, errors, label="generated runtime archive"):
    """Validate a regenerated build artifact by structure, never by a fixed hash."""
    if not path.is_file():
        errors.append(f"missing {label}: {path}")
        return False
    size = path.stat().st_size
    if size < 22:
        errors.append(f"{label} is empty/too short: {path}")
        return False
    try:
        with path.open("rb") as f:
            magic = f.read(4)
    except OSError as ex:
        errors.append(f"cannot read {label}: {path}: {ex}")
        return False
    if magic != b"PK\x03\x04":
        errors.append(f"{label} lacks ZIP local-file signature PK\\x03\\x04: {path}")
        return False
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            if not names:
                errors.append(f"{label} is a ZIP with no entries: {path}")
                return False
            bad = zf.testzip()
            if bad is not None:
                errors.append(f"{label} failed ZIP CRC test at {bad!r}: {path}")
                return False
    except (zipfile.BadZipFile, OSError, RuntimeError, ValueError) as ex:
        errors.append(f"{label} is not a readable valid ZIP: {path}: {ex}")
        return False
    return True


def check_package_root(package_root, m, comps, errors, notes):
    """Verify stable runtime facts; deliberately do not hash the whole tree/launcher.

    Rebuilding only embedded notices/licenses changes the exe hash and package
    totals, so those belong in external release evidence. The 196 attributed
    wheel files, other runtime files and exact vendor payload are unaffected.
    """
    root = package_root.resolve()
    if not root.is_dir():
        errors.append(f"--package-root not found: {root}")
        return
    inv = m.get("package_inventory", {})
    internal = root / "_internal"
    if not internal.is_dir():
        errors.append("packaged _internal directory missing")
        return
    exe = root / "ConvenientSilverPalace.exe"
    if not exe.is_file():
        errors.append(f"packaged launcher exe missing: {exe}")
    # Presence only: rebuilding embedded docs changes exe bytes/hash by design.

    att = inv.get("wheel_file_attribution", {})
    files_checked = 0
    for did, row in att.get("by_distribution", {}).items():
        for f in row.get("files", []):
            p = internal / f["path"]
            files_checked += 1
            if not p.is_file():
                errors.append(f"attributed packaged file missing ({did}): {f['path']}")
            elif p.stat().st_size != f.get("bytes") or sha256(p) != f.get("sha256"):
                errors.append(f"attributed packaged file differs ({did}): {f['path']}")
    if files_checked != 196:
        errors.append(f"expected to re-hash 196 attributed wheel files, checked {files_checked}")

    bundled_checked = 0
    for o in m.get("other_bundled_software", []):
        for f in o.get("bundle_files", []):
            p = internal / f["path"]
            bundled_checked += 1
            if not p.is_file():
                errors.append(f"listed bundled file missing ({o.get('id')}): {f['path']}")
            elif p.stat().st_size != f.get("bytes") or sha256(p) != f.get("sha256"):
                errors.append(f"listed bundled file differs ({o.get('id')}): {f['path']}")

    generated_checked = []
    for o in m.get("other_bundled_software", []):
        for g in o.get("generated_runtime_artifacts", []):
            if "sha256" in g or "bytes" in g:
                errors.append(f"generated build artifact must not be hash/size-pinned in manifest: {g.get('path')}")
            rel = g.get("path", "")
            if validate_generated_archive(internal / rel, errors, f"generated build artifact ({o.get('id')}) {rel}"):
                generated_checked.append(rel)
    if generated_checked != ["base_library.zip"]:
        errors.append(f"expected exactly one structurally validated generated artifact base_library.zip, got {generated_checked}")

    vendor = inv.get("vendor_runtime_payload", {})
    vendor_root = internal / "vendor"
    actual_vendor = sorted(p.relative_to(internal).as_posix() for p in vendor_root.rglob("*") if p.is_file()) if vendor_root.is_dir() else []
    expected_vendor = sorted(f.get("path") for f in vendor.get("vgamepad_files", []) + vendor.get("oksp_files", []))
    if actual_vendor != expected_vendor:
        errors.append(f"final vendor payload set differs from manifest (actual {len(actual_vendor)} files, expected {len(expected_vendor)}): "
                      f"missing={sorted(set(expected_vendor) - set(actual_vendor))[:6]}, unexpected={sorted(set(actual_vendor) - set(expected_vendor))[:6]}")
    if len(actual_vendor) != vendor.get("file_count") or len(expected_vendor) != 16:
        errors.append(f"final vendor payload must be exactly 16 files (actual {len(actual_vendor)}, manifest {vendor.get('file_count')})")
    actual_vendor_bytes = sum((internal / x).stat().st_size for x in actual_vendor)
    if actual_vendor_bytes != vendor.get("bytes"):
        errors.append(f"final vendor payload bytes differ from manifest ({actual_vendor_bytes} != {vendor.get('bytes')})")
    if any(x.lower().endswith(".msi") or "/test/" in x or x.endswith("/setup.py") or x.endswith(".pyc") for x in actual_vendor):
        errors.append("final vendor payload unexpectedly contains MSI/tests/setup/pyc non-runtime files")
    for list_key, expected_count in (("vgamepad_files", 11), ("oksp_files", 5)):
        rows = vendor.get(list_key, [])
        if len(rows) != expected_count:
            errors.append(f"final vendor {list_key} expected {expected_count}, manifest lists {len(rows)}")
            continue
        for f in rows:
            p = internal / f["path"]
            if not p.is_file():
                errors.append(f"expected vendor file missing ({list_key}): {f['path']}")
                continue
            if sha256(p) != f.get("sha256") or p.stat().st_size != f.get("bytes"):
                errors.append(f"vendor file differs from manifest ({list_key}): {f['path']}")
    notes.append(f"package root checked (stable runtime facts only): {files_checked} attributed wheel files and {bundled_checked} hash-pinned non-pip bundled entries re-hashed; generated base_library.zip validated structurally as non-empty readable ZIP (hash intentionally not pinned); final vendor payload exactly {len(actual_vendor)} files / {actual_vendor_bytes} bytes = 11 vgamepad + 5 OK-SP runtime data files; launcher presence only, no whole-tree digest/exe hash assertion")


def main():
    a = parse_args()
    root = a.root.resolve()
    mpath = root / "licenses" / "manifest.json"
    errors, notes = [], []
    if not mpath.is_file():
        print(f"ERROR missing manifest: {mpath}")
        return 2
    m = json.loads(mpath.read_text(encoding="utf-8"))
    if m.get("schema") != 3:
        errors.append(f"unsupported manifest schema {m.get('schema')!r}; this validator expects schema 3")
    if not (root / "THIRD_PARTY_NOTICES.md").is_file():
        errors.append("missing root THIRD_PARTY_NOTICES.md")
    for field in ("audit_scope", "package_inventory", "license_texts", "pip_components", "other_bundled_software", "reference_only_materials_not_bundled", "known_gaps_and_manual_review"):
        if field not in m:
            errors.append(f"manifest missing required field: {field}")
    reg, regpaths, qt_moved = validate_archive(root, m, errors, notes)
    comps = validate_components(m, regpaths, errors, notes)
    if a.check_installed:
        check_installed(comps, reg, a.site_packages, errors, notes)
    if a.package_root is not None:
        check_package_root(a.package_root, m, comps, errors, notes)

    plain = [t for t in reg if not t["path"].lower().endswith((".html", ".htm"))]
    htmls = [t for t in reg if t["path"].lower().endswith((".html", ".htm"))]
    ash = m.get("archive_path_shortening", {})
    rep = ash.get("path_length_report", {}).get("after", {})
    inv = m.get("package_inventory", {})
    print(f"root={root}")
    print(f"components={len(comps)}; statuses=" + ", ".join(f"{k}={sum(1 for c in comps if c.get('delivery_status')==k)}" for k in STATUSES) + f"; other bundled groups={len(m.get('other_bundled_software', []))}; gaps={len(m.get('known_gaps_and_manual_review', []))}")
    print(f"license texts={len(reg)} (plain/non-HTML={len(plain)}, official HTML={len(htmls)}, Qt WebEngine third-party snapshots={len(qt_moved)}); total bytes={sum(t.get('bytes', 0) for t in reg)}")
    print(f"archive relocation mapping: relocated={qt_moved and (ash.get('renamed_count'))} (Qt={len(qt_moved)}, other=5); longest _internal/<path>={rep.get('max_internal_relative')} chars; longest basename={rep.get('max_basename')} chars")
    vendor = inv.get("vendor_runtime_payload", {})
    print(f"stable final-package runtime facts: {inv.get('wheel_file_attribution', {}).get('matched_distribution_count')} wheel distributions, {inv.get('wheel_file_attribution', {}).get('matched_file_count')} files / {inv.get('wheel_file_attribution', {}).get('matched_bytes')} bytes byte-matched; CPython runtime files={inv.get('classified_runtime_files', {}).get('cpython_runtime_files')} (21 hash-pinned + generated base_library.zip, structurally validated only); MSVC runtime copies={inv.get('classified_runtime_files', {}).get('microsoft_vc_runtime_files_total')}; vendor payload={vendor.get('file_count')} files / {vendor.get('bytes')} bytes = {vendor.get('vgamepad_file_count')} vgamepad + {vendor.get('oksp_file_count')} OK-SP runtime files")
    print("whole-package totals, tree digest, launcher hash and generated base_library.zip hash/size are intentionally not recorded in this shipped manifest (self-reference-free); see external release evidence.")
    for n in notes:
        print("INFO", n)
    if errors:
        print(f"FAILED: {len(errors)} issue(s)")
        for e in errors:
            print(" -", e)
        return 1
    print("OK: license archive bytes/hashes/encoding, relocation mapping and length budget, local navigation and Markdown links, official Qt index mapping, 30-distribution classification, component coverage and stable runtime inventory records all passed.")
    print("This validates engineering evidence consistency only; it does not replace legal review or resolve the recorded license, source/relink, model-weight, vendor or game-asset risks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
