# Convenient Silver Palace (CSP)

**PC 版《白银之城》的每日任务与采集助手 · v0.1 Beta**

CSP 帮你把每天重复的操作变得省事：自动领取邮件、签到、送礼、地产收益、城中漫游活跃档位礼包、侦探行令，按你的勾选执行日常和采集路线，并把抽卡记录、今日待办整理成看得懂的页面。界面支持 **简体中文 / English**。

> **重要提示（请先读完再用）**
> - CSP 是第三方爱好者工具，**与游戏官方无关**，不是 Elementa、乐元素或任何官方的产品。
> - **游戏内「游戏公告 → 公平运营声明」明确禁止第三方辅助工具、自动挂机、模拟操作等行为。CSP 属于第三方自动化工具；使用它可能导致账号被限制或封禁。** 请遵守游戏规则；不建议在珍惜的账号上使用，是否使用及后果由你自行承担。
> - PC 版《白银之城》带有 **AntiCheatExpert (ACE)** 反作弊并以管理员权限运行；CSP 不会绕过反作弊、修改游戏文件或数据，也不会提供防封保证。
> - CSP **不会**购买、充值、分解、兑换或出售游戏物品。它只是模拟键盘鼠标完成你已经熟悉的日常操作。
> - 使用前请阅读本页的「v0.1 Beta 验证状态」「常见问题」和 [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)。

`v0.1 Beta`　·　`Windows 10 / 11 64-bit`　·　`简体中文 / English`

---

## 下载与启动

