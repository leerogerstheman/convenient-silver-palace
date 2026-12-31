"""Pure planning, validation and serialisation logic for the daily HTML page.

This module is deliberately free of Qt, filesystem and task-runner side effects:
it only shapes dictionaries.  ``gui.web_daily_bridge.DailyWebBridge`` uses it to
read the existing ``cfg['daily']`` block, validate a page-submitted plan and
write back the same canonical shape the native Qt daily page produces.

Production sources of truth reused here:
  * ``sc.config.DAILY_DEFAULTS`` and ``config._migrate_stamina`` semantics
  * ``tasks.stamina_plan`` (normalize / legacy mirror / stats / plan_from_config)
  * ``tasks.runner`` (enabled_items / plan_rows / expected_text)
  * ``tasks.training.DUNGEONS`` (categories and dungeon names)
  * ``tasks.vine.ROLE_ORDER`` and ``tasks.hotel_strategy`` tier names/rules

The page submits the complete canonical plan DTO it received from
``get_snapshot()['plan']``.  Unknown keys, wrong types and out-of-range values
are rejected with a structured ``PlanValidationError`` (``field`` + ``code``)
instead of being silently clamped; the bridge turns that into an error DTO.
Hidden roster fields (``hotel_cfg.team_mode`` / ``team``) are preserved from
the stored configuration and never taken from the page.
"""
from __future__ import annotations

import copy
import math
import re

from sc import config as sc_config
from tasks import runner, stamina_plan as sp, stamina_recovery as srec
from tasks.hotel_strategy import TIER_SHORT, normalize_tiers
from tasks.training import DUNGEONS
from tasks.vine import ROLE_ORDER

CATEGORIES = tuple(DUNGEONS)
STAGES = tuple(sp.STAGES)
GIFT_MODES = ("lowest", "prefer", "only")
HOTEL_TIERS = (1, 2, 3)
HOTEL_DIFFICULTIES = (0, 1, 2, 3, 4)
ENTRIES_MIN = 1
ENTRIES_MAX = 24
PREF_MAX_CHARS = 80
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

PLAN_KEYS = (
    "launch", "auto", "auto_sub", "gift", "gift_pref", "reward", "reward_sub",
    "hotel", "end", "end_sub", "stamina", "stamina_plan", "vine", "coffee",
    "hotel_cfg", "schedule",
)
# Optional additive DTO field.  Older page payloads without it stay valid and
# mean the conservative default (disabled); unknown fields are still rejected.
OPTIONAL_PLAN_KEYS = ("stamina_recovery",)


class PlanValidationError(ValueError):
    """A structured validation failure (never contains user data)."""

    def __init__(self, field: str, code: str):
        super().__init__(f"{field}: {code}")
        self.field = field
        self.code = code


def _fail(field: str, code: str):
    raise PlanValidationError(field, code)


# --------------------------------------------------------------------------- helpers
def _is_int(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(float(value)) and float(value).is_integer())


def _as_int(value, default, lo=None, hi=None):
    try:
        if isinstance(value, bool):
            raise ValueError
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError
        n = int(value)
    except (TypeError, ValueError):
        n = int(default)
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def _first_cat() -> str:
    return CATEGORIES[0]


def _canon_entry(e: dict) -> dict:
    """Canonicalise one entry loaded from config (lenient, never raises)."""
    category = str(e.get("category") or _first_cat())
    if category not in DUNGEONS:
        category = _first_cat()
    kind = str(e.get("kind") or DUNGEONS[category][0])
    if kind not in DUNGEONS[category]:
        kind = DUNGEONS[category][0]
    stage = str(e.get("stage") or sp.DEFAULT_STAGE)
    if stage not in STAGES and stage != "auto":
        stage = sp.DEFAULT_STAGE
    try:
        cost = 60 if int(e.get("cost", 30)) == 60 else 30
    except (TypeError, ValueError):
        cost = 30
    mode = str(e.get("mode") or "fixed").strip().lower()
    if mode not in sp.MODES:
        mode = "fixed"
    return {
        "enabled": bool(e.get("enabled", True)),
        "category": category,
        "kind": kind,
        "stage": stage,
        "cost": cost,
        "mode": mode,
        "runs": _as_int(e.get("runs", 1), 1, sp.RUNS_MIN, sp.RUNS_MAX),
    }


