"""配置读写（config.json）。"""
from __future__ import annotations

import json
import os

from sc.ui_backdrop import BACKDROP_DEFAULTS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "config.json")

DAILY_DEFAULTS = {
    # 每日任务页的流程勾选。顶层勾选框关闭时其下所有子项都不执行。
    "launch": True,
    "auto": True,
    # mail = the "claim all" pass on the in-game mailbox.  Off for legacy
    # configs that do not contain it; the current user's config opts in.
    "auto_sub": {"mail": False, "stamina": True, "vine": True, "coffee": True},
    "gift": True,
    "reward": True,
    "reward_sub": {"estate": True, "roaming": True},
    "hotel": True,
    "end": True,
    "end_sub": {"close_script": False, "close_game": False},
    # 自动日常参数
    "stamina": {"category": "日常筹备", "kind": "实战锻炼", "stage": "一阶",
                "runs": 1, "cost": 30, "ensure_settings": False},
    # 多副本精力计划（顺序=优先级）。entries: category/kind/stage/cost/mode/runs/enabled；
    # mode=fixed 固定 runs 次；mode=auto 按当前精力自动算（runs 为上限，1..8）；
    # mode=auto60 自动取最高轮次，按 60 精力/轮作规划预算（忽略 runs，实际领奖
    # 仍按 cost 档位 30/60 扣精力；240 精力时最多 4 轮）。
    # reserve=保留精力；on_short/on_fail=stop 停止整个计划 / skip 跳过当前条目。
    # 旧配置没有 stamina_plan 时由 load() 从上面的 stamina 自动迁移成一条固定计划。
    "stamina_plan": {
        "version": 1,
        "entries": [{"enabled": True, "category": "日常筹备", "kind": "实战锻炼",
                     "stage": "一阶", "cost": 30, "mode": "fixed", "runs": 1}],
        "reserve": 0, "on_short": "stop", "on_fail": "stop",
    },
    "vine": {"claims": 1},
    # 咖啡工坊：runs=实际要完成的日常营业局数（0..10，1 次=一局日常营业）；
    # claims=全部营业合计的成功领奖预算（每局结算最多领 1 次，实际预算=min(claims,runs)）。
    # 旧配置只有 claims（无 runs），由 _migrate_coffee 按旧界面的可见次数语义迁移。
    "coffee": {"runs": 1, "claims": 1},
    # 希尔伯特旅馆：tiers 1/2/3 = 摩登时代 / 窃语与秘辛 / 辉煌岁月（可多选/全选）；
    # difficulty 0 = 自动最高已解锁，1..4 = 难度 I..IV；rooms 单层级房间数（1..12）。
    # 多层级固定满 12 间、按周功绩排序，cap_stop=True 时周积分到 3000 即停。
    "hotel_cfg": {"tier": 1, "tiers": [1], "difficulty": 0, "rooms": 1, "runs": 1,
                  "cap_stop": True, "team_mode": "auto", "support_skills": True},
    # 恢复体力道具（稳定剂）：默认关闭；仅显式开启后才在固定次数计划缺精力时
    # 经 M 地图补充弹窗自动用；max_per_task 每次自动任务 / max_per_day 每个自然日。
    "stamina_recovery": {"enabled": False, "max_per_task": 1, "max_per_day": 1},
    "schedule": {"enabled": False, "time": "08:00"},
}


