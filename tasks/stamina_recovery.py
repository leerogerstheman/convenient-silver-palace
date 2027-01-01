"""稳定剂恢复精力：默认关闭、显式固定目标优先取用、可限额、可核对。

本模块把三件事分开：
  * 纯策略（normalize_config / recovery_units_for_progress / merge_fixed_allocation）
    不读写文件、不输入；固定次数条目才是用户明确目标，auto / auto60 永远不会因为
    恢复道具而多出轮次。目标优先：每枚名义 +60 先投影到封顶后的有效精力
    min(240, raw + k*60)，允许最后一枚即使名义越过 240、实际只补 1..59 点也用于补齐
    显式固定目标；预算判断不再用 floor((240-raw)/60) 把最后一枚挡掉。
  * 实机驱动 MapStaminaRecoveryUI：只读背包核对库存；真正使用只走 M 地图右上角
    精力栏目的「+」→「精力补充 / 消耗1稳定剂补充60精力」→「确认」。背包只读不点使用。
  * 控制器 StaminaRecoveryController：确认前把尝试写入每日账本（失败/未证实也不退还额度），
    确认只用一次点击；库存恰好 -1 且到账可被证明才确认：未封顶/溢出观测增益 60（或同时
    自然 +1 的 61）记道具有效信用 60；封顶到 240 且 before<240 时只记实际 gap
    （如 182→240 实增 58、信用 58），不把自然恢复或封顶差额虚记为 +60。到账不足/读不到/
    库存不符一律不确认、信用 0、单次后停止且不重试。
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata

from tasks import stamina_plan as sp

ITEM_NAME = "稳定剂"
ITEM_DESC_SNIPPET = "使用后可恢复60点精力"
DIALOG_PHRASE = "消耗1稳定剂补充60精力"
RESTORE_PER_USE = 60
STAMINA_CAP = sp.STAMINA_CAP
MAX_NATURAL_TICK_DURING_CONFIRM = 1
MAX_USES_LIMIT = 10
DEFAULT_CONFIG = {"enabled": False, "max_per_task": 1, "max_per_day": 1}
TARGET_CATEGORY = "贵重物"
INVENTORY_CATEGORIES = ("动机", "养成材料", "消耗品", "其他材料", "委托", "贵重物")
# 1538x870 基准帧实测：E 从默认「动机」循环到「贵重物」共 5 次；保留一轮余量。
INVENTORY_MAX_NEXT = 10
# 2027-01-01 18:50–18:53 只读逐格核实 + 脱敏截图复核：当前「贵重物」网格3行，前两行
# 各9格、第三行8格；整行图标右移一列（步距约115px），稳定剂从 2026-12-31 的
# (668,421) 移到 (783,421)；现在 (668,421) 是「历练的秘藏箱」（礼包 x8，带“使用”
# 按钮）。候选只枚举已观察到的当前第三行8个物品格中心，不含行外/空白/右侧按钮。
# 点击只做选中，绝不点使用/确认；每格都必须重新通过稳定剂标题+“使用后可恢复60点
# 精力”描述核对。运行期缓存本实例上次真正通过身份核对的格位优先复用；缓存若变旧
# 同样先重新核对失败再回退全行枚举。全部不符则保守返回 item_identity_unverified。
STOCK_CELL_XY = (783, 421)          # 当前已核实：稳定剂（标题/描述/库存 x19）
LEGACY_STOCK_CELL_XY = (668, 421)   # 2026-12-31 已核实：当时是稳定剂；2027-01-01 为礼包
STOCK_CELL_CANDIDATES = (
    STOCK_CELL_XY,
    LEGACY_STOCK_CELL_XY,
    (898, 421),
    (553, 421),
    (438, 421),
    (323, 421),
    (208, 421),
    (93, 421),
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER_PATH = os.path.join(ROOT, "logs", "stamina_recovery_ledger.json")

_SUMMARY_RE = re.compile(r"(\d{1,3})\s*/\s*240")


def _clamp(value, default, lo, hi):
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = int(default)
    return max(lo, min(hi, n))


def _is_plain_int(value) -> bool:
    """True only for real ints: bool / str / float / None never count as readings."""
    return isinstance(value, int) and not isinstance(value, bool)


def normalize_config(raw) -> dict:
    """只接受显式结构；缺省 / 旧配置 / 非法值一律安全回落为关闭。"""
    raw = raw if isinstance(raw, dict) else {}
    return {
        "enabled": raw.get("enabled") is True,
        "max_per_task": _clamp(raw.get("max_per_task", 1), 1, 0, MAX_USES_LIMIT),
        "max_per_day": _clamp(raw.get("max_per_day", 1), 1, 0, MAX_USES_LIMIT),
    }


def config_summary(cfg) -> str:
    c = normalize_config(cfg)
    lmt = f"每次任务最多 {c['max_per_task']} 个、每日最多 {c['max_per_day']} 个"
    if not c["enabled"]:
        return "恢复道具默认关闭（不会自动使用）"
    return ("恢复道具已开启：仅补固定次数目标的缺口，" + lmt
            + "；按精力自动/自动最高不会因道具加轮次；目标优先，最后一枚可补齐显式固定目标"
              "（按封顶后的有效值规划，实际有效入账以确认到账为准）；读不到、库存不足或确认异常时停止")


# ------------------------------------------------------------------ pure policy
def _fixed_rows(p, raw):
    return [r for r in sp.allocate(p, raw)["entries"]
            if r["enabled"] and r["mode"] == "fixed"]


def _fixed_complete(p, raw) -> bool:
    rows = _fixed_rows(p, raw)
    return bool(rows) and all(r["planned"] >= r["runs"] for r in rows)


def _fixed_progressed(p, base_alloc, candidate_alloc) -> bool:
    """True when some enabled fixed row plans more than in the baseline allocation."""
    base_fixed = {r["index"]: r["planned"] for r in base_alloc["entries"] if r["mode"] == "fixed"}
    for r in candidate_alloc["entries"]:
        if r["mode"] == "fixed" and r["enabled"] and r["planned"] > base_fixed.get(r["index"], 0):
            return True
    return False


def recovery_units_for_progress(plan, raw_stamina, max_units: int) -> dict:
    """至少还要确认几个道具，才新增/完成一个启用的固定次数条目（不超过 max_units）。

    返回 ``{"units": k, "reason": ""|"stamina_unknown"|"no_fixed_target"|
    "no_gap"|"budget_insufficient"|"capacity_insufficient"}``。

    目标优先：每枚的名义 +60 先投影到封顶后的有效精力
    ``min(STAMINA_CAP, raw + k*60)``，再用该有效值调用 ``allocate`` 比较固定行。
    因此最后一枚即使名义越过 240、游戏里实际只增加 1..59 点，只要能让显式固定目标
    的 planned 相比 base 增加/完成，也计入所需枚数；auto / auto60 永远不构成理由，
    也不会因此增加轮次；reserve 仍由 ``allocate`` 保护。

    原因区分：
      * ``budget_insufficient``：剩余使用额度内还凑不出任何固定目标的进展（或缺额度）；
      * ``capacity_insufficient``：即使把有效值补到容量上限 240（含扣除 reserve 后），
        仍无法解锁/完成任何启用的固定目标；已在上限但目标仍不可达也归此类。
    """
    p = sp.normalize_plan(plan)
    if raw_stamina is None or isinstance(raw_stamina, bool):
        return {"units": 0, "reason": "stamina_unknown"}
    try:
        raw = int(raw_stamina)
    except (TypeError, ValueError):
        return {"units": 0, "reason": "stamina_unknown"}
    enabled_fixed = [e for e in p["entries"] if e["enabled"] and e["mode"] == "fixed"]
    if not enabled_fixed:
        return {"units": 0, "reason": "no_fixed_target"}
    base = sp.allocate(p, raw)
    if _fixed_complete(p, raw):
        return {"units": 0, "reason": "no_gap"}
    try:
        mx = max(0, int(max_units))
    except (TypeError, ValueError):
        mx = 0
    if mx <= 0:
        return {"units": 0, "reason": "budget_insufficient"}
    # 投影到容量上限仍不能带来任何启用固定行的进展：再多的道具也无法补齐
    # （目标总成本超过可用容量、reserve 把有效值压低、或读数已在上限但目标仍不可达）。
    if not _fixed_progressed(p, base, sp.allocate(p, STAMINA_CAP)):
        return {"units": 0, "reason": "capacity_insufficient"}
    for k in range(1, mx + 1):
        projected = min(STAMINA_CAP, raw + k * RESTORE_PER_USE)
        if _fixed_progressed(p, base, sp.allocate(p, projected)):
            return {"units": k, "reason": ""}
    # 补到容量上限可以进展，但所需枚数超过剩余额度；不用半途无效的道具。
    return {"units": 0, "reason": "budget_insufficient"}


def merge_fixed_allocation(plan, raw_after_recovery, baseline_alloc) -> dict:
    """固定条目用恢复后的真实精力重算；自动条目逐项沿用恢复前预算。

    因此恢复得到的余量永远不会把 auto / auto60 变成新的刷取轮数。
    """
    p = sp.normalize_plan(plan)
    boosted = sp.allocate(p, raw_after_recovery)
    rows = []
    for b, n in zip(baseline_alloc.get("entries") or [], boosted.get("entries") or []):
        rows.append(dict(n) if n.get("mode") == "fixed" else dict(b))
    return {
        "entries": rows,
        "planned_runs": sum(r.get("planned", 0) for r in rows),
        "planned_cost": sum(r.get("planned", 0) * r.get("cost", 0) for r in rows),
        "planned_budget": sum(r.get("planned", 0) * r.get("budget_cost", 0) for r in rows),
        "stamina": raw_after_recovery,
        "effective": boosted.get("effective"),
        "reserve": p["reserve"],
        "fixed_required_cost": baseline_alloc.get("fixed_required_cost", 0),
        "baseline_planned_runs": baseline_alloc.get("planned_runs", 0),
        "baseline_planned_cost": baseline_alloc.get("planned_cost", 0),
    }


# ----------------------------------------------------------------- daily ledger
def _day(now=None) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(float(now if now is not None else time.time())))


def ledger_path(path=None) -> str:
    if path:
        return str(path)
    env = os.environ.get("SP_STAMINA_RECOVERY_LEDGER")
    return str(env) if env else LEDGER_PATH


def read_daily_ledger(path=None, now=None) -> dict:
    """只记录“已预留确认次数”；不存账号、UID、token 或截图。损坏时 fail-closed。"""
    path = ledger_path(path)
    out = {"ok": True, "date": _day(now), "attempts": 0, "path": path, "reason": ""}
    if not os.path.exists(path):
        return out
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("ledger root is not an object")
        if data.get("date") == out["date"]:
            n = data.get("attempts", 0)
            if not isinstance(n, int) or isinstance(n, bool) or n < 0:
                raise ValueError("bad attempts")
            out["attempts"] = n
        elif data.get("date") not in (None, ""):
            out["attempts"] = 0
        else:
            raise ValueError("bad date")
        return out
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "date": out["date"], "attempts": None, "path": path,
                "reason": f"ledger_invalid:{type(exc).__name__}"}


def reserve_daily_attempt(path=None, now=None) -> dict:
    """在发确认点击前原子占一个每日名额。失败就不允许点击。"""
    path = ledger_path(path)
    info = read_daily_ledger(path, now)
    if not info.get("ok"):
        return info
    day = info["date"]
    attempts = int(info["attempts"]) + 1
    payload = {"version": 1, "date": day, "attempts": attempts}
    tmp = f"{path}.tmp.{os.getpid()}"
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp, path)
        return {"ok": True, "date": day, "attempts": attempts, "path": path, "reason": ""}
    except Exception as exc:  # noqa: BLE001
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return {"ok": False, "date": day, "attempts": None, "path": path,
                "reason": f"ledger_write_failed:{type(exc).__name__}"}


# ---------------------------------------------------------------- evidence/report
def _empty_report(cfg) -> dict:
    return {"version": 1, "config": dict(cfg), "status": "disabled", "reason": "",
            "error": "", "attempted": 0, "confirmed_uses": 0, "restored_total": 0,
            "unconfirmed_attempts": 0, "events": [], "daily_date": "", "daily_attempts": 0,
            "stock_before": None, "stock_after": None}


def _refresh_report(report, controller=None, ledger_info=None):
    evs = report.get("events") or []
    report["confirmed_uses"] = sum(1 for e in evs if e.get("confirmed") is True)
    report["restored_total"] = sum(int(e.get("restored") or 0) for e in evs
                                   if e.get("confirmed") is True)
    report["unconfirmed_attempts"] = sum(1 for e in evs if e.get("confirmed") is not True)
    if evs:
        report["stock_before"] = evs[0].get("before_stock")
        report["stock_after"] = evs[-1].get("after_stock")
    if controller is not None:
        report["attempted"] = int(getattr(controller, "attempted", 0))
    if isinstance(ledger_info, dict):
        report["daily_date"] = str(ledger_info.get("date") or "")
        report["daily_attempts"] = ledger_info.get("attempts")
    return report


def _recovery_credit_from_raw(before_stamina, after_stamina) -> dict:
    """从原始 before/after 精力重算一枚稳定剂可证明的有效入账；不信任已存 restored。

    调用方必须先核对 dispatched=True 且库存恰好 -1。接受的观测：
      * 未封顶 / 溢出 A：观测增益 60（名义全额），或 61（同时自然恢复 +1，只记道具 60）。
        after 可 >240；after<240 的普通未封顶同样适用。自然的 +1 永不入道具信用。
      * 封顶 B：after 恰为 240 且 before<240，实增 1..59；信用=实增 gap=240-before
        （例 182→240 信用 58、239→240 信用 1）。before=180 的 60 已属全额；
        before=179→240 是实增 61，属上一条，只能按 +60 道具 +1 自然信用。
      * 其余（0/负增益、未封顶 1..59 或 62+、after=240 但 gap>60、读不到/非 int）不确认。
    """
    out = {"accepted": False, "credit": 0, "observed_gain": None,
           "nominal": RESTORE_PER_USE, "cap_loss": None, "natural_gain": None,
           "reason": ""}
    if not _is_plain_int(before_stamina) or not _is_plain_int(after_stamina):
        out["reason"] = "stamina_unreadable"
        return out
    before, after = int(before_stamina), int(after_stamina)
    if before < 0 or after < 0:
        out["reason"] = "stamina_out_of_range"
        return out
    gain = after - before
    out["observed_gain"] = gain
    natural = 0
    if gain == RESTORE_PER_USE:
        credit = RESTORE_PER_USE
    elif gain == RESTORE_PER_USE + MAX_NATURAL_TICK_DURING_CONFIRM:
        credit = RESTORE_PER_USE
        natural = gain - RESTORE_PER_USE
    elif after == STAMINA_CAP and before < STAMINA_CAP and 1 <= gain <= RESTORE_PER_USE:
        credit = gain
    else:
        out["reason"] = f"stamina_gain_{gain:+d}_not_verified"
        return out
    out.update(accepted=True, credit=credit, cap_loss=RESTORE_PER_USE - credit,
               natural_gain=natural, reason="")
    return out


def _event_proven_credit(ev):
    """Recompute one event's effective credit from raw evidence only (None if unproven)."""
    if not isinstance(ev, dict) or ev.get("confirmed") is not True or ev.get("dispatched") is not True:
        return None
    bs, as_ = ev.get("before_stock"), ev.get("after_stock")
    bst, ast = ev.get("before_stamina"), ev.get("after_stamina")
    if not all(_is_plain_int(v) for v in (bs, as_, bst, ast)):
        return None
    if bs < 0 or as_ < 0 or bs - as_ != 1:
        return None
    rec = _recovery_credit_from_raw(bst, ast)
    return rec if rec["accepted"] else None


