# Convenient Silver Palace (CSP)

**PC 版《白银之城》的每日任务与采集助手 · v0.2 Beta（开发中）**

CSP 把每天重复的操作整理成可勾选的流程：启动游戏 → 自动日常（刷取体力 / 红藤秘弈 / 咖啡工坊）→ 送礼 → 奖励领取（地产 + F2 城中漫游）→ 希尔伯特旅馆 → 结束（关闭游戏/脚本可选）。每一步完成后都会对比「预期 / 实际」，不符或失败会在状态栏中标红。另有采集路线、抽卡记录、独立任务、日志和设置页面。界面支持 **简体中文 / English**。

> **重要提示（请先读完再用）**
> - CSP 是第三方爱好者工具，**与游戏官方无关**，不是 Elementa、乐元素或任何官方的产品。
> - **游戏内「游戏公告 → 公平运营声明」明确禁止第三方辅助工具、自动挂机、模拟操作等行为。CSP 属于第三方自动化工具；使用它可能导致账号被限制或封禁。** 请遵守游戏规则；不建议在珍惜的账号上使用，是否使用及后果由你自行承担。
> - PC 版《白银之城》带有 **AntiCheatExpert (ACE)** 反作弊并以管理员权限运行；CSP 不会绕过反作弊、修改游戏文件或数据，也不会提供防封保证。
> - CSP **不会**购买、充值、分解、兑换或出售游戏物品，也不点击旅馆的住宿激励兑换等资源消耗入口。它只是模拟键盘鼠标完成你已经熟悉的日常操作。
> - 使用前请阅读本文的「v0.2 开发中验证状态」「常见问题」和 [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)。

`v0.2 Beta（开发中）`　·　`Windows 10 / 11 64-bit`　·　`简体中文 / English`

---

## 下载与启动

- 最新本地构建：**`CSP-v0.2-beta-win64.zip`**（与 `ConvenientSilverPalace.exe` 同一目录；发布页附件可能仍是 v0.1，见下文验证状态）。
- 解压到任意文件夹（**保留整个 `ConvenientSilverPalace` 文件夹**，不要只复制 exe）。
- 先启动游戏并登录到游戏世界，再双击 `ConvenientSilverPalace.exe`，Windows 弹出 UAC 时点「是」。
- 首次启动后，先点「概览 → 环境自检」，确认助手能看见游戏画面，再开始实际任务。
- 源码运行见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。

---

## 界面导航（六页）

| 页面 | 用途 |
|---|---|
| **概览** | 游戏窗口 / 画面 / 权限 / 上次运行；实时预览；快捷操作（启动游戏、开始每日任务、干跑、环境自检、停止）；当前任务进度条与状态摘要。 |
| **每日任务** | 勾选新每日流程（见下），查看运行状态表（步骤 / 状态 / 预期 / 实际），全选/清空、干跑、定时。 |
| **抽卡记录** | 破幕记录：从游戏读取（OCR）、按卡池/类型/时间筛选、统计、出金图、高星记录、明细表、导出/导入 JSON/CSV；布局参考 Starward。 |
| **独立任务** | 采集材料路线（勾选运行，逐条显示预期/实际拾取个数）；单项执行（刷体力、红藤、咖啡、送礼、地产、城中漫游、旅馆一次）；其他工具（回世界、回主菜单、截图、OCR、录制/回放、地图传送）。 |
| **日志** | 实时日志；按级别筛选、自动滚动、清空、打开日志目录、导出日志。 |
| **设置** | 界面语言（重启生效）、运行时自动最小化、预览刷新间隔、游戏启动器路径与附加启动参数、截图自动清理、UID/延迟隐私遮挡、路径说明。 |

快捷键：`F5` 开始每日任务、`F6` 干跑（只读）、`F8` 全局停止当前任务。

中文界面（v0.2 开发中）：

![概览](docs/images/ui_overview_v02.png)

![每日任务](docs/images/ui_daily_v02.png)

---

## 每日任务

