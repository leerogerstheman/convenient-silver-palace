"""Read-only probe: OCR historical screenshots, print the map admission decision.

This script reads PNG files only.  It imports the OCR wrapper (which uses CPU),
never sc.live / w32 / SendInput, never opens clapboard menus, and writes nothing.

Example (from any directory):
    python -B -X utf8 tools/probe_map_intel_offline.py --shots-dir F:\\bsp\\silverpalace\\shots

The checked-in screenshots under shots/ are local research evidence and may be
absent in a clean clone; the pure unit tests do not need them.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sc.map_intel import decide_map_action, read_map_surface

# filename, expected visible label, optional context
CASES = [
    ("gucia_map_pin_909_125.png", "临河区", {}),
    ("gucia_map_pin_909_125.png", "桥前区", {}),
    ("gucia_map_pin_782_339.png", "临河区", {}),
    ("gucia_map_pin_457_334.png", "临河区", {}),
    ("gather_start_map.png", "丰草区", {}),
    ("finance_map_live.png", "临河区", {}),
    ("gather_v2_recon_map.png", "教堂北区", {}),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots-dir", default=os.environ.get("SP_REPO_ROOT", ROOT).rstrip("\\/") + os.sep + "shots")
    ap.add_argument("--ocr-threads", type=int, default=None)
    args = ap.parse_args()
    if args.ocr_threads is not None:
        os.environ["CSP_OCR_THREADS"] = str(args.ocr_threads)
    from sc.vision import Ocr, imread  # local import: unit tests never require ONNX startup

    ocr = Ocr()
    missing = []
    for filename, requested, context in CASES:
        path = os.path.join(args.shots_dir, filename)
        if not os.path.isfile(path):
            missing.append(filename)
            continue
        image = imread(path)
        items = ocr.read(image)
        text = " | ".join(t for t, _score, _box in items)
        reading = read_map_surface(text)
        decision = decide_map_action(reading, requested, **context)
        payload = {
            "shot": filename, "requested": requested,
            "code": decision.code, "next_step": decision.next_step,
            "allow_click": decision.allow_click, "allow_confirm": decision.allow_confirm,
            "matched_alias": decision.matched_alias,
            "reading": {k: v for k, v in asdict(reading).items() if k != "compact_text"},
            "ocr_text": text[:600],
        }
        print(json.dumps(payload, ensure_ascii=False))
    if missing:
        print("Skipped absent local evidence: " + ", ".join(sorted(set(missing))))
    print("Probe only read historical PNGs and printed advisory decisions; no game input was sent.")
    return 0 if len(missing) < len(CASES) else 2


if __name__ == "__main__":
    raise SystemExit(main())