def _deep_merge(base, data):
    out = copy.deepcopy(base)
    if not isinstance(data, dict):
        return out
    for key, value in data.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _normalize_tiers(raw_hc: dict) -> list[int]:
    raw_tiers = raw_hc.get("tiers")
    fallback = raw_hc.get("tier", 1)
    if raw_tiers is None or raw_tiers == []:
        raw_tiers = None
    out = normalize_tiers(raw_tiers, fallback=fallback)
    return sorted(set(int(t) for t in out if int(t) in HOTEL_TIERS)) or [1]


# --------------------------------------------------------------------------- load from config
def plan_from_config(cfg) -> dict:
    """Return the canonical daily plan for a full config dict or a daily dict.

    Accepts either ``cfg`` with a ``daily`` block or an already extracted daily
    block; never mutates the input and never raises on partial/legacy data.
    """
    cfg = cfg if isinstance(cfg, dict) else {}
    if isinstance(cfg.get("daily"), dict):
        raw_daily = cfg.get("daily")
        top_gift = cfg.get("gift_pref")
    else:
        raw_daily = cfg
        top_gift = None
    raw = _deep_merge(sc_config.DAILY_DEFAULTS, raw_daily if isinstance(raw_daily, dict) else {})

    # --- stamina plan: raw stamina_plan wins, else migrate legacy daily.stamina
    raw_plan = raw_daily.get("stamina_plan") if isinstance(raw_daily, dict) else None
    raw_legacy = raw_daily.get("stamina") if isinstance(raw_daily, dict) else None
    raw_legacy = raw_legacy if isinstance(raw_legacy, dict) else None
    if isinstance(raw_plan, dict):
        p = sp.normalize_plan(raw_plan, legacy=raw_legacy)
    elif raw_legacy and raw_legacy.get("kind"):
        p = sp.normalize_plan(None, legacy=raw_legacy)
    else:
        p = sp.normalize_plan(raw.get("stamina_plan"))
    entries = [_canon_entry(e) for e in p["entries"]] or [_canon_entry({})]
    stamina_plan = {
        "version": 1,
        "entries": entries,
        "reserve": _as_int(p.get("reserve", 0), 0, 0, sp.STAMINA_CAP),
        "on_short": p.get("on_short") if p.get("on_short") in ("stop", "skip") else "stop",
        "on_fail": p.get("on_fail") if p.get("on_fail") in ("stop", "skip") else "stop",
    }
    ensure = bool((raw.get("stamina") or {}).get("ensure_settings", False))

    auto_sub = raw.get("auto_sub") if isinstance(raw.get("auto_sub"), dict) else {}
    reward_sub = raw.get("reward_sub") if isinstance(raw.get("reward_sub"), dict) else {}
    end_sub = raw.get("end_sub") if isinstance(raw.get("end_sub"), dict) else {}

    # gift preference: top-level gift_pref wins when truthy, like the native page
    gp = top_gift if isinstance(top_gift, dict) and top_gift else raw.get("gift_pref")
    gp = gp if isinstance(gp, dict) else {}
    gift_mode = str(gp.get("mode") or "lowest")
    if gift_mode not in GIFT_MODES:
        gift_mode = "lowest"
    gift_pref = {"mode": gift_mode, "preferred": str(gp.get("preferred") or "").strip()}

    # vine / coffee
    vine_raw = raw.get("vine") if isinstance(raw.get("vine"), dict) else {}
    role = str(vine_raw.get("role") or ROLE_ORDER[0])
    if role not in ROLE_ORDER:
        role = ROLE_ORDER[0]
    vine = {"claims": _as_int(vine_raw.get("claims", 1), 1, 0, 10), "role": role}
    # Coffee House: runs = sessions to start, claims = shared claim budget.
    # Read the raw daily block (not the merged defaults) so a legacy claims-only
    # config is migrated with the same semantics as config.load / runner.
    raw_coffee = raw_daily.get("coffee") if isinstance(raw_daily, dict) else None
    coffee = sc_config.migrate_coffee_cfg(raw_coffee)

    # hotel
    hc = raw.get("hotel_cfg") if isinstance(raw.get("hotel_cfg"), dict) else {}
    tiers = _normalize_tiers(hc)
    multi = len(tiers) > 1
    rooms = 12 if multi else _as_int(hc.get("rooms", 1) or 1, 1, 1, 12)
    team_mode = str(hc.get("team_mode") or "auto")
    if team_mode not in ("auto", "manual"):
        team_mode = "auto"
    team = copy.deepcopy(hc.get("team")) if isinstance(hc.get("team"), (list, dict)) else None
    hotel_cfg = {
        "tier": tiers[0],
        "tiers": tiers,
        "difficulty": _as_int(hc.get("difficulty", 0) or 0, 0, 0, 4),
        "rooms": rooms,
        "runs": _as_int(hc.get("runs", 1) or 1, 1, 1, 5),
        "cap_stop": bool(hc.get("cap_stop", True)),
        "support_skills": bool(hc.get("support_skills", True)),
        "team_mode": team_mode,
        "team": team,
    }

    # schedule: HH:mm, invalid values fall back to the native 08:00 default
    sc_raw = raw.get("schedule") if isinstance(raw.get("schedule"), dict) else {}
    time_txt = str(sc_raw.get("time") or "08:00").strip()
    if not TIME_RE.match(time_txt):
        time_txt = "08:00"
    schedule = {"enabled": bool(sc_raw.get("enabled", False)), "time": time_txt}

    plan = {
        "launch": bool(raw.get("launch", True)),
        "auto": bool(raw.get("auto", True)),
        "auto_sub": {"mail": bool(auto_sub.get("mail", False)),
                     "stamina": bool(auto_sub.get("stamina", True)),
                     "vine": bool(auto_sub.get("vine", True)),
                     "coffee": bool(auto_sub.get("coffee", True))},
        "gift": bool(raw.get("gift", True)),
        "gift_pref": gift_pref,
        "reward": bool(raw.get("reward", True)),
        "reward_sub": {"estate": bool(reward_sub.get("estate", True)),
                       "roaming": bool(reward_sub.get("roaming", True))},
        "hotel": bool(raw.get("hotel", True)),
        "end": bool(raw.get("end", True)),
        "end_sub": {"close_game": bool(end_sub.get("close_game", False)),
                    "close_script": bool(end_sub.get("close_script", False))},
        "stamina": sp.legacy_mirror(stamina_plan, ensure_settings=ensure),
        "stamina_plan": stamina_plan,
        "stamina_recovery": srec.normalize_config(raw.get("stamina_recovery")),
        "vine": vine,
        "coffee": coffee,
        "hotel_cfg": hotel_cfg,
        "schedule": schedule,
    }
    return plan


