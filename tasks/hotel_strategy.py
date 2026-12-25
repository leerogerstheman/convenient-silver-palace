"""希尔伯特旅馆的纯策略：层级排程、自动组队、选卡与协战奇袭优先级。

只做数据与判定，不操作游戏，方便离线测试。
攻略依据（2026-12-26 整理）：
- 主控优先 灰姑娘(=厄什栗) / 侦探：灰姑娘按住普攻走「高频 / 淬火」流，
  侦探靠「猎鹿时节」走技能连射流（见 docs/RESEARCH_HOTEL.md 5.1–5.3）。
- 协战：馨西亚二世（聚怪+全队增伤）、考狄莱（破韧/直伤）、尔阁（无视部分防御）。
  法索（治疗+减伤）是考狄莱未入队时的补位；反应釜最多 2 层，小怪先聚怪，
  BOSS 先破韧再增伤（B 站「靡弦」全角色启示/旅馆攻略、Hako 英文攻略）。
- 周功绩：通关 12/12 才按层级+难度结算；摩登 II +1000、摩登 I +500、
  窃语 I +500、辉煌 II +500、辉煌 I +200（12/25 实机）。周上限 3000。
  版本更新后若数值变化，排序只会影响顺序，不影响上限即停。
"""
from __future__ import annotations

import re

TIER_NAMES = {1: "摩登时代层级", 2: "窃语与秘辛层级", 3: "辉煌岁月层级"}
TIER_SHORT = {1: "摩登时代", 2: "窃语与秘辛", 3: "辉煌岁月"}
DIFF_NAMES = {1: "难度I", 2: "难度II", 3: "难度III", 4: "难度IV"}
WEEKLY_CAP = 3000
FULL_CLEAR_ROOMS = 12

# 通关 12/12 时的周功绩（tier -> difficulty -> points）。
# II-IV 的窃语/辉煌数值部分未逐档实测：未实测处按同难度通用表补齐，
# 只用于排序；真正的停止条件由运行时读到的每周积分决定。
WEEKLY_POINTS = {
    1: {1: 500, 2: 1000, 3: 1000, 4: 1500},
    2: {1: 500, 2: 1000, 3: 1000, 4: 1500},
    3: {1: 200, 2: 500, 3: 1000, 4: 1500},
}

# 多个层级时按“期望周功绩”从高到低；同分时 摩登 > 辉煌 > 窃语
# （对应 12/25 实测：摩登 II 1000 最优；辉煌 II 500 比窃语 I 500 更早解锁）。
_TIE_ORDER = {1: 0, 3: 1, 2: 2}

# 主控选择顺序：攻略推荐的两位主 C 最前，其后是其他可当主控的输出/破韧角色。
MAIN_PRIORITY = (
    "厄什栗", "侦探", "汀思黎", "考狄莱", "边沁", "蓝舌", "劳伦",
    "库拉蒂", "菲斯", "古科", "梭闪", "馨西亚二世", "尔阁", "法索", "阿芙",
    "摩根", "格林", "红蔷薇", "咯队长",
)

# 2/3/4 号位各自的优先级（先按槽位选，已选角色不重复）。
SUPPORT_PRIORITY = {
    2: ("馨西亚二世", "梭闪", "阿芙", "法索", "古科", "考狄莱", "尔阁",
        "蓝舌", "边沁", "咯队长", "库拉蒂", "菲斯", "劳伦", "汀思黎", "侦探"),
    3: ("考狄莱", "咯队长", "法索", "阿芙", "梭闪", "古科", "尔阁", "蓝舌",
        "边沁", "库拉蒂", "菲斯", "劳伦", "汀思黎", "侦探", "馨西亚二世"),
    4: ("尔阁", "古科", "阿芙", "蓝舌", "边沁", "馨西亚二世", "考狄莱", "法索",
        "咯队长", "梭闪", "库拉蒂", "菲斯", "劳伦", "汀思黎", "侦探"),
}

