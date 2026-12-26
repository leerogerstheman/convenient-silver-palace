"""历练多副本精力计划：纯数据/纯函数，不读写配置、不发送输入。

配置位置 ``config.json → daily.stamina_plan``：

    {
      "version": 1,
      "entries": [
        {"enabled": true, "category": "日常筹备", "kind": "实战锻炼",
         "stage": "一阶", "cost": 30, "mode": "fixed", "runs": 2},
        {"enabled": true, "category": "潜质探索", "kind": "燃烧实验",
         "stage": "auto", "cost": 60, "mode": "auto", "runs": 8}
      ],
      "reserve": 60,          # 保留精力，不参与分配/守卫
      "on_short": "stop",     # 精力不足：stop=停止整个计划 / skip=跳过该条目
      "on_fail": "stop"       # 条目失败：stop=停止整个计划 / skip=跳过该条目
    }

``entries`` 顺序即优先级/执行顺序。旧版 ``daily.stamina``
（category/kind/stage/runs/cost）自动迁移成一条 ``mode=fixed`` 的计划。

预算规则（``allocate``）：

* 先用保留精力之外的可用精力满足所有启用的**固定次数**条目（按顺序），
  自动条目只能使用满足固定条目之后的剩余额度；多个自动条目按顺序分配。
* 自动条目：``min(上限 runs, 剩余额度 // 单轮消耗)``，余数留在账户里。
* 读不到精力：固定条目仍按原次数执行（沿用旧行为，面板处还有一次守卫）；
  自动条目计划 0 次，交给 ``on_short`` 决定停止或跳过，绝不盲刷。
* 显示精力超过上限时只按 240 计算（保守，不把溢出部分当作可花费）。
"""

from __future__ import annotations

STAMINA_CAP = 240
COST = 30
RUNS_MIN = 1
RUNS_MAX = 8
MODES = ("fixed", "auto")
ON_SHORT = ("stop", "skip")
ON_FAIL = ("stop", "skip")
STAGES = ("一阶", "二阶", "三阶", "四阶", "五阶", "六阶")

DEFAULT_CATEGORY = "日常筹备"
DEFAULT_KIND = "实战锻炼"
DEFAULT_STAGE = "一阶"


def _clamp_int(value, default, lo, hi):
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = default
    return max(lo, min(hi, n))


def normalize_cost(value) -> int:
    try:
        return 60 if int(value) == 60 else COST
    except (TypeError, ValueError):
        return COST