# --------------------------------------------------------------------------- strict validation
def _bool(d: dict, key: str, path: str, allowed=None, required=True) -> bool:
    if key not in d:
        if required:
            _fail(path, "missing_field")
        return False
    v = d[key]
    if not isinstance(v, bool):
        _fail(path, "wrong_type")
    return v


def _int(d: dict, key: str, path: str, lo: int, hi: int, choices=None) -> int:
    if key not in d:
        _fail(path, "missing_field")
    v = d[key]
    if not _is_int(v):
        _fail(path, "wrong_type")
    n = int(v)
    if (choices is not None and n not in choices) or n < lo or n > hi:
        _fail(path, "out_of_range" if choices is None else "invalid_value")
    return n


def _text(d: dict, key: str, path: str, max_len: int, *, allow_empty=False,
          max_len_code="too_long") -> str:
    if key not in d:
        _fail(path, "missing_field")
    v = d[key]
    if not isinstance(v, str):
        _fail(path, "wrong_type")
    s = v.strip()
    if not allow_empty and not s:
        _fail(path, "empty")
    if len(s) > max_len:
        _fail(path, max_len_code)
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in s):
        _fail(path, "control_chars")
    return s


def _obj(d: dict, key: str, path: str, allowed, required=()) -> dict:
    if key not in d:
        _fail(path, "missing_field")
    v = d[key]
    if not isinstance(v, dict):
        _fail(path, "wrong_type")
    for k in v:
        if k not in allowed:
            _fail(f"{path}.{k}", "unknown_field")
    for k in required:
        if k not in v:
            _fail(f"{path}.{k}", "missing_field")
    return v


def _enum(value: str, path: str, choices) -> str:
    if value not in choices:
        _fail(path, "invalid_value")
    return value


