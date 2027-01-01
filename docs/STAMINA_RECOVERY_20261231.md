# 恢复体力道具（稳定剂）接入与真机核对（2026-12-31 晚）

> **v1.5.1 修复（2027-01-01，分支 `fix/stamina-recovery-fill-20270101`）：** v1.5.0 原实现的“名义 +60 不越 240、溢出风险拒绝、restored 固定 60”已被新的“补齐显式固定目标优先、按有效到账授信”口径取代。新口径、完整矩阵、A/B/C 与账务见 §3、§4、§6、§7；文首与 §1/§5 的 2026-12-31 真机记录是低精力历史实测（26→86/87，单枚 +60），**不是高精力 >180 的 A/B/C 验证**。当前高精力实机结果仍待验证。

> 结论先说：**已实现、默认关闭、离线全过；真机实际消耗恰好 1 个稳定剂（库存 19→18），实收 +60 精力并看到游戏「已获得 60」提示；随后用自然恢复的精力完成 1 轮 x60 自动历练领奖，结算 OCR 折算 60、自动账目 `ok`。** 真机消耗时的运行进程是弹窗处理补丁前的版本：它没有自动关掉「已获得」奖励卡，所以那次任务如实报 `fail/unverified`；最终补丁的奖励卡关闭分支只过了离线回放，**没有为复测再消耗第二个道具**。恢复额度并入扣费口径的 `recovery_credit` 路径由离线/模拟/实景 OCR 数据覆盖，真机成功领奖那一笔因为没有缺口、未产生道具抵扣。

## 1. 实机物品与页面事实（只读观察）

- M 地图右上角精力栏读数形如 `19/240+`/`24/240+`；点右侧圆形加号打开「精力补充」。
- 第一层弹窗：「精力补充 / 选择精力补充方式」。紫色药剂图标卡片当前数量 19（后为 18），金色圆形货币卡片 1886。选中稳定剂时原文：**「消耗1稳定剂补充60精力」**，底部「取消 / 确认」。
- 背包按 **B** 打开；顶部图标用 **E/Q** 循环类别。实测顺序：动机（默认）→ 养成材料 → 消耗品 → 其他材料 → 委托 → **贵重物**。`贵重物` 第三行第 6 格是紫色瓶身带链的药剂；点选后右侧标题 **「稳定剂」**、类别「消耗品」、数量 `x19`，描述原文 **「使用后可恢复60点精力。」**，右下角是「使用」。背包在此功能中只用于**只读核对名称/说明/库存**，生产代码从不点「使用」。
- 用户所说「第六个界面」与实机 OCR 的 `贵重物` 对应；准确物品名是 **稳定剂**，不是泛称体力药/稳定剂以外的货币。第二张金色货币卡不是本任务要消耗的道具。
- 真实使用是**两段式**：第一次点右下「确认」后，弹出最终框，OCR 为「精力补充 / 1/19 / 60 / 稳定剂 / 精力 / 兑换次数：1 / 19 / 取消 / 确认」；再点第二个「确认」才真正扣库存并弹出「已获得 | 60 | 点击空白区域关闭」。只点一次、把淡出帧误当关闭后发取消，均不会消耗。

真机脱敏截图/OCR（均不含原始 UID）在证据目录：
- `runtime_preflight/driver/inventory_194144.png/.json`、`runtime_preflight/driver/recovery_dialog_ready.png/.json`：只打开弹窗后取消，未确认。
- `attempt3_one_stabilizer_consumed/manual_pre/`：消耗前稳定剂 x19、地图 26/240、弹窗说明。
- `attempt3_one_stabilizer_consumed/driver/recovery_final_confirm.png/.json`：最终确认框；`confirm_observe_00…10.png/.json`：淡出、最终确认、奖励「已获得 60」全过程。
- `attempt3_one_stabilizer_consumed/manual_post/`：消耗后稳定剂 x18、地图 87/240（自然恢复随时间上涨）。

## 2. 范围审计：哪些自动任务真的扣精力

| 入口/任务 | 真正消耗的资源（代码与历史实机证据） | 是否纳入自动稳定剂 |
|---|---|---|
| 每日任务 `auto.stamina`（历练多副本：每日计划；独立任务页 `auto.stamina` 共用执行器） | 选择并领奖才扣**精力/体力**；x30 档扣30、x60 双倍档实际扣60（结算可能印底价30+「双倍」标记）。进入战斗不扣。| **纳入**；本功能核心、已真实领奖验证 |
| 旧 CLI `training` 固定历练、`roaming spend` / `daily` 的旧 `roaming_auto`、`fast100` 的 Ult/Stamina/Battle 训练轮 | 旧 roaming 每轮直接调 `run_training(...cost=30)`，确属精力消耗（一次快速100任务的多次调用共用同一额度对象） | **纳入**（仅在显式开启时把策略传入；不开启完全旧路径）。本轮未对旧 CLI 消费路径做额外真机消耗 |
| 红藤秘弈 `vine` / 独立红藤 | 结算消耗**空闲行程**（实测按结算道具数×5，如10/20/25）；不是精力，也不吃稳定剂 | **不纳入**，不变 |
| 咖啡工坊 `coffee` / 独立咖啡 | 结算领奖消耗**空闲行程**（界面 `/300`、x20 等）；不是精力 | **不纳入**，不变 |
| 希尔伯特旅馆 `hotel` | 自动流程走普通战斗/结算，账目是每周积分/会员特权/积分兑换；自动选门始终优先战斗，不进可选「住宿激励」兑换（高难度页会写「消耗精力」换奖励，但自动代码不进入、不兑换），也不购买/不使用激励宝箱 | **不纳入**；没有自动扣精力的路径，稳定剂不能替代住宿激励条件，不能假设适用 |
| 每日 `reward.roaming`（F2 城中漫游） | 只领已完成任务和活跃档礼包，不点前往；不耗精力 | **不纳入**，不变 |
| `reward.estate`、送礼、领邮件、登录/月卡、抽卡采集、地产/采集/传送辅助 | 不扣精力；送礼消耗礼物（不是精力）。没有把别的资源当精力 | **不纳入**，不变 |

结论：当前产品化自动流程中，真正会扣精力的只有「历练领奖」这一类，统一在 `Trainer` 入口接入同一策略/账目；其它任务不强行接入。若未来有新的耗精力自动动作，应像这次一样先证明其资源口径再加入控制器。

## 3. 配置与行为

`config.json → daily.stamina_recovery`（旧配置没有此键自动补默认，不覆盖任何既有字段）：

```json
{
  "stamina_recovery": {
    "enabled": false,
    "max_per_task": 1,
    "max_per_day": 1
  }
}
```