def normalize_entry(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    stage = str(raw.get("stage") or DEFAULT_STAGE)
    if stage not in STAGES and stage not in ("auto", "自动", "最高", "自动（最高已解锁）"):
        stage = DEFAULT_STAGE
    if stage in ("自动", "最高", "自动（最高已解锁）"):
        stage = "auto"
    mode_raw = str(raw.get("mode") or "fixed").strip().lower()
    mode = "auto" if mode_raw in ("auto", "自动", "auto_runs") else "fixed"
    return {
        "enabled": bool(raw.get("enabled", True)),
        "category": str(raw.get("category") or DEFAULT_CATEGORY),
        "kind": str(raw.get("kind") or DEFAULT_KIND),
        "stage": stage,
        "cost": normalize_cost(raw.get("cost", COST)),
        "mode": mode,
        "runs": _clamp_int(raw.get("runs", RUNS_MIN), RUNS_MIN, RUNS_MIN, RUNS_MAX),
    }


def _entry_from_legacy(legacy: dict) -> dict:
    raw = dict(legacy or {})
    raw.setdefault("mode", "fixed")
    raw.setdefault("enabled", True)
    return normalize_entry(raw)


def normalize_plan(raw=None, legacy=None) -> dict:
    """Return a complete, validated plan dict (never raises)."""
    raw = raw if isinstance(raw, dict) else {}
    legacy = legacy if isinstance(legacy, dict) else None
    entries_raw = raw.get("entries")
    entries = []
    if isinstance(entries_raw, list) and entries_raw:
        entries = [normalize_entry(e) for e in entries_raw if isinstance(e, dict)]
    elif legacy and legacy.get("kind"):
        entries = [_entry_from_legacy(legacy)]
    elif raw.get("kind"):
        entries = [_entry_from_legacy(raw)]
    if not entries:
        entries = [normalize_entry({})]
    on_short = str(raw.get("on_short") or "stop").lower()
    if on_short not in ON_SHORT:
        on_short = "stop"
    on_fail = str(raw.get("on_fail") or "stop").lower()
    if on_fail not in ON_FAIL:
        on_fail = "stop"
    return {
        "version": 1,
        "entries": entries,
        "reserve": _clamp_int(raw.get("reserve", 0), 0, 0, STAMINA_CAP),
        "on_short": on_short,
        "on_fail": on_fail,
    }


def plan_from_config(cfg) -> dict:
    """Read ``stamina_plan`` from a daily config dict, migrating old ``stamina``."""
    cfg = cfg if isinstance(cfg, dict) else {}
    return normalize_plan(cfg.get("stamina_plan"), legacy=cfg.get("stamina"))


def legacy_mirror(plan, ensure_settings: bool = False) -> dict:
    """The old single-dungeon ``daily.stamina`` shape (first entry)."""
    p = normalize_plan(plan)
    e = p["entries"][0]
    return {
        "category": e["category"],
        "kind": e["kind"],
        "stage": e["stage"],
        "runs": e["runs"],
        "cost": e["cost"],
        "ensure_settings": bool(ensure_settings),
    }


def effective_stamina(stamina, reserve: int = 0, cap: int = STAMINA_CAP):
    """Spendable stamina, or None when the reading is unavailable.

    Readings above the cap are treated as the cap (conservative: overflow is
    not assumed spendable). Values below reserve clamp to 0.
    """
    if stamina is None:
        return None
    try:
        st = int(stamina)
    except (TypeError, ValueError):
        return None
    return max(0, min(st, int(cap)) - max(0, int(reserve or 0)))


def auto_runs(stamina, cost, reserve: int = 0, max_runs: int = RUNS_MAX,
              cap: int = STAMINA_CAP) -> int:
    """How many runs the current stamina affords (0 when unreadable)."""
    available = effective_stamina(stamina, reserve, cap)
    if available is None:
        return 0
    max_runs = _clamp_int(max_runs, RUNS_MAX, 0, RUNS_MAX)
    return max(0, min(max_runs, available // normalize_cost(cost)))


def allocate(plan, stamina=None, cap: int = STAMINA_CAP) -> dict:
    """Pre-plan runs per entry from the current stamina reading.

    Returns ``{"entries": [...], "planned_runs", "planned_cost",
    "stamina", "effective", "reserve", "fixed_required_cost"}``. Each per-entry
    row has ``index, enabled, mode, cost, runs, planned, reason`` where reason
    is ``disabled`` / ``stamina_unknown`` / ``insufficient`` / ``""``.
    """
    p = normalize_plan(plan)
    reserve = p["reserve"]
    eff = effective_stamina(stamina, reserve, cap)
    total_fixed = 0
    for e in p["entries"]:
        if e["enabled"] and e["mode"] == "fixed":
            total_fixed += e["cost"] * e["runs"]
    fixed_left = 0 if eff is None else min(eff, total_fixed)
    auto_left = 0 if eff is None else max(0, eff - total_fixed)
    rows = []
    for i, e in enumerate(p["entries"]):
        row = {"index": i, "enabled": e["enabled"], "mode": e["mode"],
               "cost": e["cost"], "runs": e["runs"], "planned": 0, "reason": ""}
        if not e["enabled"]:
            row["reason"] = "disabled"
        elif e["mode"] == "fixed":
            if eff is None:
                row["planned"] = e["runs"]
            elif fixed_left >= e["cost"] * e["runs"]:
                row["planned"] = e["runs"]
                fixed_left -= e["cost"] * e["runs"]
            else:
                row["reason"] = "insufficient"
        else:
            if eff is None:
                row["reason"] = "stamina_unknown"
            else:
                n = min(e["runs"], auto_left // e["cost"])
                if n > 0:
                    row["planned"] = n
                    auto_left -= n * e["cost"]
                else:
                    row["reason"] = "insufficient"
        rows.append(row)
    planned_runs = sum(r["planned"] for r in rows)
    planned_cost = sum(r["planned"] * r["cost"] for r in rows)
    return {
        "entries": rows,
        "planned_runs": planned_runs,
        "planned_cost": planned_cost,
        "stamina": stamina,
        "effective": eff,
        "reserve": reserve,
        "fixed_required_cost": total_fixed,
    }


def stats(plan) -> dict:
    """Counts/costs for the GUI summary (no stamina reading needed)."""
    p = normalize_plan(plan)
    enabled = [e for e in p["entries"] if e["enabled"]]
    return {
        "total": len(p["entries"]),
        "enabled": len(enabled),
        "fixed": sum(1 for e in enabled if e["mode"] == "fixed"),
        "auto": sum(1 for e in enabled if e["mode"] == "auto"),
        "fixed_runs": sum(e["runs"] for e in enabled if e["mode"] == "fixed"),
        "fixed_cost": sum(e["runs"] * e["cost"] for e in enabled
                          if e["mode"] == "fixed"),
        "reserve": p["reserve"],
        "on_short": p["on_short"],
        "on_fail": p["on_fail"],
    }