def verified_recovery_credit(report) -> dict:
    """从 Trainer 报告独立复核可计入扣费口径的有效恢复额度；任何形状不对都不计入。

    逐事件仅信原始 before/after_stock 与 before/after_stamina：要求 confirmed is True、
    dispatched is True、库存恰好 -1、原始观测按上面规则可证明；并校验事件 restored
    （以及存在的 nominal/observed_gain/cap_loss/natural_gain 加性字段）与重算值完全一致。
    汇总必须满足 credit==restored_total、uses==confirmed_uses。restored 不再固定为 60：
    封顶 B 事件按其实际有效信用（如 58/1）入账；伪造/自相矛盾/未证实的报告整体信用 0。
    """
    zero = {"credit": 0, "uses": 0, "observed_gain": 0, "events": []}
    if not isinstance(report, dict) or not isinstance(report.get("events"), list):
        return zero
    out = {"credit": 0, "uses": 0, "observed_gain": 0, "events": []}
    for ev in report["events"]:
        if not isinstance(ev, dict):
            return zero
        if ev.get("confirmed") is not True:
            claimed = ev.get("restored", 0)
            if not _is_plain_int(claimed) or claimed != 0:
                return zero
            continue
        rec = _event_proven_credit(ev)
        if rec is None:
            return zero
        claimed = ev.get("restored")
        if not _is_plain_int(claimed) or claimed != rec["credit"]:
            return zero
        for key in ("nominal", "observed_gain", "cap_loss", "natural_gain"):
            if key in ev and (not _is_plain_int(ev[key]) or ev[key] != rec[key]):
                return zero
        out["credit"] += rec["credit"]
        out["uses"] += 1
        out["observed_gain"] += rec["observed_gain"]
        out["events"].append(dict(ev))
    uses_claim, credit_claim = report.get("confirmed_uses"), report.get("restored_total")
    if not _is_plain_int(uses_claim) or not _is_plain_int(credit_claim):
        return zero
    if out["uses"] != uses_claim or out["credit"] != credit_claim:
        return zero
    return out


