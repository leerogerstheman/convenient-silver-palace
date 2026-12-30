"""ONE-SHOT READ-ONLY snapshot for the live-lock owner (lead).

Safety contract
---------------
* Constructs ``Live(focus=False)`` and uses only screen capture + CPU OCR.
* Never calls focus / foreground activation / click / press / drag / scroll /
  move / pad.  It does not attach input hooks, read memory, or write config.
* Takes exactly ONE frame and exits.  It never loops or waits for a key.
* It does not press M or any other key.  The human lock owner manually changes
  the screen, then re-runs this script for the next snapshot.
* Does NOT write a file unless ``--save`` is explicitly given.  A saved PNG is
  raw local evidence and may contain UID; keep it outside the repository.

Run under the SAME lock/actor as the human test (lead owns the lock):
  python -B -X utf8 tools/probe_map_live_readonly.py --label world
  python -B -X utf8 tools/probe_map_live_readonly.py --label after_m --expected 临河区 --save F:\\bsp\\_research\\map-teleport-live\\after_m.png
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def main() -> int:
    ap = argparse.ArgumentParser(description="One-shot read-only game frame OCR + map admission suggestion")
    ap.add_argument("--label", default="snapshot", help="free label for this observation")
    ap.add_argument("--expected", default=None, help="visible Chinese target fragment, e.g. 临河区 / 红藤秘弈")
    ap.add_argument("--already-at-goal", action="store_true", help="caller knows player is already at/in the target")
    ap.add_argument("--save", default=None, help="explicit raw PNG output path outside repo; default: no file written")
    args = ap.parse_args()

    # Deliberately lazy imports after argument parsing.  focus=False is the
    # critical read-only switch; frame() then calls Game.raw(focus=False).
    from sc import w32
    from sc.live import Live
    from sc.map_intel import decide_map_action, read_map_surface
    from sc.vision import imwrite

    # This process may be virtual-DPI-unaware (125% display); without making
    # it aware the Win32 client rect is in virtual pixels while BitBlt reads
    # physical pixels, mixing desktop strips into the frame.  Process-local
    # only, no focus/input.
    w32.set_dpi_aware()
    live = Live(focus=False)
    foreground = bool(live.g.is_foreground())  # read-only query, never changes focus
    frame = live.frame()
    items = live.texts(frame)
    text = " | ".join(t for t, _score, _box in items)
    reading = read_map_surface(text)
    decision = decide_map_action(reading, args.expected, already_at_goal=args.already_at_goal)
    record = {
        "label": args.label,
        "captured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "foreground": foreground,
        "frame_shape": list(frame.shape),
        "ocr_count": len(items),
        "ocr_lines": [{"text": t, "score": round(float(s), 3), "box": list(b)} for t, s, b in items],
        "ocr_text": text,
        "reading": {k: v for k, v in asdict(reading).items() if k != "compact_text"},
        "decision": {k: v for k, v in asdict(decision).items() if k not in ("reading", "matched_alias")},
        "matched_alias": decision.matched_alias,
    }
    if args.save:
        parent = os.path.dirname(os.path.abspath(args.save))
        os.makedirs(parent, exist_ok=True)
        imwrite(os.path.abspath(args.save), frame)
        record["saved_png"] = os.path.abspath(args.save)
    print(json.dumps(record, ensure_ascii=False, indent=2))
    if not foreground:
        print("NOTE: capture was taken while game was not foreground; frame may be an overlay. No focus was changed.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