# 协战奇袭技的按键顺序（对应战斗 HUD 左下角 2/3/4 号位）。
# 小怪：先馨西亚聚怪；BOSS：先考狄莱破韧，再尔阁增伤。
_SUPPORT_MOB_PRIORITY = (
    "馨西亚二世", "阿芙", "法索", "考狄莱", "尔阁", "梭闪", "古科",
    "咯队长", "蓝舌", "边沁", "库拉蒂", "菲斯", "劳伦", "汀思黎", "侦探",
)
_SUPPORT_BOSS_PRIORITY = (
    "考狄莱", "咯队长", "尔阁", "阿芙", "蓝舌", "古科", "馨西亚二世",
    "法索", "梭闪", "库拉蒂", "菲斯", "劳伦", "汀思黎", "侦探", "边沁",
)


def canon_name(name: str) -> str:
    s = (name or "").strip()
    if s == "灰姑娘":
        return "厄什栗"
    return s


# 本作本地图鉴的角色名（19 人）；OCR 只接受这些名字，避免把「异常/直伤」等
# 标签或技能描述的残句当成角色名（2026-12-26 实机教训）。
CHARACTER_NAMES = (
    "厄什栗", "侦探", "汀思黎", "馨西亚二世", "阿芙", "法索", "尔阁",
    "古科", "梭闪", "蓝舌", "咯队长", "边沁", "考狄莱", "劳伦", "库拉蒂",
    "菲斯", "摩根", "格林", "红蔷薇",
)
_NAME_ALIASES = {
    "灰姑娘": "厄什栗", "馨西亚": "馨西亚二世",
    "格登": "咯队长", "格登队长": "咯队长",
}
# 详情页顶部的绝技名；名字 OCR 失手时作为第二判据（来自 12/24 实机扫描）。
_SKILL_HINTS = {
    "调试实验": "汀思黎", "俱焚之车": "厄什栗", "渡鸦如是说": "侦探",
    "新月的垂怜": "馨西亚二世", "防尘机匣": "阿芙", "死神的面容": "法索",
    "阿耳戈斯之眼": "尔阁", "监测到未知物种": "古科", "加急特派": "梭闪",
    "深渊涌现而出": "蓝舌", "爆破性发条熊": "咯队长", "非定点考察": "边沁",
}


def character_from_text(text: str) -> str | None:
    """从详情 OCR 文本提取本地角色名；返回规范名，识别不到返回 None。

    顺序：① 整段 token 精确匹配角色名/别名 → ② 绝技名提示 → ③ 文本内
    出现完整角色名（按名字长度从长到短，减少短名字误命中）。
    """
    raw = text or ""
    tokens = [re.sub(r"[\s★*]+", "", x) for x in re.split(r"[\n|]", raw)]
    for tok in tokens:
        if not tok:
            continue
        if tok in CHARACTER_NAMES:
            return tok
        if tok in _NAME_ALIASES:
            return _NAME_ALIASES[tok]
        # 名字与等级/星级粘在同一 token 时，仅接受「以完整角色名开头」
        for name in CHARACTER_NAMES:
            if tok.startswith(name) and len(tok) <= len(name) + 3:
                return name
        for alias, canon in _NAME_ALIASES.items():
            if tok.startswith(alias) and len(tok) <= len(alias) + 3:
                return canon
    compact = re.sub(r"\s+", "", raw)
    for hint, name in _SKILL_HINTS.items():
        if hint in compact:
            return name
    for name in sorted(CHARACTER_NAMES, key=len, reverse=True):
        if name in compact:
            return name
    for alias, canon in sorted(_NAME_ALIASES.items(), key=lambda kv: len(kv[0]),
                               reverse=True):
        if alias in compact:
            return canon
    return None


def normalize_tiers(tiers=None, fallback: int = 1) -> list[int]:
    """把 tiers/tier 输入规范成 1..3 的有序去重列表；空则回退到 fallback。"""
    out: list[int] = []
    if tiers is None:
        tiers = [fallback]
    if isinstance(tiers, (int, float, str)):
        tiers = [tiers]
    for raw in tiers:
        try:
            t = int(raw)
        except (TypeError, ValueError):
            continue
        if 1 <= t <= 3 and t not in out:
            out.append(t)
    if not out:
        try:
            t = int(fallback)
        except (TypeError, ValueError):
            t = 1
        out = [t if 1 <= t <= 3 else 1]
    return out


