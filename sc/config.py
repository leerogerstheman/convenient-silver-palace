"""配置读写（config.json）。"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "config.json")

DAILY_DEFAULTS = {
    # 每日任务页的流程勾选。顶层勾选框关闭时其下所有子项都不执行。
    "launch": True,
    "auto": True,
    "auto_sub": {"stamina": True, "vine": True, "coffee": True},
    "gift": True,
    "reward": True,
    "reward_sub": {"estate": True, "roaming": True},
    "hotel": True,
    "end": True,
    "end_sub": {"close_script": False, "close_game": False},
    # 自动日常参数
    "stamina": {"category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
                "runs": 1, "cost": 30, "ensure_settings": False},
    "vine": {"claims": 1},
    "coffee": {"claims": 1},
    # 希尔伯特旅馆：tiers 1/2/3 = 摩登时代 / 窃语与秘辛 / 辉煌岁月（可多选/全选）；
    # difficulty 0 = 自动最高已解锁，1..4 = 难度 I..IV；rooms 单层级房间数（1..12）。
    # 多层级固定满 12 间、按周功绩排序，cap_stop=True 时周积分到 3000 即停。
    "hotel_cfg": {"tier": 1, "tiers": [1], "difficulty": 0, "rooms": 1, "runs": 1,
                  "cap_stop": True, "team_mode": "auto", "support_skills": True},
    "schedule": {"enabled": False, "time": "08:00"},
}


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
    "daily": DAILY_DEFAULTS,
    "gift_pref": {"mode": "lowest", "preferred": ""},
    "gucia_dir": "",
    "schedule": {"enabled": False, "time": "08:00"},
    "launch": {"launcher_exe": "", "extra_args": ""},
    "shots": {"auto_cleanup": True, "keep_days": 7, "mask_uid": True},
    "ui": {"preview": True, "preview_ms": 1200, "auto_minimize": True,
           "language": "auto"},
    # Gathering-route presets selected in the Independent page: {route_id: bool}.
    "routes": {},
    "safety": {"dry": False},
}


def _merge(base: dict, data: dict) -> dict:
    """Recursively fill defaults so older config files gain new sub-keys."""
    out = json.loads(json.dumps(base))
    for k, v in (data or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    if os.path.exists(PATH):
        try:
            with open(PATH, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                cfg = _merge(cfg, data)
        except Exception:
            pass
    return cfg


def save(cfg: dict) -> None:
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
