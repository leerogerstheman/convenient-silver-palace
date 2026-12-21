"""In-game English -> canonical Chinese OCR vocabulary.

The automation logic was written against the Chinese client.  Rather than
duplicating every task in English, OCR text and OCR hit lists pass through
:func:`canonicalize_text` before existing keyword checks.  Chinese text is
returned unchanged, so the same code paths serve both clients.

The English strings below are a compatibility layer: core menus, buttons,
regions and the gathering items used by the routes we have implemented.  The
game is an Unreal client with its own localisation; labels not in this table
should be added here after checking them against a real English-client
screenshot (see docs/language.md).  Unknown English text simply passes through
and causes the normal "unknown screen" stop instead of a blind click.
"""
from __future__ import annotations

import re

# English UI label -> the canonical Chinese label used by the tasks.
EN_TO_ZH: dict[str, str] = {
    # main menu / shared navigation
    "city events": "城中大事",
    "city affairs": "城建事务",
    "agenda": "议程",
    "inventory": "背包",
    "characters": "角色",
    "commissions": "委托",
    "partners": "同谋",
    "phase plan": "阶段计划",
    "store": "商店",
    "acquaintances": "人脉",
    "revelation": "破幕",
    "truthfinder's warrant": "侦探行令",
    "detective's warrant": "侦探行令",
    "detective warrant": "侦探行令",
    "detective talents": "侦探天赋",
    "property": "地产",
    "agent port": "特工港",
    "evidence board": "线索板",
    "map": "地图",
    "mail": "邮件",
    "settings": "设置",
    "exit": "退出",
    "close": "关闭",
    "back": "返回",
    "cancel": "取消",
    "confirm": "确认",
    "ok": "确认",
    "yes": "确认",
    "claim all": "领取全部",
    "collect all": "领取全部",
    "claim": "领取",
    "receive": "领取",
    "claim rewards": "领取奖励",
    "claimable": "可领取",
    "current claimable": "当前可领取",
    "claimable now": "当前可领取",
    "go": "前往",
    "proceed": "前往",
    "travel": "前往",
    "quick move": "快速移动",
    "fast move": "快速移动",
    "quick travel": "快速移动",
    "teleport": "快速移动",
    "opening sign in": "开幕签到",
    "opening sign-in": "开幕签到",
    "sign in": "签到",
    "sign-in": "签到",
    "city roaming": "城中漫游",
    "city events.": "城中大事",
    "to-do": "待办事项",
    "to do": "待办事项",
    "todo": "待办事项",
    "to-do list": "待办事项",
    "gift": "赠礼",
    "send gift": "赠礼",
    "present": "赠礼",
    "city property": "地产",
    "estate": "地产",
    "detective's gauntlets": "侦探试炼",
    "detective gauntlets": "侦探试炼",
    "combat approaches": "战斗途径",
    "fourteen-day deduction": "十四日推演",
    "fourteen day deduction": "十四日推演",
    "14-day deduction": "十四日推演",
    "14 day deduction": "十四日推演",
    # world HUD prompts
    "summon mount": "召唤马匹",
    "call mount": "召唤马匹",
    "summon horse": "召唤马匹",
    "call horse": "召唤马匹",
    "function wheel": "功能轮盘",
    "action wheel": "功能轮盘",
    "observe": "观察",
    "grab": "抓取",
    "interact": "互动动作",
    "jump": "跳跃",
    "sprint": "冲刺",
    "walk": "缓行",
    # exploration / map / estate / info
    "exploration": "探索度",
    "exploration progress": "探索度",
    "explore progress": "探索度",
    "exploration degree": "探索度",
    "mogo street": "莫戈街",
    "riri avenue": "日日大道",
    "city property overview": "城市地产",
    "reputation and peril": "声望与危情",
    "reputation & peril": "声望与危情",
    # daily-side submenus
    "enter training": "进入历练",
    "exit training": "退出历练",
    "training": "历练",
    "break the curtain": "破幕",
    "break curtain": "破幕",
    "city trends": "城中动向",
    "all-purpose affairs": "万能事务",
    "red vine": "红藤秘弈",
    "redvine": "红藤秘弈",
    "challenge": "挑战",
    # gathering items (names currently used by the route presets)
    "golden mistletoe": "金枝槲寄生",
    "golden branch mistletoe": "金枝槲寄生",
    "mistletoe": "金枝槲寄生",
    "recyclable white sand": "可回收白砂",
    "reclaimable white sand": "可回收白砂",
    "white sand": "可回收白砂",
    "short-lived electro core": "短效电激核心",
    "ephemeral electro core": "短效电激核心",
    "electro core": "短效电激核心",
    "jar snail": "小罐螺",
    "canned snail": "小罐螺",
}

# Official region names as used by the Gucia Library screenshots / localisation
# (see the English folder names in data/map_points.json image paths).
REGION_EN: dict[str, str] = {
    "首冠区": "First Crown",
    "金融区": "Finance Quarter",
    "公司分部": "UMI Branch Quarter",
    "中心环塔": "Central Toroid",
    "哨区": "Sentinel",
    "桥前区": "Bridgehead",
    "丰草区": "Meadow",
    "临河区": "Riverside",
    "福荣区": "Felix",
    "教堂北区": "North Church Quarter",
    "教堂南区": "South Church Quarter",
    "布客区": "Boutique",
}
REGION_EN_TO_ZH = {v.lower(): k for k, v in REGION_EN.items()}
EN_TO_ZH.update(REGION_EN_TO_ZH)

# Keywords that are sufficient (even without canonicalisation) for the few
# UI-state classifiers.  Kept here so screen recognition and tasks stay aligned.
EXTRA_KEYWORDS = {
    "world": ("summon mount", "function wheel", "observe"),
    "map": ("exploration", "mogo street", "riri avenue"),
    "info": ("reputation and peril", "reputation & peril"),
    "estate": ("city property", "phase plan"),
}


def _phrase_pattern(key: str) -> re.Pattern[str]:
    parts = [re.escape(p) for p in key.split()]
    body = r"[\s\-_]+".join(parts)
    return re.compile(r"(?<![A-Za-z])" + body + r"(?![A-Za-z])", re.IGNORECASE)


_PATTERNS = [(_phrase_pattern(k), v) for k, v in
              sorted(EN_TO_ZH.items(), key=lambda kv: -len(kv[0]))]


def canonicalize_text(text: str) -> str:
    """Replace known English labels with the Chinese labels tasks look for."""
    if not text:
        return text
    out = str(text)
    for pat, zh in _PATTERNS:
        out = pat.sub(zh, out)
    return out


def has_any(text: str, words) -> bool:
    """Case-insensitive keyword check for Chinese OR English OCR text."""
    low = (text or "").lower()
    for w in words:
        if w and (w in (text or "") or w.lower() in low):
            return True
    return False