流程固定为：**启动游戏 → 自动日常 → 送礼 → 奖励领取 → 希尔伯特旅馆 → 结束**。
每个阶段的父勾选框控制该阶段，子项可单独勾选；**没有勾选的不会执行**。勾选与参数保存到 `config.json`，下次打开保留。

| 阶段 | 子项 / 参数 | 说明 |
|---|---|---|
| ① 启动游戏 | — | 游戏已在世界则跳过；否则运行启动/登录流程并等待进入世界。 |
| ② 自动日常 | **刷取体力**：分类 / 副本 / 阶数 / 轮数 / 领奖档 30 或 60 | 历练自动战斗；每轮领奖扣 30 精力（双倍 60）。战斗设置**默认不调整**，沿用游戏当前设置。 |
| | **红藤秘弈**：领奖次数 0–10 | 自动打一局（约 10–15 分钟）；每次领奖消耗结算道具数×5 空闲行程；0=只玩不领。 |
| | **咖啡工坊**：领奖次数 0–10 | 自动完成一局日常营业（约 3–5 分钟，可出 60+ 单）；领奖消耗按结算页显示；0=只玩不领。 |
| ③ 送礼 | 礼物偏好：最低默契（默认 ≤400）/ 优先指定 / 只送指定 | 今日待办有送礼任务时送 1 次，角色走「同谋」上次查看的档案；今日已完成或无任务会跳过，不重复送。 |
| ④ 奖励领取 | **地产收益** | ESC → 地产 → 点左上角「当前可领取」；点后徽标消失才算领到。 |
| | **城中漫游（F2）** | F2 → 待办事项 → 城中漫游，领取已完成任务与 20/40/60/80/100 活跃档位礼包；只点领取，不点前往。 |
| ⑤ 希尔伯特旅馆 | 层级（摩登时代 / 窃语与秘辛 / 辉煌岁月）、难度 I–IV、每次房间数 1–12、次数 1–5 | 见下文。 |
| ⑥ 结束 | **关闭游戏**、**关闭脚本（CSP）** | 收尾动作，可单独选、同时选或都不选；先关游戏再关脚本。 |

### 结果核对与状态显示

- 运行状态表每行 = 步骤 / 状态 / 预期 / 实际（说明）；颜色：**绿=完成，灰=跳过，黄=注意，红=与预期不符/失败**。
- 底部状态栏显示当前步骤与进度（如「正在执行：希尔伯特旅馆（5/8）」）。
- 核对内容：
  - 刷取体力：战斗与领奖次数应等于轮数；结算页「消耗：N」应等于轮数×每轮消耗（原始精力读数仅作参考，自然恢复不会造成误报）。
  - 红藤/咖啡：`done`、领奖次数达到预算并回到世界。
  - 送礼：角色今日可接受次数必须减少。
  - 地产：领取后「当前可领取」应消失；无收益记为跳过。
  - 城中漫游：领取任务次数、活跃档位礼包、活跃度前后值与剩余可领取项。
  - 希尔伯特旅馆：开始与结束后读取 F2 旅馆页「每周积分 X/3000」，结算后应增加或已达 3000 上限。
  - 采集路线：逐条比较预期拾取与实际拾取个数，短缺标红。
- 每次运行写出 `logs/daily_YYYYmmdd_HHMMSS.md` 与 `.json` 报告。

---

## 希尔伯特旅馆（2026-12-23 实机研究）