_STATUS_TEXT = {
    "disabled": "恢复道具未启用",
    "no_fixed_target": "未使用（没有启用的固定次数条目；按精力自动/自动最高不构成使用理由）",
    "no_gap": "未使用（固定目标无缺口）",
    "stamina_unknown": "未使用（读不到精力）",
    "limit_reached": "未继续使用（已达次数上限）",
    "stock_insufficient": "未使用（稳定剂库存不足）",
    "budget_insufficient": "未使用（剩余使用额度不足以补齐下一个固定目标；未消耗道具）",
    "capacity_insufficient": "未使用（即使补到精力容量上限仍不足以完成启用的固定目标；未消耗道具）",
    "used": "已使用并确认",
    "partial": "已使用并确认，但仍有固定目标缺口",
    "failed": "未使用（操作/读取失败，已保守停止）",
    "unverified": "已发确认但未获有效到账证据，停止且不再重试",
}


def report_text(report) -> str:
    """面向任务报告的短说明：只含物品/计数/前后值，不含任何账号标识。

    已确认事件的新口径文字同时展示：库存前后、地图精力前后、实增 observed_gain、
    名义每枚 +60、有效入账（=restored/信用）、封顶少入账（60-信用），自然 +1 单独说明
    且不计道具信用。未确认事件只展示实际观测到的变化并明确“未计入信用”，不再硬编码
    恢复+60。显示前会从原始字段重算；与 stored restored 不一致的确认记录按未证实显示。
    """
    if not isinstance(report, dict) or not report:
        return ""
    status = str(report.get("status") or "")
    text = _STATUS_TEXT.get(status, status or "未执行")
    evs = report.get("events") or []
    if isinstance(evs, list) and evs:
        bits = []
        proven_n = 0
        nominal_total = 0
        credited_total = 0
        loss_total = 0
        for e in evs:
            if not isinstance(e, dict):
                bits.append("事件形状异常，未计入信用")
                continue
            rec = _event_proven_credit(e)
            claimed = e.get("restored")
            if rec is not None and _is_plain_int(claimed) and claimed == rec["credit"]:
                proven_n += 1
                nominal_total += rec["nominal"]
                credited_total += rec["credit"]
                loss_total += rec["cap_loss"]
                nat_txt = (f"（其中自然恢复 +{rec['natural_gain']} 不计道具信用）"
                           if rec["natural_gain"] else "")
                bits.append(f"稳定剂 {e.get('before_stock')}→{e.get('after_stock')}（库存-1），"
                            f"确认成功：精力 {e.get('before_stamina')}→{e.get('after_stamina')}，"
                            f"实增 {rec['observed_gain']:+d}{nat_txt}；名义每枚 +{rec['nominal']}，"
                            f"有效入账 +{rec['credit']}，封顶少入账 {rec['cap_loss']}")
                continue
            if e.get("confirmed") is True:
                bits.append("确认记录未通过原始库存/精力与入账重算，未计入信用，不盲目重试")
                continue
            obs = e.get("observed_gain")
            bst, ast = e.get("before_stamina"), e.get("after_stamina")
            if not _is_plain_int(obs) and _is_plain_int(bst) and _is_plain_int(ast):
                obs = ast - bst
            if _is_plain_int(obs):
                bits.append(f"未证实：稳定剂 {e.get('before_stock')}→{e.get('after_stock')}，"
                            f"精力 {bst}→{ast}（实测变化 {obs:+d}），未计入信用，不盲目重试")
            else:
                bits.append(f"未证实：稳定剂 {e.get('before_stock')}→{e.get('after_stock')}，"
                            f"精力后测读不到（实测变化未知），未计入信用，不盲目重试")
        text += "；".join(bits)
        claims_ok = (_is_plain_int(report.get("confirmed_uses"))
                     and _is_plain_int(report.get("restored_total"))
                     and proven_n == report.get("confirmed_uses")
                     and credited_total == report.get("restored_total"))
        if not claims_ok:
            # Never headline a tampered summary as confirmed/used when the raw
            # events do not add up to its own claims.
            text = "报告状态与原始事件证据不一致，未计入信用；" + "；".join(bits)
        if proven_n:
            text += (f"；合计确认 {proven_n} 枚：名义共 +{nominal_total}，"
                     f"有效入账共 +{credited_total}，封顶少入账共 {loss_total}")
    elif report.get("confirmed_uses"):
        # A legitimate controller report always carries the raw per-event list.
        # A headline claiming confirmed uses without any recomputable event is
        # never presented as verified success.
        text = "报告声称有已确认恢复，但缺少可逐笔重算的原始事件，未计入信用"
    if report.get("reason") and status not in ("used", "no_gap", "disabled"):
        text += f"（{report.get('reason')}）"
    return text


