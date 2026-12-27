"""Persistent run directory for gather route v2.

Layout (under logs/route_runs/<run_id>/ by default)::

    manifest.json          route id/digest, policy snapshot, start time
    journal.jsonl          append-only events (seq, ts, kind, ...)
    state.json             atomic snapshot for UI / resume
    result.json            final structured result
    ocr/<label>.jsonl      per-frame OCR observations for evidence
    frames/<label>.jpg     baseline / event / raw-key evidence frames

The journal is the source of truth; state.json is an atomic convenience
snapshot.  A crash after an input but before the target commit may cause that
target to be retried on an explicit resume: commit semantics are at-least-once,
never silently exactly-once.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import time
from datetime import datetime
from typing import Any

ENGINE_VERSION = "gather-route-v2/1.0"


def _iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def _slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_.-]+", "-", str(text or "route")).strip("-")
    return (s or "route")[:48]


def _safe_label(label: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(label or "x")).strip("_")
    return (s or "x")[:80]


def _atomic_json(path: str, obj: Any) -> None:
    tmp = path + ".tmp.%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=str)
        f.write("\n")
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            pass
    os.replace(tmp, path)


class RunSession:
    def __init__(self, run_dir: str, manifest: dict, *, resumed: bool = False):
        self.run_dir = os.path.abspath(run_dir)
        self.manifest = manifest
        self.run_id = manifest["run_id"]
        self.resumed = resumed
        self.journal_path = os.path.join(self.run_dir, "journal.jsonl")
        self._ocr_handles: dict[str, Any] = {}
        self._seq = 0
        if os.path.isfile(self.journal_path):
            with open(self.journal_path, encoding="utf-8") as f:
                for line in f:
                    try:
                        ev = json.loads(line)
                        self._seq = max(self._seq, int(ev.get("seq", 0)))
                    except Exception:  # noqa: BLE001
                        continue
        self._journal = open(self.journal_path, "a", encoding="utf-8")
        for sub in ("frames", "ocr"):
            os.makedirs(os.path.join(self.run_dir, sub), exist_ok=True)

    # ------------------------------------------------------------ creation
    @classmethod
    def create(cls, root: str, route: dict, digest: str, *,
               source_schema: int = 2) -> "RunSession":
        root = os.path.abspath(root)
        os.makedirs(root, exist_ok=True)
        rid = str(route.get("id", "route"))
        for _ in range(20):
            stamp = time.strftime("%Y%m%d-%H%M%S")
            run_id = f"{stamp}-{_slug(rid)}-{secrets.token_hex(2)}"
            run_dir = os.path.join(root, run_id)
            try:
                os.makedirs(run_dir, exist_ok=False)
                break
            except FileExistsError:
                continue
        else:
            raise RuntimeError("cannot allocate run directory")
        now = time.time()
        manifest = {
            "run_id": run_id, "route_id": rid, "route_digest": digest,
            "source_schema": source_schema, "engine": ENGINE_VERSION,
            "started_at": _iso(), "started_epoch": now,
            "policy": route.get("policy"),
            "route_name": route.get("name"),
        }
        _atomic_json(os.path.join(run_dir, "manifest.json"), manifest)
        os.makedirs(os.path.join(run_dir, "frames"), exist_ok=True)
        os.makedirs(os.path.join(run_dir, "ocr"), exist_ok=True)
        return cls(run_dir, manifest, resumed=False)

    @classmethod
    def attach(cls, run_dir: str) -> "RunSession":
        run_dir = os.path.abspath(run_dir)
        with open(os.path.join(run_dir, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        inst = cls(run_dir, manifest, resumed=True)
        inst.append("run_resumed")
        return inst

    # ------------------------------------------------------------ append/write
    def append(self, kind: str, *, durable: bool = False, **fields: Any) -> dict:
        self._seq += 1
        ev = {"seq": self._seq, "ts": _iso(), "kind": kind}
        ev.update(fields)
        try:
            line = json.dumps(ev, ensure_ascii=False, allow_nan=False, default=str)
        except Exception:  # noqa: BLE001
            line = json.dumps(ev, ensure_ascii=False, default=str)
        self._journal.write(line + "\n")
        self._journal.flush()
        if durable:
            try:
                os.fsync(self._journal.fileno())
            except OSError:
                pass
        return ev

    def record_ocr(self, label: str, frame_no: int, t_ms: float, items: Any) -> str:
        label = _safe_label(label)
        path = os.path.join(self.run_dir, "ocr", label + ".jsonl")
        h = self._ocr_handles.get(path)
        if h is None:
            h = open(path, "a", encoding="utf-8")
            self._ocr_handles[path] = h
        rows = []
        for it in list(items or []):
            if isinstance(it, dict):
                text, score, box = it.get("text", ""), it.get("score", 0.0), it.get("box")
            elif isinstance(it, (tuple, list)):
                text = it[0] if len(it) > 0 else ""
                score = it[1] if len(it) > 1 else 0.0
                box = it[2] if len(it) > 2 else None
            else:
                text, score, box = str(it), 0.0, None
            try:
                box_v = [float(x) for x in list(box)[:4]] if box is not None else None
            except Exception:  # noqa: BLE001
                box_v = None
            try:
                score_v = float(score)
            except Exception:  # noqa: BLE001
                score_v = 0.0
            rows.append({"text": str(text), "score": score_v, "box": box_v})
        rec = {"frame_no": int(frame_no), "t_ms": float(t_ms), "items": rows}
        h.write(json.dumps(rec, ensure_ascii=False, allow_nan=False) + "\n")
        h.flush()
        return os.path.relpath(path, self.run_dir).replace("\\", "/")

    def save_frame(self, label: str, frame: Any) -> str | None:
        if frame is None:
            return None
        label = _safe_label(label)
        path = os.path.join(self.run_dir, "frames", label + ".jpg")
        try:
            import cv2
            ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            if not ok:
                return None
            n = 1
            while os.path.exists(path):
                n += 1
                path = os.path.join(self.run_dir, "frames", f"{label}_{n}.jpg")
            with open(path, "wb") as f:
                f.write(buf.tobytes())
            return os.path.relpath(path, self.run_dir).replace("\\", "/")
        except Exception as e:  # noqa: BLE001
            try:
                self.append("frame_save_failed", label=label, error=str(e))
            except Exception:  # noqa: BLE001
                pass
            return None

    def write_state(self, state: dict) -> None:
        obj = dict(state)
        obj["updated_at"] = _iso()
        _atomic_json(os.path.join(self.run_dir, "state.json"), obj)

    def write_result(self, result: dict) -> None:
        _atomic_json(os.path.join(self.run_dir, "result.json"), result)

    def close(self) -> None:
        for h in list(self._ocr_handles.values()):
            try:
                h.close()
            except Exception:  # noqa: BLE001
                pass
        self._ocr_handles.clear()
        try:
            self._journal.close()
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ readers
    def read_state(self) -> dict | None:
        p = os.path.join(self.run_dir, "state.json")
        if not os.path.isfile(p):
            return None
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            return None


def read_journal(run_dir: str) -> list[dict]:
    out: list[dict] = []
    p = os.path.join(run_dir, "journal.jsonl")
    if not os.path.isfile(p):
        return out
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except Exception:  # noqa: BLE001
                continue
    return out


def inspect_run(run_dir: str) -> dict:
    """Read-only summary used by CLI/tests/UI; never modifies the run."""
    run_dir = os.path.abspath(run_dir)
    manifest, state, result = {}, None, None
    for name, target in (("manifest.json", "manifest"), ("state.json", "state"),
                         ("result.json", "result")):
        p = os.path.join(run_dir, name)
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    if target == "manifest":
                        manifest = json.load(f)
                    elif target == "state":
                        state = json.load(f)
                    else:
                        result = json.load(f)
            except Exception:  # noqa: BLE001
                pass
    events = read_journal(run_dir)
    return {"run_dir": run_dir, "manifest": manifest, "state": state,
            "result": result, "journal_events": len(events),
            "journal_tail": events[-20:]}