def validate_plan(payload, existing_plan: dict | None = None) -> dict:
    """Validate a canonical page plan and return the canonical plan to save.

    Raises ``PlanValidationError`` with a stable ``code`` and ``field`` path.
    """
    if not isinstance(payload, dict):
        _fail("plan", "wrong_type")
    for k in payload:
        if k not in PLAN_KEYS and k not in OPTIONAL_PLAN_KEYS:
            _fail(str(k), "unknown_field")
    for k in PLAN_KEYS:
        if k not in payload:
            _fail(k, "missing_field")

    launch = _bool(payload, "launch", "launch")
    auto = _bool(payload, "auto", "auto")
    auto_sub_raw = _obj(payload, "auto_sub", "auto_sub", ("mail", "stamina", "vine", "coffee"),
                        ("stamina", "vine", "coffee"))
    auto_sub = {k: _bool(auto_sub_raw, k, f"auto_sub.{k}") for k in ("stamina", "vine", "coffee")}
    if "mail" in auto_sub_raw:
        auto_sub["mail"] = _bool(auto_sub_raw, "mail", "auto_sub.mail")
    else:
        # Legacy page payloads written before mail became a daily subitem stay
        # conservative: absent means do not start claiming mail.
        auto_sub["mail"] = False

    gift = _bool(payload, "gift", "gift")
    gp_raw = _obj(payload, "gift_pref", "gift_pref", ("mode", "preferred"), ("mode", "preferred"))
    mode = _enum(_text(gp_raw, "mode", "gift_pref.mode", 16), "gift_pref.mode", GIFT_MODES)
    preferred = _text(gp_raw, "preferred", "gift_pref.preferred", PREF_MAX_CHARS,
                      allow_empty=True, max_len_code="too_long")
    gift_pref = {"mode": mode, "preferred": preferred}

    reward = _bool(payload, "reward", "reward")
    reward_sub_raw = _obj(payload, "reward_sub", "reward_sub", ("estate", "roaming"),
                          ("estate", "roaming"))
    reward_sub = {k: _bool(reward_sub_raw, k, f"reward_sub.{k}") for k in ("estate", "roaming")}

    hotel = _bool(payload, "hotel", "hotel")
    end = _bool(payload, "end", "end")
    end_sub_raw = _obj(payload, "end_sub", "end_sub", ("close_game", "close_script"),
                       ("close_game", "close_script"))
    end_sub = {k: _bool(end_sub_raw, k, f"end_sub.{k}") for k in ("close_game", "close_script")}

    # legacy stamina block: only ensure_settings is editable from the page
    st_raw = _obj(payload, "stamina", "stamina",
                  ("category", "kind", "stage", "runs", "cost", "ensure_settings"),
                  ("category", "kind", "stage", "runs", "cost", "ensure_settings"))
    for k in ("category", "kind", "stage"):
        if not isinstance(st_raw.get(k), str):
            _fail(f"stamina.{k}", "wrong_type")
    _int(st_raw, "runs", "stamina.runs", sp.RUNS_MIN, sp.RUNS_MAX)
    _int(st_raw, "cost", "stamina.cost", 30, 60, choices=(30, 60))
    ensure = _bool(st_raw, "ensure_settings", "stamina.ensure_settings")

    # stamina plan
    pl_raw = _obj(payload, "stamina_plan", "stamina_plan",
                  ("version", "entries", "reserve", "on_short", "on_fail"),
                  ("version", "entries", "reserve", "on_short", "on_fail"))
    version = _int(pl_raw, "version", "stamina_plan.version", 1, 1, choices=(1,))
    entries_raw = pl_raw.get("entries")
    if not isinstance(entries_raw, list):
        _fail("stamina_plan.entries", "wrong_type")
    if len(entries_raw) > ENTRIES_MAX:
        _fail("stamina_plan.entries", "too_many_entries")
    if len(entries_raw) < ENTRIES_MIN:
        _fail("stamina_plan.entries", "too_few_entries")
    entries = []
    entry_keys = ("enabled", "category", "kind", "stage", "cost", "mode", "runs")
    for i, raw_e in enumerate(entries_raw):
        base = f"stamina_plan.entries[{i}]"
        e = _obj({"e": raw_e}, "e", base, entry_keys, entry_keys)
        # _obj gave the path base.e.* for nested checks; validate with explicit paths
        enabled = _bool(e, "enabled", f"{base}.enabled")
        cat = _text(e, "category", f"{base}.category", 32)
        if cat not in DUNGEONS:
            _fail(f"{base}.category", "invalid_value")
        kind = _text(e, "kind", f"{base}.kind", 32)
        if kind not in DUNGEONS[cat]:
            _fail(f"{base}.kind", "invalid_value")
        stage = _text(e, "stage", f"{base}.stage", 16)
        if stage not in STAGES and stage != "auto":
            _fail(f"{base}.stage", "invalid_value")
        cost = _int(e, "cost", f"{base}.cost", 30, 60, choices=(30, 60))
        emode = _enum(_text(e, "mode", f"{base}.mode", 16), f"{base}.mode", sp.MODES)
        runs = _int(e, "runs", f"{base}.runs", sp.RUNS_MIN, sp.RUNS_MAX)
        entries.append({"enabled": enabled, "category": cat, "kind": kind, "stage": stage,
                        "cost": cost, "mode": emode, "runs": runs})
    reserve = _int(pl_raw, "reserve", "stamina_plan.reserve", 0, sp.STAMINA_CAP)
    on_short = _enum(_text(pl_raw, "on_short", "stamina_plan.on_short", 8),
                     "stamina_plan.on_short", ("stop", "skip"))
    on_fail = _enum(_text(pl_raw, "on_fail", "stamina_plan.on_fail", 8),
                    "stamina_plan.on_fail", ("stop", "skip"))
    stamina_plan = {"version": version, "entries": entries, "reserve": reserve,
                    "on_short": on_short, "on_fail": on_fail}

    # 稳定剂恢复：新字段，旧页面/旧夹具缺省 = 关闭。严格校验类型与范围，不悄悄夹紧。
    sr_in = payload.get("stamina_recovery", {"enabled": False, "max_per_task": 1, "max_per_day": 1})
    sr_raw = _obj({"stamina_recovery": sr_in}, "stamina_recovery", "stamina_recovery",
                  ("enabled", "max_per_task", "max_per_day"),
                  ("enabled", "max_per_task", "max_per_day"))
    stamina_recovery = {
        "enabled": _bool(sr_raw, "enabled", "stamina_recovery.enabled"),
        "max_per_task": _int(sr_raw, "max_per_task", "stamina_recovery.max_per_task", 0, srec.MAX_USES_LIMIT),
        "max_per_day": _int(sr_raw, "max_per_day", "stamina_recovery.max_per_day", 0, srec.MAX_USES_LIMIT),
    }

    vine_raw = _obj(payload, "vine", "vine", ("claims", "role"), ("claims", "role"))
    claims = _int(vine_raw, "claims", "vine.claims", 0, 10)
    role = _text(vine_raw, "role", "vine.role", 32)
    _enum(role, "vine.role", ROLE_ORDER)
    vine = {"claims": claims, "role": role}

    coffee_raw = _obj(payload, "coffee", "coffee", ("runs", "claims"), ("runs", "claims"))
    coffee = {"runs": _int(coffee_raw, "runs", "coffee.runs", 0, 10),
              "claims": _int(coffee_raw, "claims", "coffee.claims", 0, 10)}

    hc_keys = ("tier", "tiers", "difficulty", "rooms", "runs", "cap_stop",
               "support_skills", "team_mode", "team")
    hc_raw = _obj(payload, "hotel_cfg", "hotel_cfg", hc_keys, hc_keys)
    difficulty = _int(hc_raw, "difficulty", "hotel_cfg.difficulty", 0, 4)
    tiers_in = hc_raw.get("tiers")
    if not isinstance(tiers_in, list):
        _fail("hotel_cfg.tiers", "wrong_type")
    if not tiers_in or len(tiers_in) > 3:
        _fail("hotel_cfg.tiers", "invalid_value")
    tiers = []
    for i, t in enumerate(tiers_in):
        if not _is_int(t) or int(t) not in HOTEL_TIERS:
            _fail(f"hotel_cfg.tiers[{i}]", "invalid_value")
        if int(t) in tiers:
            _fail(f"hotel_cfg.tiers[{i}]", "invalid_value")
        tiers.append(int(t))
    tiers.sort()
    tier = _int(hc_raw, "tier", "hotel_cfg.tier", 1, 3, choices=HOTEL_TIERS)
    rooms = _int(hc_raw, "rooms", "hotel_cfg.rooms", 1, 12)
    runs_h = _int(hc_raw, "runs", "hotel_cfg.runs", 1, 5)
    cap_stop = _bool(hc_raw, "cap_stop", "hotel_cfg.cap_stop")
    support = _bool(hc_raw, "support_skills", "hotel_cfg.support_skills")
    # hidden fields are accepted in the DTO but never trusted from the page
    if "team_mode" not in hc_raw or "team" not in hc_raw:
        _fail("hotel_cfg.team_mode" if "team_mode" not in hc_raw else "hotel_cfg.team",
              "missing_field")
    if _int(hc_raw, "tier", "hotel_cfg.tier", 1, 3, choices=HOTEL_TIERS) != tiers[0]:
        # native page always persists the lowest selected tier as the legacy field
        _fail("hotel_cfg.tier", "invalid_value")
    multi = len(tiers) > 1
    if multi:
        rooms = 12  # multi-tier always plays all 12 rooms per tier

    existing_hc = {}
    if isinstance(existing_plan, dict) and isinstance(existing_plan.get("hotel_cfg"), dict):
        existing_hc = existing_plan["hotel_cfg"]
    hidden_mode = existing_hc.get("team_mode", "auto")
    if hidden_mode not in ("auto", "manual"):
        hidden_mode = "auto"
    hidden_team = copy.deepcopy(existing_hc.get("team")) if isinstance(existing_hc.get("team"), (list, dict)) else None
    hotel_cfg = {
        "tier": tiers[0], "tiers": tiers, "difficulty": difficulty, "rooms": rooms,
        "runs": runs_h, "cap_stop": cap_stop, "support_skills": support,
        "team_mode": hidden_mode, "team": hidden_team,
    }

    sch_raw = _obj(payload, "schedule", "schedule", ("enabled", "time"), ("enabled", "time"))
    sch_enabled = _bool(sch_raw, "enabled", "schedule.enabled")
    time_txt = _text(sch_raw, "time", "schedule.time", 5)
    if not TIME_RE.match(time_txt):
        _fail("schedule.time", "invalid_time")
    schedule = {"enabled": sch_enabled, "time": time_txt}

    return {
        "launch": launch, "auto": auto, "auto_sub": auto_sub,
        "gift": gift, "gift_pref": gift_pref,
        "reward": reward, "reward_sub": reward_sub,
        "hotel": hotel, "end": end, "end_sub": end_sub,
        "stamina": sp.legacy_mirror(stamina_plan, ensure_settings=ensure),
        "stamina_plan": stamina_plan,
        "stamina_recovery": stamina_recovery,
        "vine": vine, "coffee": coffee,
        "hotel_cfg": hotel_cfg, "schedule": schedule,
    }