# --------------------------------------------------------------- OCR token helpers
def _norm(s) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(s or "")))


# OCR can misread the bottom-left account label as UID/JID or digits; the PNG is
# already masked by mask_uid(), and the companion JSON must never grow a raw
# account identifier either. Six-digit runs never occur in the HUD tokens this
# module needs (item count, x19, 240, percentages, ms), so dropping them is safe.
_SENSITIVE_EVIDENCE_TEXT_RE = re.compile(r"(?:UID|JID|U[I1L]D|J[I1]D|\d{6,})", re.IGNORECASE)


def _sensitive_evidence_text(text) -> bool:
    return bool(_SENSITIVE_EVIDENCE_TEXT_RE.search(str(text or "")))


def _tok_dicts(items):
    out = []
    for it in items or []:
        try:
            if isinstance(it, dict):
                text, score, box = it.get("text", ""), it.get("score", 0.0), it.get("box")
            else:
                text, score, box = it[0], it[1], it[2]
            box = [float(v) for v in box]
            if len(box) != 4:
                continue
            out.append({"text": _norm(text), "raw": str(text), "score": float(score or 0), "box": box})
        except Exception:  # noqa: BLE001
            continue
    return [t for t in out if t["text"]]


def parse_map_state(items) -> dict:
    toks = _tok_dicts(items)
    for it in toks:
        m = _SUMMARY_RE.search(it["text"])
        if m:
            return {"stamina": int(m.group(1)), "box": it["box"], "token": it["text"]}
    return {"stamina": None, "box": None, "token": ""}


def parse_inventory_state(items) -> dict:
    toks = _tok_dicts(items)
    out = {"is_inventory": any(t["text"] == "背包" for t in toks[:8]),
           "category": "", "title_ok": False, "desc_ok": False, "stock": None}
    for t in toks[:15]:
        if t["text"] in INVENTORY_CATEGORIES and t["box"][0] < 320 and t["box"][1] < 140:
            out["category"] = t["text"]
            break
    right = [t for t in toks if t["box"][0] >= 1050]
    out["title_ok"] = any(t["text"] == ITEM_NAME and 95 <= t["box"][1] <= 180 for t in right)
    desc = "".join(t["text"] for t in right)
    out["desc_ok"] = ITEM_DESC_SNIPPET in desc
    for t in right:
        m = re.fullmatch(r"[x×X](\d{1,4})", t["text"])
        if m and 195 <= t["box"][1] <= 290:
            out["stock"] = int(m.group(1))
            break
    return out


def parse_dialog_state(items) -> dict:
    toks = _tok_dicts(items)
    flat = "".join(t["text"] for t in toks)
    phrase = DIALOG_PHRASE in flat
    title = ("精力补充" in flat) or ("选择精力补充方式" in flat)
    confirm = next((t for t in toks if t["text"] == "确认" and t["box"][1] > 450), None)
    cancel = next((t for t in toks if t["text"] == "取消" and t["box"][1] > 450), None)
    st = parse_map_state(items).get("stamina")
    # First-layer「选择精力补充方式」ONLY: the stabilizer card's quantity is the
    # pure-digit token at the observed fixed position (1538x870 baseline: x~700,
    # y~410, above「消耗1稳定剂补充60精力」); the currency card count is at x~803.
    # The second final-confirm frame has phrase=False, so it never contributes here.
    offer_quantity = None
    if phrase and title:
        offers = []
        for t in toks:
            if not re.fullmatch(r"\d{1,4}", t["text"]):
                continue
            x, y, w, h = t["box"]
            if 640 <= x <= 760 and 380 <= y <= 450 and 10 <= w <= 80 and 10 <= h <= 45:
                offers.append((abs(x - 700.0) + abs(y - 410.0), int(t["text"])))
        if offers:
            offer_quantity = min(offers)[1]
    return {"present": bool(title or phrase), "phrase": phrase, "title": title,
            "ready": bool(phrase and title and confirm is not None and cancel is not None),
            "confirm": confirm, "cancel": cancel, "stamina": st,
            "offer_quantity": offer_quantity}


def _refill_menu_decrement_verified(after_offer_quantity, before_offer_quantity) -> bool:
    """After the final confirmation, the reopened first-layer refill menu must show
    the stabilizer card quantity decreased by exactly one versus the pre-confirm menu.
    Unknown/missing/mismatched quantities are never treated as arrival proof."""
    if not _is_plain_int(after_offer_quantity) or not _is_plain_int(before_offer_quantity):
        return False
    return after_offer_quantity >= 0 and after_offer_quantity == before_offer_quantity - 1


def _post_reward_arrival_verified(out, dialog_state, st_now, reward_dismissed):
    """Return (settled, via_refill_menu) for a post-final-confirm observation.

    Only after the final confirmation click AND reward「已获得60」was seen and its
    blank card dismissed. The map HUD reading is judged by the same raw arrival rule
    used for accounting (``_recovery_credit_from_raw``):
      * normal/overflow gain 60, or 61 with one natural tick -> accepted, credit 60;
      * capped B after==240 with before<240 and real gain 1..59 -> accepted, credit gap;
      * unchanged/old/short/excess/unreadable readings -> rejected (keep waiting).
    Two stable shapes are accepted: bare map HUD (dialog absent), or the first-layer
    refill menu returned after reward dismissal, which must also show the stabilizer
    card quantity decreased by exactly one. Missing/mismatched quantity is rejected.
    """
    if not isinstance(out, dict) or out.get("final_confirmation_clicked") is not True:
        return False, False
    if out.get("reward_obtained_seen") is not True or reward_dismissed is not True:
        return False, False
    if st_now is None or not _is_plain_int(st_now):
        return False, False
    raw = _recovery_credit_from_raw(out.get("before_stamina"), st_now)
    # accepted already implies a provable positive credit (60 normal/overflow, or
    # the real 1..59 capped gap); keep the explicit positive-credit guard in one
    # place for both the bare-HUD and refill-menu paths.
    if not raw["accepted"] or int(raw.get("credit") or 0) <= 0:
        return False, False
    present = bool(dialog_state.get("present"))
    if not present:
        return True, False
    refill_ready = bool(dialog_state.get("present") and dialog_state.get("phrase")
                        and dialog_state.get("title") and dialog_state.get("ready")
                        and dialog_state.get("confirm") is not None
                        and dialog_state.get("cancel") is not None)
    if not refill_ready:
        return False, False
    if not _refill_menu_decrement_verified(dialog_state.get("offer_quantity"),
                                           out.get("before_offer_quantity")):
        return False, False
    return True, True