- **入口**：F2 → 待办事项 → 「希尔伯特旅馆」页签（显示 每周积分 X/3000）→ 点旅馆卡片 → 门口 `F` → 大厅。
- **大厅**：左侧显示 会员特权、每周报酬 X/3000、Lv 与积分兑换；右侧选择层级（摩登时代 / 窃语与秘辛 / 辉煌岁月）。
- **层级页**：选难度 I–IV。阵容不足 4 人时先「推荐搭档」→ 选 4 人预设的「应用」→「应用成功」，再「登记入住」。有进行中的进度时按钮为「续订客房」，自动化会继续进度而不会终止。
- **房间**：`F` 开启战斗（主控角色在场；其余 3 名协战角色通过简化战斗的奇袭技辅助）→ 自动战斗 → 催化剂 / 礼宾卡选择（点中间卡片 →「确认」）→「选择一扇门进入下一房间」。门上方有标签（实机见到「战斗」「随机事件」同时出现）；**暂停菜单的「脱离卡死」会把角色重置到面向门的位置**，再按标签方向直走/横移进门。实机已从第 1 层走到第 3 层（第 2 层失败后「重新挑战」成功）。
- **结束**：达到本次计划房间数（默认 1）后 `ESC` →「退出战斗」→ 确认 → 结算页 → 退出 → 点右上角返回两次 → 大世界；随后重新打开 F2 旅馆页核对每周积分。
- **积分**：结算按当前进度给每周积分（实机清 1/12 间：每周报酬 +40、会员特权 +5、积分兑换 +10；清 2/12 间：周积分 120→170、+50），每周上限 3000。
- **限制**：自动跨房间/选门仍是尽力而为，没有接入「脱离卡死 + 门标签」策略；长时间不操作会战斗失败（实测超过 1 分钟，可「重新挑战」）。每日任务「通关 1 次希尔伯特旅馆」需要完整通关；本机只实机验证到第 3 层，未验证 5 层 Boss / 住宿激励 / 12 层通关。**完整机制、奖励表、19 人启示对应、队伍/催化剂/礼宾卡构筑与刷取策略见 [docs/RESEARCH_HOTEL.md](docs/RESEARCH_HOTEL.md)。** 不点击住宿激励兑换/购买/充值。

---

## 独立任务：采集与单项

### 采集路线

内置「**金枝槲寄生 · 桥前区**」：跨城区用思维图钉快速移动 → 地图对齐 → 依次走到 3 个花坛节点按 F 拾取。
- 2026-12-22 已验证跨区传送与走位；2026-12-23 复测 3/3 路径点到达，但节点未刷新（0/3 拾取），页面会按预期 3 / 实际 0 标红。
- 其他 3 种采集物（小罐螺 / 可回收白砂 / 短效电激核心）大量节点位于屋顶、屋顶花园、平台或檐口，现有地面 2D 路线器无法稳定到达；**没有把未拾取成功的路线写入预设**。详见 [docs/GATHER_ROUTES_STATUS.md](docs/GATHER_ROUTES_STATUS.md) 与 [docs/RESEARCH_GATHER.md](docs/RESEARCH_GATHER.md)（点位分布、地面路线邻接候选、飞马/钩索/故障电网等策略研究）。

### 单项执行

刷取体力一次、红藤秘弈一局、咖啡工坊一局、送礼一次、领取地产收益、城中漫游领取（F2）、希尔伯特旅馆一次。参数与每日任务页共用，结果显示在每日任务页的运行状态表。

### 其他工具

回世界、回主菜单、截图、OCR 识别、录制路线、回放路线（F9 结束录制）、地图传送（输入思维图钉地点名）。

---

## v0.2 开发中验证状态（2026-12-23）