def expected_weekly(tier: int, difficulty: int) -> int:
    """排序用的期望周功绩；difficulty=0（自动）按该层级最高档估算。"""
    table = WEEKLY_POINTS.get(int(tier), {})
    if int(difficulty) == 0:
        return max(table.values()) if table else 0
    return int(table.get(int(difficulty), 0))


def order_tiers(tiers, difficulty: int = 1) -> list[int]:
    """多层级时的执行顺序：期望周功绩高的先打，同分 摩登>辉煌>窃语。"""
    selected = normalize_tiers(tiers)
    return sorted(selected, key=lambda t: (-expected_weekly(t, difficulty),
                                           _TIE_ORDER.get(t, 9), t))


def build_schedule(tiers=None, difficulty: int = 1, rooms: int = 1, runs: int = 1,
                   tier: int = 1) -> list[dict]:
    """生成本次旅馆任务的执行表。

    - 只选 1 个层级：沿用操作者的 rooms/runs（原行为）。
    - 选择 2–3 个层级：按周功绩排序；每层固定打满 12 间（只有满通才结算周功绩），
      按 runs 轮重复；是否提前停止由运行时读到周积分后决定。
    """
    selected = normalize_tiers(tiers, fallback=tier)
    runs = max(1, min(5, int(runs or 1)))
    rooms = max(1, min(FULL_CLEAR_ROOMS, int(rooms or 1)))
    diff = max(0, min(4, int(difficulty if difficulty is not None else 1)))
    multi = len(selected) > 1
    out: list[dict] = []
    if not multi:
        for _ in range(runs):
            out.append({"tier": selected[0], "difficulty": diff,
                        "rooms": rooms, "multi": False})
        return out
    ordered = order_tiers(selected, diff)
    for _ in range(runs):
        for t in ordered:
            out.append({"tier": t, "difficulty": diff,
                        "rooms": FULL_CLEAR_ROOMS, "multi": True})
    return out


def describe_schedule(schedule: list[dict]) -> str:
    if not schedule:
        return ""
    parts = []
    for s in schedule:
        d = "自动" if s["difficulty"] == 0 else DIFF_NAMES.get(s["difficulty"], str(s["difficulty"]))
        parts.append(f"{TIER_SHORT.get(s['tier'], s['tier'])}·{d}·{s['rooms']}间")
    return " → ".join(parts)


# ---------------------------------------------------------------- 自动组队
def choose_team(roster: dict, available=None) -> dict:
    """从已扫描到的图鉴（名字→位置）选出主控与 2/3/4 号位协战。

    返回值：
      {"main": str|None, "partners": [str, ...], "missing": {...}}
    roster 为空/None 时回退到攻略默认队（由调用方按固定位置配置）。
    """
    names = list((roster or {}).keys())
    if available is not None:
        names = [n for n in names if n in set(available)]

    def pick(candidates, used):
        for c in candidates:
            if c in names and c not in used:
                return c
        return None

    main = pick(MAIN_PRIORITY, set())
    if main is None:
        return {"main": None, "partners": [], "missing": {}}
    used = {main}
    partners: list[str] = []
    missing: dict[int, str] = {}
    for slot in (2, 3, 4):
        p = pick(SUPPORT_PRIORITY[slot], used)
        if p is None:
            missing[slot] = "无可用协战"
            continue
        partners.append(p)
        used.add(p)
    return {"main": main, "partners": partners, "missing": missing}


def strategy_for_main(main: str) -> str:
    """主控对应的一局内选卡流派。"""
    m = canon_name(main)
    if m == "厄什栗":
        return "cinderella"
    if m == "侦探":
        return "detective"
    if m == "汀思黎":
        return "tinsley"
    return "generic"


def support_key_plan(partners) -> dict:
    """协战名字 -> HUD 按键（2/3/4 号位），并给出小怪/BOSS 奇袭顺序。"""
    names = [canon_name(n) for n in (partners or [])]
    # partners 依次对应 2、3、4 号位；仅保留有名字的槽位。
    pairs = [(str(i + 2), n) for i, n in enumerate(names) if n]

    def order(priority):
        out = []
        for want in priority:
            for key, name in pairs:
                if name == want and key not in out:
                    out.append(key)
        for key, name in pairs:
            if key not in out:
                out.append(key)
        return out

    return {"mob": order(_SUPPORT_MOB_PRIORITY),
            "boss": order(_SUPPORT_BOSS_PRIORITY),
            "slots": {key: name for key, name in pairs}}


