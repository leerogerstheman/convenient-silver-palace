<div align="center">

<img alt="Convenient Silver Palace logo" src="./gui/assets/app_256.png" width="148" />

# Convenient Silver Palace

**《白银之城》PC 端每日任务与采集助手 · v1.5.2**

[![GitHub Release](https://img.shields.io/github/v/release/leerogerstheman/convenient-silver-palace?label=release&style=flat-square)](https://github.com/leerogerstheman/convenient-silver-palace/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/leerogerstheman/convenient-silver-palace/total?label=downloads&style=flat-square)](https://github.com/leerogerstheman/convenient-silver-palace/releases)
[![Platform](https://img.shields.io/badge/platform-Windows%2011%20x64-3776AB?style=flat-square)](https://github.com/leerogerstheman/convenient-silver-palace/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.12%20%C2%B7%20PySide6-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Stars](https://img.shields.io/github/stars/leerogerstheman/convenient-silver-palace?style=flat-square)](https://github.com/leerogerstheman/convenient-silver-palace/stargazers)

[**下载最新版**](https://github.com/leerogerstheman/convenient-silver-palace/releases/latest) · [新手教程](./docs/GETTING_STARTED.md) · [配置指南](./docs/CONFIGURATION.md) · [使用手册](./docs/USER_GUIDE.md) · [更新日志](./docs/CHANGELOG.md)

</div>

> [!WARNING]
> **先读风险再使用。** CSP 是非官方爱好者工具，与 Elementa、乐元素及相关权利人没有隶属、合作或背书关系。游戏内公平运营声明禁止第三方辅助工具、自动挂机、模拟操作；使用 CSP 可能导致账号被限制或封禁。**不要在有价值的账号上使用。**
>
> CSP 只做屏幕识别与普通键鼠/手柄模拟，不读写游戏内存、不修改客户端或数据、不绕过 ACE 反作弊，也不提供防封保证。它不会购买、充值、分解、兑换或出售任何游戏物品。下载即表示你理解并自行承担账号、数据与设备风险。

> [!NOTE]
> **v1.4.2 历史更新：** 日间/夜间主题切换不再重设整个应用的样式表，改为只刷新主窗口；同机隔离实测核心样式刷新从约 1.4–2.7 秒降到约 0.4 秒，整次切换约 0.6 秒。主题颜色、配置保存/失败回滚和全部任务功能不变；v1.4.1 的断线恢复、抽卡提前停止翻页与动机缩略图全部保留。

> **v1.5.2 更新（2027-01-01）：** 修复点击底部 Windows 任务栏里的 CSP 图标只能置前、不能最小化的问题：无边框窗口补回原生 `WS_MINIMIZEBOX`，已激活时点任务栏按钮可标准最小化、再点恢复；自绘最小化按钮、原生 Snap 与自动最小化保持。版本号显示 **v1.5.2**。
>
> **v1.5.1 历史更新（2027-01-01）：** 修复原生界面普通下拉框/外观滑块被鼠标滚轮误改的问题——现在滚轮只滚外层页面，点击、键盘和弹窗内浏览仍正常；稳定剂恢复改为“补齐显式固定目标优先”，固定 4 轮×60 精力、起始 2 精力且额度 4 时可正确算出并尝试补满 4 枚，不再被旧算术挡在第 3 枚；封顶到 240 时按实际有效到账入账（如末枚 182→240 记 +58），未证实仍不授信、不重试。库存读取也改为在当前贵重物第三行的已观察候选格逐格严格核对稳定剂标题/描述，并缓存已验证格位；新增物品把图标挤离旧坐标时，旧格位选到礼包会被拒绝，不会误用。日志与界面也分清阶位、次数模式与未解锁拦截。版本号显示 **v1.5.1**。
>
> **v1.5.0 历史更新（2027-01-01）：** 默认原生 Qt 六页已支持本机图片背景（原生设置 →「界面外观」）；历练固定目标缺精力时可选自动使用稳定剂（默认关闭、可设每次/每日上限）；CSP 标题栏与底部状态栏拖向屏幕顶部可触发 Windows 原生 Snap 布局，自绘最大化按钮也支持悬停布局。版本号显示 **v1.5.0**。详见 `docs/CHANGELOG.md`、`docs/USER_GUIDE.md` 与 `docs/THEMES.md`。

> **此前源码进展（已包含在 2027-01-01 安装版）：** 每日任务加入可选「领取邮件」，不再安排签到/十四日；一轮真机验收发现并修复咖啡「跳过并退出」、红藤未领奖结算退出与诊断DPI问题。验收结果、未通过项及地图/采集研究见 [`docs/VALIDATION_20261231.md`](./docs/VALIDATION_20261231.md)、[`docs/RESEARCH_MAP_TELEPORT_GATHER.md`](./docs/RESEARCH_MAP_TELEPORT_GATHER.md)。

---

## 立即下载

从 **[GitHub Releases](https://github.com/leerogerstheman/convenient-silver-palace/releases/latest)** 下载 **`CSP-v1.5.2-win64.zip`** 和同名 `.sha256`，核对后解压到不含中文的路径（例如 `D:\CSP`）。升级时请解压到新的空目录，再把旧运行目录的 `_internal\config.json` 与 `_internal\data\gacha_history.json` 手动备份过去。

| 项目 | 说明 |
|---|---|
| 发布格式 | Windows 11 x64，PyInstaller one-folder 完整离线包；不需要另装 Python、pip 或运行库 |
| 解压要求 | **保留整个 `ConvenientSilverPalace` 文件夹**，不要只复制其中的 exe |
| 运行方式 | 先启动游戏并登录到游戏世界 → 右键 `ConvenientSilverPalace.exe` →「以管理员身份运行」→ UAC 选「是」 |
| 游戏窗口 | 使用窗口化，推荐 16:9、不低于 1538×870；不要最小化或切独占全屏。当前版本以系统前台真实键鼠输入为主 |
| 语言 | 简体中文 / English（设置 → 界面语言，重启生效） |
| 外观主题 | 原生窗口右上角常驻「外观主题：☀ 日间 / ☾ 夜间」，原生设置页顶部提供同名卡片；两处同步，点击立即切换并只保存 `ui.theme`。默认原生界面无需启用 HTML |
| 界面外观 | 原生设置页「界面外观」卡片可浏览/粘贴本机图片作为六页共用背景（默认不启用、不内置图库）；支持实时预览、背景/面板/遮罩不透明度、cover/contain 与五锚点，保存后重启保留，不上传/不写日志。默认原生无需启用 HTML；详见 `docs/USER_GUIDE.md` 5.4 |
| 窗口与显示 | 可拖四边、四角或右下角手柄缩放；小窗口下文字/表格自动换行，超出内容可用横/纵滚动条完整查看 |
| 次数与定时 | 小时/分钟、轮数、保留精力、领奖预算、旅馆房间与轮数、截图保留天数均为点击下拉选择具体值；预览毫秒等连续自由值仍是文本输入 |
| 首次启动 | 不会凭空生成配置；首次保存设置或切换主题后才写入运行目录 |

> [!CAUTION]
> **任务运行时会接管你的鼠标和键盘，并把游戏窗口切到前台。** 当前版本没有实现可靠的全后台运行，也没有数字签名。运行任务期间请不要操作电脑、切换窗口或锁屏；可以先打开「设置 → 执行任务时自动最小化窗口」。任务结束后助手会恢复自己的窗口。
>
> 「环境自检」「干跑 F6」可帮助先检查识别与权限，但它们仍属于自动化脚本，**不是挂机保险**。首次使用请按[零基础新手教程](./docs/GETTING_STARTED.md)用不会消耗资源的选项试跑。

---

## v1.5.2 更新要点

- **任务栏点击最小化：** 默认无边框窗口此前缺 Win32 `WS_MINIMIZEBOX`；Explorer 对已激活窗口的任务栏点击需要该位才投递 `SC_MINIMIZE`。现在幂等补齐 `WS_THICKFRAME | WS_MAXIMIZEBOX | WS_MINIMIZEBOX`，不添加原生标题栏/边框、不改 Snap 命中或自绘按钮；已激活时点任务栏按钮标准最小化，再点恢复，工作区/任务栏按钮保留。
- **验证：** 真实 Windows QPA 隔离窗口回归 3 项通过；Snap 离线 10 项、主题/标题/布局等既有回归通过。真实任务栏物理点击、最小化↔恢复两轮与自绘按钮见 [任务栏最小化修复记录](docs/RESEARCH_CSP_TASKBAR_MINIMIZE_20270101.md)。

## v1.5.1 历史更新要点

- **原生控件滚轮不再改值：** 默认纯 Qt 界面 31 个下拉框（含阶位、次数、领奖档、分类/副本、外观铺放/位置、数值档）和 3 个外观不透明度滑块全部改为滚轮安全类型。滚轮滑过或聚焦在控件上只滚动外层页面，不再改选项/数值/触发保存；点击、键盘、拖滑块与显式浏览下拉列表保持正常。可选 HTML 页未改，真实触控板连续像素滚动未硬测。
- **稳定剂补齐目标优先：** 规划时先把每枚名义 +60 投影到封顶后的有效精力 `min(240, 当前 + 60×枚数)`，只为能完成显式固定次数目标而用，不再用“严格不超 240”把最后必需的一枚拒之门外。例如固定 4×60、起始 2、额度 4，旧版在第 3 枚后判定不足；v1.5.1 会算到第 4 枚并实际按单次确认尝试，目标完成后立即停。auto/auto60 不会因此增加轮次，保留精力仍受保护；额度不足与容量不足分开提示。 背包物品格过期另修：只枚举当前已观察到的第三行 8 个物品格，逐格确认「稳定剂」标题与恢复 60 点描述；缓存上次核实格位但每次重新核对，失效就回退整行，不会把礼包当成稳定剂或点击使用。
- **按真实有效到账记账：** 每次仍须库存恰好 -1、单次确认且可透明核对。普通/溢出实增 60（或同时自然恢复 1 的 61）记道具信用 60；若游戏封顶到 240，则只记实际有效增量（182→240 记 58、239→240 记 1），报告同时显示观察增益、名义 60、有效入账与封顶少入账。拒绝、到账不足、库存不符或读不到一律未证实、信用 0、不重试、不继续领奖；账本已预留的尝试仍保留。高精力时游戏可能允许溢出、封顶到 240 或直接拒绝的哪一种尚未实机验证，代码离线兼容三者；本次只读实测为低精力 10/240，无法验证最后一枚。
- **阶位/次数文案与提醒：** 界面明确区分「自动阶位（最高已解锁）」与「自动最高次数（60精力/轮，不改阶位）」；计划/日志分行显示。进入前发现所选阶位未解锁会直接说明请求档位、识别到的已解锁档、未开战/未领奖/未消耗，并提醒复核整条计划，而不是误报扣费差异。
- **验证范围：** 离线回归覆盖滚轮集成、稳定剂补齐/封顶/账务、库存定位与到账状态机、阶位上锁诊断及既有任务/GUI 相关回归。按用户要求另做一次受控真机尝试（固定 M→右上角入口→两段确认）：唯一一次确认实际使精力 18→78（+60）、稳定剂 19→18、重开背包读到 x18；该次旧到账判定误报 `unverified` 的原因（奖励关闭后回到首层弹窗）已定位并修正，修正逻辑用这次真实帧离线回放通过，未再消耗第二枚。高精力 >180 时游戏溢出/封顶/拒绝边界、多枚真实连续消耗、可选 WebEngine 与真实触控板连续滚动不在本次已验证范围。构建、部署与证据见[开发记录](docs/DEVELOPMENT.md)及 GitHub Release。

## v1.5.0 历史更新要点

- **原生自定义图片背景：** 默认纯 Qt Widgets 六页无需启用 HTML 前端即可选本机图片作背景。原生「设置 → 界面外观」支持本机 PNG/JPG/JPEG/WebP/BMP、草稿实时预览、保存、清除、还原、默认值，以及背景不透明度、面板/卡片不透明度、主题遮罩强度、cover/contain、五个锚点和日间/夜间遮罩；空路径保持原主题。不内置图片，不上传、不写图片路径日志，不引入新依赖。
- **稳定剂恢复精力（默认关闭）：** 每日任务「刷取体力」可选开启「精力不足时自动使用稳定剂」，每次任务/每日各设 0–10 上限。只在固定次数目标的明确缺口时，经 M 地图右上角精力补充的两段确认使用，实测 1 个稳定剂 +60 精力；保留原有精力、240 上限及结算 OCR/少扣多扣守卫。auto/auto60 不因道具增加轮次；红藤、咖啡消耗的是空闲行程，不接入稳定剂。v1.5.1 的目标优先规则与实际到账口径见上方更新说明。
- **CSP 接入 Windows 原生 Snap：** 窗口保持自绘无边框外观，但标题栏空白/装饰区和底部状态栏由 Windows 原生 caption 拖动处理；拖向屏幕顶部时出现 Windows 11 Snap 布局栏，可吸附半屏；悬停自绘最大化按钮也出现贴靠布局。最小化、还原、四边/角缩放、主题与自动最小化保持可用。
- **验证范围：** 新增/回归测试覆盖背景安全解码与状态、真实 MainWindow/HiDPI、稳定剂策略/账本/弹窗回放/原生控件、原生 Snap 命中测试/GUI 布局；在隔离窗口实测了真实鼠标拖顶、Snap 栏、半屏吸附、最小/最大化、缩放与背景激活态。稳定剂真实使用一次后，奖励卡自动关闭与“道具信用抵扣同跑成功”仅做离线回放；多屏/亮色 Snap 长稳、真实 WebEngine 大流程未新增实机覆盖，详见 [更新日志](docs/CHANGELOG.md) 与 [使用手册](docs/USER_GUIDE.md)。

## v1.4.2 历史更新要点

- **日间/夜间主题切换提速：** 原因是旧路径在每次点击后同步调用 `QApplication.setStyleSheet()`，让 Qt 重新样式化整个进程的控件（含隐藏页与抽卡表）；不是渲染、OCR 或网络等待。现在应用调色板和属性仍全局更新，但主题 QSS 只设在 `MainWindow`，并由子控件继承；托盘菜单也挂到主窗口下继承同一主题。
- **界面与状态不变：** 两套配色、标题栏/DWM、两个主题入口的选中状态、`ui.theme` 配置键及保存失败回滚都保持原行为。隔离环境同机实测：核心样式刷新从 1.44–2.65 秒降到 0.38–0.40 秒，包含保存和窗口更新的整次切换约 0.58 秒。
- **验证范围：** 原生主题/入口/网页主题桥接/真实窗口像素与 DWM/布局/下拉框等回归通过；计时来自离屏及真实 Windows QPA 隔离窗口，不改动真实用户配置、游戏或存档。

## v1.4.1 更新要点

- **错误码 80 断线恢复：** `sc/live_guard.py` 新增专用严格识别（标题「提示」、正文「网络波动，连接已断开，请重新登录」、「错误码：80」、精确按钮「确认」），命中后点一次确认并核实离开弹窗，再复用登录流程：连续识别确认登录/标题页、等待资源完整性检查、点「登入」和 `CLICK TO START` 的实际提示位置、处理登录后的月卡两段提示，连续确认世界 HUD 才记成功；需要人工的选服/账号/验证/更新页不点击。确认与重新登录有冷却、次数、超时上限；完成后停止原任务上下文并如实报告 `network_restored=true`，不盲目续跑旧战斗。普通短暂网络弹窗的原行为保留。
- **抽卡记录提前停止翻页：** 刷新时逐页与旧存档核对；整页记录（按卡池、时间、类型、名称及同秒重复序号的多重集合）都属于现有存档且整批闭合后，不再向更旧的页翻。存档为空、损坏、页形异常、任何一行不能确认或可能漏读时沿用原来的全量翻页；新增记录、去重、名称纠正、颜色回填和新增识别流程不变。
- **动机图片补齐：** 从第三方社区 wiki nod.wiki 的动机图鉴补齐 67 个动机名的 128×128 JPEG 缩略图（含本地存档此前缺图的 18 个三星动机）；原有角色图和 4 张旧动机图保留。来源清单与 CREDITS 如实注明第三方、非官方及授权未核实。
- **验证范围：** 离线回归覆盖三项改动及关键既有流程。断线恢复的真实页面顺序已由人工点击后的只读抓屏/OCR 证实（错误码 80 → 登录页 → 资源完整性检查 → 标题页 → 世界）；**自动重登整链和合成点击确认未获实机端到端验证**，遇到需人工页面会安全停止。

## v1.4.0 更新要点

- **咖啡工坊次数分开并可多局：** 每日任务把「营业次数」与「领奖预算」拆开；1 次营业是一局完整营业（可出 60+ 单/杯），不是单杯。旧 `claims` 配置自动迁移为同次数的营业次数与预算，独立任务继续使用自己的营业次数/领奖预算。补充暖色糖浆配料的色相校验，形状分与真实颜色冲突时按像素证据保守判定；未知页面或未知配料立即停止，不猜测点击。
- **地产两段式协助：** 按实机新版「城市地产 → 协助报告 → 一键协助」适配。只识别报告页明确的「一键协助」白名单动作；按 Y 只发一次，必须同时确认回到城市地产主界面并出现「协助开始」才记为已重新派遣。带召回/中止提示、按钮不明或确认不充分时不补按、不计成功；总览倒计时路径仍只用 B 安全退出，不碰召回。
- **刷取体力连续多轮：** 结算领奖后，若同一计划条目还有下一预算法轮，点右下「再来一次」并在有界等待内确认战斗 HUD，直接交给 AutoFight 续战；最后一轮仍点「退出历练」回世界。缺按钮、点击未命中、确认框或不明画面均按原路线安全回退或停止，不盲点「确认」。此前已实现的原地 F 续轮回退保留，第二轮起不必重走 F2 菜单。
- **x60 双倍档记账纠正：** 实测选 x60 双倍时奖励带三个「双倍」标记、结算页仍按基础档显示「消耗：30」，但每轮实际扣 60。现在只有同帧清晰读到 30、所选为 60 且至少两个独立「双倍」标记齐全时，才按 `30×2=60/轮` 计入实际消耗并把基础展示值留在取证里；正常 30 档仍记 30，缺证据/异常/实际少扣或多扣仍告警。界面同时把刷取体力编辑行整理为分类 → 副本 → 阶数 → 次数 → 轮数 → 领奖。
- **希尔伯特旅馆长跑与叠加界面：** 每夜按已勾选层级与自动最高已解锁难度连续经营，周积分 3000 即停。AutoFight 遇礼宾卡/催化剂/纪念品选择、暂停/保留进度/退出战斗或结算等非战斗界面立即松开输入并交回旅馆主循环；选完卡继续，不把卡牌说明里的“击败敌人”误当战斗。2026-12-30 实机整夜从周积分 1000 打到 3000（三次结算：摩登时代 III、辉煌岁月 II、窃语与秘辛 I，共 36 间），在周上限正常停止。
- **月卡与断网守卫：** 启动流程识别月卡首次登录的「图例 → 点击领取 → 获得月卡资源 → 再点 → 世界」两段式；断网时只对明确的网络提示做少量、限频的重试，失败保留进度并明确报告，不盲点未知弹窗。两者均有离线状态机/真实帧识别回归；整夜实机没有真正出现月卡图例或断网，因此不将它们声称为已实机命中。
- **启动器多窗口与核验加强：** 自动启动忽略 Qt 内部/托盘辅助窗口，只操作真正的启动器主窗口，减少多窗口误选；旅馆/历练添加 GuardedLive 识别与安全交接。新增/扩展离线回归覆盖咖啡多局与旧配置迁移、地产两段式白名单、月卡两帧、启动窗口过滤、再来一次状态机、双倍结算换算及组合路径。
- **验证边界：** 旅馆整夜实机达到周积分上限；地产两段式有现场 OCR/操作证据；其余新增流程主要为真实截图/OCR 样例回放和离线假对象回归。咖啡连续多局、月卡实机命中、断网重连、x60 记账新规则和「再来一次」在实际任务中的持续使用仍应在之后实玩中核对日志与结果；游戏或 UI 更新可能改变按钮文案，程序会在不确定时停止或回退。`test_p0_offline.py` 仍存在与本版无关的既有 GUI 阶数文案断言失败，未用改动测试掩盖。

### v1.3.0 界面与次数控制（v1.4.2 继续包含）

- **原生窗口左上品牌图标：** 标题栏最左用上项目已有官方应用插画（24×24），侧栏品牌区放大显示 44×44；不遮标题、不改窗口按钮，不抢拖动或点击，日夜主题自动重绘。
- **可缩放、可滚动、不截字：** 修复非全屏时横向内容被隐藏滚动条裁切的问题。无边框窗口支持左右/上下及对角拖动缩放并带右下角手柄，默认 `1300×880`、最小 `900×600`；六个原生页按需出现横/纵滚动条，按钮/下拉/参数行整项换行，长文字与表格行重算高度，公开可读悬停提示；滑动条夜/日主题友好。
- **有限数值改点击下拉：** 9 个原有数值控件（定时小时/分钟、每日轮数、保留精力、红藤/咖啡领奖次数、旅馆房间/轮数、截图保留天数）和 4 个新增独立任务次数/预算控件均为真实非可编辑下拉框，点击展开全部合法值；完整保留原范围、配置类型和读取容错，中英文/主题/键盘可用，滚轮不会误改。
- **每日刷取体力新增「自动最高（60精力/轮）」：** 保留固定与旧「按精力自动」。新模式忽略轮数，按可用精力 ÷ 60 取最高轮次，每规划一轮占 60 点预算，余数保留，固定条目优先；实际领奖仍按所选 30/60 档扣精力，报告核对该实际档位。240 精力、保留 0 时最多 4 轮；不足 60、未知精力安全停止，不预支未来恢复。
- **独立任务可自定义次数：** 红藤新增「局数 0–10 / 领奖预算 0–10」，咖啡新增「营业次数 0–10 / 领奖预算 0–10」；次数真正传给执行器，支持多局、共用成功领奖上限、0 局不启动、预算 0 只打不领、失败即停并如实报告。咖啡 1 次=一局完整日常营业（不是 1 杯）；领奖预算默认各 1，不随局数自动增加。**独立任务的城中漫游领奖已移除**，每日任务中的城中漫游保留。
- **验证范围：** 五项新增离线回归（8 项图标、8 组自动轮次、6 项响应式、下拉完整点击/保存、独立任务 UI→调度→执行循环）全部通过；整合后原有 GUI、主题、i18n、runner、精力、旧事故、Web 桥接等回归通过。真实新窗口拖边手感、Windows 125%/150% DPI 与独立多局实机仍按下文边界看待。

### v1.2.0 主题入口与体力结算校验修复（v1.3.0 继续包含）

- **原生界面补上日间 / 夜间主题入口：** 默认 Qt Widgets 标题栏右侧常驻「外观主题：☀ 日间 / ☾ 夜间」，原生设置页顶部也有同名卡片；两处实时同步，点击立即重绘整个界面并只保存 `ui.theme`。保存失败会回滚按钮和主题、显示“保存失败，当前仍为…”，不假装成功。支持 Tab / Shift+Tab / 空格及中英文标签。
- **修复体力结算 OCR 异常值把正确扣减判错：** 2026-12-27 17:40 的日志里实际精力 59→29（正确扣 30）、计划 30、战斗与领奖各 1/1，却因结算 OCR 读到 `3` 被误报 mismatch。新逻辑解析原始文本与相邻字框拆位，并结合每轮计划档位和实测精力差交叉校验：异常 OCR 不再否决实测确认的 30，真实多扣、少扣、错档、领错档或多轮对调仍判失败，缺失读数不放宽容差。
- **结算取证：** 每次领奖保存脱敏后的结算帧及同名 JSON（OCR 原文、分数、文字框、解析结果与可疑标记），保存在运行目录的 `shots/settle_cost_*.png` 及同名 `.json`；保存失败不影响已发生的领奖和报告。
- **文档与默认模式对齐：** README 与现行指南明确默认是原生六页、HTML 仅是显式设置 `SP_WEB_UI` 的可选预览；历史 v1.1.0 包没有原生主题入口，升级到 v1.2.0 后可从此标题栏或设置页操作。
- **验证范围：** 原生主题入口新增 10 项真实控件树/离屏 QTest 回归，结算解析与交叉校验新增 13 组离线回归；相关既有回归通过。结算冲突时保存实机帧的路径仍需真实消费性流程继续观察；本版未新增后台键鼠或自动消费玩法。

### v1.1.0 稳定性修复（v1.2.0 继续包含）

- OCR 默认限制为 2 个计算线程（`CSP_OCR_THREADS` 可覆盖）；助手隐藏、被遮挡或任务执行期间不再重复抓屏 OCR。2026-12-27 实机回归中助手任务期平均约 1.19 核，完成后静置 15 秒平均约 0.01 核。
- 启动流程确认进入世界后直接记成功，不因复检 OCR 漏读误报失败；世界恢复不盲按 ESC。补全 Win32 原型并重试前台切换；安全关闭新版「协助报告」，不误点 A / 一键协助。

---

## 界面预览（可选 HTML 前端历史示意图）

> 下面两张图是文档沿用的可选本地 HTML 前端历史示意图，**不代表 v1.4.2 默认原生界面的实际外观**；默认纯 Qt Widgets 原生六页、品牌图标、下拉框及滚动条的外观以运行的程序与本版 Release 截图为准。

<table>
  <tr>
    <td align="center" width="50%">
      <img src="./docs/images/v1/overview_light.png" alt="CSP 界面概览 · 白天主题" width="100%" />
      <br /><sub><strong>概览</strong> · 白天主题 · 实时画面与快捷操作</sub>
    </td>
    <td align="center" width="50%">
      <img src="./docs/images/v1/daily_dark.png" alt="CSP 每日任务 · 黑夜主题" width="100%" />
      <br /><sub><strong>每日任务</strong> · 黑夜主题 · 今日流程与勾选</sub>
    </td>
  </tr>
</table>

当前默认交付是 **纯 Qt Widgets 原生六页**：**概览 / 每日任务 / 抽卡记录 / 独立任务 / 日志 / 设置**，不加载 HTML，也不创建 WebEngine。仓库另含可选的本地 HTML 前端预览，只有显式设置 `SP_WEB_UI`（旧别名 `CSP_WEB_UI`，例如 `overview` 或 `all`）才在该进程启用；未设置、`off`/`0`/`none`/`false` 或未知值仍走原生。可选 HTML 页面另带白天/黑夜胶囊，并读取同一 `ui.theme`；其全部资源同样从安装包本地读取，不加载远程网页。

---

## 能做什么

| 模块 | 能力 | v1.4.2+ 验证口径 |
|---|---|---|
| **每日一条龙** | 按顺序执行已勾选阶段：启动游戏 → 自动日常 → 送礼 → 地产/城中漫游奖励 → 希尔伯特旅馆 → 可选的关闭游戏/关闭脚本 | 流程、勾选、持久化、干跑与结果表有离线回归；各游戏内子步骤的实机范围见下行 |
| **刷取体力** | 有序多副本精力计划，可混排分类/副本/阶数/奖励档；固定次数、按当前精力自动，或自动最高轮次（按 60 精力/轮预算，实际领奖仍按所选档位扣）；支持保留精力、上限与失败策略 | 单副本日常、领奖与结算核对有实机记录；**多副本计划、自动次数（含自动最高 60/轮）与跨条目切换仅完成离线验证**，实机仍待补 |
| **红藤秘弈** | 自动打牌、选牌与领奖；6 名角色的独立策略；可设角色、领奖次数、长跑 | 默认策略多局实机；6 角色大厅识别/切换实机；其余角色对局策略与新 10 张手牌布局离线验证 |
| **咖啡工坊** | 自动营业、制作与领奖，可选关卡 1–7 与次数 | 第 7 关一局 42 单、回到大厅；其余关卡组合未逐项实机 |
| **送礼 / 地产 / 城中漫游** | 按偏好送礼；地产定时收益与协助安全确认；领取已完成任务与活跃档礼包 | 各项有实机操作记录；游戏更新后仍可能变化，请观察结果表 |
| **希尔伯特旅馆** | 三层级多选、自动难度、自动组队、12 间周期、周积分核对与满 3000 即停 | 难度 I、II 完整 12/12 通关实机；自动组队/竞赛房间与难度门禁实机到登记前。**难度 III/IV 的「自选奖励/自选启示」未自动化；新协战键与部分角色阵容未完成整局实机** |
| **抽卡记录** | 从游戏画面 OCR 读取破幕记录，识别相对旧档的新增；整页已与旧档匹配时提前停止翻页；按卡池/时间筛选统计，导入导出 JSON/CSV；动机缩略图覆盖 71 个图鉴名 | 曾有 247 行 OCR、新增 55 条（46 单抽、1 十连）实机；提前停止和补图有离线/真实存档回放测试，尚未实机验证 |
| **独立任务与工具** | 单项刷体力/送礼/地产/旅馆；红藤指定 0–10 局与领奖预算 0–10、咖啡指定 0–10 次完整营业与领奖预算 0–10；回世界、截图、OCR、录制回放、传送。独立漫游领奖已移除 | UI 持久化、单项调度参数、红藤预算/停止、咖啡多局预算/失败循环均有离线假对象回归；**独立多局尚未做实机验证**。地图传送依赖 OCR 与当前语言/画面 |
| **采集路线** | 内置金枝槲寄生·桥前区路线；逐点显示预期/实际拾取 | **实验性，尚不能作为稳定采集功能宣传**：两轮实机多次到达候选点但新增拾取为 0；其他采集物尚未形成可用路线 |
| **日志与设置** | 实时日志、警告/错误计数、打开日志目录；外观主题（日间/夜间）、语言、自动最小化、预览间隔、隐私遮挡、截图清理；窗口与页面可缩放滚动，有限数值可下拉选择 | 原生标题栏常驻与设置页顶部主题入口、六页多尺寸换行/滚动、13 个数值下拉完整范围与点击保存均有真实控件树/离屏交互回归；保存失败回滚有测试 |

快捷键：`F5` 开始每日任务 · `F6` 干跑分析（不点击） · `F8` 全局停止 · F9 结束录制。

> [!IMPORTANT]
> **默认并不是保守只读。** 每日任务页默认已勾选若干真实动作，包括战斗、领奖和移动。第一次使用请先读教程，点「清空」后只勾选一个你了解的免费步骤；见 [新手教程](./docs/GETTING_STARTED.md) 与 [配置指导](./docs/CONFIGURATION.md)。

---

## 三步开始

1. **下载并解压**完整发布包，启动《白银之城》并进入可操作的游戏世界；把游戏设为窗口模式，保持画面不被其它窗口遮挡。
2. **以管理员身份运行** `ConvenientSilverPalace.exe`。游戏是管理员进程，CSP 发布 exe 也声明 `requireAdministrator`；不匹配权限时 Windows 会拦截模拟输入。
3. **先读结果再托管**：打开[零基础新手教程](./docs/GETTING_STARTED.md)，按「清空 → 只选免费只读步骤 → 环境自检/干跑 → 核对预期/实际」试跑；确认识别、窗口与语言无误后再选自己的日常组合。运行中不要使用鼠标键盘。

更细的开关、风险、回退、数据位置与隐私遮挡说明见 **[配置指导](./docs/CONFIGURATION.md)**；各功能截图和逐步说明见 **[使用手册](./docs/USER_GUIDE.md)**。

---

## 适合谁，不适合谁

- **适合**：愿意自己核对每一步、能接受封号风险、在固定电脑上手动发起任务并看着结果表的玩家；需要中文/英文界面、本地记录与自选流程的用户。
- **不适合**：希望完全后台挂机、一边游戏一边办公/玩游戏、要求无人值守数小时、要求 1280×720 小窗口、要求全自动清空所有玩法、或无法接受第三方工具风险的账号。
- **当前明确不做 / 未做**：绕过反作弊、读写游戏内存、自动充值/消费、自动抽卡、全称/全后台键鼠、保证任何游戏版本永久可用。

---

## 已知限制与排查

| 现象或限制 | 说明与处理 |
|---|---|
| 点了开始后助手/游戏窗口来回切换 | 当前任务设计会把游戏切到前台；助手会最小化，并在结束后恢复。后台输入只有调研，**v1.5.2 仍未实现**。请等待当前步骤结束按 F8，再操作电脑 |
| 提示需要管理员 / 模拟输入无效 | 从资源管理器右键「以管理员身份运行」，确认 UAC 点「是」；不要只把 exe 拖进其它低权限终端启动 |
| 找不到按钮、识别失败或结果标红 | 先核对游戏为 16:9、不低于 1538×870、语言与设置；在日志页看OCR/识别上下文，重启 CSP 后重试。游戏更新可能要重新适配 |
| 采集路线走完仍 0 拾取 | 已知限制：接近/点击/延迟提示识别已修，但现有地面 2D 路线不能可靠到达屋顶等立体节点，未验证路线不内置 |
| 多副本或新角色策略与预期不符 | 先按「仅离线验证」看待；建议先用一局/一档手动确认，保留精力，不要把重要资源全交给自动计划 |
| 界面字体/主题看起来仍是旧版 | 关闭所有旧 CSP 进程，确认运行目录与左下角版本为 v1.5.2；不要从旧压缩包叠加覆盖，先解压到新空目录 |
| 找不到日间/夜间（白天/黑夜）主题切换 | v1.5.2 延续默认原生窗口右上角「外观主题：☀ 日间 / ☾ 夜间」与设置页同名卡片，两处均可点击并同步。v1.1.0 及更早的正式包没有原生入口，请从新版 Release 升级；不需要启用可选 HTML |
| 文字显示不全或窗口不能缩放 | v1.5.2 延续可拖四边/四角或右下角手柄；内容超出时会出现可见的横/纵滚动条，中文页面按宽度换行。若刚升级仍异常，先确认未从旧安装目录叠加文件，并反馈页面、窗口尺寸与缩放比例 |
| 杀毒软件提示未知发布者 | 发布包没有代码签名证书，可能出现 SmartScreen 提示；请从本仓库 Releases 下载并核对 SHA-256，不要把安全软件加入永久白名单来绕过检查 |

更多排查步骤：[docs/TROUBLESHOOTING.md](./docs/TROUBLESHOOTING.md)。开发与离线/实机验证记录：[docs/DEVELOPMENT.md](./docs/DEVELOPMENT.md)、[docs/RELEASE_DEPLOYMENT.md](./docs/RELEASE_DEPLOYMENT.md)。下一阶段先做哪些实机验收、各项判据与当前状态见 **[实机验收矩阵](./docs/VERIFICATION_MATRIX.md)**；只读识别诊断用 `python -X utf8 main.py diagnose [截图路径]`。

---

## 数据、隐私与来源

- 配置、日志、截图与抽卡存档只写入你本机的 CSP 运行目录；CSP 不上传它们。**不要上传带账号信息的截图或 `logs/`、`shots/`、`config.json`、抽卡存档到公开 Issue**，先检查并遮挡 UID/角色/服务器信息。
- 抽卡页可选读取本机已有游戏记录；截图自动遮挡默认遮住左下角 UID 与延迟，但 OCR 日志仍可能含角色名或界面文本。
- 地图点位默认来自玩家整理的公开地图；游戏画面、角色、卡牌、图标、地图、界面文字及相关素材权利归原权利人，CSP 不主张所有权，也没有取得官方素材再分发授权。若权利人认为某项内容不应随包提供，请通过 Issues 联系移除。
- 软件组件、版本和许可证原文随发布包提供，见 [第三方软件许可与声明](./THIRD_PARTY_NOTICES.md) 与 [数据来源与致谢](./docs/CREDITS.md)。CSP 自有代码当前**没有附加开源许可证**；本仓库公开可见不等于允许复制、再分发或商用。第三方组件仍受各自许可约束。

## 参与贡献与反馈

- 遇到问题请先查[常见问题](./docs/TROUBLESHOOTING.md)与已有 Issues。反馈时附：CSP 版本、Windows 版本、游戏语言/分辨率、复现步骤、脱敏后的日志或截图；**不要提交密码、验证码、token、账号存档或未遮挡的游戏截图**。
- 功能建议请说明用法、是否消耗游戏资源、能否先用只读方式验证。涉及战斗、抽卡、消费和游戏规则变化的改动必须保留明确的失败停止点，不能以“提高成功率”为名静默盲点。
- 欢迎提交修正 OCR、窗口适配、文档、离线测试与后台运行安全方案的 PR。提交前请跑相关离线测试并说明实机验证范围；不要把未验证能力写进默认流程。

---

## 声明与致谢

CSP 参考了同类自动化工具在界面可读性、更新说明、状态表与安全边界上的做法，并感谢以下开源/社区项目：

- [MaaAssistantArknights / MAA](https://github.com/MaaAssistantArknights/MaaAssistantArknights) 与 [MaaFramework](https://github.com/MaaXYZ/MaaFramework)：自动化任务、状态反馈与文档组织的长期参考；
- [MaaSilverPalace](https://github.com/ArsvineZhu/MaaSilverPalace)、[ok-sp](https://github.com/Els00Qan/ok-sp)、BetterGI 等同类项目的公开思路与玩家攻略；
- Qt / PySide6、Qt WebEngine、OpenCV、ONNX Runtime、RapidOCR、NumPy、Pillow、pywin32、pywinauto、vgamepad 等开源组件及其维护者。

具体组件版本、原文与尚未解决的权利边界以 [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md)、[docs/CREDITS.md](./docs/CREDITS.md) 和 [licenses/SOURCES.md](./licenses/SOURCES.md) 为准。本项目按「现状」提供，不附带任何明示或暗示担保；作者与贡献者不对账号处罚、数据丢失、设备影响或其它损失负责。

---

<details>
<summary><b>English Quick Start</b></summary>

**Convenient Silver Palace (CSP) v1.5.2** is an unofficial Windows 11 x64 assistant for *Silver Palace*, using screen recognition and ordinary mouse/keyboard simulation. **It is not affiliated with or endorsed by the game's rights holders. Third-party automation is prohibited by the in-game Fair Operation Notice; use may lead to suspension or a permanent ban. Use at your own risk.** CSP does not modify game memory/files, bypass ACE, or buy/sell/convert anything.

1. Download `CSP-v1.5.2-win64.zip` and its `.sha256` from [GitHub Releases](https://github.com/leerogerstheman/convenient-silver-palace/releases/latest); extract the **whole `ConvenientSilverPalace` folder** to a simple path.
2. Start the game, log in and place it in windowed mode (16:9, at least 1538×870 is recommended; do not minimize or use exclusive fullscreen). Then run `ConvenientSilverPalace.exe` **as administrator**.
3. Read the beginner guide first if you can read Chinese. The GUI defaults are **not read-only**: clear the ticks and select only a free step you understand before your first run. Press `F8` to stop.
4. Switch the interface to English in **Settings → Interface language → English**, then restart. The six pages are Overview, Daily Tasks, Gacha Records, Independent Tasks, Logs and Settings.

**Known limitations:** actual tasks steal foreground and inject system mouse/keyboard input; reliable background operation is **not implemented**. Don't touch the computer while a task runs. Multi-dungeon stamina auto plans and several new character policies are offline-tested only. Gathering routes are experimental (zero new pickups verified). Hotel difficulty III/IV self-selection is not automated. Tested target: Windows 11 x64; Windows 10 and other display/DPI/multi-monitor setups are unverified. No code-signing certificate is included.

**v1.5.2:** restores the native Win32 WS_MINIMIZEBOX bit on the frameless window so clicking CSP's taskbar button when already active minimizes it normally and clicking again restores it, without adding native chrome or changing Snap/custom buttons. **v1.5.1:** fixes mouse-wheel changes to native form controls (the wheel now scrolls only the page), makes Stabilizer recovery prioritize completing explicit fixed-run targets (projecting the last item after the 240 cap), credits only the observed effective arrival (e.g. 182→240 credits 58) and reports insufficient quota vs insufficient capacity separately; it also clarifies stage vs run-count labels and locked-stage reports. It also locates the stabilizer by exact title/description across the observed third-row inventory cells (caching only a verified cell after re-checking it each time). High-stamina real-game overflow/cap/reject behavior remains to be verified. **v1.5.0:** adds a local-picture backdrop for the default native Qt pages (preview/save/rollback, opacity, scrim, fit and anchor controls), an opt-in Stabilizer recovery flow for fixed-run stamina shortfalls (off by default; per-task and per-day caps), and native Windows 11 Snap caption dragging/hover layouts for the frameless CSP window. **v1.4.2:** speeds up the native Day/Night switch by applying the theme QSS to the main window instead of resetting the application-wide stylesheet; palette, visual result, persistence and failure rollback are unchanged. In isolated desktop measurements the core style refresh dropped from about 1.44–2.65 s to 0.38–0.40 s, with the full switch taking about 0.58 s. **v1.4.1:** adds strict error-80 disconnect recovery with re-login/world confirmation, early-stop pagination for gacha history when a fully matched old page is reached, and 67 newly filled motive thumbnails from nod.wiki. Manual retest confirmed the real page sequence; fully automatic recovery has not yet been end-to-end verified in-game. **v1.4.0:** adds configurable daily Coffee House session/claim budgets and multi-session handling, two-stage estate assistance flow, direct “Again” continuation between budgeted training rounds, corrected x60 double-reward stamina accounting, safer hotel/combat overlay handoff, and monthly-card/network guards. The overnight hotel run reached the weekly 3000/3000 cap. **v1.3.0:** native brand icons, responsive resizable/scrollable pages, numeric drop-downs and initial auto-max/independent controls. See the Chinese notes above and the GitHub Release for exact validation scope and limits.

Licence and source-material notes: [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md) · [docs/CREDITS.md](./docs/CREDITS.md). Project-specific source has no open-source licence at present.

</details>