| 项目 | 状态 |
|---|---|
| 六页界面 / 每日流程勾选 / 分派 / 持久化 | 离线 Qt 测试通过（真实控件点击/勾选，不操作游戏） |
| 结果核对 / 红字标出不符 / 跳过 / 状态栏进度 | 离线测试通过（`test_runner_offline.py`、`test_gui_actions_offline.py`） |
| 希尔伯特旅馆（1 间 + 结算 + 积分核对） | **实机通过**：2026-12-23 04:29–04:32，每周积分 80→120（+40），结算奖励 每周+40/兑换+10，用时 216 秒，回大世界后 F2 复核成功；推荐阵容 4 人 + 登记入住自动完成 |
| 希尔伯特旅馆（多房间 / 门标签 / 失败重试） | **晚间实机**：第 1 层「战斗」门 → 第 2 层（首次因长时间不操作失败，点「重新挑战」后走位按 F 战斗通过）→ 门同时出现「战斗」「随机事件」，右移进入事件房（3/12）。结算 2/12，周积分 120→170（+50）。完整刷取策略见 [docs/RESEARCH_HOTEL.md](docs/RESEARCH_HOTEL.md) |
| 希尔伯特旅馆（5 层 Boss / 住宿激励 / 12 层通关） | 跨房间自动找门仍为尽力而为，未实机验证 5 层与 12 层；默认每次 1 间 |
| 地产收益 | **实机通过**（领取成功，徽标消失/出现倒计时） |
| F2 城中漫游领取 | **实机通过**：领取 1 个已完成任务奖励 + 20 档活跃礼包，活跃度 0→50 |
| 送礼（每日重置后复测） | **实机通过**：永生花束 +200，角色可接受次数 3→2 |
| 刷取体力（日常筹备·实战锻炼·一阶 ×1） | **实机通过**：战斗 10/10、领奖成功、结算页消耗 30；本轮战后原地领奖未打开面板，自动回退菜单重进领奖并成功 |
| 刷取体力（日常筹备·动机分析·一阶 ×1） | **实机通过**：手动解锁快速移动后，战斗 10/10、领奖 1/1，结算页确认消耗 30 精力 |
| 历练副本选择（4 类 24 个普通副本） | **逐个实机核对**：24 个中 20 个已解锁快速移动；当前账号未解锁的是资金筹集、腐化实验、狼王的狩猎、滚石的炮火。行装整顿为 8 张可左右拖动的横向卡片；已修复多行卡片误点上一行、行内按钮被裁切需滚动的问题 |
| 采集路线（金枝槲寄生·桥前区） | 3/3 路径点到达；节点未刷新，0/3 拾取（结果标红，符合预期） |
| 红藤秘弈 / 咖啡工坊（自动日常子项） | 既有实验流程接入每日流程；2026-12-19 历史实机咖啡完成 67 单/20000 奖励并核对扣除 20 空闲行程；红藤旧版跑通进桌、出牌与领奖（多次失败局，见日志）。**规则、奖励、社区打法、角色/商店策略与 CSP 缺口见 [docs/RESEARCH_VINE.md](docs/RESEARCH_VINE.md) 与 [docs/RESEARCH_COFFEE.md](docs/RESEARCH_COFFEE.md)**；v0.2 未重新完整实跑 |
| 抽卡记录 / 日志 / 设置 / 独立任务 | 离线测试通过；抽卡读取、路径设置等沿用既有流程 |
| 英文游戏客户端 OCR | 既有词表 + 离线测试通过；未逐屏实机校准 |
| 关闭游戏 / 关闭脚本 | 关闭脚本通过请求→收尾关闭；关闭游戏向窗口发送 WM_CLOSE，本轮未实测关闭整个游戏进程 |

> 自动化无法保证游戏更新后界面永远不变。游戏更新后若某步骤提示找不到按钮或画面不认识，请在日志中记下截图和文字。

---

## 常见问题

**点「开始每日任务」没有反应 / 提示没有启用任何步骤？**  
到「每日任务」页勾选至少要执行的项目；没有勾选时不会执行任何操作。

**提示「需要管理员权限」？**  
游戏以管理员运行，CSP 必须同样以管理员运行才能模拟鼠标键盘。双击 exe 或 `gui.bat` 时在 UAC 弹窗点「是」。

**提示「游戏窗口不在前台」或「窗口被遮挡」？**  
把游戏切到前台，或把助手窗口移开；建议在「设置」开启「执行任务时自动最小化窗口」。运行任务时不要同时操作其他程序。

**希尔伯特旅馆很慢或没增加积分？**  
默认每次只清 1 间房再结算，约 3–4 分钟；每周积分上限 3000。若结算后积分不增加，状态表会标红并显示前后值。需要完整通关请把「每次房间数」调高，但跨房间自动找门仍在验证。

**采集路线到了节点却没拾取？**  
采集物刷新周期尚未确认（不是每日 04:00）；节点未刷新时路线会走到点但拾取 0，页面按预期/实际标红。请先在游戏里确认节点是否还在。