# --------------------------------------------------------------------------- actions / derived data
def select_all(plan: dict, on: bool) -> dict:
    """Mirror ``MainWindow._set_all_daily`` exactly.

    Production toggles the 14 tick boxes (launch, auto + 4 sub, gift, reward +
    2 sub, hotel, end + close_game + close_script) to ``on``.  In particular
    selecting all also ticks "close game"/"close script"; the page warns about
    that explicitly.  Stamina plan rules and hotel options are left untouched.
    """
    out = copy.deepcopy(plan)
    val = bool(on)
    for k in ("launch", "auto", "gift", "reward", "hotel", "end"):
        out[k] = val
    out["auto_sub"] = {k: val for k in ("mail", "stamina", "vine", "coffee")}
    out["reward_sub"] = {k: val for k in ("estate", "roaming")}
    out["end_sub"] = {"close_game": val, "close_script": val}
    return out


def derive(plan: dict) -> dict:
    """Read-only projections for the page (no IO)."""
    rows = runner.plan_rows(plan)
    return {
        "items": [r["id"] for r in rows],
        "rows": rows,
        "stamina_stats": sp.stats(plan.get("stamina_plan")),
    }


def catalog() -> dict:
    """Static option catalog (canonical Chinese values; labels added by bridge)."""
    return {
        "roles": list(ROLE_ORDER),
        "categories": [{"value": c, "dungeons": list(DUNGEONS[c])} for c in CATEGORIES],
        "stages": list(STAGES),
        "gift_modes": list(GIFT_MODES),
        "difficulties": list(HOTEL_DIFFICULTIES),
        "tiers": [{"value": n, "name": TIER_SHORT[n]} for n in HOTEL_TIERS],
        "limits": {
            "entries_min": ENTRIES_MIN, "entries_max": ENTRIES_MAX,
            "runs_min": sp.RUNS_MIN, "runs_max": sp.RUNS_MAX,
            "reserve_min": 0, "reserve_max": sp.STAMINA_CAP,
            "claims_min": 0, "claims_max": 10,
            "hotel_rooms_min": 1, "hotel_rooms_max": 12, "hotel_multi_rooms": 12,
            "hotel_runs_min": 1, "hotel_runs_max": 5,
            "pref_max_chars": PREF_MAX_CHARS,
        },
    }