- **默认 `enabled=false`**：Runner 不向 Trainer 传策略，不打开背包/地图、不写账本；既有固定/自动/auto60预算、OCR/自然恢复账务、预期文案（未开启时不追加新文本）保持原样。
- `max_per_task`：一次顶层自动任务内最多**确认使用**几个（0–10；0=不自动用）。旧 roaming 多次训练轮共用同一个任务控制器，不能每轮重置额度。
- `max_per_day`：本机本地自然日内所有自动任务合计最多几个（0–10）。默认账本 `logs/stamina_recovery_ledger.json`，仅保存 `date` 与 `attempts`，不含账号/UID/截图。**在点击最终确认前原子预留名额**；确认后未证实的尝试也计入，不自动退还；账本损坏/不可写则 fail-closed 不点。证明确实没消耗的例外只能人工按证据清理（本次实验为独立证据目录账本，没有改产品默认状态）。
- 原生 Qt 每日页「刷体力」下新增复选框「精力不足时自动使用稳定剂」、两个下拉上限（0–10）。关闭/父项 gate 与既有页一致；保存到同一 `daily.stamina_recovery`；真实配置未被测试写改。英文目录补齐 `sc/i18n_catalog.py`。
- 可选 Web 每日页 `web/daily.html`/`daily.js` 同步显示该开关和两个数字输入；`gui/web_daily_plan.py` DTO 增加加性字段 `stamina_recovery`，旧负载缺字段=安全关闭，未知字段/错类型/越界仍拒绝。Web UI 自动化测试在本机缺 `PySide6.QtWebChannel`，只完成离线 DTO/桥接回归和 `node --check web/daily.js`，未宣称浏览器渲染已实机验。

### 策略（纯函数 `tasks/stamina_recovery.py`，v1.5.1 修复口径）

- **只帮固定次数目标补缺口**。`fixed` 的显式 `runs × cost` 是目标；`auto`/`auto60` 只是按当前精力推导，不构成用道具的理由，恢复所得余量也不会增加它们的轮次（固定行取恢复后分配，自动行逐行沿用恢复前预算）。`reserve` 在第 0 步由 `allocate` 扣除，恢复后仍不能花保留精力。
- **补齐目标优先（封顶后的有效值投影）**：这是用户选择的产品口径，不再固守“每枚都必须完整入账 +60”。预算候选时 `k` 只到剩余使用额度（`k=1..remaining`），把每枚名义 `+60` 投影到实际可计有效值 `min(240, raw + k*60)`，用该有效值调用 `allocate`，取最小 `k` 使某个启用的 `fixed` 行 `planned` 相比基线 `base` 增加/完成。不再用 `fits=(240-raw)//60` 把最后一枚挡掉：例如起始 182 名义到 242，但封顶有效值 240，固定 4×60 的 `planned` 由 0 变 4，因此需要 1 枚；游戏实际是溢出到 242、封顶到 240 还是拒绝，由真实的到账证据决定（见 §4）。
- **代表性矩阵（固定 4 轮×60=240、reserve 0，结果来自离线纯函数实跑）**：

| raw 起始精力 | 剩余额度 mx | 返回 units | reason | 说明 |
|---:|---:|---:|---|---|
| 2 | 4 | 4 | `""` | 2→62→122→182→名义242/有效240，最后一枚补齐目标 |
| 2 | 3 | 0 | `budget_insufficient` | 投影只能到 182，不烧半途无效道具 |
| 181 | 1 | 1 | `""` | 投影封顶 240，固定 4 轮完成 |
| 182 | 1 | 1 | `""` | 同上 |
| 239 | 1 | 1 | `""` | 目标优先：预估有效只增 1 也补齐；真实到账见 §4 |
| 180 | 1 | 1 | `""` | 180→240 |
| 59 | 3 | 0 | `budget_insufficient` | 投影最高 239<240 |
| 59 | 4 | 4 | `""` | 59→名义299/有效240 |
| 0 | 4 | 4 | `""` | 0→名义240/有效240 |
| 60 | 3 | 3 | `""` | 60→120→180→240 |
| 120 | 2 | 2 | `""` | 120→180→240 |
| 120 | 1 | 0 | `budget_insufficient` | 只到 180，不够固定整条 |
| 240 | 1 | 0 | `no_gap` | 已完整 |
| 242 | 1 | 0 | `no_gap` | 读数 242 的有效值仍是 240，固定 4 轮已完整 |
| 179 | 1 | 0 | `budget_insufficient` | 179+60=239 仍不足 240；mx2→units2 |
| 100 | 1 | 0 | `budget_insufficient` | 100+60=160<240；mx3→units3 |

  固定 2 轮×60=120：raw0/mx1→units0/`budget_insufficient`（单独一枚只到 60，不能完成整条，不烧半途无效道具）；mx2→units2。目标总成本超过可用容量（如固定 5×60=300>240，或 reserve 把 240 的有效值压到不足目标）时，即使把有效值投影到容量上限也无进展，返回 `capacity_insufficient`；原始读数已在上限但固定目标仍不可达同样归此类。多固定条目仍按 `allocate` 的原顺序/优先级语义比较所有启用固定行；auto/auto60 永远不构成理由且合并分配时沿用恢复前预算。
- **原因区分（全套状态/文案一致）**：`stamina_unknown` 读不到；`no_fixed_target` 无启用固定目标；`no_gap` 固定目标已完整；`budget_insufficient` 剩余使用额度内凑不出任何固定目标进展（或缺额度）；`capacity_insufficient` 即使达到精力容量上限、扣完 reserve 后仍不足（含已封顶仍不足）。旧 `overflow_risk` 不再由策略/控制器产出，已从核心、状态表、GUI/i18n/Web 文案移除，避免把“目标优先的封顶边界”伪装成额度不足或不可能的溢出拒绝。
- **不额外加“浪费阈值”**：raw239/181/182 的最后一枚有效增可能只有 1/59/58，仍按用户选定的目标优先执行，但控制器/报告必须透明展示实增、名义 +60、有效入账和封顶少入账，不得把差额或伴随的自然恢复虚记为道具 +60。若未来想对极小增益设阈值，是新的产品取舍，需另行确认，本修复不擅自回退。
- **实机读取与 fail-closed**：读不到起始精力、无驱动、库存读不到/不足、类别或物品身份/描述不符、地图/加号/弹窗/文字/按钮未确认，均不点确认；控制器返回明确原因并停止消耗路径。确认前每轮都重新从地图读最新精力（以及使用 `confirm_use` 后回读的库存），每次都用新鲜读数和剩余额度重新计算所需枚数；若此时目标已完成/无缺口，只取消、不确认。两段确认/奖励卡只读关闭分支保持 v1.5.0 实现，未用真实稳定剂复测新策略；`read_inventory` 的库存格位在后续只读诊断中确认已过期并补修，见 §3.1。


### 3.1 库存定位只读诊断与补修（2027-01-01 18:42–18:58，v1.5.1 修复）