DEFAULTS = {
    "steps": {
        "mail": True,
        # Retired: sign-in and the 14-day track are no longer daily steps.
        "signin": False,
        "fourteen": False,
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
           "language": "auto", **BACKDROP_DEFAULTS,
           # Daylight / Moonlit Salon web appearance: "dark" (default) or "light".
           "theme": "dark"},
    # Native Independent page controls.  These do NOT alter daily.* checkboxes:
    # vine: runs = rounds to play, claims = total successful-claim budget.
    # coffee: runs = full business sessions, claims = total successful-claim budget.
    # Both counts are clamped again by tasks.runner (0..10; effective claims<=runs).
    "independent": {
        "vine": {"runs": 1, "claims": 1},
        "coffee": {"runs": 1, "claims": 1},
    },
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


def _migrate_stamina(cfg: dict, raw_daily) -> None:
    """Normalize daily.stamina_plan and migrate legacy daily.stamina.

    The old single-dungeon fields stay in place (mirrored from the first
    entry for backward compatibility); a config without ``stamina_plan`` gains a
    one-entry fixed plan built from its legacy fields.
    """
    try:
        from tasks import stamina_plan as sp
    except Exception:
        return
    daily = cfg.get("daily")
    if not isinstance(daily, dict):
        return
    raw = raw_daily if isinstance(raw_daily, dict) else {}
    legacy = raw.get("stamina") if isinstance(raw.get("stamina"), dict) else None
    raw_plan = raw.get("stamina_plan")
    if isinstance(raw_plan, dict):
        plan = sp.normalize_plan(raw_plan, legacy=legacy)
    elif legacy:
        # merged defaults also contain stamina_plan; only the raw file decides
        # whether the old single-dungeon fields must be migrated.
        plan = sp.normalize_plan(None, legacy=legacy)
    else:
        plan = sp.normalize_plan(daily.get("stamina_plan"))
    daily["stamina_plan"] = plan
    ensure = bool((daily.get("stamina") or {}).get("ensure_settings", False))
    daily["stamina"] = sp.legacy_mirror(plan, ensure_settings=ensure)


def migrate_coffee_cfg(raw) -> dict:
    """Return canonical daily Coffee House settings from a stored daily.coffee block.

    Canonical shape: ``{"runs": 0..10, "claims": 0..10}``.  A legacy block has
    only ``claims`` (possibly missing/None/out of range).  The old daily page
    exposed that single count as the Coffee House count; users who set it to N
    expected N sessions, so it migrates to ``runs=N, claims=N``.  ``claims=0``
    was documented as "play one session without claiming" and becomes
    ``runs=1, claims=0``.  Explicit ``runs`` is always honoured, even when it
    differs from ``claims`` (for example runs=2, claims=5 -> at most 2 claims).
    The real execution clamps identically in ``tasks.runner.normalize_coffee_cfg``.
    """
    raw = raw if isinstance(raw, dict) else {}

    def _bounded(value, default):
        try:
            n = int(value)
        except (TypeError, ValueError):
            n = int(default)
        return max(0, min(10, n))

    raw_claims = raw.get("claims", 1)
    if raw_claims is None:
        raw_claims = 0
    claims = _bounded(raw_claims, 1)
    if raw.get("runs") is not None:
        runs = _bounded(raw.get("runs"), 1)
    else:
        runs = max(1, claims)
    return {"runs": runs, "claims": claims}


def _migrate_coffee(cfg: dict, raw_daily) -> None:
    """Normalize daily.coffee; the raw file decides legacy vs explicit runs."""
    daily = cfg.get("daily")
    if not isinstance(daily, dict):
        return
    raw = raw_daily if isinstance(raw_daily, dict) else {}
    daily["coffee"] = migrate_coffee_cfg(raw.get("coffee"))


def _migrate_stamina_recovery(cfg: dict, raw_daily) -> None:
    """Normalize daily.stamina_recovery; a legacy config without it stays off."""
    daily = cfg.get("daily")
    if not isinstance(daily, dict):
        return
    raw = raw_daily.get("stamina_recovery") if isinstance(raw_daily, dict) else None
    try:
        from tasks.stamina_recovery import normalize_config
        daily["stamina_recovery"] = normalize_config(raw)
    except Exception:
        daily["stamina_recovery"] = {"enabled": False, "max_per_task": 1, "max_per_day": 1}


def load() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    raw_daily = None
    if os.path.exists(PATH):
        try:
            with open(PATH, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                raw_daily = data.get("daily")
                cfg = _merge(cfg, data)
        except Exception:
            pass
    _migrate_stamina(cfg, raw_daily)
    _migrate_coffee(cfg, raw_daily)
    _migrate_stamina_recovery(cfg, raw_daily)
    return cfg


def save(cfg: dict) -> None:
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
