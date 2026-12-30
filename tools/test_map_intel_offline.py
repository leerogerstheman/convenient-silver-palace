"""Offline tests for sc.map_intel using OCR text frozen from real 12-19..26 logs.

No screen capture, OCR engine, game attach, config or network is used here.
Run: python -B -X utf8 tools/test_map_intel_offline.py
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from sc.map_intel import decide_map_action, evaluate_map_text, ocr_lines, read_map_surface

PIN_LINHE = ("思维图钉 | 爵区莫戈街临河区 | 侦探在思维中锚定的地点，该区划的关键枢 | "
             "纽。 | 滨河公园 | 快速移动 | 及时报亭 | UID:3600433690")
PIN_BRIDGE = ("思维图钉 | 爵区莫戈街桥前区 | 侦探在思维中锚定的地点，该区划的关键枢 | "
              "纽。 | 桥前街 | 快速移动 | UID:3600433690")
PIN_FURONG_BAD_OCR = ("思维图钉 | X | 爵区莫戈街临河区 | 侦探在思维中锚定的地点，该区划的关键枢 | "
                      "纽。 | 牧松事务所 | 及时报亭 | 快速移动 | 美食广场 | UID:3600433690")
UNKNOWN_EVENT = ("未知事件 | 爵区莫戈街临河区 | 此处发现异常迹象，有未知的突发事件尚未处 | "
                 "理。 | 事件目标 | 前往事件所在地点确认 | 滨河公园 | 概率获得 | 前往 | 追踪 | "
                 "及时报亭 | UID:3600433690")
CALIBRATE_EVENT = ("校准故障灯具 | 爵区莫戈街临河区 | 在此处发现了故障的灯具。联合矿物公司开发 | "
                   "的菲涅尔光釜能发出十分稳定的光线，使用液 | 银操控控制菲涅尔光釜，将光线照射到灯具 | "
                   "上，可以校准故障的灯具。 | 事件目标 | 控制菲涅尔光釜，校准全部故障灯 | 具 | "
                   "滨河公园 | 概率获得 | 前往 | 追踪 | 及时报亭 | UID:3600433690")
DUNGEON_FAST = ("动机分析 | 动机分析 | 爵区白日大道教堂南区 | 布客区 | 万事皆有其因，每个人的每个行为，背后都由 | "
                "动机所驱动。 | 可获得奖励： | 消耗精力：30 | 快速移动 | UID:3600433690")
DUNGEON_TRACK_ONLY = ("动机分析 | 动机分析 | 爵区白日大道教堂南区 | 布客区 | 万事皆有其因，每个人的每个行为，背后都由 | "
                      "动机所驱动。 | 斜角诊所 | 教堂南 | 不泡 | 可获得奖励： | 消耗精力：30 | 前往 | 追踪 | UID:3600433690")
VINE_ENTRY = ("红藤秘弈 | 爵区莫戈街临河区 | 相关活动地点 | 当信息成为权力，白银城的阴影之中，狩猎秘 | "
              "密之人正以红藤牌为锋刃，针对各类情报展开 | 竞逐。 | 红藤秘弈 | 红藤之下，隐藏着多少秘事？ | "
              "数探事务所 | 临河区 | 奖励预览 | 及时报亭 | 美食广场 | 快速移动 | UID:3600433690")
COFFEE_ENTRY = ("咖啡工坊 | 爵区莫戈街临河区 | 相关活动地点 | 繁忙的订单令白果分身乏术，若此时有一名善 | "
                "于品鉴咖啡的侦探在一旁提醒帮忙，想必能从 | 容稳住出餐节奏，精准拿捏每一杯的风味分 | "
                "咖啡工坊 | 寸。 | 探事务所 | 临河区 | 及时报亭 | 美食广场 | 奖励预览 | 许普诺斯花房 | "
                "福荣区 | 快速移动 | UID:3600433690")
TRACK_CONFIRM = "是否快速移动到距离最近的思维图钉处并追踪目标？"
DIRECT_CONFIRM = "是否快速移动？ | 确认 | 取消"
FLOOR_ONE = "临河区 | 220/240 | 探索度50.00% | 数探事务所-一层 | UID:3600433690"
GROUND_MAP = ("丰草区 | 62/240+ | 探索度19.48% | 滨河公园 | 及时报亭 | [2] | 美食广场 | "
              "许普诺斯花房 | 福荣区")
WORLD = ("Alt | 脱轨 | 前往货运码头 | 38m | 抓取 | 观察 | 召唤马匹V | 跳跃一 | 冲刺Shift | "
         "缓行Ctrl | Enter | 功能轮盘Tab | UID:3600433690")
TRACK_ONLY_SEWER = ("下水道出入口 | 教堂 | 爵区莫戈街福荣区 | 下水道是这个为城市水利系统打造的空间，"
                    "同时也是阴谋与秘密的藏身之地。 | 美食广场 | 诺斯花房 | 福荣区 | 前往 | 追踪 | "
                    "时尚步行街 | UID:3600433690")
TRACK_ACTIVE_SEWER = TRACK_ONLY_SEWER.replace("追踪", "取消追踪")
PASSED = 0


def check(cond: bool, label: str, detail: object = "") -> None:
    global PASSED
    if not cond:
        raise AssertionError(f"{label}: {detail}")
    PASSED += 1
    print(f"  ok  {label}")


def code(text: str, requested, **kw):
    d = evaluate_map_text(text, requested, **kw)
    return d.code, d


def test_pin_success_and_wrong_target() -> None:
    r = read_map_surface(PIN_LINHE)
    check(r.surface == "map" and r.panel_kind == "pin", "图钉面板识别", r)
    check(r.panel_heading == "爵区莫戈街临河区", "取标题下一行作可见地名", r.panel_heading)
    check(r.quickmove_button and not r.track_button, "图钉只有快速移动可点击", r.buttons)
    d = decide_map_action(r, "临河区")
    check(d.code == "TELEPORT_READY" and d.allow_click and not d.allow_confirm,
          "目标地名匹配才允许快速移动", d)
    check(d.matched_alias == "临河区", "记录匹配到的可见地名", d.matched_alias)
    # A blue star at another district is not permission to travel to the wrong place.
    c, d = code(PIN_LINHE, "桥前区")
    check(c == "TARGET_MISMATCH" and not d.allow_click, "临河图钉不能匹配桥前区", d)
    c, d = code(PIN_BRIDGE, "桥前区")
    check(c == "TELEPORT_READY" and d.allow_click, "桥前区图钉正例", d)
    # Real failed OCR: stray X before the heading.  Missing target is not guessed.
    r = read_map_surface(PIN_FURONG_BAD_OCR)
    check(r.panel_heading == "X", "坏帧前导 X 成为标题行", r.panel_heading)
    c, d = code(PIN_FURONG_BAD_OCR, "福荣区")
    check(c == "TARGET_MISMATCH" and not d.allow_click, "坏 OCR 不因后文有临河/福荣而放行", d)
    c, d = code(PIN_LINHE, "TP0202")
    check(c == "TARGET_MISMATCH" and not d.allow_click, "Gucia 编号不是可见面板地名", d)
    c, d = code(PIN_LINHE, None)
    check(c == "TARGET_REQUIRED" and not d.allow_click, "未声明目标时不放行", d)


def test_events_are_track_only_not_teleports() -> None:
    for label, text, kind in (("未知事件", UNKNOWN_EVENT, "event_unknown"),
                              ("校准灯具事件", CALIBRATE_EVENT, "event_objective")):
        r = read_map_surface(text)
        check(r.panel_kind == kind and r.layer == "ground", label + "分类", r.panel_kind)
        check(r.go_button and r.track_button and not r.quickmove_button,
              label + "按钮为前往/追踪、无快速移动", r.buttons)
        c, d = code(text, "临河区")
        check(c == "TRACK_ONLY_EVENT" and not d.allow_click and not d.allow_confirm,
              label + "永不升级为传送许可", d)
    r = read_map_surface(UNKNOWN_EVENT)
    check("前往" in r.buttons and "追踪" in r.buttons, "独立按钮行被识别", r.buttons)
    # "前往事件所在地点确认" / "并追踪目标" must not invent button lines.
    r = read_map_surface("是否存在前往事件所在地点确认的目标？")
    check(not r.go_button and not r.track_button, "目标句子中的前往/追踪不是按钮", r.buttons)
    check(not r.quickmove_button, "确认句中的快速移动不是按钮", r.buttons)


def test_entry_panels_stamina_vine_coffee() -> None:
    r = read_map_surface(DUNGEON_FAST)
    check(r.panel_kind == "entry" and r.panel_title == "动机分析", "副本地图详情页", r)
    c, d = code(DUNGEON_FAST, "动机分析")
    check(c == "TELEPORT_READY" and d.allow_click, "已解锁副本快速移动正例", d)
    c, d = code(DUNGEON_FAST, "实战锻炼")
    check(c == "TARGET_MISMATCH" and not d.allow_click, "副本标题错配不放行", d)
    r = read_map_surface(DUNGEON_TRACK_ONLY)
    check(r.panel_kind == "entry" and not r.quickmove_button and r.go_button and r.track_button,
          "未解锁副本只有前往/追踪", r.buttons)
    c, d = code(DUNGEON_TRACK_ONLY, "动机分析")
    check(c == "TRACK_ONLY_OR_WALK_ENTRY" and not d.allow_click, "未解锁不伪装直达传送", d)
    for label, text, name in (("红藤秘弈", VINE_ENTRY, "红藤秘弈"), ("咖啡工坊", COFFEE_ENTRY, "咖啡工坊")):
        r = read_map_surface(text)
        check(r.panel_kind == "entry" and r.panel_title == name and r.quickmove_button,
              label + "活动详情页可识别", r.panel_title)
        c, d = code(text, name)
        check(c == "TELEPORT_READY" and d.allow_click, label + "仅证明该已验证文案可传送", d)
        c, d = code(text, "希尔伯特旅馆")
        check(c == "TARGET_MISMATCH" and not d.allow_click, label + "界面不能当旅馆入口", d)


def test_generic_track_only_and_active_cancel_tracking() -> None:
    """Actual 12/31 fresh OCR: no 未知事件 header; after click, 追踪→取消追踪."""
    r = read_map_surface(TRACK_ONLY_SEWER)
    check(r.surface == "map" and r.layer == "ground" and r.panel_kind == "event_track_only",
          "实机无头部事件按前往/追踪分类", r)
    check(r.panel_title == "下水道出入口", "通用事件取首行标题", r.panel_title)
    check(r.go_button and r.track_button and not r.tracking_active and not r.quickmove_button,
          "通用事件按钮为前往/追踪且非传送", r)
    c, d = code(TRACK_ONLY_SEWER, "下水道出入口")
    check(c == "TRACK_ONLY_EVENT" and not d.allow_click and not d.allow_confirm,
          "通用事件即使标题匹配也永不作为传送", d)
    r = read_map_surface(TRACK_ACTIVE_SEWER)
    check(r.panel_kind == "event_track_only" and r.tracking_active and r.track_button,
          "已追踪状态：取消追踪仍是事件非快速移动", r)
    check("取消追踪" in r.buttons and "追踪" not in r.buttons and r.go_button,
          "取消追踪是独立按钮而非把追踪子串当真", r.buttons)
    c, d = code(TRACK_ACTIVE_SEWER, "下水道出入口")
    check(c == "TRACK_ONLY_EVENT" and not d.allow_click and not d.allow_confirm,
          "已追踪事件也不得升级为传送", d)
    r = read_map_surface(PIN_LINHE)
    check(not r.tracking_active and not r.track_button, "普通图钉不因同帧追踪字样误判", r)


def test_confirmation_is_not_a_quickmove_button() -> None:
    r = read_map_surface(TRACK_CONFIRM)
    check(r.surface == "confirmation" and r.confirmation_tracks, "最近图钉并追踪确认句", r)
    check(not r.quickmove_button and not r.track_button, "确认句不是按钮", r.buttons)
    for authorized in (False, True):
        d = decide_map_action(r, "红藤秘弈", quickmove_already_authorized=authorized)
        check(d.code == "TRACK_FALLBACK_CONFIRMATION" and not d.allow_confirm and not d.allow_click,
              f"追踪回退确认永不自动确认(auth={authorized})", d)
    r = read_map_surface(DIRECT_CONFIRM)
    check(r.surface == "confirmation" and not r.confirmation_tracks, "普通快速移动确认", r)
    d = decide_map_action(r, "红藤秘弈")
    check(d.code == "CONFIRMATION_NOT_AUTHORIZED" and not d.allow_confirm,
          "未经上一步授权的确认不点", d)
    d = decide_map_action(r, "红藤秘弈", quickmove_already_authorized=True)
    check(d.code == "TELEPORT_CONFIRMATION_READY" and d.allow_confirm and not d.allow_click,
          "仅已授权普通确认可进入确认步骤", d)


def test_layers_plain_world_and_fail_closed() -> None:
    r = read_map_surface(FLOOR_ONE)
    check(r.layer == "floor" and r.floor_label == "一层" and r.region == "临河区",
          "室内楼层地图识别", r)
    c, d = code(FLOOR_ONE, "临河区")
    check(c == "WRONG_LAYER_FLOOR" and not d.allow_click, "室内楼层不允许城市图钉传送", d)
    pin_on_floor = "数探事务所-一层 | " + PIN_LINHE
    c, d = code(pin_on_floor, "临河区")
    check(c == "WRONG_LAYER_FLOOR" and not d.allow_click, "楼层上的星形也不放行", d)
    c, d = code(FLOOR_ONE, "临河区", already_at_goal=True)
    check(c == "NOOP_ALREADY_AT_GOAL" and d.next_step == "none", "已在目标地图时停手", d)
    r = read_map_surface(GROUND_MAP)
    check(r.surface == "map" and r.panel_kind == "none" and r.layer == "ground" and r.region == "丰草区",
          "普通城市地面地图", r)
    c, d = code(GROUND_MAP, "丰草区")
    check(c == "MAP_PLAIN_NO_PANEL" and not d.allow_click, "无详情面板只观察不点", d)
    r = read_map_surface(WORLD)
    check(r.surface == "world", "世界 HUD 不是地图", r)
    c, d = code(WORLD, "红藤秘弈")
    check(c == "WORLD_READY" and d.next_step == "none", "世界 HUD 表示已落地", d)
    for label, text in (("空 OCR", ""), ("只有 UID", "UID:3600433690 | l58ms"),
                        ("菜单页", "城中大事 | 待办事项 | 角色 | 搭档 | 地图 | 城中动向 | 背包")):
        c, d = code(text, "临河区")
        check(c == "NOT_A_MAP" and not d.allow_click and not d.allow_confirm, label + "不猜图", d)
    # ASCII parentheses/whitespace noise, and list-valued aliases.
    r = read_map_surface("思维图钉 | ）爵区莫戈街临河区 | 快速移动")
    check(r.panel_heading == "爵区莫戈街临河区", "OCR 前导括号被清理", r.panel_heading)
    d = decide_map_action(r, ["桥前区", "临河区"])
    check(d.code == "TELEPORT_READY" and d.matched_alias == "临河区", "多别名按可见标题匹配", d)
    check(ocr_lines("Ａ | Ｂ｜Ｃ\nD") == ("A", "B", "C", "D"), "NFKC/分隔符规范化", ocr_lines("Ａ | Ｂ｜Ｃ\nD"))


def main() -> int:
    tests = [test_pin_success_and_wrong_target, test_events_are_track_only_not_teleports,
             test_entry_panels_stamina_vine_coffee, test_confirmation_is_not_a_quickmove_button,
             test_layers_plain_world_and_fail_closed,
             test_generic_track_only_and_active_cancel_tracking]
    for t in tests:
        print(t.__name__)
        t()
    print(f"MAP INTEL OFFLINE TESTS OK ({PASSED} assertions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