def _world_markers(text: str) -> bool:
    s = str(text or "")
    return any(w in s for w in ("召唤马匹", "功能轮盘", "缓行Shift", "缓行Ctr"))


# ------------------------------------------------------------- live M-map driver
class MapStaminaRecoveryUI:
    """实机驱动。库存读取仅用 B 背包；消耗只走 M 地图「+」弹窗的确认。"""
    def __init__(self, live, log=None, evidence_dir=None, sleep=time.sleep):
        self.L = live
        self.log = log or (lambda *a: None)
        self.evidence_dir = evidence_dir or os.environ.get("SP_STAMINA_RECOVERY_EVIDENCE") or ""
        self.sleep = sleep
        self._last_items = []
        self._last_frame = None
        # Last cell that actually passed the exact title+description identity
        # check in this driver instance. Additive speed hint only: it is still
        # re-verified on every read and never accepted by position alone.
        self._verified_stock_cell = None

    def _stock_cell_candidates(self):
        """Cached verified cell first (if it is a known grid cell), then the full row-3 enumeration."""
        cached = self._verified_stock_cell
        ordered = []
        if cached in STOCK_CELL_CANDIDATES:
            ordered.append(cached)
        for cell in STOCK_CELL_CANDIDATES:
            if cell not in ordered:
                ordered.append(cell)
        return tuple(ordered)

    def _observe(self):
        f = self.L.frame()
        items = self.L.texts(f)
        self._last_frame = f
        self._last_items = items
        return items

    def _text(self, items=None):
        its = self._last_items if items is None else items
        return " | ".join(str(t[0]) if not isinstance(t, dict) else str(t.get("text", "")) for t in its)

    def _snapshot(self, name, items=None):
        if not self.evidence_dir:
            return None
        try:
            import cv2
            from sc.shots_cleanup import mask_uid
            os.makedirs(self.evidence_dir, exist_ok=True)
            frame = self._last_frame if self._last_frame is not None else self.L.frame()
            png = os.path.join(self.evidence_dir, name + ".png")
            cv2.imwrite(png, mask_uid(frame))
            safe = []
            for it in (self._last_items if items is None else items):
                try:
                    t, s, b = it[0], it[1], it[2]
                    if _sensitive_evidence_text(t):
                        continue
                    safe.append({"text": str(t), "score": float(s), "box": [float(x) for x in b]})
                except Exception:  # noqa: BLE001
                    continue
            with open(os.path.join(self.evidence_dir, name + ".json"), "w", encoding="utf-8") as fh:
                json.dump(safe, fh, ensure_ascii=False, indent=1)
            return png
        except Exception as exc:  # noqa: BLE001
            self.log(f"[恢复道具] 证据保存失败（不影响保守判定）：{type(exc).__name__}")
            return None

    def _wait_world(self, timeout=3.5):
        end = time.time() + timeout
        while time.time() < end:
            its = self._observe()
            if _world_markers(self._text(its)):
                return True
            self.sleep(0.25)
        return _world_markers(self._text(self._observe()))

    def _poll_inventory(self, timeout=2.0):
        end = time.time() + timeout
        last = {}
        while time.time() < end:
            its = self._observe()
            last = parse_inventory_state(its)
            if last["is_inventory"]:
                return last, its
            self.sleep(0.25)
        return last, self._last_items

    def read_inventory(self, verify_item=True):
        """打开 B 背包 → E 切到贵重物 → 按候选格位只读选中并逐格核对稳定剂。

        每个候选格位都必须重新通过精确标题/描述身份核对；一旦身份成立即停止换格，
        库存读不到也不转点其他物品。结束时 B 关闭回世界。
        """
        out = {"ok": False, "stock": None, "reason": "", "evidence": "",
               "matched_cell": None, "cell_attempts": [], "cell_cache_used": False}
        try:
            its = self._observe()
            if not parse_inventory_state(its)["is_inventory"]:
                if not _world_markers(self._text(its)):
                    out["reason"] = "inventory_entry_not_world"
                    return out
                self.L.press("b")
                self.sleep(1.2)
            state, its = self._poll_inventory(2.5)
            if not state.get("is_inventory"):
                out["reason"] = "inventory_not_open"
                return out
            state = parse_inventory_state(its)
            for _ in range(INVENTORY_MAX_NEXT):
                if state.get("category") == TARGET_CATEGORY:
                    break
                self.L.press("e")
                self.sleep(1.1)
                state = parse_inventory_state(self._observe())
            if state.get("category") != TARGET_CATEGORY:
                out["reason"] = f"inventory_category_not_found:{state.get('category') or 'unknown'}"
                return out
            # 2027-01-01 布局可能随新物品插入整体平移。候选格位只做“选中”，每次
            # 都重新要求 parse_inventory_state 同时给出精确标题“稳定剂”和描述
            # “使用后可恢复60点精力”；一旦身份成立就停在该格（库存没读成也不去
            # 点别的物品），全部候选都不成立则 item_identity_unverified。
            st = {}
            its = self._last_items
            matched_cell = None
            attempts = []
            cached_cell = self._verified_stock_cell
            order = self._stock_cell_candidates()
            out["cell_cache_used"] = bool(order and order[0] == cached_cell)
            for cell in order:
                self.L.click(*cell)
                self.sleep(1.1)
                identity_seen = False
                for _ in range(4):
                    its = self._observe()
                    st = parse_inventory_state(its)
                    if st.get("title_ok") and st.get("desc_ok"):
                        identity_seen = True
                        if st.get("stock") is not None:
                            break
                    self.sleep(0.35)
                attempts.append({"cell": [int(cell[0]), int(cell[1])],
                                 "identity_ok": bool(identity_seen),
                                 "stock_known": st.get("stock") is not None})
                if identity_seen:
                    matched_cell = (int(cell[0]), int(cell[1]))
                    self._verified_stock_cell = matched_cell
                    break
                if cell == cached_cell:
                    # The previously verified cell no longer shows the exact item:
                    # invalidate the stale hint and continue with the full enumeration.
                    self._verified_stock_cell = None
            out["cell_attempts"] = attempts
            out["matched_cell"] = list(matched_cell) if matched_cell is not None else None
            if matched_cell is None:
                self._verified_stock_cell = None
                out["reason"] = "item_identity_unverified"
                return out
            if st.get("stock") is None:
                out["reason"] = "item_stock_unreadable"
                return out
            out.update(ok=True, stock=int(st["stock"]))
            out["evidence"] = self._snapshot("inventory_" + time.strftime("%H%M%S"), its) or ""
            return out
        except Exception as exc:  # noqa: BLE001
            out["reason"] = f"inventory_error:{type(exc).__name__}"
            return out
        finally:
            try:
                if parse_inventory_state(self._last_items).get("is_inventory"):
                    self.L.press("b")
                    self._wait_world(3.0)
            except Exception:  # noqa: BLE001
                pass

    def open_dialog(self):
        out = {"ok": False, "stamina": None, "reason": "", "evidence": ""}
        try:
            its = self._observe()
            if not _world_markers(self._text(its)):
                out["reason"] = "map_entry_not_world"
                return out
            self.L.press("m")
            self.sleep(1.6)
            items = self._observe()
            ms = parse_map_state(items)
            if ms["stamina"] is None:
                out["reason"] = "map_stamina_unreadable"
                return out
            out["stamina"] = int(ms["stamina"])
            box = ms["box"]
            px = box[0] + box[2] - 10
            py = box[1] + box[3] / 2.0
            self.L.click(px, py)
            ds = {}
            for _ in range(12):
                self.sleep(0.30)
                items = self._observe()
                ds = parse_dialog_state(items)
                if ds["ready"]:
                    out.update(ok=True, evidence=self._snapshot("recovery_dialog_ready", items) or "")
                    return out
            out["reason"] = "dialog_not_verified:" + ("phrase_missing" if not ds.get("phrase") else "controls_missing")
            return out
        except Exception as exc:  # noqa: BLE001
            out["reason"] = f"map_entry_error:{type(exc).__name__}"
            return out

    def cancel_dialog(self):
        """只点取消/ESC关闭自己的补充弹窗与地图，绝不点确认。"""
        try:
            for _ in range(4):
                items = self._observe()
                ds = parse_dialog_state(items)
                if ds.get("present"):
                    c = ds.get("cancel")
                    if c:
                        b = c["box"]
                        self.L.click(b[0] + b[2] / 2.0, b[1] + b[3] / 2.0)
                    else:
                        self.L.press("esc")
                    self.sleep(0.8)
                    continue
                if parse_map_state(items)["stamina"] is not None:
                    self.L.press("m")
                    self.sleep(0.9)
                    continue
                if _world_markers(self._text(items)):
                    return True
                self.L.press("esc")
                self.sleep(0.6)
            return _world_markers(self._text(self._observe()))
        except Exception:  # noqa: BLE001
            return False

    def confirm_use(self, before_stock=None, before_stamina=None):
        """只点一次确认；实机核对精力变化后回世界，再只读重开背包核对库存。"""
        out = {"dispatched": False, "before_stock": before_stock, "before_stamina": before_stamina,
               "after_stamina": None, "after_stock": None, "reason": "", "history": [],
               "evidence_before": "", "evidence_after": "", "world": False,
               "before_offer_quantity": None, "after_offer_quantity": None,
               "accepted_via_refill_menu": False, "accepted_raw_credit": None}
        items = self._observe()
        ds = parse_dialog_state(items)
        if not ds.get("ready"):
            out["reason"] = "dialog_not_ready"
            return out
        if ds.get("stamina") is not None:
            out["before_stamina"] = int(ds["stamina"])
        if ds.get("offer_quantity") is not None:
            out["before_offer_quantity"] = int(ds["offer_quantity"])
        out["evidence_before"] = self._snapshot("recovery_before_confirm", items) or ""
        c = ds["confirm"]["box"]
        # 唯一一次确认点击。此后任何超时、读不到、不一致都只记录并停止。
        self.L.click(c[0] + c[2] / 2.0, c[1] + c[3] / 2.0)
        out["dispatched"] = True
        self.log("[恢复道具] 已发出唯一一次确认点击，开始核对精力/库存")
        # 实机确认是两段式：首次「确认」选中方式后会出现「兑换次数：1 / 60 / 稳定剂」
        # 的最终确认框；必须再点一次该框内的「确认」才会扣库存。首次点击后先只观察，
        # 不能把压暗过渡/空 OCR 当关闭，也不能在最终结果出来前发取消/ESC/M。
        out["confirm_clicks"] = 1
        out["secondary_confirmation_seen"] = False
        out["final_confirmation_clicked"] = False
        out["evidence_second_confirm"] = ""
        out["reward_obtained_seen"] = False
        out["evidence_reward"] = ""
        reward_dismissed = False
        deadline = time.time() + 14.0
        dialog_gone = False
        accepted_hud = False
        second_clicked_at = None
        stable_clear = 0
        poll_i = 0
        while time.time() < deadline:
            self.sleep(0.35)
            items = self._observe()
            ms = parse_map_state(items)
            ds2 = parse_dialog_state(items)
            st_now = ms.get("stamina")
            if st_now is not None:
                out["after_stamina"] = int(st_now)
            if ds2.get("offer_quantity") is not None:
                out["after_offer_quantity"] = int(ds2["offer_quantity"])
            visible = [str(t[0]) for t in items if "UID" not in str(t[0]).upper()]
            excerpt = " | ".join(visible)
            flat_now = _norm("".join(visible))
            phase = "after_final_confirm" if second_clicked_at else "awaiting_first_response"
            rec = {"t": round(time.time(), 2), "stamina": st_now, "phase": phase,
                   "dialog_present": bool(ds2["present"]), "dialog_phrase": bool(ds2["phrase"]),
                   "offer_quantity": ds2.get("offer_quantity"),
                   "confirm_clicks": int(out["confirm_clicks"]), "text_excerpt": excerpt[:180]}
            final_prompt = bool(ds2["present"] and ds2.get("confirm") and not ds2["phrase"]
                                and ("兑换次数" in flat_now
                                     or ("稳定剂" in flat_now and "60" in flat_now)))
            if final_prompt and not second_clicked_at:
                out["secondary_confirmation_seen"] = True
                out["evidence_second_confirm"] = self._snapshot("recovery_final_confirm", items) or ""
                c2 = ds2["confirm"]["box"]
                # 唯一一次最终确认点击；之后只观察，任何超时/不一致都不再点。
                self.L.click(c2[0] + c2[2] / 2.0, c2[1] + c2[3] / 2.0)
                out["confirm_clicks"] = 2
                out["final_confirmation_clicked"] = True
                second_clicked_at = time.time()
                deadline = second_clicked_at + 18.0
                rec["phase"] = "final_confirm_clicked"
                self.log("[恢复道具] 最终确认框已核对并仅点击一次，继续只读等待到账")
            # 最终确认到账后游戏先弹「已获得 | 60 | 点击空白区域关闭」奖励页。
            # 这是非交互消费提示，只点一次空白关闭（与旅馆奖励页同一实测做法），
            # 不点任何确认/使用；关掉后继续只读核对地图 HUD 与背包库存。
            reward_popup = bool(second_clicked_at and (not reward_dismissed)
                                and ("点击空白区域关闭" in flat_now
                                     or ("已获得" in flat_now and "60" in flat_now)))
            if reward_popup:
                out["reward_obtained_seen"] = True
                out["evidence_reward"] = self._snapshot("recovery_reward_obtained", items) or ""
                rec["phase"] = "reward_dismiss_blank_click"
                self.L.click(300, 300)
                reward_dismissed = True
                deadline = max(deadline, time.time() + 16.0)
                self.log("[恢复道具] 已读到获得60奖励提示，仅点一次空白处关闭并继续核对")
            out["history"].append(rec)
            if self.evidence_dir:
                self._snapshot(f"confirm_observe_{poll_i:02d}", items)
            poll_i += 1
            # Real 2027-01-01 controlled sequence: after the reward card is seen and
            # blank-dismissed, the game returns to the FIRST-LAYER refill dialog (not
            # bare map HUD). Both stable shapes are judged using the SAME raw arrival
            # rule as accounting (normal/overflow 60/61 OR capped B real gain 1..59),
            # never a hard-coded ">= before+60" which would reject capped B and wait
            # until timeout. Unchanged/short/excess readings, missing reward, missing
            # final confirm or a bad/missing quantity remain rejected.
            settled, via_refill_menu = _post_reward_arrival_verified(
                out, ds2, st_now, reward_dismissed)
            if settled:
                stable_clear += 1
                if stable_clear >= 2:
                    accepted_hud = True
                    dialog_gone = bool(not ds2["present"])
                    out["accepted_via_refill_menu"] = bool(via_refill_menu)
                    out["accepted_raw_credit"] = _recovery_credit_from_raw(
                        out.get("before_stamina"), st_now).get("credit")
                    break
            else:
                stable_clear = 0
        out["accepted_hud"] = bool(accepted_hud)
        out["evidence_after"] = self._snapshot("recovery_after_confirm", self._last_items) or ""
        # 只有 HUD 已明确到账，或从未触达最终确认框时，才允许取消/关地图收尾。
        # 已点最终确认却仍未到账时保持现场，不再发送任何可能打断或重复消费的输入。
        closed_world = self.cancel_dialog() if (accepted_hud or not second_clicked_at) else False
        out["dialog_gone_observed"] = dialog_gone
        if closed_world:
            inv = self.read_inventory()
            if inv.get("ok"):
                out["after_stock"] = int(inv["stock"])
            else:
                out["reason"] = "post_inventory_" + str(inv.get("reason") or "unknown")
        else:
            out["reason"] = "world_not_confirmed_after_use"
        out["world"] = closed_world
        if out["after_stamina"] is None:
            out["reason"] = out["reason"] or "post_stamina_unreadable"
        return out


