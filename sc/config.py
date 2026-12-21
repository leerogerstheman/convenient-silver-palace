"""配置读写（config.json）。"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "config.json")

DEFAULTS = {
    "steps": {
        "mail": True,
        "signin": True,
        "fourteen": True,
        "events": False,
        "gift": True,
        "store": True,
        "roaming": True,
        "roaming_auto": False,
        "estate": True,
        "detective": True,
        "gacha": False,
    },
    "gift_pref": {"mode": "lowest", "preferred": ""},
    "gucia_dir": "",
    "schedule": {"enabled": False, "time": "08:00"},
    "launch": {"launcher_exe": ""},
    "shots": {"auto_cleanup": True, "keep_days": 7, "mask_uid": True},
    "ui": {"preview": True, "preview_ms": 1200, "auto_minimize": True,
           "language": "auto"},
    # Gathering-route presets selected in the Daily page: {route_id: bool}.
    "routes": {},
    "safety": {"dry": False},
}


def load() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    if os.path.exists(PATH):
        try:
            with open(PATH, encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    cfg[k].update(v)
                else:
                    cfg[k] = v
        except Exception:
            pass
    return cfg


def save(cfg: dict) -> None:
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