1. 下载 **`CSP-v0.1-beta-win64.zip`**：[直接下载](https://github.com/leerogerstheman/convenient-silver-palace/releases/download/v0.1-beta/CSP-v0.1-beta-win64.zip) · [v0.1 Beta 发布页](https://github.com/leerogerstheman/convenient-silver-palace/releases/tag/v0.1-beta)（含校验文件与更新说明）。
2. 解压到任意文件夹（**保留整个 `ConvenientSilverPalace` 文件夹**，不要只复制 exe）。
3. 先启动游戏并登录到游戏世界，再双击 `ConvenientSilverPalace.exe`；Windows 会弹出管理员权限（UAC）提示，点「是」。
4. 首次启动后，先点「概览 → 干跑分析」或「环境自检」，确认助手能看见游戏画面，再开始实际任务。

也可以下载源码运行：需要 Python 3.12、PySide6、OpenCV 等依赖，详见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。

> 当前为 **v0.1 测试版**：功能可用，但部分内容仍在验证中。请先看下面的「验证状态」。

---

## 30 秒了解 CSP

- **每日计划**：从 11 个日常步骤和采集路线中勾选今天想做的项目，顶部会实时显示「将执行」，点一次「开始每日」即可按勾选顺序执行；不勾的不会执行。
- **任务页**：只读查看游戏内「今日待办」列表；也可以单独执行一次历练、地产收益或侦探行令。
- **采集路线（预设）**：内置「金枝槲寄生 · 桥前区」路线，支持跨城区用思维图钉传送、自动走路和按 F 拾取；也支持从网站点位录制自己的路线。其他 3 种采集物（小罐螺 / 可回收白砂 / 短效电激核心）的节点多在屋顶/平台，目前仍在验证立体到达方式，详见 [docs/GATHER_ROUTES_STATUS.md](docs/GATHER_ROUTES_STATUS.md)。
- **抽卡记录**：读取游戏内「破幕」记录，在本地保存、筛选、统计和导出；新用户没有记录时也能正常打开。
- **中英双语**：助手界面可切换简体中文 / English；英文游戏客户端有核心 OCR 词表支持（仍在完善）。
- **安全与透明**：每次操作都有日志和截图，关键步骤出错会停止并说明原因，不会在没有识别出目标时盲点。

中文每日页：

![中文每日页](docs/images/daily_zh.png)

English Daily page：

![English Daily page](docs/images/daily_en.png)

更多截图见 `docs/images/`。

---

## 第一次使用（建议按顺序）

1. **打开游戏**，登录并进入可以自由行动的世界画面。
2. **启动 CSP**（`ConvenientSilverPalace.exe`），确认左下角或「概览」的权限状态为「管理员：是」。
3. 在「概览」点 **「环境自检」**，确认能识别到游戏世界；也可以点 **「干跑分析」**，干跑只识别和计划，不点击、不移动。
4. 到 **「每日」** 页，只勾选今天想执行的项目。顶部会写明「已选 X 个日常步骤、Y 条采集路线。将执行：……」。
5. 点 **「开始每日（按勾选）」**。运行期间请**不要操作鼠标键盘**，等日志显示结束或提示后，再查看结果。

> 如果助手窗口遮住了游戏，预览会提示「窗口被遮挡」。在「设置」中开启「执行任务时自动最小化窗口」，或把助手窗口移到屏幕一侧即可。

---

## 界面导航

| 页面 | 用途 |
|---|---|
| **概览** | 游戏连接/管理员/当前画面/上次运行状态；实时预览；启动游戏；一键启动并执行；开始每日；干跑；环境自检；停止当前任务。 |
| **每日** | 勾选日常步骤与采集路线，查看计划汇总，开始每日、只运行路线、干跑、只冲 100、每天定时、送礼偏好。 |
| **任务** | 上半部分只读读取游戏今日待办；下半部分单独开始一次历练、领取地产收益或侦探行令。 |
| **抽卡** | 破幕记录：从游戏读取（OCR）、按卡池/类型/时间筛选、统计、出金图、表格、导出/导入 JSON、CSV。 |
| **工具** | 启动游戏、回世界、自动战斗、抽卡记录、自动采集 3 个（旧实验）、历练刷精力、探索截图、战斗探测、观战采样、录制/回放路线、回主菜单、截图、OCR、打开日志目录；地图传送；红藤秘弈与咖啡工坊实验入口。 |
| **地图** | 全收集地图点位浏览（korv.top 数据；可只读导入本机 Gucia Library）、筛选和最近邻路线预览。**v0.1 未改此页交互**。 |
| **日志** | 实时运行日志。 |
| **设置** | 界面语言（重启生效）、运行时自动最小化、预览刷新间隔、游戏启动器路径、截图自动清理、UID/延迟隐私遮挡、路径说明。 |

快捷键：助手窗口聚焦时 `F5` 开始每日、`F6` 干跑、`F7` 一键；`F8` 是全局停止当前任务（窗口最小化或在后台也可用）。

---

## 「每日」页：怎么选、会跑什么

- **开始每日（按勾选）**：先执行已勾选的日常步骤，再执行已勾选的采集路线。两个都没勾时会提示「没有勾选」，不会自己运行任何东西。
- **只运行选中的采集路线**：只跑已勾选的路线。
- **干跑（不操作）**：只识别、计划和检查路线文件，不点击、不移动、不执行路线。
- **只冲 100（最快）**：不使用上方勾选，直接做城中漫游任务把活跃度冲到 100，达到即停。会消耗精力和礼物；结束后停在城中漫游页面，按 ESC 或点「回世界」返回。
- **全选步骤 / 清空步骤**：只作用于日常步骤，不影响采集路线。
- 勾选结果保存到 `_internal/config.json`（源码运行时是项目根目录 `config.json`），下次打开保留。

### 日常步骤

| 步骤 | 默认 | 做什么 |
|---|---|---|
| 领取邮件 | 开 | 打开邮件并领取全部。 |
| 每日签到 | 开 | 城中大事 → 开幕签到活动；如果当前版本已经下架开幕签到，会自动改为领取当前「十四日推演」签到。 |
| 十四日推演签到 | 开 | 城中大事 → 十四日推演 → 领取当天可领奖励。 |
| 城中大事补领（实验） | 关 | 逐个活动页尝试领取可领奖励；默认关闭，未完整验证所有活动页。 |
| 送礼 | 开 | 今日待办有送礼任务时送 1 次；使用「同谋」上次查看的角色档案；没有该任务则跳过。 |
| 商店（只看不买） | 开 | 打开商店后退出，不购买任何东西。 |
| 城中漫游 · 领取已完成任务 | 开 | 只领取已完成任务奖励和 20/40/60/80/100 活跃度档位礼包，不点「前往」。 |
| 城中漫游 · 快速冲 100 | 关 | 自动做房产证券 / 送礼 / 绝技 / 消耗精力等任务，活跃达到 100 即停；会消耗精力和礼物。 |
| 地产收益 | 开 | 领取城市地产当前可领取的收益。 |
| 侦探行令 | 开 | 领取行录、纪事中可领取的奖励。 |
| 破幕（抽卡）记录录入 | 关 | 逐页读取 4 个卡池的抽卡记录并保存；约 1–4 分钟，默认关闭。 |

**送礼偏好**：默认选「默契增量最低且不超过 400」的可用礼物，避免特别高默契的礼物；切到「优先指定」或「只送指定」后，可以在输入框填写礼物名（例如 `永生花束`），明确指定的礼物允许超过 400 默契。

---

## 「任务」页：两个不同的区域

1. **① 查看游戏内今日待办（只读）**  
   点「读取今日待办（只读）」后，CSP 打开游戏里的「待办事项 → 城中漫游」，自动只读滚动任务列表，把全部任务、进度、奖励和状态读成表格，再把列表滚回顶部。它**只是看板**，不会替你完成任务，也不会点「领取 / 前往」。
2. **② 单独执行某项（立即开始）**  
   下方的历练、地产收益、侦探行令按钮，点哪个就立刻执行哪个；不受「每日」页勾选影响，也不会排队保存。想按顺序跑多项或每天自动跑，请回「每日」页勾选并运行。

**历练说明**：支持 4 类 20 个普通副本。已实机验证「实战锻炼 · 一阶」；其他分类、副本、阶数可能可用，但未必全部实机验证。每次领奖扣 30 精力（双倍 60）；进入战斗本身不扣精力，战斗失败或提前退出时可能拿不到奖励。**开始前默认不调整游戏战斗设置**（沿用你当前的简化模式/辅助状态，不进入设置页）；需要自动切换时，勾选任务页「开始前自动检查并开启简化模式+辅助」或手动点左侧按钮。战斗结束后优先**原地领奖，不再重新传送**：先按 F；若因站在沙漏光柱里而没有提示，则先后退离开（S），再原路小步走回（W），每步按 F，直到打开领奖面板（本机实测后退约 3 秒、走回第 10 步时打开）。后退/走回未打开面板时再尝试转视角找沙漏，最后才回退旧流程（菜单→历练→前往→快速移动）；认不出所选副本或阶数仍会中止，不会改用默认档。小地图上的蓝色菱形是支线任务追踪，不是领奖目标。

---

## 采集路线（v0.1 重点）

### 内置路线：金枝槲寄生 · 桥前区

在「每日」页的「采集路线」区勾选 **金枝槲寄生 · 桥前区**，再点「只运行选中的采集路线」；也可以和日常步骤一起，用「开始每日」执行。

- **路线点位**：TP0202（桥前区传送图钉）→ 花坛采集点 `GM0205 → GM0208 → GM0211`。
- **跨城区传送**：游戏城市地图是一张连续地图，已解锁的思维图钉可以在不同城区之间快速移动。CSP 会自动对齐地图，把目标图钉移入可点击区域后点选「快速移动」；即使角色在其他城区也可以使用。
- **已实机验证**：
  - 2026-12-20：三个采集点已实机采到。
  - 2026-12-21 / 12-22：多次通过用户界面从其他城区跨区传送到桥前区 TP0202，并走完 3/3 路径点（其中一次从公司分部出发，地图自动拖动 4 次找到图钉）。
- **仍在等待验证的部分**：采集物刷新。2026-12-20 约 23:30 采过后，到 12-22 凌晨仍未刷新（超过 48 小时）。因此「跨区传送与走位」已验证，但近期路线运行时按 F 拾取为 0/3，属于节点尚未刷新，不是传送失败。具体刷新周期尚未确认（看起来不是每日 04:00 重置）。

### 跨城区传送是怎么工作的

1. 打开城市地图；
2. 用地图图像对齐，按坐标找到目标思维图钉的位置；
3. 如果图钉在当前画面外，自动拖动地图把它移到可点击区域；
4. 点图钉 →「快速移动」→ 等待回到游戏世界；
5. 开始按路线走路、按 F 拾取。

如果图钉尚未解锁、地图无法拖动或多次拖动后仍找不到图钉，CSP 会中止并提示，不会在错误的位置盲点。

### 其他采集物的路线验证

Gucia 地图里除金枝槲寄生外还有 3 种可采集物：**小罐螺**（115 个节点）、**可回收白砂**（81 个）、**短效电激核心**（74 个）。2026-12-22 对这些材料的候选图钉与节点做了实机路线尝试，结论是：大量节点位于**屋顶、屋顶花园、平台、檐口或下水道**，而现有路线器只有地面 2D 直线移动，无法判断高度，也无法稳定绕开楼体；站在水平距离 3–4 米内的街面上按 F 不会出现拾取提示。因此本轮**没有把任何未实机拾取成功的路线写入预设**。详细尝试记录、地图证据和后续立体寻路方案见 [docs/GATHER_ROUTES_STATUS.md](docs/GATHER_ROUTES_STATUS.md)。

### 录制其他路线

README 面向普通用户，不展开 JSON 细节。需要增加新材料/新城区的路线时，请阅读 [docs/ROUTE_SYSTEM.md](docs/ROUTE_SYSTEM.md)（包含数据来源、JSON 格式、实机录制步骤和限制）。

---

## 中英双语

- **助手界面**：「设置 → 界面语言」选择「跟随系统 / 简体中文 / English」，**保存后重启助手生效**（不需要重启游戏）。导航、每日页、任务页、抽卡页、工具页、设置、路线状态与运行提示均已翻译；部分旧任务模块的内部诊断日志仍为中文。
- **英文游戏客户端**：内置核心 OCR 词表，会把常见英文菜单、按钮、区域名、世界 HUD 和材料名转换为中文规范标签再处理。**这部分尚未在英文客户端逐屏实机校准**；若英文客户端页面没有反应，请切回中文客户端，或按 [docs/LANGUAGE.md](docs/LANGUAGE.md) 的方法补充词表。
- CSP 不会自动切换游戏语言。

---

## 与其他同类项目的对比

GitHub 上还有 ok-sp / ok-spa / MaaSP / MaaSilverPalace / Gloaming02 等《白银之城》自动化项目，各有侧重（活跃档位礼包、阶段计划、一键派遣、希尔伯特旅馆、悬赏缉录、红藤求解器、抽卡统计等）。本轮的调研、CSP 已补齐项和仍未做的缺口整理在 [docs/COMPARISON.md](docs/COMPARISON.md)，其中 **20/40/60/80/100 活跃档位礼包已并入城中漫游步骤**（红点识别实测；完整领取确认待每日重置后有可领礼包时复测）。

## v0.1 Beta 验证状态

| 项目 | 状态 |
|---|---|
| 界面性能 / 后台状态轮询 / 遮挡提示 | 已修复并测试；游戏世界状态可正确识别 |
| 离线自动测试 | 17 个测试文件在干净副本中全部通过（含每日/任务/工具/抽卡/设置/地图、双语、界面响应、路线与礼物解析） |
| 每日页默认 8 步（2026-12-22 04:00 重置后实机） | 已通过：邮件（领取全部）、每日签到→改领十四日推演 1 次、十四日（已领为 0）、送礼（修复后成功送出永生花束 +200，角色次数 3→2）、商店打开退出、漫游领取 1 次、地产收益已领取、侦探行令当日纪事领取 1 次；结束回世界 |
| 每日签到兼容 | 当前版本已下架「开幕签到」；实测自动改领当前「十四日推演」并领取成功；不再误点待签到格子 |
| 送礼任务在列表下方 | 已修复：只读自动滚动读取全部任务（5 条）并滚回顶部；首次漏检被复测发现，修复后成功送礼 |
| 只读读取今日待办（任务页） | 实机通过：自动滚动读到 5 条任务、只读不点领取/前往，结束后回到世界 |
| 只冲 100（快速冲活跃） | 实机通过（修复后）：正确读取活跃 90，自动执行历练与领奖，活跃升至 150 后按目标 100 停止；过程会自动消耗精力（测试多轮合计约 120 精力） |
| 一键：启动 → 进世界 → 每日流程 | 实机通过：游戏已在世界时点一键，4 秒完成世界检测，执行勾选的邮件步骤并回到世界（冷启动/登录分支本轮未重跑） |
| 单独开始每日 / 只运行选中路线 / 干跑（不操作） | 实机通过；干跑只识别校验，无点击 |
| 城中大事补领（实验，默认关） | 实机跑完 9 个活动页，当前账号无「领取」可点（0 次），界面正常回到世界；有奖励可领的分支仍需后续实测 |
| 历练（日常筹备 · 实战锻炼 · 一阶 ×1） | 实机通过：进入战斗、自动战斗完成、领取 30 精力奖励并回到世界 |
| 抽卡记录读取（破幕 4 个卡池） | 抽卡页刷新：112 → 157 条（约 103 秒）；每日步骤：新增 39 条、共 196 条（约 210 秒），均成功回世界 |
| 采集路线（跨区传送 + 3 个路径点） | 实机通过（自动拖动地图 4 次找到图钉）；按 F 拾取等待节点刷新 |
| 城中漫游活跃档位礼包（20–100） | 红点坐标/识别已在真实截图验证；12-22 11:58 通过真实 GUI 只选「漫游」步骤实机跑了一遍：领取 1 次已完成任务，随后正确报告「没有带红点的可领取礼包」并回到世界（当日 5 档已全部领取）。点击领取→红点消失的完整路径待次日重置后复测；未确认时不会重复点击 |
| 其他 3 种采集物路线（小罐螺 / 可回收白砂 / 短效电激核心） | 12-22 实机排查 5 组候选/多条接近路径，节点多在屋顶/平台/受楼体阻挡，未产生已拾取成功的路线；未写入预设。记录见 [docs/GATHER_ROUTES_STATUS.md](docs/GATHER_ROUTES_STATUS.md) |
| 阶段计划奖励 / 一键派遣 / 悬赏缉录 / 5 类 24 副本 | 本轮未实现；阶段计划页面已只读探测（12-22 当前 3/7，无领取按钮） |
| 英文游戏 OCR | 词表 + 离线测试通过；**英文客户端未逐屏实机验证** |
| 红藤秘弈 / 咖啡工坊 / 自动战斗 / 观战采样 / 战斗探测等实验工具 | 按钮与参数传递经离线测试；本轮未逐一重新实跑长时或消耗性实验 |
| 地图页重新设计 | 尚未进行（v0.1 只修正了传送逻辑和说明，地图页界面未改） |

**本轮实机验证环境**：2026-12-22 01:45–04:54，PC《白银之城》客户端 1.0.1.16，中文客户端，游戏窗口 1920×1080（基准 1538×870），管理员权限；通过真实 CSP 界面按钮与勾选框驱动。其中 04:04–04:54 为 04:00 每日重置后的集中复测（签到、送礼、只冲 100、一键、今日待办、城中大事、每日抽卡记录）。验证过程消耗了游戏内精力与 1 份「永生花束」（均为测试日常任务的实际游戏资源）。

> 自动化无法保证游戏更新后界面永远不变。游戏更新后若某个步骤提示找不到按钮或画面不认识，请在日志中记下截图和文字，并等待适配或提交反馈。

---

## 常见问题

**点「开始每日」没有反应 / 提示没有勾选？**  
检查「每日」页的实际勾选框；勾选状态会保存。两个都没勾选时不会执行任何操作，这是有意的安全行为。

**提示「需要管理员权限」？**  
游戏以管理员运行，CSP 必须同样以管理员运行才能模拟鼠标键盘。双击 exe 或 `gui.bat` 时在 UAC 弹窗点「是」。若从源码运行，确认安装 Python 后用 `gui.bat`。

**提示「游戏窗口不在前台」或「窗口被遮挡」？**  
把游戏切到前台，或把助手窗口移开；建议在设置中开启「执行任务时自动最小化窗口」。运行任务时不要同时操作其他程序。

**路线传送成功但 F 一个都没捡到？**  
先确认采集点是不是已经采过、或还没刷新。采集物不是每天 04:00 刷新；CSP 在节点未刷新时会走完路径但拾取为 0。可以到游戏里手动确认采集物是否还在。

**地图页找不到路线执行？**  
v0.1 的地图页仅用于点位查看和路线预览；真正可执行的路线在「每日 → 采集路线」。地图页的重做会在后续版本考虑。

**抽卡页是空的？**  
新用户本来没有抽卡记录。点击「刷新记录（游戏内读取）」会从游戏里读取并建立本地档案；也可以在「抽卡」页导入之前导出的 JSON。抽卡记录只保存在你本机，不会上传，也不会随安装包附带。

**游戏更新后功能失效？**  
游戏 UI 时常调整，部分步骤可能需要更新。不要把账号密码或验证码告诉任何人；在 GitHub Issues 反馈时附上日志时请先检查是否包含个人 UID 或角色名。

**怎么彻底重置助手配置？**  
关闭 CSP，删除运行目录下的 `_internal/config.json`（源码运行时是项目根目录 `config.json`），重新启动即可。删除 `_internal/logs`、`_internal/shots` 不影响使用。

**如何停止正在运行的任务？**  
按 `F8`，或在「概览」点「停止当前任务」。CSP 会在下一个检查点安全停止；某些正在进行的鼠标动作需要等当前步骤结束。

---

## 数据、隐私与声明

- 所有日志、截图、配置、抽卡记录都在你本机的 CSP 文件夹内；CSP 不会把账号资料、UID、抽卡记录或截图上传到网络。
- 默认截图会遮住左下角的 UID 和延迟信息（可在「设置」关闭遮挡）。日志与报告仍可能包含游戏角色名或界面文本，分享前请自行检查。
- 地图点位默认来自玩家整理的 korv.top 地图；如需导入 Gucia Library，仅从你本机的解压目录读取，**不随 CSP 分发**其数据或美术素材。
- 游戏画面、角色、卡面、地图与 UI 素材版权归 Elementa / 乐元素及相关权利人所有；本工具中的相关素材仅用于本地自动化和界面展示，如有侵权请联系移除。
- 第三方组件与数据来源见 [docs/CREDITS.md](docs/CREDITS.md)。

CSP 按「现状」提供，不附带任何明示或暗示的担保；使用本工具造成的账号处罚、数据丢失或其他损失由使用者自行承担。

---

## 反馈与参与

- 问题反馈：请使用 [GitHub Issues](https://github.com/leerogerstheman/convenient-silver-palace/issues)，附上复现步骤、CSP 版本、游戏客户端版本和日志末尾（先移除个人信息）。源码与更新记录见 [GitHub 仓库](https://github.com/leerogerstheman/convenient-silver-palace)。
- 开发、测试与打包：见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。
- 使用细节与常见问题：[docs/USER_GUIDE.md](docs/USER_GUIDE.md)、[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)。
- 版本变化：[docs/CHANGELOG.md](docs/CHANGELOG.md)。

---

## English Quick Start

**Convenient Silver Palace (CSP)** is a third-party fan-made assistant for the PC version of *Silver Palace*. It automates selected daily chores and gathering routes using screen recognition and keyboard/mouse input. **It is not affiliated with the game's developers/publishers and is not endorsed by them.** The in-game Fair Operation Notice prohibits third-party helper tools, auto-play, and simulated input; using CSP may lead to account restrictions or a ban. **Use at your own risk, and do not use it on an account you value.** The game uses ACE anti-cheat and runs as administrator; CSP does not bypass anti-cheat or modify game files.

1. Download **`CSP-v0.1-beta-win64.zip`** ([direct download](https://github.com/leerogerstheman/convenient-silver-palace/releases/download/v0.1-beta/CSP-v0.1-beta-win64.zip) · [release page](https://github.com/leerogerstheman/convenient-silver-palace/releases/tag/v0.1-beta)) and extract the whole `ConvenientSilverPalace` folder.
2. Start and log into the game first, then run `ConvenientSilverPalace.exe` and accept the UAC prompt. No separate Python installation is required.
3. The assistant UI is **Chinese by default**. To switch to English: **Settings → Interface language → English**, then restart the assistant. (The game itself is not changed.)
4. Go to **Overview → Dry run / Self-test** first. A dry run only reads the screen and plans; it never clicks or moves.
5. On **Daily**, tick only the daily steps and gathering routes you want, review the “Will run” summary, then press **Run Daily (checked items)**. Unchecked items are never executed.
6. **Tasks** lets you read the in-game daily to-do list (read-only) and run one training / property / warrant action immediately.
7. **What is verified (2026-12-22):** the default daily plan (mail, 14-day sign-in fallback, gift, shop, roaming claim, property income, detective), the task-page read-only scroll, one training run, gacha page refresh plus the daily gacha step, fast-100 reaching its target, one-key when the game is already in world, and cross-quarter teleport + 3/3 waypoints of the built-in Golden Mistletoe route passed live. **Pending:** F-pickup on that route after the gather nodes respawn; English-client in-game OCR calibration; a redesigned map tab; experimental tools (red-vine, coffee, combat probe, spectate) were not re-run end-to-end. See the Chinese sections above and [docs/USER_GUIDE.md](docs/USER_GUIDE.md) for details.
8. CSP never buys, tops up, salvages, exchanges, or sells in-game items. Please do not operate the mouse/keyboard while a task is running.

*Last updated: 2026-12-22 · v0.1 Beta.*