# ------------------------------------------------------------------- controller
class StaminaRecoveryController:
    def __init__(self, cfg, driver=None, ledger_path_override=None, now_fn=None, log=None):
        self.cfg = normalize_config(cfg)
        self.driver = driver
        self.ledger_path_override = ledger_path_override
        self.now_fn = now_fn or time.time
        self.log = log or (lambda *a: None)
        self.attempted = 0
        self.events = []

    def _now(self):
        return float(self.now_fn())

    def _log(self, msg):
        try:
            self.log(msg)
        except Exception:  # noqa: BLE001
            pass

    def _ledger(self):
        return read_daily_ledger(self.ledger_path_override, self._now())

    def _cancel(self):
        if self.driver is not None:
            try:
                self.driver.cancel_dialog()
            except Exception as exc:  # noqa: BLE001
                if exc.__class__.__name__ == "GuardAbort":
                    raise
                self._log(f"[恢复道具] 取消弹窗异常：{type(exc).__name__}")

    def apply(self, plan, raw_stamina, baseline_alloc=None) -> tuple[dict, dict]:
        p = sp.normalize_plan(plan)
        cfg = self.cfg
        baseline = baseline_alloc if isinstance(baseline_alloc, dict) else sp.allocate(p, raw_stamina)
        report = _empty_report(cfg)
        raw = raw_stamina
        if not cfg["enabled"]:
            _refresh_report(report, self, self._ledger())
            return merge_fixed_allocation(p, raw, baseline), report
        if raw is None or isinstance(raw, bool):
            report.update(status="stamina_unknown", reason="stamina_unknown")
            _refresh_report(report, self, self._ledger())
            return merge_fixed_allocation(p, None, baseline), report
        try:
            raw = int(raw)
        except (TypeError, ValueError):
            report.update(status="stamina_unknown", reason="stamina_unknown")
            _refresh_report(report, self, self._ledger())
            return merge_fixed_allocation(p, None, baseline), report
        enabled_fixed = [e for e in p["entries"] if e["enabled"] and e["mode"] == "fixed"]
        if not enabled_fixed:
            report.update(status="no_fixed_target", reason="no_fixed_target")
            _refresh_report(report, self, self._ledger())
            return merge_fixed_allocation(p, raw, baseline), report
        if _fixed_complete(p, raw):
            report.update(status="no_gap", reason="no_gap")
            _refresh_report(report, self, self._ledger())
            return merge_fixed_allocation(p, raw, baseline), report
        if self.driver is None:
            report.update(status="failed", reason="driver_missing", error="recovery_driver_missing")
            _refresh_report(report, self, self._ledger())
            return merge_fixed_allocation(p, raw, baseline), report

        stock_cache = None
        hard_error = ""
        reason = ""
        while True:
            led = self._ledger()
            if not led.get("ok"):
                hard_error = "recovery_ledger_invalid"
                reason = str(led.get("reason") or "ledger_invalid")
                break
            rem_task = max(0, cfg["max_per_task"] - self.attempted)
            rem_day = max(0, cfg["max_per_day"] - int(led.get("attempts") or 0))
            remaining = min(rem_task, rem_day)
            if remaining <= 0:
                reason = "daily_limit" if rem_day <= rem_task else "task_limit"
                break
            decision = recovery_units_for_progress(p, raw, remaining)
            if decision["units"] <= 0:
                reason = decision["reason"]
                break
            # 读库存（只会打开 B 背包，不点使用）
            if stock_cache is None:
                try:
                    inv = self.driver.read_inventory()
                except Exception as exc:  # noqa: BLE001
                    if exc.__class__.__name__ == "GuardAbort":
                        raise
                    inv = {"ok": False, "reason": f"inventory_exception:{type(exc).__name__}"}
                if not isinstance(inv, dict) or not inv.get("ok"):
                    hard_error = "recovery_inventory_unavailable"
                    reason = str((inv or {}).get("reason") or "inventory_failed")
                    break
                stock_cache = int(inv.get("stock"))
            if stock_cache < 1:
                reason = "stock_insufficient"
                break
            # 打开 M 地图补充弹窗（只打开，不确认）
            try:
                dlg = self.driver.open_dialog()
            except Exception as exc:  # noqa: BLE001
                if exc.__class__.__name__ == "GuardAbort":
                    raise
                dlg = {"ok": False, "reason": f"open_dialog_exception:{type(exc).__name__}"}
            if not isinstance(dlg, dict) or not dlg.get("ok"):
                self._cancel()
                hard_error = "recovery_dialog_unavailable"
                reason = str((dlg or {}).get("reason") or "dialog_failed")
                break
            fresh = dlg.get("stamina")
            if fresh is None or isinstance(fresh, bool):
                self._cancel()
                hard_error = "recovery_stamina_unreadable"
                reason = "map_stamina_unreadable"
                break
            try:
                fresh = int(fresh)
            except (TypeError, ValueError):
                self._cancel()
                hard_error = "recovery_stamina_unreadable"
                reason = "map_stamina_invalid"
                break
            raw = fresh
            # 自然恢复/新读数后重新按真实缺口计算；不需要了只取消，绝不确认。
            led = self._ledger()
            if not led.get("ok"):
                self._cancel()
                hard_error = "recovery_ledger_invalid"
                reason = str(led.get("reason") or "ledger_invalid")
                break
            rem_day = max(0, cfg["max_per_day"] - int(led.get("attempts") or 0))
            remaining = min(max(0, cfg["max_per_task"] - self.attempted), rem_day)
            decision = recovery_units_for_progress(p, raw, remaining)
            if decision["units"] <= 0:
                self._cancel()
                reason = decision["reason"]
                break
            # 先写每日预留，再点击：写失败绝不点击。
            reserved = reserve_daily_attempt(self.ledger_path_override, self._now())
            if not reserved.get("ok"):
                self._cancel()
                hard_error = "recovery_ledger_unavailable"
                reason = str(reserved.get("reason") or "reserve_failed")
                break
            self.attempted += 1
            self._log(f"[恢复道具] 预留第 {self.attempted} 次确认：当前精力 {fresh}，库存 {stock_cache}，"
                      f"从当前还需 {decision['units']} 枚补齐固定目标；将只点击一次确认")
            try:
                outcome = self.driver.confirm_use(before_stock=stock_cache, before_stamina=fresh)
            except Exception as exc:  # noqa: BLE001
                if exc.__class__.__name__ == "GuardAbort":
                    raise
                outcome = {"dispatched": False, "before_stock": stock_cache,
                           "before_stamina": fresh, "reason": f"confirm_exception:{type(exc).__name__}"}
            ev = self._make_event(outcome, len(self.events) + 1, stock_cache, fresh)
            self.events.append(ev)
            report["events"] = self.events
            _refresh_report(report, self, self._ledger())
            if not ev["confirmed"]:
                hard_error = "recovery_confirmation_unverified" if ev.get("dispatched") else "recovery_not_dispatched"
                reason = ev.get("reason") or "unverified"
                break
            self._log(f"[恢复道具] 已确认：库存 {ev['before_stock']}→{ev['after_stock']}，"
                      f"精力 {ev['before_stamina']}→{ev['after_stamina']}，实增 {ev['observed_gain']:+d}，"
                      f"名义 +{ev['nominal']}，有效入账 +{ev['restored']}，封顶少入账 {ev['cap_loss']}")
            raw = int(ev["after_stamina"])
            stock_cache = int(ev["after_stock"]) if ev.get("after_stock") is not None else None
            if stock_cache is None:
                hard_error = "recovery_inventory_unavailable"
                reason = "post_inventory_missing"
                break
            # 回到循环顶部：额度/缺口/目标完成后立即停止，不因开启而继续刷。

        report["events"] = self.events
        _refresh_report(report, self, self._ledger())
        report["error"] = hard_error
        report["reason"] = reason or ""
        alloc = merge_fixed_allocation(p, raw, baseline)
        if hard_error:
            report["status"] = "unverified" if hard_error == "recovery_confirmation_unverified" else "failed"
        elif report["confirmed_uses"] > 0:
            report["status"] = "used" if _fixed_complete(p, raw) else "partial"
            if report["status"] == "partial" and not reason:
                report["reason"] = "budget_insufficient"
        else:
            if reason == "no_gap":
                report["status"] = "no_gap"
            elif reason in ("budget_insufficient", "daily_limit", "task_limit"):
                report["status"] = "limit_reached" if reason in ("daily_limit", "task_limit") else "budget_insufficient"
            elif reason == "capacity_insufficient":
                report["status"] = "capacity_insufficient"
            elif reason == "stock_insufficient":
                report["status"] = "stock_insufficient"
            else:
                report["status"] = "failed"
                if not hard_error:
                    report["error"] = "recovery_" + (reason or "failed")
        report["summary"] = report_text(report)
        return alloc, report

    @staticmethod
    def _make_event(outcome, index, before_stock, before_stamina) -> dict:
        """把一次确认结果变成可审计事件；仅原始 before/after 可证明时才 confirmed。

        restored=有效信用（可计入账务的实际贡献，不是固定名义 60）；nominal 恒为每枚
        名义 60；cap_loss=名义-有效信用（封顶少入账）；natural_gain=观测到的同时自然恢复
        （gain61 时的 +1，仅说明，不入道具信用）。未确认事件 restored=0、信用 0。
        """
        outcome = outcome if isinstance(outcome, dict) else {}
        dispatched = outcome.get("dispatched") is True
        bs = outcome.get("before_stock", before_stock)
        bst = outcome.get("before_stamina", before_stamina)
        ast = outcome.get("after_stamina")
        as_ = outcome.get("after_stock")
        ev = {"index": index, "dispatched": dispatched, "confirmed": False,
              "before_stock": bs, "before_stamina": bst, "after_stamina": ast, "after_stock": as_,
              "observed_gain": None, "nominal": RESTORE_PER_USE, "restored": 0,
              "cap_loss": None, "natural_gain": None,
              "reason": str(outcome.get("reason") or ""),
              "dialog_gone_observed": outcome.get("dialog_gone_observed"),
              "confirm_clicks": outcome.get("confirm_clicks"),
              "secondary_confirmation_seen": outcome.get("secondary_confirmation_seen"),
              "accepted_hud": outcome.get("accepted_hud"),
              "reward_obtained_seen": outcome.get("reward_obtained_seen"),
              "evidence_before": os.path.basename(str(outcome.get("evidence_before") or "")),
              "evidence_after": os.path.basename(str(outcome.get("evidence_after") or "")),
              "evidence_second_confirm": os.path.basename(str(outcome.get("evidence_second_confirm") or "")),
              "evidence_reward": os.path.basename(str(outcome.get("evidence_reward") or ""))}
        if not dispatched:
            ev["reason"] = ev["reason"] or "not_dispatched"
            return ev
        if not all(_is_plain_int(v) for v in (bs, as_, bst, ast)):
            ev["reason"] = ev["reason"] or "stock_or_stamina_after_unreadable"
            return ev
        bs_i, as_i, bst_i, ast_i = int(bs), int(as_), int(bst), int(ast)
        drop = bs_i - as_i
        credit_info = _recovery_credit_from_raw(bst_i, ast_i)
        ev["observed_gain"] = credit_info["observed_gain"]
        if bs_i < 0 or as_i < 0:
            ev["reason"] = ev["reason"] or "stock_out_of_range"
            return ev
        if drop != 1:
            ev["reason"] = ev["reason"] or (f"stock_delta_{drop:+d}_not_-1")
            return ev
        if not credit_info["accepted"]:
            ev["reason"] = ev["reason"] or credit_info["reason"] or "stamina_gain_not_verified"
            return ev
        ev.update(confirmed=True, restored=credit_info["credit"],
                  nominal=credit_info["nominal"], cap_loss=credit_info["cap_loss"],
                  natural_gain=credit_info["natural_gain"], reason=ev["reason"])
        return ev