**抽卡页是空的？**  
新用户本来没有抽卡记录。点「刷新记录（游戏内读取）」或导入之前导出的 JSON；存档只在本机。

**怎么彻底重置助手配置？**  
关闭 CSP，删除运行目录下的 `_internal/config.json`（源码运行时为项目根目录 `config.json`），重新启动即可。

**如何停止正在运行的任务？**  
按 `F8`，或在「概览」点「停止当前任务」。CSP 会在下一个检查点安全停止；某些正在进行的鼠标动作需要等当前步骤结束。

---

## 数据、隐私与声明

- 所有日志、截图、配置、抽卡记录都在你本机的 CSP 文件夹内；CSP 不会把账号资料、UID、抽卡记录或截图上传到网络。
- 默认截图会遮住左下角的 UID 和延迟信息（可在「设置」关闭遮挡）。日志与报告仍可能包含游戏角色名或界面文本，分享前请自行检查。
- 地图点位默认来自玩家整理的 korv.top 地图；如需导入 Gucia Library，仅从你本机的解压目录读取，**不随 CSP 分发**其数据或美术素材。
- 游戏画面、角色、卡面、地图与 UI 素材版权归 Elementa / 乐元素及相关权利人所有；本工具中的相关素材仅用于本地自动化和界面展示，如有侵权请联系移除。
- 第三方组件与数据来源见 [docs/CREDITS.md](docs/CREDITS.md)；同类项目对比见 [docs/COMPARISON.md](docs/COMPARISON.md)。

CSP 按「现状」提供，不附带任何明示或暗示的担保；使用本工具造成的账号处罚、数据丢失或其他损失由使用者自行承担。

---

## English Quick Start

**Convenient Silver Palace (CSP)** is a third-party fan-made assistant for the PC version of *Silver Palace*. It automates selected daily chores and gathering routes using screen recognition and simulated input. **It is not affiliated with the game's developers/publishers and is not endorsed by them.** The in-game Fair Operation Notice prohibits third-party helper tools, auto-play, and simulated input; using CSP may lead to account restrictions or a ban. **Use at your own risk, and do not use it on an account you value.** The game uses ACE anti-cheat and runs as administrator; CSP does not bypass anti-cheat or modify game files.

1. Extract the whole `ConvenientSilverPalace` folder from **`CSP-v0.2-beta-win64.zip`** (local build; the GitHub release page may still host v0.1).
2. Start and log into the game first, then run `ConvenientSilverPalace.exe` and accept the UAC prompt.
3. The UI is **Chinese by default**. To switch to English: **Settings → Interface language → English**, then restart CSP.
4. Six pages: **Overview · Daily Tasks · Gacha Records · Independent Tasks · Logs · Settings**.
5. **Daily Tasks** runs only the stages you tick, in fixed order: Launch → Auto dailies (Spend stamina / Scarlet Gambit / Coffee House) → Gift → Rewards (Property + City Roaming via F2) → Hilbert Hotel → Finish (Close game / Close script, each optional).
6. Every executed step shows **Expected vs Actual** and ends as Done (green) / Skipped (grey) / Warning (amber) / Mismatch or Failed (red). A status bar shows the current step and progress; reports are written to `logs/daily_*.md`.
7. **Hilbert Hotel** (2026-12-23 live-tested for 1 room + settlement): F2 → To-do → Hilbert Hotel → card → lobby → tier/difficulty → check in (lineup auto-filled via Recommended Lineup if needed) → auto fight → catalyst/courtesy card picks. After the planned rooms, ESC → Quit Battle → confirm → settlement → exit to world; weekly points read before/after via the F2 hotel tab (live: 80 → 120, +40, cap 3000). Multi-room door navigation is best-effort and still being verified.
8. CSP never buys, tops up, salvages, exchanges, or sells in-game items. Do not operate mouse/keyboard while a task is running.

*Last updated: 2026-12-23 · v0.2 Beta (dev).*