# ---------------------------------------------------------------- 选卡评分
def _text(col: dict) -> str:
    return "".join(col.get("text") or [])


def score_card(title: str, col: dict, strategy: str = "cinderella") -> int:
    """按当前主控流派给三选一卡牌打分，分高者优先。"""
    s = _text(col)
    name = col.get("name") or ""
    if title == "催化剂选择":
        if strategy == "cinderella":
            sc = 0
            if name == "发烟硫" or "发烟硫" in s:
                sc += 30
            if "高频" in s:
                sc += 8
            if "普攻" in s:
                sc += 5
            if "真实" in s:
                sc += 2
            if "直伤" in s:
                sc += 2
            if "低频" in s:
                sc -= 2
            if "协战" in s or "生存" in s:
                sc -= 6
            if "技能伤害" in s and "普攻" not in s:
                sc -= 1
            return sc
        if strategy == "detective":
            sc = 0
            if name == "寒水方" or "寒水方" in s:
                sc += 40
            if "技能伤害" in s:
                sc += 14
            if "偏低频" in s or "低频" in s:
                sc += 8
            if "重力" in s:
                sc += 6
            if "高频" in s:
                sc -= 3
            if "普攻" in s:
                sc -= 2
            if "协战" in s or "生存" in s:
                sc -= 4
            return sc
        if strategy == "tinsley":
            sc = 0
            if "破韧" in s:
                sc += 14
            if "增益" in s:
                sc += 10
            if "虚弱" in s:
                sc += 6
            if "绝技" in s:
                sc += 4
            if "高频" in s:
                sc += 2
            if "协战" in s:
                sc += 2
            if "低频" in s:
                sc -= 2
            return sc
        sc = 0
        for word, w in (("攻击", 4), ("暴击", 5), ("暴伤", 5), ("增伤", 4),
                        ("伤害", 3), ("高频", 2), ("低频", 2), ("破韧", 3)):
            if word in s:
                sc += w
        if "治疗" in s or "生存" in s:
            sc -= 3
        return sc
    if title == "礼宾卡选择":
        if strategy == "cinderella":
            sc = 0
            if "火中锻剑" in s or "火中锻剑" in name:
                sc += 50
            if "高频增势" in s:
                sc += 12
            if "高频" in s:
                sc += 5
            if "造成伤害时" in s:
                sc += 3
            if "淬火" in s or "复仇之火" in s:
                sc += 8
            if "灰姑娘" in s:
                sc += 4
            if "治疗" in s or "恢复" in s:
                sc += 2
            if "暴击" in s or "增伤" in s:
                sc += 2
            return sc
        if strategy == "detective":
            sc = 0
            if "猎鹿时节" in s or "猎鹿时节" in name:
                sc += 60
            if "技能伤害" in s:
                sc += 15
            if "低频增势" in s:
                sc += 12
            if "低频" in s:
                sc += 6
            if "重力" in s:
                sc += 4
            if "暴击" in s or "增伤" in s:
                sc += 3
            if "火中锻剑" in s or "淬火" in s:
                sc -= 5
            if "治疗" in s or "恢复" in s:
                sc -= 2
            return sc
        if strategy == "tinsley":
            sc = 0
            if "弱点识破" in s or "弱点识破" in name:
                sc += 20
            if "破韧增势" in s:
                sc += 15
            if "破韧" in s:
                sc += 8
            if "绝技" in s:
                sc += 6
            if "增伤" in s or "暴击" in s:
                sc += 3
            if "治疗" in s or "恢复" in s:
                sc -= 2
            return sc
        sc = 0
        for word, w in (("攻击", 4), ("暴击", 5), ("暴伤", 5), ("增伤", 4),
                        ("伤害", 3), ("绝技", 2), ("高频增势", 4), ("低频增势", 4)):
            if word in s:
                sc += w
        if "治疗" in s or "恢复" in s:
            sc -= 2
        return sc
    return 0


def describe_team(team: dict) -> str:
    if not team or not team.get("main"):
        return "未选出"
    return "主控=" + team["main"] + "；协战=" + "/".join(team.get("partners") or [])
