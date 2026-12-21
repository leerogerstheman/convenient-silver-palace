# 中英文双语与英文客户端 OCR

本文说明 CSP 的界面双语和英文游戏客户端兼容原理，以及如何补充词表。

## 1. 助手界面（简体中文 / English）

设置页「界面语言（重启后生效）」：

| 选项 | 行为 |
|---|---|
| 跟随系统 | 系统语言为英文时使用 English，否则中文（默认） |
| 简体中文 | 始终中文 |
| English | 始终英文 |

保存到 `config.json → ui.language`（`auto` / `zh` / `en`）。界面在启动时按当前语言构建，**切换后重启 CSP 生效**，不需要重启游戏。开发/测试可用环境变量 `SP_UI_LANG=en` 或 `SP_UI_LANG=zh` 覆盖。

实现方式：

- `sc/i18n.py`：`tr()`、语言解析、占位符格式化；中文原字符串就是翻译 key。
- `sc/i18n_catalog.py`：界面英文词表（导航、每日页、任务页、抽卡页、工具页、设置、路线状态等）。
- `gui/qt_i18n.py`：启动时遍历静态 Qt 控件（标签、按钮、复选框、下拉项、表头、占位符、tooltip）做一次翻译。
- 动态文本（状态卡片、计划汇总、勾选计数、抽卡统计、路线状态、日志、图表里的 `抽`/`均`）在更新点显式调用 `tr()`。
- 只翻译显示，不改变保存到 `config.json` 的步骤/路线 key。

已经验证：

- `tools/test_gui_i18n_offline.py` 在 offscreen Qt 下分别构建中文、英文窗口，检查英文界面中所有静态控件、下拉、表头、占位符和 tooltip 没有漏翻的中文。允许保留的只有语言选择器里的「简体中文」、示例礼物名「永生花束」、示例图钉名「及时报亭」、版权名「乐元素」，以及抽卡记录中的游戏中文专名。
- 界面截图在 `docs/images/`。
- 任务模块内部诊断日志仍以中文为主；GUI 状态提示、计划汇总、路线状态与错误提示会随语言切换。

## 2. 英文游戏客户端：OCR 归一化层

CSP 没有复制另一套英文任务逻辑，而是把英文客户端 OCR 到的按钮、菜单、区域名、材料名归一成任务模块原本检查的中文标签。

`sc/game_lang.py` 中维护 `EN_TO_ZH`：

```python
EN_TO_ZH = {
    "City Events": "城中大事",
    "Claim All": "领取全部",
    "Quick Move": "快速移动",
    "Opening Sign In": "开幕签到",
    "Bridgehead": "桥前区",
    "Golden Mistletoe": "金枝槲寄生",
    ...
}
canonicalize_text("Claim All") == "领取全部"
```

接入点：

- `sc/actions.py`：`Actions.texts()` 对 OCR 文本做规范化，使 `find_text / click_text` 能用中文目标词找到英文按钮。
- `sc/live.py`：`Live.texts()` 同步规范化，所以 `Live.text()`、`click_text()`、`wait_text()` 对已收录标签也能命中。
- `sc/screens.py`：OCR 文本规范化，并额外加入英文世界关键词（Summon Mount / Function Wheel 等）。
- `tasks/gather.py`：拾取正则与提示同时识别英文获得提示和英文材料名。
- 区域名参考数据中已有的官方英文（Bridgehead、Finance Quarter 等）。

### 当前边界

- 这层兼容目前是**核心词表 + 离线单元测试**，**尚未在英文客户端逐屏实机校准**。CSP 不会自动修改游戏语言。
- 主要菜单、通用按钮、区域、世界 HUD、用到的采集材料已覆盖；历练、送礼、红藤、咖啡、破幕等专用页面的英文按钮如果措辞不同，仍需要补充。
- 未知英文画面不会被乱点：规范化后匹配不到任何已知安全词时，任务按「不认识画面就停下」处理。

### 如何补充英文词

1. 在游戏启动器里把游戏切成 English（CSP 不会自动切换）。
2. 对需要的画面使用「工具 → OCR 识别」或 `python main.py ocr`，记录英文 OCR 原文和截图。
3. 在 `sc/game_lang.py → EN_TO_ZH` 增加 `"English label": "中文规范标签"`；只映射到已有中文业务词，不要改任务判断。
4. 运行 `python tools/test_i18n_offline.py`；再用 `python main.py daily --dry` 等检查对应画面能识别且不会误点。

如果实际英文措辞与现有词表不同，通常只需要补充 `EN_TO_ZH`，不需要改旧任务模块。

界面截图见 [USER_GUIDE.md](USER_GUIDE.md)。相关测试：`tools/test_i18n_offline.py`、`tools/test_gui_i18n_offline.py`。