- **现象复现与初始屏幕差异：** 第一轮 18:19 探针前后 `read_inventory` 都是 `item_identity_unverified`。18:42/18:45 的首次诊断只读抓帧发现游戏停在带「哨区 / 探索度65.77% / 中心环塔 / 14/240+」的非标准 HUD（OCR 无 `召唤马匹/功能轮盘/缓行Shift` 等世界按键提示），故探针拒绝输入；18:47 一次 B 后 9.35 秒内 6 个脱敏快照的 OCR 不变、帧差仅水印/环境动画（变化像素<1%），确认 B 在该画面无效果，未再发键。18:48 用既有只读 `cancel_dialog`（只在检测到地图/弹窗时按 M/ESC/取消，绝不确认/使用）恢复标准世界。`Live(frame)` 的一次前台切换失败发生在 B 后仅读阶段；改用 `focus=False` 只读抓帧完成后续，不再抢前台。
- **逐步证据（`inventory_readonly_diag_20270101\run_20270101_184940` 与 `run_20270101_185150`，驱动快照脱敏）：**
  1. 标准世界 B 打开背包；第一次及后续时间点抓到的类别都是 **动机**（右侧默认选中「午间梦之谜」，OCR `背包/动机/动机数量323/2000`）。不是继承贵重物，也不是类别解析失败。
  2. 每次 E 后类别 OCR 实测：动机 → 养成材料 → 消耗品 → 其他材料 → 委托 → **贵重物**，共 5 次（`INVENTORY_MAX_NEXT=10` 足够）；每次 OCR 均见对应类别标题与右侧详情。等待/类别循环不是失败原因。
  3. 在贵重物点击旧固定格位 **`(668,421)`**：从点击后约 3.5s 到 17.75s 共 6 个时刻 OCR 稳定为标题 **「历练的秘藏箱」**、类型「礼包」、数量 **`x8`**、描述「使用后可以从英雄的历练x1…选择一个」、右下「使用」；`parse_inventory_state` 得 `is_inventory=true, category=贵重物, title_ok=false, desc_ok=false, stock=8`。降阈值 OCR（min_score 0.2）也是同一物品。因此旧代码在 `title_ok/desc_ok` 判定为 `item_identity_unverified` 是**正确的保守拒绝**：它确实没选中稳定剂；不是 OCR 漏读标题/描述，也不是库存数字读不到。
  4. 对照 2026-12-31 成功截图的 `(668,421)` 稳定剂图标模板在当前 `贵重物` 帧做离线模板匹配：旧实机截图的第 1–3 行图标在当前帧整体右移一列（约 115px），最佳匹配中心为 **`(783,421)`**，相关度约 0.98（当前 `(668,421)` 已变成礼包）。说明背包目录因新增条目整体位移，不是账号/存档被改，也不是纯临时环境；硬编码旧格位与新布局直接冲突。
  5. 只读点击候选 **`(783,421)`**（`run_20270101_185150`）：右侧 OCR `稳定剂`（score 1.000）、消耗品、`x19`、`使用后可恢复60点精力。`parse_inventory_state = {is_inventory:true, category:贵重物, title_ok:true, desc_ok:true, stock:19}`，点击后各时刻稳定；B 关闭后 `world_markers=true`。全程未点右下「使用」或任何确认。
- **修复实现：** `STOCK_CELL_XY=(783,421)` 为当前已核实主格，`LEGACY_STOCK_CELL_XY=(668,421)` 保留为旧布局次选，`STOCK_CELL_CANDIDATES` 只枚举当前已观察到的第三行8个物品格中心 `(783,421),(668,421),(898,421),(553,421),(438,421),(323,421),(208,421),(93,421)`（对应当前贵重物网格3行：前两行各9格、第三行8格；不含属于前两行的 `(1013,421)`、行外/空白格或右侧“使用”按钮）。驱动实例新增 `_verified_stock_cell` 缓存：只记录本实例真正通过精确标题+描述核对的格位，返回加性 `cell_cache_used`；下一次读取优先点该格但仍重新OCR核对后才接受，若缓存格已变旧则立刻清除并回退整行枚举，绝不只凭坐标授信。`read_inventory` 对每个候选仅左键选中并等待/轮询；每次都重新要求 `title_ok=true`（精确「稳定剂」）且 `desc_ok=true`（精确包含「使用后可恢复60点精力」）。身份一旦成立立即停在该格，不因库存暂时读不到而转点别的物品；库存随后仍读不到则 `item_stock_unreadable`。全部候选身份均不成立返回 `item_identity_unverified`，绝不把礼包、近似标题或错描述当稳定剂；整个流程仍只点候选格，从不点「使用/确认」，finally 仍 B 关闭。`parse_inventory_state` 的标题/描述/库存核对没有放宽。返回新增 `matched_cell` 与 `cell_attempts`（只含坐标与布尔）便于审计。
- **只读实机复测补丁：** 在 18:56 首次调用因 OCR 较慢期间前台被切换、`Game.ensure_foreground` 在 B 发送前抛错（`inventory_error:RuntimeError`，零游戏动作、无输入，可安全重试）；随后 18:56:58–18:57:33 单次 `read_inventory` 实跑返回 **`ok=true, stock=19, matched_cell=[783,421], cell_attempts=[{783,421 identity_ok=true stock_known=true}]`**，底层实际成功动作只有 `B → E×5 → click(783,421) → B`，共 8 个；证据脱敏快照 `driver/inventory_185729.png/.json` 重新解析仍是稳定剂/19。随后无输入只读抓帧 `world=true, inventory=false`。只读探针未调用 `confirm_use/open_dialog`、未点使用/确认、未写真实配置或账本；高精力 A/B/C 与最终确认到账仍未实机验证，本次只证明库存前置门已能恢复读成。
- **隐私加固：** 诊断中发现 OCR 会把左下账号标识误读成 `JID:<数字>`/`U1D` 或裸长数字，原 `_snapshot` 仅过滤含 `UID` 的 token。现 `_sensitive_evidence_text` 同时过滤 UID/JID/U1D/ULD 变体与 ≥6 位连续数字，PNG 继续 `mask_uid`；不影响游戏 HUD token（`x19`/`2071`/`240`/百分比/毫秒）。本轮证据 JSON 已全部复核无账号标识；旧的 2026-12-31 证据目录未改。


### 3.2 2027-01-01 受控真实单枚尝试与到账 UI 修正（19:06–19:09）

- **授权范围：** 人类用户经 lead 直接指示按固定 M 地图路线“用的做法试试”，明确授权做一次受控真实验证：**只实际尝试使用1枚稳定剂**，隔离证据/隔离账本，不接着跑多枚/领奖/刷材料；若确认前拒绝或到账不明立即停止，绝不重试/手工补点。此前所有只读探针没有消耗；本节是唯一一次受控真实消耗。
- **隔离执行：** 脚本/证据根 `F:\bsp\_research\csp-stamina-recovery-fill-20270101-evidence\controlled_one_use_20270101\`；run=`run_20270101_190622`。临时计划仅存在内存（固定一阶实战 x60×1），控制器配置 enabled max_per_task=1/max_per_day=1，`ledger_path_override=run\isolated_ledger.json`。真实默认账本与真实 config 未写；没有训练/领奖/刷材料。受控驱动运行的是本轮修复前已提交的分支代码（c37/757 定位修复在，但到账 UI 容错尚未加）。
- **前后读数与唯一确认：**
  - 19:06:34 只读预检固定 M 弹窗：`open_dialog.ok=true, stamina=17`，首层 ready，证据 `preflight\recovery_dialog_ready.png/.json`，OCR 数量19（关闭取消，未确认）。
  - 取消回世界后控制器重新读新鲜地图精力 **18**、库存只读 **19**（证据 `driver\inventory_190710.*`）。19:07:20 唯一一次 `confirm_use(before_stock=19,before_stamina=18)`：19:07:22 首确认一次 → 19:07:25 最终确认框「兑换次数：1」一次 → 19:07:28 奖励「已获得60」并仅点空白300,300一次。`confirm_call_count=1`，未再调用/重试。
- **旧代码误报到账不明（如实保留）：** 旧 `confirm_use` 返回 `dispatched=true, confirm_clicks=2, before_stock=19, before_stamina=18, after_stamina=78, reward_obtained_seen=true, secondary_confirmation_seen=true, final_confirmation_clicked=true`，但 `accepted_hud=false, dialog_gone_observed=false, after_stock=null, world=false, reason=world_not_confirmed_after_use`。控制器按当时 fail-closed：`status=unverified, error=recovery_confirmation_unverified, attempted=1, confirmed_uses=0, restored_total=0`，隔离账本 `{version:1,date:2027-01-01,attempts:1}`。原始 run 的 report/ledger 不修改、不伪造成功。
- **为何是旧 UI 判定漏路径：** 实际逐次脱敏 OCR（`run_...\driver\confirm_observe_00..13.json`）：00 首确认后淡出仅 `18/240`；01 最终确认 `18/240 | 精力补充 | 1/19 | 60 | 稳定剂 | 精力 | 兑换次数：1 | 19 | 取消 | 确认`；02 过渡仅 `已获得`；03 完整奖励 `已获得 | 60 | 点击空白区域关闭`（驱动点一次空白）；04 起稳定回到**首层「选择精力补充方式」**：`78/240 | 2071 | 精力补充 | 选择精力补充方式 | 18 | 2071 | 消耗1稳定剂补充60精力 | 取消 | 确认`。旧代码只接受 `not ds.present` 且 HUD 增≥60，故一看到首层弹窗仍 present 就把 accepted_hud 一直置 false，未进入取消/回世界/背包核对，最终 `world_not_confirmed_after_use`。这不是没到账，是固件 UI 路径假设错误。
- **独立只读后验（`post_verify_20270101_190825`，仅 cancel/read_inventory/open_dialog+cancel，零 confirm/use）：**
  1. 当场第一层弹窗仍在且 ready：地图 HUD **78/240**，稳定剂数量 **18**（相对确认前19恰-1），证据 `post_immediately_after_attempt.png/.json`。
  2. 仅点取消并按 M 回世界后，用本分支已修库存定位只读背包：`ok=true, stock=18, matched_cell=[783,421], identity_ok=true, stock_known=true`，脱敏库存截图 `driver\inventory_190907.png/.json`（标题「稳定剂」/描述/ x18），没有点使用。
  3. 再只读打开固定 M 弹窗复核：地图精力 **78**、稳定剂数量 **18**，证据 `post_refill_display_after_inventory.png/.json`；仅取消回世界，`post_final_world.png/.json` 显示 `world_markers=true`。
  - **物理结论：恰好消耗1枚（19→18）、精力实增+60（18→78）、奖励页已见，无自然恢复混淆。** 起始精力18属普通低精力 +60，不是高精力封顶/溢出/拒绝的 A/B/C 证据。若按本次真实原始观测补算单事件（before_stock19/after_stock18、before_stamina18/after_stamina78、dispatched=true），`_make_event` 判 confirmed、observed_gain60、restored/有效信用60、cap_loss0、natural_gain0；但这是独立后验合成审计，不是旧 run 原始报告自动改成成功。
- **代码修正：** `parse_dialog_state` 加性返回 `offer_quantity`：仅当 phrase+title（首层选择精力补充方式）成立时，取固定卡位区域（640≤x≤760、380≤y≤450 的1–4位纯数字 token，优先最接近(700,410)）解析；实际 before=19、after=18，二层最终框与奖励页均None，货币2071位于x≈803不误取。`_refill_menu_decrement_verified(after,before)` 要求真 int、after≥0、after==before-1。`confirm_use` 新增 `before_offer_quantity/after_offer_quantity/accepted_via_refill_menu/accepted_raw_credit`：在 `second_clicked_at` 已发生、`reward_obtained_seen` 且 `reward_dismissed`、地图 HUD 新读数经 `_recovery_credit_from_raw(before_stamina, st_now)["accepted"]` 判为有效到账（普通/溢出实增60或含自然+1的61；**封顶B after=240且before<240实增1..59也接受**，不再用硬编码 `st_now>=before_stamina+60`，否则封顶会误超时；不变/旧值/不足/超额/读不到均拒绝）、首层弹窗 `present/phrase/title/ready`且有确认/取消按钮、数量恰为before-1 同时成立并连续2次观测后，才置 `accepted_hud=true`；随后仍只调用 `cancel_dialog()`（取消首层→M关地图，绝不确认）回世界，再 `read_inventory()` 必须出现库存恰好 before-1，之后才由 `_make_event` 授信。裸地图 HUD 路径保留但同样只在最终确认+奖励已见并关闭+raw accepted后成立。未满足任一条件（数量读不到/没减/多减、HUD不增、奖励未见、未最终确认）仍不置 accepted、不取消不重试、unverified/failed、信用0。库存核对继续同时使用固定 M 弹窗首层数量、地图 HUD/奖励证据与已修候选格背包兜底，身份与数量核对不放宽。
- **回归：** 新增 `tools/test_stamina_recovery_refill_menu_20270101_offline.py`，**5组全PASS**：首层数量解析（实际box token）及错量/缺失/类型拒绝；按本次真实 OCR 方向（before首层19→淡出→最终框→局部/完整奖励→点击空白→首层18/78连续→取消/M→世界→背包x18）的 fake Live 回放，断言首确认1、最终确认1、空白1、取消1、候选格选中1、绝不点使用，驱动返回 accepted_hud=true/accepted_via_refill_menu=true/dialog_gone_observed=false/world=true/after_stock18/after_stamina78/reason空；`_make_event` confirmed restored60、verified credit60、report_text“稳定剂19→18 / 精力18→78 / 实增+60 / 有效入账+60”；纯规则组：封顶B before181/182/183/200/239→240（实增59/58/57/40/1<60）被驱动gate接受并按真实gap记信用，裸地图与首层均可，普通+60/自然+1（179→240记道具60）、溢出A242 accept，旧值/不足/C/类型/数量错误拒绝；超时组用可控时钟回放 no-reward（虽然HUD78/卡18）和 stale-old-value（奖励已见已关+卡18但HUD仍18），confirm_use均超时返回world_not_confirmed_after_use、只两次确认（一次首层一次最终）、无reward时空白0、旧值空白1、无取消/无M/B/无重试/无使用点击、after_stockNone、事件未确认信用0。驱动级负例组：数量没减（HUD78但卡仍19）、未封顶到账不足（HUD60/240 before18，实增42）、差一点到240（HUD239/240 before182，实增57但after≠240）均由`confirm_use`整流程超时unverified，只首确认1次+最终确认1次、reward空白各一次、不取消/M/B、不重试/不点使用、after_stockNone、信用0；另UI到账已接受后`read_inventory`返回错库存x19（未扣）或x17（扣2）时，driver仅各确认一次且回世界，但`_make_event`按stock_delta_+0/+2拒绝confirmed=false/restored0、verified credit0，控制器按fail-closed unverified不重试（不把错库存当成功）。未对真实游戏再次确认来测试新代码。

## 4. 账务：恢复是收入，按可验证的有效到账授信（v1.5.1 修复口径）

`tasks/stamina_cost.reconcile_stamina_cost(..., recovery_credit=0)` 参数与“恢复是期内收入”口径不变；变化的是 `recovery_credit` 只能来自经独立重算的有效信用，而不再是每枚固定名义 60。

### 4.1 每事件字段与单枚可证明效果

- `observed_gain = after_stamina - before_stamina`：地图原始实测变化（可能含同时自然恢复的 1 点，或封顶导致少于名义 60）。
- `nominal = 60`：每枚稳定剂的名义恢复，仅作对照。
- `restored` / 有效信用：**可计入账务的实际贡献**，不是固定名义。`restored_total` 是已确认事件的 `restored` 之和；`cap_loss = nominal - restored`（封顶少入账）；`natural_gain` 仅记录观测增益 61 里多出的自然 +1，永不入道具信用。`restored=0` 表示未确认/不授信。
- 确认前提（`_make_event`）：`dispatched is True`（确已发出确认）、库存 `before_stock-after_stock == 1`（恰扣 1）、原始四个库存/精力字段都是真 int（bool/浮点/字符串/None 都不行），且如下原始增益可证明：

| 观测类别 | 原始 before→after 示例 | observed_gain | 名义 nominal | 有效入账 restored | 封顶少入账 cap_loss | natural_gain |
|---|---|---:|---:|---:|---:|---:|
| 普通未封顶 | 19→79 / 26→86 | 60 | 60 | 60 | 0 | 0 |
| 普通 + 同时自然 1 | 26→87 / 100→161 | 61 | 60 | 60 | 0 | 1 |
| 正好补到上限 | 180→240 | 60 | 60 | 60 | 0 | 0 |
| 封顶 B | 181→240 | 59 | 60 | 59 | 1 | 0 |
| 封顶 B（用户实例） | **182→240** | **58** | 60 | **58** | **2** | 0 |
| 封顶 B | 239→240（目标优先最后一枚只增 1） | 1 | 60 | **1** | **59** | 0 |
| 封顶前 gap61 | 179→240 | 61 | 60 | 60 | 0 | 1（只算 +60 道具 + 自然 1） |
| 溢出 A（after>240） | 182→242 / 239→299 | 60 | 60 | 60 | 0 | 0 |
| 溢出 A + 自然 1 | 239→300 | 61 | 60 | 60 | 0 | 1 |
| C 拒绝 / 库存没减 | 182→182（或不扣库存） | 0 | 60 | 0（未确认） | — | — |
| 未封顶到账不足 | 19→78 / 182→239 | 59/57 | 60 | 0（未确认） | — | — |
| 异常过多/读不到/库存≠-1 | 178→240、区间 -1..59 以外的非 60/61、None、bool 等 | 记录或 None | 60 | 0（未确认） | — | — |

  判定规则：增益为 60 或 61 时按名义全额记道具信用 60（after 可 >240，也可 <240；61 多出的 1 只记自然）；否则若 `after_stamina == 240` 且 `before_stamina < 240` 且实增为 1..59，则按 `restored = 实增 gap = 240-before` 记封顶有效信用；其余全部拒绝。`before→after=179→240` 的 gap61 落在第一条（60 道具 +1 自然），不会记 61 道具信用。代码不会把封顶差额或自然 1 虚记为 +60。
- C/拒绝/到账不足/库存没减、减多、后测读不到/类型异常：`confirmed=False`、该事件 `restored=0`、最高 `status=unverified`（未点确认则 `failed`），只发过的一次最终确认不重试、不追加点击；Trainer 带 `error=recovery_confirmation_unverified` 在领奖前返回，Runner 不进入后续训练/领奖。确认前已原子预留的每日账额不退还。若同一次任务前几枚真实已确认、后一枚才异常，仅保留前几枚原始可重算的信用，异常那枚信用 0，整体仍 unverified 停止。整份报告中的已确认事件本身若不满足上述条件，独立验证整体归零。

### 4.2 独立验证 `verified_recovery_credit(report)`

只从原始 `before_stock/after_stock/before_stamina/after_stamina` 按上表重算，不信任存储的 `restored`：每个 `confirmed is True` 事件必须 `dispatched is True`、库存恰 -1、原始类型正确且增益可证明，事件 `restored`（以及存在的加性字段 `nominal` / `observed_gain` / `cap_loss` / `natural_gain`）必须与重算值完全一致；未确认事件 `restored` 必须为 0；汇总必须 `credit == restored_total` 且 `uses == confirmed_uses`，计数字段必须是真 int。任一形状不符、篡改（例如 182→240 却写 restored=60/cap_loss=0/observed_gain=60、虚增 restored_total、bool/字符串混入）整份返回 `{credit:0, uses:0, observed_gain:0, events:[]}`。正常/封顶/自然+1/溢出/混合/旧形状（无加性字段但原始值正确）均有离线回归。

### 4.3 Runner / stamina_cost 抵扣与 raw2 四次 B 到 240 的全链路

`扣费口径净减少 = 观测净减少（期初−期末） + 已证实的有效信用`；把该值交给原 OCR 合法档位权威、x60 双倍折算、delta 过小/过大、自然恢复 0–15、缺失/异常 OCR 规则，**没有放宽这些守卫**。

- 低/普通例：期初 19、道具 19→79（信用 60）、x60 领奖后期末 19 → 观测净减 0，调整 0+60=60，成立；完全没扣时观测净减 −60，调整后 0<60 失败；只扣 30 时调整后 30<60 失败；多扣仍被上界拒绝。自然 +1 不入信用，只由原自然恢复容差处理。
- **raw2 四次 B 到 240 离线全链路（真实 `Trainer.run` + 真实 `DailyRunner._run_stamina`，driver 模拟封顶 B）**：期初 2 → 四次确认 62、122、182、240，实增 60/60/60/58，有效信用 60+60+60+58=**238**（名义共 240，封顶少入账 2，全程无自然恢复）。封顶 B 实测/入账一致，确认 4 次后 `status=used` 停止，不续用、不加 auto 轮。随后 Trainer 正常完成并领奖 4 轮×x60=240，期末 0。Runner `before=2, after=0` → 观测净减 2；加已验证有效信用 238 → 扣费口径净减 240，等于 `planned_cost=240`、`claimed_costs=[60,60,60,60]`，判定 `ok` 且实际文案显示“道具确认补充 238 / 可核对净减少 240 / 实增 +58 / 有效入账 +58 / 封顶少入账 2 / 合计有效入账共 +238”。若错误地把四枚记成名义 240，调整后为 242 会被判不一致（离线负例验证）。C/首次异常的真实 Trainer 模拟同样在领奖前停止、信用 0、账本已尝试 1。

### 4.4 报告与结构化兼容

`report_text` 对已确认事件展示：`稳定剂 before→after（库存-1），确认成功：精力 before→after，实增 ±N（自然 +1 若有时单独标“不计道具信用”）；名义每枚 +60，有效入账 +credit，封顶少入账 loss`，并汇总“合计确认 N 枚：名义共 +…，有效入账共 +…，封顶少入账共 …”。封顶成功例：`精力 182→240，实增 +58；名义每枚 +60，有效入账 +58，封顶少入账 2`。未确认事件只展示实际观测变化（或“后测读不到（实测变化未知）”）并明确“未计入信用，不盲目重试”，不再硬编码“恢复 +60”；与原始值/stored restored 不一致的confirmed记录按未通过重算显示，摘要数字与原始事件不一致时不再以“已使用并确认”开头。结构化报告保留版本 1、原字段与脱敏（无 UID/token/账号；`evidence_*` 只存 basename），仅加性增加 `nominal` / `cap_loss` / `natural_gain`，`restored`/`restored_total` 语义改为有效信用；`verified_recovery_credit` 返回形状 `{credit, uses, observed_gain, events}` 不变，`credit`/`observed_gain` 随封顶实际值而不再恒为 60/use。Runner 实际文本的“道具确认补充 N”现在就是该有效信用。

## 5. 真机时间线（总计实际净消耗 1 个）

真实配置哈希前后均为 `BC8ADE…A68F`（完整哈希见证据/最终汇报），没有被任何 job 写改；真机作业均走 `tools/elev_run.py` + `tools/live_lock.py`，`SP_ACTOR=stamina`，锁最终 IDLE；未充值/购买/抽卡/直改正式存档/覆盖安装/推送。仅通过真实游戏战斗自然恢复与外发的一次性测试计划消耗精力。

1. **只读预检**：观察稳定剂x19、描述+60；调最终驱动只打开弹窗、截图OCR、取消回世界，库存仍19、地图约23/19:42。未点击确认。
2. **attempt1_no_consumption（19:43:01–19:47:43）**：临时计划固定实战一阶1轮x60、恢复开启1/1。Runner开跑前实际图/背包仍19、24。驱动第一下确认后把压暗OCR空缺帧误判为结束，发了取消；后来独立背包仍19，Runner如实 `fail/recovery_confirmation_unverified`，未领奖未扣精力。净道具消耗0。账本/报告/日志归档在该目录。
3. **attempt2_no_consumption（19:50–19:55）**：改成只观察不取消仍不够：日志显示第一下后实际出现第二层「兑换次数：1」确认框，旧轮询没有点它；超时未二次点，库存仍19，Runner再次 `fail/unverified`，自然恢复25→26，未领奖。净道具消耗0。归档同目录。
4. **attempt3_one_stabilizer_consumed（19:56:22–20:01:15）**：修正为两段确认（首确认→观察→最终确认仅一次）。开启前背包x19、地图26/240。19:59:12首确认；19:59:18最终确认仅一次；随后游戏显示「已获得 60 / 点击空白区域关闭」。此时加载的是尚未加入奖励卡关闭的代码，控制器等待地图HUD超时后如实 `unverified` 并未重试，Runner fail；但独立证据：
   - 弹药/奖励OCR `confirm_observe_03..10.json` 明示 **已获得 60**；
   - Runner清理后自己读到的地图精力为 **86**（开跑前26，恰+60）；
   - 20:01:15独立背包 **x19→x18 恰好-1**、地图 **87**（消耗后又经过一段时间自然+1）、弹窗第一项数量也从19变18、描述仍+60；
   - 证明确实消耗了1个；真实 +60 与用户口径一致，后测87是额外自然恢复。未再尝试使用。
5. **最终代码补丁**：确认到账后遇到「已获得/点击空白区域关闭」只点一次(300,300)空白关闭（沿用旅馆同类奖励卡做法），再继续只读地图HUD/背包；不做任何额外确认。此新分支用真实两次确认及奖励OCR形状的脚本回放离线测试通过，**没有在真机重新消耗第二个来复测它**。若到账/库存后测仍不成立则保持现场并 unverified，不取消不重试。
6. **领奖与扣费真实验证（恢复功能保持开、读原有已尝试1/1账本；均只用自然精力）**：
   - 第一次继续测试（`post_claim_attempt1_network_mismatch`）：开跑前库存18、精力87；自动战斗1轮finished，点x60领奖时真实出现「网络重新连接中」，Guard未乱点，约25s后消失并读回世界（挂着的界面文字有领取奖励）；Runner最终 `mismatch`：结算无消耗读数，精力87→88（仅自然+1），无法确认扣60，结算未计入成本。库存仍18。此笔不记成功扣费，证明原守卫没因开了恢复便放过无扣费。
   - 第二次继续测试（`post_claim_attempt2`，最终代码）：开跑前x18、88/240，恢复控制器 `ok/no_gap 未使用（固定目标无缺口）`；战斗完成1/1，实际领奖1/1；结算同帧OCR **历练成功/获得/4个「双倍」/消耗：30**，按既有x60规则折算实际60（已保存脱敏截图+JSON）；Runner终态 **ok**：`结算…折算30×2=60/轮，实际合计60（预期60）；实测精力88→29（净减少59），期间自然恢复约+1；恢复道具：未使用（固定目标无缺口）`。独立后测背包仍x18（无第二次道具消耗）、地图29/240。账本仍{date:2026-12-31, attempts:1}。实际扣费由结算证据+净值59+自然恢复1交叉证实。
   - 因而真机验证了「道具入账+60、库存-1、之后真实自动领奖扣60有账目」；**带道具信用抵扣的同一次领奖全链路没有在真机同一跑里走到 ok**，原因与边界如实如上。

主要证据根目录：`F:\bsp\_research\stamina-recovery-20261231-191130\`。其中 `attempt3.../real_verification.json` 是失败但真实的该次运行；`post_claim_attempt2/real_verification.json`、`settle_cost_suspect_20261231_201226_256.png/.json` 是最终真实成功领奖及脱敏结算证据。所有持久证据图片已遮UID、OCR JSON剔除UID token。

## 6. 测试与结果（更新到 2027-01-01 v1.5.1）

全部纯离线：假 driver / 假 Live / 临时目录，临时 config/ledger，不发真实输入、不触碰真实配置和账本。

- **新增 `tools/test_stamina_recovery_fill_20270101_offline.py`（已加入 `.gitignore` 白名单），实跑 12 组全 PASS、exit 0**：
  1. 纯策略封顶目标优先矩阵（固定4×60 的 raw2/mx4、raw2/mx3、181/182/239/180、59 mx3/mx4、0、60、120、240/242、raw179/100 等，固定2×60 raw0 mx1/mx2）；
  2. 原因区分（budget vs capacity vs unknown/no-target/no-gap）、reserve 保护到容量上限仍不足、多固定条目 `allocate` 语义、auto/auto60 不加次且合并预算冻结、控制器 `budget_insufficient`/`capacity_insufficient` 不读库存不点确认；
  3. A/B/自然+1 到账矩阵 17 个接受观测与 14 个拒绝观测；逐笔重算 credit/observed/nominal/cap_loss/natural 与报告文字；
  4. `_make_event` 形状/派遣/库存/类型 fail-closed；
  5. `verified_recovery_credit` 正常/封顶/自然/溢出/混合/旧形状接受，以及 40+ 伪造/自相矛盾报告（假 restored、假总额、bool/字符串/浮点、假加性字段、after_stock/after_stamina 篡改等）整体归零；
  6. `report_text` 封顶 58/自然 61/未证实/读不到/伪造摘要文案与脱敏；
  7. 控制器 raw2 B 四次确认：实读 2/62/122/182 → after 62/122/182/240，信用 60/60/60/58=238，库存 20→16，账本 4，`used` 停，验证/伪造；
  8. 控制器 A 溢出 raw2 四次到 242（信用 60×4=240）、B 单枚边界 180/181/182/183/200/239、raw179 额度2两枚信用 60+1=61；
  9. C/到账不足（不扣库存/扣库存无到账/增益57）/第四枚异常/未派遣：信用 0、单次后停、unverified/failed、账本保留、无重试；第四枚异常仅保留前三枚真实信用 180；
  10. 每轮重新读地图精力：开弹窗前 fresh 240 直接 no_gap 取消不确认；第一枚后 fresh 读数跳到 180 则只再补 1 枚而不是按旧读数烧满 4 枚；读/开弹窗失败仍 fail-closed；
  11. 真实 `Trainer.run` + 真实 `DailyRunner._run_stamina`（假 Live/fake driver）raw2 四次 B 到 240：信用 238、领奖 4×60=240、Runner `ok`、文案含有效 238/净减 240/封顶 58；虚记名义 240 调整 242 验证失败；C 首次异常真实 Trainer 领奖前停止；
  12. 源码/中英 i18n/Web 提示无旧 `overflow_risk`/“溢出风险”拒绝文案，统一目标优先 + 实际有效入账。
- **更新并实跑 `tools/test_stamina_recovery_offline.py`：11 组 PASS、exit 0**（旧 overflow_risk/预算断言改为目标优先新口径；保留默认关闭、auto不增轮、reserve、库存0/读失败/弹窗失败/账本损坏或写失败、确认未派遣、库存未减/减多/增益0/59/62/后测库存读不到、单次停止、伪造归零、OCR/双倍/少扣多扣/自然容差、两段确认+奖励卡回放、原生 Qt 临时配置/新 tooltip/摘要、Web DTO 等 fail-closed 回归）。
- **库存定位补修回归（第二轮提交，纯离线 fake Live）：** 新增 `tools/test_stamina_inventory_locator_20270101_offline.py`，**6 组全 PASS exit 0**：当前继承类别动机→5×E→贵重物，首格 `(783,421)` 精确稳定剂 x19 成功且仅点一个候选、B关闭回世界（并断言候选恰为当前第三行8个已观察物品格、不含1013/右侧按钮）；旧布局 `(668,421)` 与右侧 `(898,421)` 回退成功且每格重新核对；旧格礼包/近似标题/错误描述/假 x19 库存全部拒绝、点遍候选也 `item_identity_unverified` 且从不点「使用」；身份成立但库存读不到只返回 `item_stock_unreadable` 不换格；已验证格位缓存二次读取只点缓存格但仍重新核对，随后模拟布局再变使缓存格变成礼包，旧缓存失效并回退找到新格553、更新缓存，全部失配时清缓存且仍不点使用；已继承贵重物不按 E、证据 JSON 过滤 UID/JID/U1D/长数字。随后复跑 `test_stamina_recovery_fill_20270101_offline.py` **12组 PASS**、`test_stamina_recovery_offline.py` **11组 PASS**（旧两段确认回放改按当前已核实主格 `(783,421)`）。另实机只读 `read_inventory` 补丁返回 `ok/stock19/matched783`（见 §3.1），不是确认使用实验。
- **受控真实单枚到账 UI 修正回归（最终提交，纯离线回放）：** 新增 `tools/test_stamina_recovery_refill_menu_20270101_offline.py` **5 组全 PASS exit 0**，使用 2027-01-01 19:07 真机受控尝试的脱敏 OCR token/box 序列（首层19→最终框→奖励→首层18/78→取消→背包x18）回放新 `confirm_use`：成功 accepted_via_refill_menu、只两次确认+一次空白+一次取消+一次候选格选中、从不点使用、`after_stock=18`，`_make_event` confirmed/restored60、`verified_recovery_credit` credit60。错误数量/缺失/类型等 guard 拒绝；驱动级负例（数量没减、未封顶不足、182→239差一点到240）整流程超时unverified/零信用；UI接受后错库存x19/x17由`_make_event` stock_delta拒绝confirmed=false/credit0且不重试。另加 raw-credit gate 组（封顶B实增1..59被驱动接受并记真实gap，不变/旧值/不足/超额/拒绝不接受）与超时组（无reward或旧值，驱动超时unverified、不取消不重试、事件信用0，只各确认一次）。复跑旧 recovery、fill、locator 及受影响回归全 PASS。注意这只离线验证修正后的到账判定；没有再次真实消耗来复测新代码。
- **受影响回归实跑通过**：`test_stamina_plan_offline.py`、`test_stamina_cost_offline.py`、`test_combined_stamina_again_offline.py`、`test_runner_offline.py`、`test_daily_round_auto_offline.py`、`test_gui_i18n_offline.py`、`test_gui_value_dropdowns_offline.py`、`test_gui_actions_offline.py`、`test_web_daily_offline.py`、`test_daily_mail_offline.py`、`test_p0_offline.py`、`node --check web/daily.js`。
- **已知基线失败/未改无关**：`test_i18n_offline.py` 仍仅报既有 `tasks/gather_route.py:387` 缺目录词条（非本次改动文件/文案）；未运行依赖本机缺失 `PySide6.QtWebChannel` 的可选 Web UI 自动化，不宣称浏览器实机渲染。以上为相应阶段的离线/隔离测试记录；随后按用户另行授权的受控单枚实测及 v1.5.1 发布记录见 §3.2、更新日志与 DEVELOPMENT；测试本身未改真实配置或账本。

## 7. 未验证边界与后续建议（2027-01-01 更新）

- **高精力（>180）A/B/C 仍未经实机确认（最高优先边界）。** 截至本修复，真机只验证过低精力 26→86/87（v1.5.0 历史实测）与 2027-01-01 受控真实一枚 **18→78、弹窗数量19→18、奖励页已见**（§3.2，普通+60）。高精力时点最终确认后，游戏可能 A 允许溢出到 242（实增 60）、B 允许使用但封顶到 240（实增 gap，如 182→240 只增 58、239→240 只增 1），或 C 直接拒绝/到账不足；没有证据证明是哪一种。v1.5.0 安装版的真实最终确认从未在起始 >180 时执行过。
- **本次只读实机核实（2027-01-01 18:19–18:21）。** 先查 `live_lock` 为 IDLE、安装版最新任务日志仍停在 17:35:12（无新任务在跑），再用 `SP_ACTOR=stamina D:\Python312\python.exe -X utf8 F:\bsp\silverpalace\tools\elev_run.py <新探针> --timeout 120`；探针只允许调用 `MapStaminaRecoveryUI.read_inventory/open_dialog/cancel_dialog` 与只读 OCR/脱敏快照，没有调用 `confirm_use`、没有点确认/使用方框、没有写真实 config/ledger/game。实际读数：地图/弹窗 **10/240**、`下次恢复00:04:23|完全恢复22:58:23`（因此 ≤180，按约定不等待自然恢复、不消耗/购买、不反复试，记录即停）；弹窗标准就绪：`精力补充`、`选择精力补充方式`、`消耗1稳定剂补充60精力`、`取消[610,602,44,27]`、`确认[886,602,42,26]`，只点取消后 `canceled_world=true` 并回到大世界。`read_inventory` 在弹窗前后均返回 `ok=false, reason=item_identity_unverified, stock=null`，所以库存模块并未独立读成；弹窗 OCR 摘录里出现数量 `19`，但身份核对未通过的读数不作为库存确认。结论：**只读证据只表明低精力时弹窗仍给确认选项；不能区分高精力的 A/B/C，最终点确认后的到账规则仍未验证。** 证据在 worktree 外的 `F:\bsp\_research\csp-stamina-recovery-fill-20270101-evidence\high_stamina_ro_probe_20270101\`（探针源码、`run_20270101_181926\summary.json`、driver 脱敏 PNG/JSON；均不含原始 UID；原 2026-12-31 证据目录未覆盖）。
- **为什么代码在 A/B/C 未知下可安全上线（仅离线验证）：** 规划只用封顶后的有效值 240 估计；确认仍以库存恰 -1 + 原始到账可证明为准。A：按观测 60/61 记 60；B：按实际 gap 记 1..59；C/到账不足：事件信用 0、unverified 单次停、不重试、不进训练领奖。风险是若真机为 C，目标优先策略会按用户选择对最后一枚合法尝试一次确认，失败只消耗已预留账额但不会继续点击；若真机为 B，最后一枚可能只提供 1..59 有效点且报告会如实显示损失；若真机为 A，溢出读数 >240 在分配时仍钳到 240，但每笔实增若为 60 则如实信用 60。**高精力真机结果仍待用户另行授权验证**，不得用真实稳定剂做确认实验或把离线模拟说成实机通过。
- **库存格位后续边界（2027-01-01 18:42–18:58 补修）：** 实机已核实当前 `贵重物` 稳定剂在 `(783,421)`（x19），旧 `(668,421)` 是「历练的秘藏箱」礼包 x8；原因是对照旧成功截图整行图标右移约一列。修复后的 `read_inventory` 已实机只读读成库存19/标题描述全部核对通过并返回世界，但未进入 `confirm_use`/地图弹窗/真实使用，更未确认高精力 A/B/C。生产可读性的剩余风险：若游戏未来把稳定剂移动到候选列表之外（例如再插入整行导致换行到其他 y）或图标/文字改版，`read_inventory` 会保守返回 `item_identity_unverified` / `item_stock_unreadable`，控制器仍不确认、不使用；此时需按本次只读逐步法重新核实格位/解析，不得放宽身份核对或盲点「使用」。候选只枚举已观察的当前第三行8个物品格中心；只有 `(783,421)` 是游戏当前实机OCR证实，旧 `(668,421)` 是历史实测且当前已证实为礼包，其余6个第三行格仅有脱敏截图/模板匹配与离线 fake 覆盖。缓存只是速度提示仍逐次重新核对，不是身份依据。`_snapshot` 脱敏已加固但仍只是本地证据文件，不应对外发送未复核原始截图。
- **受控真实单枚后的到账 UI 边界（2027-01-01 19:07）：** 实测奖励「已获得60」关闭后游戏仍停在首层「选择精力补充方式」弹窗，地图HUD78/240与稳定剂数量18均可见；新代码凭“奖励已见且已关+首层ready+HUD新读数经raw信用规则accepted（普通/溢出60/61或封顶B实增1..59）+数量恰before-1连续2次”接受，再仅取消/M回世界并背包核对 stock18。原始隔离 run 由旧代码执行，报告仍为 unverified/credit0/ledger attempts1，独立只读后验确认物理成功；新代码只离线回放真实OCR序列，未再次真机确认。若以后游戏改为直接回世界/其他中间页，旧裸地图HUD路径保留、未知UI仍fail-closed不重试。原生 `read_inventory` 也已在同轮实测读取消耗后的 x18，说明固定M数量证据与候选格背包兜底都正常。
- **其它未变边界：** `MapStaminaRecoveryUI` 的两段确认及奖励卡空白关闭路径已由 §3.2 受控单枚真实尝试走到「已获得60」并关闭；但当时运行的是到账判定旧代码，修正后的到账接受逻辑用本次真实帧离线回放通过，未为复测修复版再消耗第二枚；多枚真实连续消耗、高精力溢出/封顶在本机从未真机执行；“道具有效信用抵扣同跑领奖到 Runner ok”只有离线/模拟（含本次真实 Trainer+Runner 代码路径+fake driver）证据；旧 `roaming fast100/spend` 接缝也仍为离线覆盖。默认推荐每次 1、每日 1；大额度会消耗真实稀有道具，谨慎开启。背包读取依赖类别 E 循环、稳定剂候选格位与名称/说明/库存 OCR；2027-01-01 后续已把单一固定格位改为候选格位逐格严格身份核对并实机只读读成19，若布局再变/OCR不匹配仍 `item_identity_unverified`/`item_stock_unreadable` 保守停止，绝不点使用。任何真实开启/上限调高/高精力实验都需用户明确授权并在隔离证据/账本路径下进行，v1.5.1 的构建部署状态见更新日志与 DEVELOPMENT；上述测试/只读探针本身不写真实配置。
