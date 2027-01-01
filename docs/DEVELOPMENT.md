# 开发、测试与打包

面向想从源码运行、修改或构建 CSP 的用户。普通使用者请看 [README](../README.md) 和 [USER_GUIDE](USER_GUIDE.md)。

## 2027-01-01：v1.5.2 发布构建与本机安装版

- **修复/主线：** `432b57b` 补回 `WS_MINIMIZEBOX` 并修任务栏最小化；`c7ea9b6` 将可见/应用版本与文档更新为 v1.5.2。真实隔离 Windows QPA 任务栏物理点击（启用前无消息；修复后两轮 `SC_MINIMIZE`↔`SC_RESTORE`）与真实窗口回归 3 项通过；Snap 离线 10 项、主题/入口/标题/布局回归通过。该真实窗口回归在一次整合运行中 `test_03` 曾受临时 `state.tmp→state.json` WinError5 影响，独立重跑 3/3 通过；属测试临时文件竞争风险，未改生产逻辑。
- **构建：** 从干净 `main@c7ea9b6` 以 `D:\csp-build-20270101` 构建 one-folder，约 122.8 秒成功。冻结候选与部署后 `--selftest` 均退出 0，报告首行 `CSP Convenient Silver Palace v1.5.2`、`frozen=True`、OCR ok，无 FAIL/MISS。exe SHA-256 `a452ad3691f53d08425498590774119c7fe5bbbd90e551346933f6c279a902f4`。发布包 `CSP-v1.5.2-win64.zip` **622 文件 / 241,564,865 字节**、SHA-256 `033faa050136111d57cc91b87beb85ff32a1b5e69b975e91e0527ad5b2a035a5`；zip 完整性无坏项，已移除候选自检日志，敏感文件检查为空。
- **本机替换：** `deploy_update.py` 经 `elev_run` 管理员执行：旧 idle helper PID 38404（v1.5.1 exe `85918786…FFA7`）正常退出，原树完整留在 `F:\bsp\_research\release-v1.5.2-20270101\rollback\live_before_swap` 并另留 pristine backup。新 GUI PID 38116 启动，窗口 style **`0x96070000`**（包含 `WS_THICKFRAME|WS_MAXIMIZEBOX|WS_MINIMIZEBOX`）、exstyle `0x80100`，存活响应。用户配置（`f2bd414a…a674`，mtime 18:46:21）与抽卡历史（`6b2449e6…ce48c`）前后一致；真实默认稳定剂账本未创建；日志基线42仅 `exe_selftest.txt` 更新，截图27张逐文件哈希一致。构建/部署证据见 `F:\bsp\_research\release-v1.5.2-20270101\deploy_result.json`。

## 2027-01-01：v1.5.1 发布构建与本机安装版

- **功能/主线：** v1.5.1 包含阶位/次数文案与未解锁诊断（`810a6c4`）、原生控件滚轮防护（`465e47c`）、稳定剂补齐显式固定目标与按有效到账记账（`57b45e3`）、应用版本与发布说明（`de5692d`）、当前第三行候选格的稳定剂库存定位与缓存（`845a749` / `3cad745` / `7a4ddd7`）、奖励关闭后首层补充弹窗的到账判定及封顶 B 原始信用规则（`7ca3148` / `105dc8a`），以及受控真实记录与文档收尾（`f997a83`）。候选真实尝试消耗 1 枚并 +60 的独立证据与边界见下方稳定剂章节；修复后的到账判定用真实帧离线回放，没有再消耗第二枚。
- **离线验证：** 稳定剂补齐 12 组、既有恢复 11 组、库存定位/缓存 6 组、到账首层弹窗与原始信用规则 4 组 PASS；滚轮真实 MainWindow 回归 5 组/12 条 PASS；阶位诊断、计划/成本/续战/Runner/日常轮次、GUI i18n/数值下拉/操作、Web 每日/抽卡/独立/总览桥接、P0 及 `node --check web/daily.js` 在整合后的 `main` 复跑通过。已知与本改动无关的 `test_i18n_offline.py` 既有 `tasks/gather_route.py:387` 缺词条仍不计通过；可选 WebEngine UI 自动化受本机开发环境缺 QtWebChannel 限制。
- **构建：** 从干净 `main@f997a83` 用 `D:\csp-build-20270101`（PySide6 6.12.1 完整 Addons/WebEngine、PyInstaller 6.22.3）构建；约 167 秒成功。冻结候选与部署后的安装版 `--selftest` 均退出 0（约 4.89s / 5.04s），报告首行 `CSP Convenient Silver Palace v1.5.1`、`frozen=True`、`ocr engine ok`、无 FAIL/MISS。exe SHA-256 `85918786d2df92f8fe259580807be6e0dd041d858b249eaf9fe6854bf764ffa7`。发布压缩包 `CSP-v1.5.1-win64.zip` **622 个文件 / 241,562,513 字节**、SHA-256 `66e1cfe11392f3ec00f4003b79ec34fe22ad09496e6d8452400757f7b4dceadf`，zip 完整性无坏项，打包前移除候选目录的 selftest 日志，敏感文件检查为空。
- **本机替换：** 由 `tools/elev_run.py` 调度 `deploy_update.py`，旧 idle helper PID 27008（exe `EDCC3C94…736D`）正常退出并完整移入 `rollback\live_before_swap`，另留 `rollback\ConvenientSilverPalace_before`；新安装版 PID 38404 启动并存活，窗口标题可见、Snap 样式保留。部署前后用户 `_internal/config.json`（外部 18:46 保存后的 `f2bd414ad68ce886d7ca72309124506ece4c90116b808bd5cc5310d518f3a674`，2709 字节、mtime 18:46:21）与 `data/gacha_history.json`（`6b2449e60b4d79b98edb039e7f6c88c4fc0382589426f81599e4ea97286ce48c`）一致；真实默认稳定剂账本未创建。基线 42 份日志/30 张截图：`exe_selftest.txt` 因必需自检更新，应用启动按其正常 `keep_days=2` 策略清理 3 张 2026-12-30 旧结算截图并写 `shots_cleanup.log`（剩余27）；其余日志与原截图均保持，全部原文件保留在回滚树。构建/部署证据见 `F:\bsp\_research\release-v1.5.1-20270101\deploy_result.json`。

## 2027-01-01：v1.5.1 修复（滚轮防护、阶位诊断、稳定剂补齐目标与到账驱动）

- **背景：** 安装版 v1.5.0 最新任务日志（2027-01-01 17:33:56–17:35:12）中固定 4 轮×60、起始 OCR 精力 2、恢复开启上限 4/4，却报 `budget_insufficient` 且 confirmed/used 0。根因是旧 `recovery_units_for_progress` 的 `fits=(240-2)//60=3` 只试 k=1..3，而 fixed 条目补到 240 才完整；属策略边界，不是额度真的不足，文案误导。
- **实现：** `tasks/stamina_recovery.py` 纯策略改为目标优先：k 只到剩余额度，投影 `min(STAMINA_CAP, raw+k*60)` 后与 base 比较启用 fixed 行 planned，取最小 k；不再被 fits 挡最后一枚。新增/区分 `capacity_insufficient` 与 `budget_insufficient`、`stamina_unknown`、`no_fixed_target`、`no_gap`；`overflow_risk` 从核心状态/文案移除；`config_summary`/`report_text`/控制器日志同步，GUI tooltip/摘要、中英 `sc/i18n_catalog.py`、可选 Web `daily.html/daily.js` 提示更新为“目标优先 + 实际有效入账”，不再有“溢出风险不使用”。auto/auto60 预算仍冻结、reserve 仍保护、不增加浪费阈值；每轮确认前仍用新鲜地图读数重算。
- **账务：** `_make_event`/`_recovery_credit_from_raw`/`verified_recovery_credit` 按原始 before/after 库存与精力重算。普通/溢出 A 观测增益 60（或自然 +1 的 61）记道具有效信用 60（自然不入账）；封顶 B after=240 且 before<240 按实增 gap 1..59 记信用（182→240 记 58、239→240 记 1；179→240 的 61 只记道具 60 + 自然 1）；C/不足/读不到/库存≠-1 拒绝，单次停、信用 0、不重试、不进领奖、账本保留。事件 `restored` 语义改为有效信用并加性记录 `nominal/cap_loss/natural_gain`，`restored_total/verified credit` 不再恒为每枚 60；逐笔与总额/次数严格一致，伪造报告归零。`report_text` 展示实增、名义、有效入账、封顶少入账，未证实不硬编码 +60。Runner/stamina_cost 仍用调整净减=观测净减+验证信用，原 OCR/双倍/自然容差/少扣多扣守卫不变。
- **只读实机核实：** 2027-01-01 18:19–18:21 在 `live_lock` IDLE、安装版无新任务时走 `elev_run`+`SP_ACTOR=stamina`，探针只调用 `read_inventory/open_dialog/cancel_dialog` 与只读 OCR/脱敏快照。实际地图/弹窗 **10/240**（≤180），标准补充弹窗就绪含取消/确认按钮，仅取消回世界；严格按约定不为测试等待自然恢复、不消耗/购买、不反复试。`read_inventory` 前后均 `item_identity_unverified`，库存模块未读成；未调用 `confirm_use`、未点确认、未改真实 config/ledger/game、未覆盖旧证据。证据在 `F:\bsp\_research\csp-stamina-recovery-fill-20270101-evidence\high_stamina_ro_probe_20270101\`。因此**高精力 A/B/C 及最终确认到账规则仍待实机验证**，代码只以安全兼容三种结果并用离线模拟覆盖，不宣称已实机证实。
- **离线验证（实际结果）：** 新增 `tools/test_stamina_recovery_fill_20270101_offline.py`（白名单入库）**12 组 PASS exit 0**：策略矩阵/原因/reserve/auto冻结、A/B/自然到账矩阵、`_make_event` fail-closed、credit独立重算与伪造、报告文案、控制器 B raw2 四次信用 238、A 溢出 242 信用 240、B 单边界与 raw179 两枚信用61、C/不足/未派遣不重试、fresh 重读、真实 `Trainer.run`+`DailyRunner._run_stamina` raw2 四次到240信用238且 Runner ok/名义240会失败、源码/i18n无旧溢出拒绝。更新后 `test_stamina_recovery_offline.py` **11 组 PASS**；受影响回归 `test_stamina_plan_offline.py`、`test_stamina_cost_offline.py`、`test_combined_stamina_again_offline.py`、`test_runner_offline.py`、`test_daily_round_auto_offline.py`、`test_gui_i18n_offline.py`、`test_gui_value_dropdowns_offline.py`、`test_gui_actions_offline.py`、`test_web_daily_offline.py`、`test_daily_mail_offline.py`、`test_p0_offline.py`、`node --check web/daily.js` 全过；`test_i18n_offline.py` 仍仅既有 `tasks/gather_route.py:387` 缺词条，未修无关。以上为初始纯离线/临时文件/fake driver 验证，未改真实配置/账本；随后按用户另行授权做了受控单枚真实尝试并据真机帧修复到账驱动，见下方追加记录。

- **后续只读诊断与库存定位补修（18:42–18:58，第二轮提交）：** 集成审查指出第一轮探针 `read_inventory` 两次 `item_identity_unverified` 是生产前置门。逐步只读诊断（证据 `F:\bsp\_research\csp-stamina-recovery-fill-20270101-evidence\inventory_readonly_diag_20270101`）确认：B 打开背包继承类别是动机；5 次 E 正确切到贵重物；旧固定格位 `(668,421)` 当前实际选中「历练的秘藏箱」礼包 x8（`title_ok=false desc_ok=false stock=8`），持续3.5–17.75s及低阈值OCR均稳定，是选错物品而非等待/OCR。旧成功截图模板匹配显示整行图标右移一列约115px，稳定剂当前在 `(783,421)`；只读点该格得到精确稳定剂/x19/描述，parse 全通过并回世界。修复：`STOCK_CELL_XY=(783,421)`，候选只枚举当前已观察的第三行8个物品格 `[783,668,898,553,438,323,208,93]`（均y421，当前网格3行=前两行各9格、第三行8格；不含1013/行外/空白/右侧按钮）；驱动实例缓存上次真正通过身份核对的格位（`cell_cache_used`），缓存格仍重新OCR核对，变旧即清除并回退整行。每格必须重新通过精确标题+描述，身份成立即停不换格，全部失败 `item_identity_unverified`，库存读不到 `item_stock_unreadable`，只点候选格不点使用/确认；返回加性 `matched_cell/cell_attempts/cell_cache_used`。同提交加固 `_snapshot` JSON 过滤 UID/JID/U1D/长数字（PNG仍mask_uid）。新增 `test_stamina_inventory_locator_20270101_offline.py` 6组PASS（含缓存复用/陈旧缓存回退），复跑 `test_stamina_recovery_fill_20270101_offline.py` 12组、`test_stamina_recovery_offline.py` 11组PASS。实机只读调用补丁 `read_inventory`（输入仅B+5E+click783+B）返回 `ok=true stock=19 matched=[783,421] attempts=1`，证据 `verify_fix_20270101_185658/driver/inventory_185729` 重解析全通过，随后无输入确认世界；零 `confirm_use/open_dialog`/使用确认点击。期间18:42/18:45 先在非标准区域HUD（一次B无效后停键），18:48既有只读 `cancel_dialog` 恢复世界；一次18:56 B前因前台切换失败返回 `inventory_error:RuntimeError` 零输入后重试成功。该阶段只读且未部署；随后按用户另行授权的受控单枚真实使用与 UI 修正见下。

- **受控真实单枚尝试与到账UI修正（19:06–19:09，后续提交）：** 人类用户经lead直接授权按固定M路线只实际尝试1枚。隔离run `...\controlled_one_use_20270101\run_20270101_190622`：预检地图17/弹窗数量19；控制器新鲜读数18、库存19；唯一confirm_use（19:07:20）首确认19:07:22一次、最终确认19:07:25一次、奖励60于19:07:28并只点空白一次，confirm_call_count=1；无多枚/领奖/材料/重试/手工补点，真实config/默认账本未写，隔离ledger attempts1。旧代码因奖励关闭后回到首层补充弹窗仍present而误报accepted_hud=false/dialog_gone=false/after_stock=null/world=false/world_not_confirmed_after_use→controller unverified credit0；原始证据不篡改。独立只读后验`post_verify_20270101_190825`（仅cancel/read_inventory/open_dialog+cancel）当场OCR首层HUD78/数量18，取消/M回世界后背包ok stock18 matched783，再开M仍78/18，只取消回世界；物理结论恰好消耗1枚19→18、精力18→78 +60、奖励已见，属低精力普通到账，非高精力A/B/C。修复：parse_dialog_state加offer_quantity（首层固定卡位x≈700,y≈410纯数字，货币x≈803不取、二层最终框None）；confirm_use记录before/after数量，仅最终确认+奖励已见已关+HUD新读数经_recovery_credit_from_raw accepted（普通/溢出60/61或封顶B实增1..59，不再硬编码≥+60）+首层ready+数量恰before-1连续2次→accepted_via_refill_menu；之后只cancel_dialog回世界再库存核对，未知UI仍fail-closed。新`test_stamina_recovery_refill_menu_20270101_offline.py`5组PASS（数量解析/错量guard/真实OCR序列回放产confirmed restored60 credit60/封顶B实增1..59被raw gate接受并按gap记信用/无reward或旧值超时unverified且不取消不重试不点使用；驱动级数量没减/未封顶不足/182→239近上限均超时零信用；UI接受后错库存x19/x17被_make_event stock_delta拒绝confirmed=false/credit0不重试）；旧recovery11、fill12、locator6及受影响回归全过。未再次真实确认来测试新代码；高精力仍待验证。

## 2027-01-01：v1.5.0 发布构建与本机安装版

- **功能/主线：** v1.5.0 包含恢复体力道具（`bf995f4`）、原生图片背景（`c90d3cc` / 合并 `1e950f3`；补齐入库测试 `4780ff1`）、布局测试期望更新（`131ab29`）、CSP 原生 Windows Snap（`9cb2906` 移植为 `88b3c16`），以及发布用的版本标识/文档更新。背景测试 30+10+3、Snap 离线 9、布局 6、主题/入口/标题图标、体力 11 组及 Web 桥接/任务回归通过；合并后在 `main@88b3c16` 真实窗口复测标题栏/底部状态栏拖顶 Snap 栏、最大化、最小化、边缘缩放与背景激活态。
- **构建：** 从 v1.5.0 干净提交用新隔离 venv 安装固定版本 `requirements-build.txt`（PySide6 6.12.1 完整 Addons/WebEngine、PyInstaller 6.22.3；依赖自检 native/html 均 READY）构建 one-folder；冻结候选与部署后安装版均 `--selftest` 退出 0、报告首行 `CSP Convenient Silver Palace v1.5.0`、`frozen=True`、OCR ok，保留完整 WebEngine 文件。发布压缩包 `CSP-v1.5.0-win64.zip` 622 个文件、SHA-256 `AF17397FBB802C92D86C7A1C4AC92CC757401460DE2D109268295EB7441EE109`（完整性检查通过，无个人配置/抽卡历史/日志/截图）。
- **本机替换：** 安装目录 `F:\bsp\ConvenientSilverPalace`，进程已按 v1.5.0 启动；exe SHA-256 `EDCC3C94DEF8E36E9EA6B2B137476723DF3F006765F188BEB6D213BB640A736D`。替换前旧 idle helper 被正常停止并完整备份至 `F:\bsp\_research\release-v1.5.0-20270101\rollback\live_before_swap`；用户 `_internal/config.json`（`4BEF4C6D…`）、`data/gacha_history.json`（`6B2449E6…`）、既有 30 份日志与 24 张/项截图在替换及首次启动后保持原哈希。构建/部署详情见该目录的 `deploy_result.json`。

## 2026-12-31 晚：稳定剂恢复精力（默认关闭，可选接入耗精力自动任务）

- **范围审计：** 真正消耗精力的自动路径是历练领奖（每日 `auto.stamina` 与独立任务共用 `DailyRunner→Trainer`；旧 CLI `training/roaming/daily` 也可显式传入恢复策略）。红藤/咖啡扣空闲行程、旅馆不进入「住宿激励」兑换且普通结算只核对每周积分、F2 漫游只领已完成奖励、送礼/地产/邮件不耗精力，均不接道具。详见 [STAMINA_RECOVERY_20261231.md](STAMINA_RECOVERY_20261231.md)；[RESEARCH_STAMINA.md](RESEARCH_STAMINA.md) 顶部已标注旧「不使用道具」结论被取代。
- **实现：** 新增 `tasks/stamina_recovery.py` 纯策略/账本/地图与背包驱动；`daily.stamina_recovery={enabled:false,max_per_task:1,max_per_day:1}`，原生 Qt 与可选 Web 每日页暴露开关和0–10上限，中英目录补齐；`sc/config` 缺省/旧配置自动关闭。只补固定次数明确目标缺口，逐行冻结 auto/auto60 原预算，保护 reserve，拒绝240溢出；只认稳定剂名称/描述恢复60与库存，两段地图确认；确认前原子占每日账额，异常/未证实不重试且计额。默认关闭不调用驱动、不加文案/账务形状。
- **账务：** `stamina_cost.reconcile(..., recovery_credit=)`；`verified_recovery_credit` 仅接受库存恰-1且实测+60/61的确认事件（信用仅60），调整扣费口径后仍走原OCR权威、x60双倍折算、少扣/多扣/自然恢复容差守卫。Runner实际与报告JSON增加恢复前后/扣费换算，结构化报告随任务保存。
- **测试：** 新 `tools/test_stamina_recovery_offline.py` 11组PASS（默认回归、缺口/上限/多目标、auto/auto60冻结、240/reserve、库存/地图/背包读失败、未证实/伪造证据不授信、两段确认+奖励卡回放、原生Qt临时配置、Web DTO）；核心/咖啡/红藤/旅馆/GUI/P0/主题回归通过。`test_i18n_offline`仍只有既有gather_route缺词；Web UI测试因环境缺QtWebChannel未跑，JS `node --check`过。
- **真机（授权总净消耗1）：** `tools/elev_run`+锁 `SP_ACTOR=stamina`，临时计划不改正式 `config.json`（SHA-256前后同）。只读/前两次尝试证实必须点两层确认；前两次库存仍19、净耗0，归档 `attempt1_no_consumption`/`attempt2_no_consumption`。第三次库存19→18恰-1，实收提示「已获得60」，Runner清理后读86（开跑26，+60），后来自行恢复87；但该次运行未加载奖励卡自动关闭，如实报unverified/fail。最终补丁仅离线回放奖励卡空点一次关闭，未再次真机消耗。随后恢复保持开、读已用账本只靠自然精力：一次网络重连领奖无扣费读数被诚实判mismatch；重试1轮x60 finished+claimed，OCR四「双倍」+底价30折算60，Runner ok「88→29，自然+1，结算60；恢复道具未使用无缺口」，后测库存仍18、地图29。未用道具信用抵扣的同跑真机credit路径未完成，已记录边界。已进入 2027-01-01 主分支本地安装版，未另发 GitHub Release。

## 2026-12-31 夜间：实机验收、每日邮件与真实边界修复（待发布）

完整证据与通过/未通过口径见 [`VALIDATION_20261231.md`](VALIDATION_20261231.md)，状态回写 [`VERIFICATION_MATRIX.md`](VERIFICATION_MATRIX.md)。游戏 1.0.1.21，全部输入经 `tools/elev_run.py` 与实机锁；收尾锁为空闲、角色回世界，未构建/部署安装版。

- **每日邮件：** `daily.auto_sub.mail` 布尔值，默认关（旧配置不改变行为），当前用户配置为开；原生 Qt/可选网页均有「领取邮件」，原生与可选网页计划验证、`tasks.runner` 顺序 `launch→mail→auto.stamina→auto.vine→auto.coffee→…`。`tasks.daily.claim_mail` 返回实际打开/点击次数供任务报告判定。今日 `steps.signin`/`steps.fourteen` 设 false，旧 CLI 默认 enabled 与 `sc.config.DEFAULTS.steps` 不再包含这两步。实机新 runner 只开 mail：打开邮箱、点击领取全部4次、回世界，报告ok。
- **只读诊断 DPI：** 非管理员125%缩放下 `Game` 的 Win32客户区为虚拟像素，BitBlt物理像素，导致 `diagnose_live` 抓错位图。修在 `diagnose_live` 抓帧前调用 `w32.set_dpi_aware()`（进程内，不聚焦/不输入）；新增顺序单测。真实世界测到 `screen=world`，7个状态模板全低于阈值靠 OCR 回退，证据而非抹掉阈值。
- **咖啡多局实机缺陷：** 预算耗尽后的真实结算按钮是合一标签「跳过并退出」；旧代码只精点「跳过」/「退出」导致 `结算退出后未回大厅`。`CoffeeRunner._click_skip_exit` 精确匹配新/旧标签，用于结算退出/恢复/跳过；`test_coffee_skip_exit_offline.py` 与既有测试通过。真机修复后连续两局营业完成25杯、空闲耗尽两次正确点「跳过并退出」并回世界；runner如实报告领奖0/1 `mismatch`。首跑已实机领1次空闲20→0，尚未在同一连续进程演示2局+claim1。
- **红藤多局实机缺陷：** 显式 runs=2/claims=1 真实完成两局（首局败→自动重新挑战→次局胜）；成本OCR缺失故保守不领奖，runner `mismatch`；旧成功结算无「退出」，`exit_activity` 停住。补丁先精确点「跳过」离开结算（不碰领取/重挑战），既有+新 `test_vine_skip_exit_offline.py` 通过；随后在真实残留结算页调修复函数成功回世界。
- **世界地图/采集研究新对话：** 独立 worktree/会话产出并已整合 [`RESEARCH_MAP_TELEPORT_GATHER.md`](RESEARCH_MAP_TELEPORT_GATHER.md)、`sc/map_intel.py`（52断言）、`sc/gather_verdict.py`（22断言）。lead 实机补证 M 开/关、`临河区`地面图OCR、真实蓝色四尖星→「思维图钉…快速移动」、白环菱形→「环流水道…快速移动」、紫徽记→「逃犯的计谋…快速移动」；均只选面板或只读，不点传/追踪按钮。追踪/取消、四玩法 M 专属入口、本轮采集正向仍待实机；不放宽「消失≠已采集」。
- 其余实测：V02提前停止（有新增分支，3池命中、1池空档回退，临时副本251→312，正式哈希不变）；V04两轮x30完整但OCR没读到低对比「再来一次」，走回退原地F，runner仍ok故不能宣称again通过。新测试：`test_daily_mail_offline.py`、`test_coffee_skip_exit_offline.py`、`test_vine_skip_exit_offline.py`；相关 runner/web/gui/i18n/coffee/vine/p0回归通过，系统缺QtWebChannel故网页UI测试未跑、`node --check`与纯逻辑通过。
- **V03 x60严格口径未过：** 等自然恢复至60后真点「消耗x60获取2倍奖励」、完成领奖并实测60→0，结算截图多个双倍、显示底价30；但OCR成本=None/missing，原始evidence `trusted=false` 仍被回填 `claimed_costs=[60]`，DailyRunner报ok而不是矩阵要求的证据不全→mismatch。V05/V09因预算有限未跑；跨04:00自然遇到月卡图例并留帧，但F2探针越过第二段不记自动整链通过。最终余额精力0、world、锁IDLE。
- **06:13后追加：** 实机确认下水道出入口/饮食之间只有前往/追踪，实战锻炼/纯化实验/环流水道为快速移动入口；追踪可重复设置、重开仍为「取消追踪」，取消恢复「追踪」，原任务追踪保留（[独立补记](MAP_INTERACTION_GATHER_20261231.md)）。`sc.map_intel.py` 已覆盖 tracked 状态；`test_map_intel_offline.py` 60断言通过。另用gather v2实走最近小罐螺候选两次分别 blocked/budget（collected0、无toast），花坛60帧环视未见确认目标，未盲按F/左键，金枝槲寄生背包前后×113。

## 2026-12-31：P0 测试隔离、实机验收矩阵与只读识别诊断（待发布）

- **P0 测试隔离（先修红）：** `tools/test_p0_offline.py` 以前实例化 `MainWindow` 时直接读仓库的 `config.json`，用例却假定当前阶数为「一阶」；仓库配置是 `stamina_plan.stage=auto`，因此 `test_gui` 在干净代码上也红，而界面标注本身并无缺失。现在模块启动即把 `config.PATH` 指到临时目录的空配置（`SP_GUI_TEST=1`、语言固定 `zh`），并新增断言确认使用隔离配置。2026-12-31 在 `D:\Python312\python.exe` 实跑 exit 0（`ALL P0 OFFLINE TESTS OK`），仓库 `config.json` 哈希前后不变。不要再以 xfail 或改界面文案绕过；测试不得读用户/仓库可变配置。
- **实机验收矩阵：** 新增 [`docs/VERIFICATION_MATRIX.md`](VERIFICATION_MATRIX.md)，按 R0 只读、R1 无资源消耗、R2 有限消耗、R3 自然/高风险分级，列出 v1.4.0–v1.4.2 仍需实机确认的项目、最小验收步骤、通过判据、证据要求与当前状态（只记已有文档证实的事实；本次未新增任何实机消耗或对局）。`test_p0_offline.py` 的已知既有失败状态撤销。
- **最小只读识别诊断：** 新增 `sc/recognition_doctor.py`、CLI `python -X utf8 main.py diagnose [图片或留空] [--expect <screen>] [--json] [--text-top N]`。输出当前 `sc.screens.detect` 结论、7 个状态模板整帧 TM_CCOEFF_NORMED 峰值/阈值/位置、OCR 候选（原字 + canonical）、源图与规范化尺寸、各段耗时；非 1538×870 的存档截图按 `Game.frame` 同尺寸 INTER_AREA 规范化。只读：`Game.frame(focus=False)`，不点击、不按键、不移动、不聚焦，不改模板/配置/存档。进度码 0 正常，2 期望不符，1 输入/模板/OCR/无窗口错误。`tools/test_recognition_doctor_offline.py` 8 项通过，覆盖真实 `Game.frame(focus=False)` 读帧、无 `w32` 输入/焦点调用、模板命中/不匹配/未知、分辨率规范化、命令行 JSON/退出码。另用旧实机截图 `shots/launch_world.png` 做只读 smoke：1920×1080 规范到 1538×870，`screen=world`（OCR 兜底），模板峰值记录在报告；未在真实游戏做新的实时采证。

## 2026-12-30：主题切换性能（v1.4.2）

- 现象与定位：日间/夜间点击后约 3–4 秒才完成。隔离计时确认 `QApplication.setStyleSheet(LIGHT_QSS/DARK_QSS)` 位于主线程同步路径，一次性重新样式化整个进程的 671–725 个控件（含隐藏页面）；Windows QPA 实测这一步 1.44–2.65 秒，不是渲染/OCR/网络/动画延迟。
- 改动：`gui/qt_theme.py` 增加 `apply_app_palette()`（全应用轻量调色板 + 属性）与 `apply_window_theme()`（只对 `MainWindow` 设置主题 QSS，子控件继承）；`apply_app_theme()` 仍作为独立工具/单测的全应用兼容路径。`gui/qt_app.py` 的 `MainWindow` 改用窗口级 QSS，构建时清空遗留应用级 QSS，`main()` 启动只先设调色板，托盘菜单 `QMenu(self)` 随主窗口继承主题。`ThemeController`、`ui.theme` 保存/失败回滚、DWM 标题栏、颜色 token 与任务逻辑未改。
- 实测（同机隔离、只读 live 历史的副本、302 条抽卡记录）：应用级 setStyleSheet 1.44–2.65 秒 → 窗口级 0.38–0.40 秒；完整 `set_theme` 约 0.58 秒（离屏约 0.42 秒）。基准脚本与结果：`F:\bsp\_research\theme-latency-20261230\`。
- 回归：`test_native_theme_offline.py`、`test_native_theme_entry_offline.py`、`test_web_native_theme_offline.py`、`test_native_theme_real_window.py`、`test_gui_layout_offline.py`、`test_gui_value_dropdowns_offline.py` 均通过；原测试中 `app.styleSheet()` 的过时断言改为验证窗口级 QSS 且应用级为空。未改动真实 `config.json`、抽卡存档或游戏。

## 2026-12-30：抽卡记录提前停止翻页（v1.4.1）

- `tasks/gacha.py`：`GachaScraper` 增加可选 `history`（不传时只读加载默认存档）；新增 `_HistoryView` / `_EarlyStopTracker`，`scrape_banner()` 逐页核对旧档。整页记录（按 `type,name,banner,time` 同签名计数得到与 `merge_records_ex` 一致的 `n`，再以 `record_key` 对照）全部命中且同秒批次闭合时提前停止；有新增时读到第一张全旧页为止。旧档校验包含字段/重算 key/重复/连续 `n`/条数容量；空档、异常页形、漏读、歧义或无法排除缺页时回退原全量翻页。每池独立，`scrape_stats`/`last_banner_stats` 记录页数、停止页、原因与诊断。
- `tasks/daily.py`：每日抽卡步骤先读旧档并传给同一采集器；后续仍由原 `merge_records_ex()` 完成去重、`n`、颜色回填、`fix_names()`、新增统计与存档写入。旧档更早页原本缺失的 `color` 不会因提前停止而在本次补齐（已知取舍）。
- **测试：** `tools/test_gacha.py` 新增 17 个离线用例（无新增各池仅第 1 页、新增边界页、同秒/同名跨页、旧档缺行/坏 key/序号不连续回退、其它池损坏、`color`/纠名、`scan_gacha` 契约）；并通过只读真实存档的页形回放：三池均停在第 1 页、新增 0、合并前后存档一致。`test_gacha_icons.py`、`test_web_gacha_static.py`、`test_web_gacha_bridge.py`、`test_p0_offline.py` 通过；`test_web_integration_offline.py` 在当前环境缺少 `PySide6.QtWebChannel`，导入失败，与本改动无关。

## 2026-12-30：动机缩略图补齐（v1.4.1）

- 来源：第三方社区 wiki nod.wiki `sp=motives` 图鉴两页（<https://nod.wiki/zh-cn/silver-palace/wiki?sp=motives&pg=1>、`pg=2`），72 条卡片 / 71 个不同中文名（14 个 5★、40 个 4★、18 个 3★；「洞若观火之谜」同名两卡，采用靠前的 `CI-SP-ITM-A75E58`，另一张记于清单 `alternates`）。
- 产出：`gui/assets/gacha/motive_*.jpg` 新增 67 张 128×128 JPEG（原 1048×588 RGBA WebP 避开透明圆角裁 584×584 后 LANCZOS 缩放）；`data/gacha_icons.json` 现覆盖全部 71 个动机名，保留原 4 张动机图与全部角色映射；真实存档 36 个不同名称 0 缺图。`nod_wiki` 与逐名 `source/crop/ref` 记录来源、非官方、授权未核实。
- 工具与测试：新增 `tools/fetch_nod_motive_icons.py`（静态索引快照、按 ref 缓存、RIFF 长度校验、真实解码、可重复运行）；更新 `tools/test_gacha_icons.py`、`tools/test_web_gacha_render.py`。通过：`test_gacha_icons.py`、`test_web_gacha_bridge.py`（33）、`test_web_gacha_static.py`（74 checks）、`test_web_gacha_render.py`（WebEngine venv，3278 checks/20 截图）、`test_gui_i18n_offline.py`、`test_gui_actions_offline.py`。`test_i18n_offline.py` 仍有既有基线缺 `tasks/gather_route.py:387` 词条，本轮未改该文件。
- 同步修改抽卡页页脚与中英 i18n（不再把全部素材称为官方）、`docs/CREDITS.md`、`THIRD_PARTY_NOTICES.md`、`docs/USER_GUIDE.md`。证据：`F:\bsp\_research\gacha-motive-icons\review\motive_new_contact_sheet.png`、`F:\bsp\_research\gacha-motive-icons\render-evidence\gacha_verify_report.json`（研究目录，不入库）。
eview\motive_new_contact_sheet.png`、`F:sp\_research\gacha-motive-icons
ender-evidence\gacha_verify_report.json`（研究目录，不入库）。

## 2026-12-30：断线错误码 80 自动恢复（v1.4.1）

> 状态：已整合入 v1.4.1；以下为从实现、真机尝试到人工点击只读监测与修正的过程记录，最终交付边界见 CHANGELOG。


- **触发与现状：** v1.4.0 的 `LiveGuard` 只把网络弹窗当通用短暂异常：识别到网络正文后在白名单按钮中点一次，弹窗消失若落到登录页则以 `network_relogin_required` 中止，不负责重登；`tasks/launch.main` 能处理标题→登录→月卡→世界，但遇到错误码 80 弹窗没有分支。
- **识别：** `sc/live_guard.py` 的 `assess_session_lost_dialog` / `match_network_dialog` 增加 `session_lost_error80` 专用判定与 `session_lost_uncertain` 无点击判定：标题「提示」、正文同时含「网络波动」「连接已断开」「请重新登录」（允许标点/空格/常见 OCR 异体与多行拼接）、精确 `错误码：80`、精确按钮「确认」；保守区域见 `_SL_*_ZONE`，每项置信度阈值 `_SESSION_LOST_MIN_SCORE=0.80`。`match_network_dialog` 只在此专用判定返回 `none` 时才走原通用逻辑，因此其它错误码、其它按钮、低置信度不会被通用白名单兜底点击。
- **状态机：** `LiveGuard._recover_session_lost`：确认一次（不重复点同一提示）→ 等弹窗消失 → 连续两次稳定识别登录/标题页 → 复用 `sc/relogin.py` 的已验证点击（标题 55% 中央；登录页精确标签，恢复流程不允许「找不到按钮点中心」的旧兜底）→ 月卡两段提示各最多 2 次 → 连续两次世界 HUD。整体受 `network_timeout`（默认 60s）约束，分阶段 `network_confirm_timeout=12s`、`network_transition_timeout=15s`、`network_relogin_timeout=45s`、`network_click_cooldown=4s`、`network_max_confirms=2`、`relogin_click_cooldown=3s`、`relogin_max_clicks=4`。成功抛 `NetworkReloginRecovered`（`network_relogin_recovered`，`GuardAbort`）；未确认/确认后仍在/过渡超时/重复断线/登录超时/人工页分别为 `network_disconnect_unconfirmed`、`network_prompt_unconfirmed`、`network_transition_timeout`、`network_repeated_disconnect`、`network_relogin_timeout`、`network_relogin_required`。所有失败都不发后续输入且 `guard.tripped=True`。
- **任务集成：** `GuardedLive`、AutoFight、Hotel、Trainer 继续通过 `GuardAbort` 中止，不续跑旧上下文。`tasks/launch.py` 的 `main` 只在 OCR 命中 `session_lost*` 家族时交给同一个 `LiveGuard`（`capture_live` 真实重取帧、点击坐标加窗口原点），成功回世界才返回 True，`GuardAbort` 记日志并返回 False。`tasks/runner.py` 对 `network_relogin_recovered` 传播 `abort/network_error/network_restored=true`，报告不再写保留断线画面，并跳过后续步骤/收尾 ESC/关游戏。通用短暂网络弹窗的处理与恢复原画面续跑语义不变。
- **测试：** `python -X utf8 tools/test_disconnect_error80_offline.py`（现为 14 组，真实夹具 OCR + 假 Live/Game/时间 + 假 AutoFight/launch/runner）。夹具 `tools/fixtures/network_error80_20261230.png` 是 `F:\bsp\_research\disconnect-error-20261230\game_network_error_80.png` 的去桌面文字弹窗裁切（x=480..1419,y=260..839，940×580）；原始证据未改，不随仓库。相关既有回归：`test_live_guard_overnight_offline.py`、`test_monthly_card_login_offline.py`、`test_runner_offline.py`、`test_launch_window_filter_offline.py`、`test_incident_20261227_offline.py`、`test_hotel_offline.py`、`test_daily_round_auto_offline.py`、`test_trainer_again_after_claim_offline.py` 均 exit 0。未做真实点击、未改配置/部署目录、未提交/推送/发布。
- **真机尝试（2026-12-30 20:21–20:31，经用户明确授权；证据目录 `F:\bsp\_research\disconnect-live-20261230\`，不入库）：**
  - 只读复测：游戏被移到副屏后为物理客户区 1920×1080；真实实机帧 OCR 归一化后命中 `提示`/`网络波动，连接已断开，请重新登录`/`错误码：80`/`确认`，`match_network_dialog` 返回 `session_lost_error80`、置信度≈0.999、归一化点击 `(770,579)`。相比初次主屏帧，UI 从偏右变为水平居中；现有归一化分区/关系几何无需修改即可识别，自动重登尚未获得后续页面证据。
  - 提权点击：非提权进程无法移动管理员游戏上的物理指针（UIPI，相关尝试在点击前校验中止）；使用仓库 `tools/elev_run.py`→`SilverPalaceAutoLaunch` 提权通道后，`IsUserAnAdmin=True`，指针实际落在物理 `(-1317,868)`、`WindowFromPoint`/前台/焦点均游戏且 `GetGUIThreadInfo` active/focus/capture 均为游戏窗口。分别于 20:29:03.933 用一次约 30ms 普通 SendInput 左键点击、20:30:57.725 用一次约 221ms 的 down-wait-up，均由实时 OCR 的「确认」框中心映射到物理坐标，未点击其它位置。
  - 结果：两次之后分别连续抓帧 28s（177帧）和 32s（188帧），8–10fps；每轮 16/18 次实时 OCR 及事后抽检均持续只读到同一条错误码 80 弹窗，全帧亮度均值稳定在 56.6–57.1，没有弹窗消失、登录/标题、月卡或加载画面被捕获。按自设有界 2 次确认停止，游戏现仍停在错误码 80 弹窗。当前无法判定是游戏未采纳合成点击、点击需要更强交互方式，还是网络仍不可用使同弹窗立即复发；因此「确认后的真实页面/能否自动重登」仍未知，代码假设未被推翻也未被证实，本轮不再扩范围改游戏输入方式。
  - 后续（已由用户于 21:30 左右本人点击）：见下一节只读监测；真实首帧登录页与后续资源检查/标题页已取得，不再只是推测。
- **人工点击后的只读实机监测（21:30:51–21:32:05，证据 `F:\bsp\_research\disconnect-live-20261230\user_click_monitor_2130\`）：** `monitor_readonly.py` 仅用 `w32.capture` 读副屏物理客户区 `(-2278,149,1920,1080)` + OCR，不调用任何 focus/move/click/press。~8–9fps 抓取 574 帧（551 JPEG），42 次实时 OCR；`capture_timeline.jsonl`、`post_ocr.jsonl`、`page_changes.jsonl` 记录毫秒相对时间/墙钟/均值/全部文字与框。真实页面顺序与耗时：① 监测首帧 21:30:51.309 已是登录页 `登入 | 退出 | 版本号：1.0.1.21`（`classify_recovery_screen`→`login`，label=`登入`，click=(1854,235)@1920×1080），直到约 21:30:54；确认点击在监测开始前已发生，未测到确认→登录页耗时。② 21:30:55.159–21:31:05.037 `正在检查资源完整性`，OCR 采样 0.46%(13/2803)→12.91→23.47→28.65→35.00→44.63→100.00%(2803/2803)，约 10 秒自动完成。③ 21:31:06–21:31:11 版本号/黑场/渐亮过渡（捕获均值 41↔26→115→63 等，OCR 仅版本号/`口`/`11`）。④ 21:31:12.000 起标题页 `公告/设置/白银之城/登出/修复/CLICKTOSTART/Asia/退出/版本号`（→`title`，click=(960,594)@1920×1080），持续到 21:32:04.682(最后帧)/21:32:05.205(最后OCR)稳定约 52 秒；未出现 error80、月卡图例/奖励、世界 HUD。监测期间本脚本零输入；登录页→资源检查的触发是否含用户随后的手动点击无法仅凭屏幕区分，但资源检查→渐亮→标题页的自动推进已完整逐帧记录。
- **由实测驱动的修正与回归：** `sc/relogin.py` 原把「检查资源完整性/正在检查」放 `UPDATE_MARKERS`，`classify_recovery_screen` 会把真实资源检查页判成 `update`，守卫在登录页动作后遇到它会按“更新需人工”抛 `network_relogin_required` 提前停。现将这两词移入 `LOADING_MARKERS`→`transition`（无点击目标，仅等待），真正「更新已完成/重新启动游戏/正在更新/更新中」仍为 `update`。`tools/test_disconnect_error80_offline.py` 增第 14 组：回放本次真实 OCR 框/文案（login/资源进度带点与不带点/title/真正更新弹窗仍 update），并用假时钟重放 `确认→登入→6s资源检查进度→标题→世界`，断言守卫等待整段进度、点击次数2（登入+标题）后确认世界、不误停。14组全过；既有 live_guard 22组、monthly_card_login、runner、launch_window_filter 复跑 exit0。其余更早既有回归仍为本轮此前通过的同一逻辑范围。
- **续监测与标题页点击修正（21:35:37–约21:40，只读 `user_click_monitor_2130_part2/`，同样零输入、initial_fg=False 仍不切前台）：** 用户未再操作，标题页一直稳定；该轮跑满 300 秒：2668 帧全部保存、216 次 OCR（实际监控进程导入的是修改前代码，旧结果仅195 title+21 unknown）。实测提示行形态：`CLICKTOSTART` 129 次、丢首 C 的 `LICKTOSTART` 85 次、碎片 `TOSTART`/`KTOSTART` 各1次；提示框在 1920×1080 原始帧中心 x=956–979.5（中位965）、y=762.5–764（中位763），另有右侧「公告/设置/登出/修复/退出」与底部「Asia/版本号」固定文案。原 `login_page_action` 标题点击写死 `(960,594)`（55%高），比真实提示行高约169px；且仅当 raw 含「CLICK」或精确「白银之城」才认出标题，标题动画 shimmer 使 OCR 把城区读成中/门/凸/扫/口/白銀等变体时误判 unknown。已修正 `sc/relogin.py`：先在所有 hit 中查 `KTOSTART/TOSTART/CLICK+START` 提示 token，命中即以该 hit 的 OCR 中心为点击目标；即使 logo 变体也能凭提示 token 判为 title；若提示行完全漏读但标题页仍由旧标记确认，保留旧 `(width//2,int(height*.55))` 兜底以兼容既有 launch 合成测试。用新分类器回放本轮全部真实 OCR：216/216→`title`，click 为实际帧 OCR 命中中心（约956–980,762–764；碎片命中略偏右但仍在提示行），不再误用594。离线第14组新增真实 `LICKTOSTART`+中/门/凸/白銀 logo 变体、`KTOSTART` 分片及仅 logo fallback 断言；14组+4个既有回归复跑 exit0。**人工点击 CLICK TO START 后已进入世界（只读观察，非自动点击）：** 用户于 21:43:50 前后手动完成标题点击；21:43:50–21:43:54 提权只读探针 `title_click_live_2143/` 的新鲜抓帧/OCR 已是世界 HUD（右侧「抓取/观察/召唤马匹/跳跃/冲刺/缓行/功能轮盘」等实战按键提示，无月卡提示），因此探针在发送任何输入前按断言中止，`title_click_record.json` 不存在、本代理没有点击标题。标题→世界过渡的精确耗时未捕获，修好的 OCR实际提示框点击目标也尚未由自动链路真机实点验证。随后 21:44:06–21:44:23 纯只读 `user_click_monitor_2130` 同源监测（证据 `world_after_user_title_2145/`，162帧/6次OCR）显示用户继续手动操作：开场仍在世界HUD，之后出现游戏内九宫格主菜单（城中大事/待办事项/角色/背包/委托/脱离卡死等）、动机/背包与消耗品详情页面；这些菜单被 `classify_recovery_screen` 记为 unknown，不是断线恢复流程的页面，不触发任何输入，也不能当作世界HUD稳定性样本。已确认事实仅到「人工点击后可进入世界」；自动重登整链（确认→登入→资源检查→标题自动点击→世界/月卡）仍未端到端实机验证。

## 2026-12-27 夜：每日刷取体力「自动最高（60精力/轮）」

- **现状核对**：v1.2.0 的原生每日任务页已有「固定次数 / 按精力自动」下拉与上限 `runs`（1–8），并非只缺 UI 入口；既有 `auto` 按条目实际领奖档 `cost`（30 或 60）计算 `min(runs, 可用//cost)`，固定条目先按实际成本预留、扣除 `reserve`、读数上限 240、未知读数计划 0。用户要的「自动判断最高轮次按六十精力算」与此不同，因此新增第三模式而不改旧 `auto`/`fixed` 语义。
- **`tasks/stamina_plan.py`**：`MODES=("fixed","auto","auto60")`，`AUTO60_COST=60`、`AUTO60_MAX_RUNS=4`；`normalize_entry` 接受 `auto60`（及 `auto_60`/`max60` 等别名）；新增 `auto60_runs(stamina,reserve)` 与 `budget_per_round(entry)`。`allocate` 中 `auto60` 忽略 `runs`，每轮占 60 规划额度、`planned=auto_left//60`，共享固定条目预留后的余量并按行序分配；行新增 `budget_cost`，结果新增 `planned_budget`。`planned_cost` 仍为真实预计扣费 `planned × cost`（30 档时与 `planned_budget` 不同）。`stats` 仅在用到时新增 `auto60` 计数，旧统计形状不变。
- **`tasks/training.py` / `tasks/runner.py`**：未知精力时 `auto60` 与 `auto` 一样按 0 安全回退；条目起跑与逐轮守卫的预算门槛对 `auto60` 用 60（即使领奖档为 30）；实际领奖仍传 `cost=30/60`，`claimed_costs`/`planned_cost`/结算核对按真实扣费。返回的条目含 `budget_cost`，汇总新增 `planned_budget`；`stamina_expected` 明示「自动最高（按60精力/轮预算，实际每轮 -cost，不设轮数上限）」。runner 对 `planned_runs`、战斗/领奖数与结算消耗的核对逻辑不变，因此实际少跑（次数/消耗不符）仍如实记 `mismatch`，安全跳过记 `skip`。
- **`gui/qt_app.py` + `sc/i18n_catalog.py`**：原生每日页模式下拉新增可见项「自动最高（60精力/轮）」；选中后「轮数」输入禁用并提示该模式不使用它；表格次数列显示「自动最高(60/轮)」、预计消耗按 4×实际领奖档上限显示；摘要显示自动最高条数/60 预算/实际仍按 30/60 档扣费；中英词条、提示与说明同步。配置保存 `mode="auto60"`，保留 `reserve`/`on_short`/`on_fail`，重启由 `plan_from_config → normalize_entry` 恢复；旧固定/自动行为与旧镜像不变。
- **可选 HTML**：`gui/web_daily_plan.py` 的宽松规范化与严格校验接受 `auto60`；`web/daily.js` 编辑器加同一选项（自动最高时禁用轮数）并补中英动态摘要/行文案。默认原生 Qt 六页不依赖 HTML。
- **离线回归**：新增 `tools/test_daily_round_auto_offline.py`：纯函数 0/59/60/119/120/…/239/240/溢出边界、reserve、30/60 档差异、余数、未知/禁用、固定优先与多自动行序优先级、配置往返；真实 `Trainer.run` 假 Live 循环核对 30/60 档实际轮次与扣费、`runs=1` 被忽略、运行中 59 精力（够 30 不够 60）停跑；`DailyRunner` 从临时配置读取 `auto60`，核对报告 expected/actual、自然恢复 +12 容差、运行中掉到 59 时如实 `mismatch`、0 轮 `skip`；真实离屏 `MainWindow` 可见下拉项/禁用轮数/摘要/表格/保存/重启恢复/旧模式兼容/英文；可选 HTML schema 往返。全部仅假 Live、临时配置，无真实点击/扣体。
- **未实机验证**：`auto60` 的真实游戏选档/领奖/跨条目与 OCR 时序仍属离线验证范围；未消耗任何真实精力、未改游戏资源或用户配置。

- `gui/qt_app.py`
  - `g_range` 只保留两项：`近 180 天`（data `"180"`，默认）与 `至今`（data `"all"`）。`_gacha_records()` 仍返回 `(hist, recs, days)`：`days is None` 表示至今、不设时间下限，其余为近 N 天；仍先对完整历史调用 `gacha.enrich()` 再按时间/卡池过滤，所以表内 `since` 不被时间窗截断。
  - `refresh_gacha()` 新增 `full_pity`：直接用 `hist["records"]` 中该池完整历史调用 `_gacha_pool_pity()`（原实现把时间筛选后的行传进去，会把窗口外的垫抽吃掉），用于统计卡 `g_pity` 与各池出金段头。至今时总抽数卡副标题为「存档共 {n} 条 · 至今（全部历史）」，近 180 天保持原格式；无记录提示区分全部/具体卡池 × 近 180 天/完整历史；无金色与无四/五星的占位文案也改为「当前范围内」。
  - 明细表标题由 `_card()` 的静态标题改为 `self.g_table_title`：全部卡池为「全部记录（按卡池分区）」，具体池为 `「{pool}」记录`；`_gacha_visible_sections` 在单池无记录时为空。`_set_gacha_pool()` 继续同步 `self.g_pool`、按钮 checked 后直接调用 `refresh_gacha()`；出金/高星布局清理重建和 `g_table` 行集都在同一同步刷新中完成。页脚改为说明「近 180 天 / 至今」及完整历史垫抽。
  - 链接结论：在 e36be84 工作区干净的隔离副本上，先用离屏 Qt 实际 `click()` 全部 5 个卡池页签，`g_pool`、checked 状态、`g_total`、`g_pity` 与 `g_table` 行数/名称/分区标题均即时变化；当前源码不存在联动断点。`clicked -> _set_gacha_pool -> refresh_gacha -> g_table` 是同步直连，无延迟信号或缓存。用户所见「下方不变」只可能来自改动前启动的旧进程/旧打包版本，或静态标题「全部记录」造成的误读（数据其实已变）；现已把标题随页签改为可区分的文本。源码运行需重启 GUI 才加载新代码，打包版需重新打包（本轮未改 `dist/`、未重启任何进程）。
- `sc/i18n_catalog.py`：补 `至今 / 存档共 {n} 条 · 至今（全部历史）/「{pool}」记录 / 三种无记录文案 / 范围内暂无金色记录 / 当前范围内还没有四/五星记录…` 及新页脚中英词条，移除不再出现的 7/30 天等旧词条。
- 测试：`tools/test_gui_actions_offline.py` 的抽卡用例覆盖两项下拉及 data、默认近 180 天、至今包含 200/250 天前旧记录、近 180 天只含窗口内记录、逐个页签点击后的 g_table 行/内容/分区标题/统计卡/出金段头/高星占位、完整历史垫抽不随窗口缩小、空存档、仅旧记录、每个空池的无记录文案、英文动态文案、导入按当前筛选刷新，以及选中单池/近 180 天时 JSON/CSV 导出仍为完整存档。
- 离线验证（2026-12-26，Windows 隔离副本，`PYTHONPATH=副本根`、`QT_QPA_PLATFORM=offscreen`、`D:\Python312\python.exe -X utf8 -B`）：`test_gui_actions_offline.py`（含新增/重写的 3 个抽卡用例）、`test_gui_i18n_offline.py`、`test_i18n_offline.py`、`test_gui_responsive_offline.py`、`test_gacha.py`、`test_gacha_icons.py`、`test_p0_offline.py`、`test_runner_offline.py`、`test_stamina_plan_offline.py`、`test_hotel_offline.py`、`test_vine_offline.py` 全部 exit 0（vine 的实机截图用例按脚本自身条件 SKIP）。
- 边界：时间筛选只影响抽卡页显示与统计，不改 `data/gacha_history.json`、导入导出与其它页面；测试全部用内存/临时目录假存档与临时 config，未触碰真实存档或用户配置。未做实机验证。

## 2026-12-26：历练多副本精力计划与按精力自动次数

- `tasks/stamina_plan.py`（新增，纯函数）：`normalize_entry` / `normalize_plan` / `plan_from_config` / `legacy_mirror` / `effective_stamina` / `auto_runs` / `allocate` / `stats`。`allocate` 预算规则：固定次数条目按顺序先占预算（整条够才排），自动条目只花 `max(0, 可用 - 固定总需求)` 的额度，按顺序 `min(runs 上限, 额度 // cost)`，余数保留；`effective_stamina = max(0, min(读数, 240) - reserve)`；读不到读数时固定条目保留旧次数、自动条目计划 0（`stamina_unknown`）。
- 配置：`sc/config.py` 的 `DAILY_DEFAULTS` 新增 `daily.stamina_plan = {version, entries, reserve, on_short, on_fail}`，默认一条「日常筹备·实战锻炼·一阶·单倍 30·固定 1 次」；`load()` 的 `_migrate_stamina()` 在原始文件没有 `stamina_plan` 时用旧 `daily.stamina` 迁移，之后始终把第 1 条镜像回旧字段（保留 `ensure_settings`），旧配置和其它读取 `daily.stamina` 的代码不受影响。`jobs/` 之外没有改 `config.json`。
- `tasks/training.py`：`Trainer.run(..., plan=None, start_stamina=None)` 统一走多条目循环；不传 `plan` 时把旧 `kind/stage/runs/cost/category` 包成一条固定计划，`results` 平铺结构、`claimed_costs`、`planned_cost`、`cost` 对旧测试保持兼容。每条目返回 `{index, category, kind, stage, mode, cost, runs_requested, planned, done, claimed, cost_settled, status, reason}`；`status` = ok/skipped/short/failed/stopped/disabled。执行前/每轮读精力并扣 reserve；`enter_battle` 返回 `no_stamina` 归为短缺，其余进入失败按 `on_fail`；战斗非 `finished`、回不到世界、领奖未 `claimed` 均失败并停止该条（默认 `on_fail=stop`，避免继续白耗）。自动条目启动时若当前画面/传入值都没有精力，会调用一次 `tasks.hub.read_stamina`（F2 → 历练页）再算；仍读不到就计划 0。
- `tasks/runner.py`：`expected_text("auto.stamina", plan)` 走 `stamina_expected`（单条固定且 reserve=0 时保留旧文案，含「精力 -N」；多条/自动显示条目摘要与策略）；`_run_stamina()` 读取 `daily.stamina_plan`（或迁移旧字段），把 `plan=...` 和 `start_stamina=before` 传给 `run_training`，以 `res["planned_runs"]/["planned_cost"]` 为预期核对 `finished`/`claim:claimed`/结算页 `claimed_costs`。计划轮数为 0 记 `skip`；有条目被 skip 但其余匹配记 `warn`（详情列条目原因）；有停止原因或次数/消耗不符记 `mismatch`。旧 mock 返回无 `planned_*` 时回落到旧 `runs*cost`。
- `gui/qt_app.py`：每日页「刷取体力」保留旧控件并新增 `tr_mode`（固定次数 / 按精力自动）、`tr_table`（#/分类/副本/阶数/领奖/次数/预计消耗）、`btn_tr_add/remove/up/down`、`tr_reserve`、`tr_on_short`、`tr_on_fail`、`tr_plan_summary`；`_tr_refresh_table/_tr_load_entry/_on_tr_add/_on_tr_remove/_on_tr_move/_on_daily_changed` 维护 `self._tr_entries`，`_collect_daily_plan()` 同时写 `stamina_plan` 与旧 `stamina` 镜像，`_load_daily_into_widgets()` 用 `plan_from_config` 读/迁移。控件随 `ck_auto` 联动禁用；`_update_stamina_plan_summary` 显示条数/固定自动统计/预计消耗/保留精力。`sc/i18n_catalog.py` 补全部新中英词条。
- 测试：新增 `tools/test_stamina_plan_offline.py`（纯规划：归一化/迁移、自动次数、余数/不足/满溢出/保留、固定+自动混合分配、禁用条目；配置迁移：仅旧字段、显式 plan 优先、空配置默认；Trainer：多条目顺序与预算、自动 0 次不进入、溢出钳制、on_short/on_fail skip/stop、读不到精力固定兼容/自动回退、领奖失败不再继续、全部禁用；runner：多条目 expected/actual、planned 0 skip、skip 条目 warn、结算消耗；GUI：真实控件新增/编辑/排序/删除/摘要/保留/策略/持久化/英文动态摘要与表头）。运行环境：隔离副本 `F:\bsp\_research\stamina-test`（排除 `config.json/.git/logs/shots/dist/build`），`PYTHONPATH=副本根`、`QT_QPA_PLATFORM=offscreen`。通过：`test_stamina_plan_offline.py`、`test_p0_offline.py`、`test_runner_offline.py`、`test_gui_actions_offline.py`、`test_gui_i18n_offline.py`、`test_i18n_offline.py`、`test_gui_responsive_offline.py`。
- 参考：BetterGI 自动秘境文档（刷到体力用尽、OCR 树脂不准所以建议留余量或设次数上限）https://www.bettergi.com/feats/task/domain.html ；March7thAssistant `power_plan` / `power_plan_keep` / `power_plan_continue` / `instance_names_challenge_count` 配置 https://github.com/moesnow/March7thAssistant/blob/main/assets/config/config.example.yaml ；StarRailAssistant「清体力：自由选择关卡、挑战次数、挑战顺序」https://github.com/Shasnow/StarRailAssistant 。详见 `docs/RESEARCH_STAMINA.md`。
- **未实机验证**（未消耗任何真实精力）：多条目真实切换（跨分类的进入/返回世界、行装整顿拖动/滚动）、F2 读取精力与 `before/after` 的时序、自动次数下的选阶/领奖识别、跨条目领奖衔接。建议实机脚本：先用只读的 F2 读取 + 只导航到选阶面板（不领取）的探针核对 2 个不同分类副本切换与精力读数；再在实机锁（`SP_ACTOR=stamina`）下用最低成本计划验证一次单倍 30 与一次双倍 60（总计约 90 精力），最后才验证 30+60 混合自动分配（按当前精力自动计算，可设置 `reserve` 避免耗尽）。任何实机前需与统筹确认并由 `tools/elev_run.py` 获取互斥锁。

## 2026-12-26：红藤秘弈角色切换与按角色策略

- `tasks/vine.py`
  - 角色表：`ROLE_ORDER`、`ROLE_INFO`（`hand`/`slots`/`focus`/`min_buy`/`passive`/`drop`/`boost`/`weaken`/`clue_saver`）。`role_from_passive(text)` 用被动说明的子串组识别，顺序为阿芙→劳伦→边沁→尔阁→库拉蒂→红蔷薇（避免边沁“额外线索”、库拉蒂锁定说明里的“红蔷薇难度V”误判）；`role_from_text(passive, full)` 被动优先、全页角色名兜底。
  - `VineAuto(role=DEFAULT_ROLE)`：`role_info` / `hand_size` / `max_informants` 属性；`do_shop` 按角色槽位与偏好调用 `plan_shop_actions(..., max_informants=, role=)`；`play()` 把 `clue_saver` 传给 `choose_action`。
  - `choose_action(..., clue_saver=False)`：边沁在 `discards==1 and plays>=2 and val>=floor(quota*0.85)` 时改为出牌，其余分支保持原逻辑（全部旧断言不变）。
  - 手牌几何：`_hand_span(frame)` 取白卡水平范围；`_hand_xs` 对 8 张返回实机标定 `CARD_XS`，对 10 张（尔阁）用 `(right-86-left)/9` 反推步进并校验 58~80px，超界回退 `HAND_XS_10`；`_slots` 按 `self.hand_size` 与可见条宽 `vis_w` 检测上沿（8 张 need=60、10 张 need=45），`read_hand` / `_select` 的张数检查改为 `!= self.hand_size`。
  - 大厅：`_read_role_passive(frame)`（基准帧 ROI (100,236)-(484,466)）、`lobby_role()`、`is_lobby(text)`（不能用“回合”一刀切排除：阿芙/边沁被动含“每回合/回合结束”，改用“回合 n/m”正则与具体页面词）、`_click_role_arrow()`（右侧 OCR `E/>E` 优先，`ROLE_NEXT_XY=(1480,427)` 兜底）、`switch_role(target, max_clicks=8)`。
  - `run_vine(..., role=DEFAULT_ROLE)`：非法角色直接返回 `bad_role`；每轮在确认是角色大厅时先切换并复核，失败返回 `role_<reason>`（`locked`/`unreadable`/`not_found`）；结果 dict 多 `role` 状态。`_FakeLoopVine` 工厂兼容 `role=` 关键字（`tools/test_vine_offline.py`）。
- 入口：`tasks/runner.py` 读取 `plan["vine"]["role"]` 传给 `run_vine` 并显示在预期/实际；`gui/qt_app.py` 红藤行新增 `cb_vine_role`（选项来自 `tasks.vine.ROLE_ORDER`），加载/保存 `daily.vine.role`，加入可选联动；`main.py` 增加 `--role`（默认红蔷薇）；`config.json` 默认 `"role": "红蔷薇"`；`sc/i18n_catalog.py` 补 6 个角色英文名与下拉提示。
- 测试：`tools/test_vine_offline.py` 新增 `check_roles_offline()`（6 角色被动识别、锁定说明不误认、全页兜底、劳伦/库拉蒂/阿芙/尔阁购买过滤、尔阁 min_buy、边沁省弃牌、10 张合成白卡帧槽位、8 张槽位保持、大厅判定含“回合”被动、箭头切换/已到位/锁定状态机、>E OCR 定位、未知角色拒绝）；`tools/test_gui_actions_offline.py` 补角色下拉保存、配置落盘与新窗口恢复；`test_gui_i18n_offline.py`、`test_runner_offline.py`、`test_gui_actions_offline.py` 通过。
- 大厅实测：`tools/job_vine_roles_lobby.py`（只在大厅：循环一圈记录角色/解锁、用正式 `switch_role` 切一个已解锁角色再切回、退出回世界，不点挑战）。2026-12-26 02:17–02:20（游戏 1.0.1.21，`tools/elev_run.py` + 实机锁）通过：当前红蔷薇（已通关 5/8）；6 角色全部识别为已解锁并循环；切阿芙 1 击成功、切回红蔷薇 5 击成功；退出回大世界、原角色恢复。日志 `logs/elev_job_vine_roles_lobby.log`；截图 `shots/vine_role_lobby_00.png`、`shots/vine_role_switched_alf.png`、`shots/vine_role_final.png`。`>E` OCR 未单独命中，走 `ROLE_NEXT_XY=(1480,427)` 兜底成功。此前 01:51 窗口被遮挡、02:00–02:13 游戏网络断开后不响应合成输入，均由统筹重启游戏排除，未向错误窗口发点击。
- 诊断脚本（临时，可删）：`tools/job_vine_probe_menu.py`、`tools/job_vine_probe_input.py`、`tools/job_vine_probe_input2.py`。
- **待实机复核**：尔阁 10 张手牌的实际几何与选牌上沿；阿芙/劳伦/边沁/尔阁/库拉蒂在对局中的商店购买与胜率。
- 已知限制（未做）：难度/关卡选择、商店刷新、火漆/卡牌版本计分、从界面重读已持有知情者、阿芙 3 次出牌的专项模拟评估（当前沿用‘配额=需求/剩余出牌’公式）。

## 2026-12-26 凌晨：抽卡页按卡池分区、补高高星素材

- `gui/qt_app.py`
  - 卡池下拉框改为 5 个可选中页签（`全部卡池` + `tasks.gacha.BANNERS` 的四池）；当前值存在 `self.g_pool`，页签在 `self.g_pool_btns`。卡池顺序直接复用 `gacha.BANNERS`，新增池时只在采集端改一处。
  - 移除 `g_type` 和「类型」列；`self.g_range` 改为 `7 / 30 / 180` 天，默认 180。`_gacha_records()` 返回 `(hist, recs, days)`；先对完整历史 `gacha.enrich()` 再截时间，所以出金条的 `since` 仍按完整池历史计算，不被时间窗截断。
  - `refresh_gacha()` 统一按 `banner` 分组：全部卡池时只取有记录的池，出金区每组一个 `GachaChart`，高星区每组一个标题 + 最近高星，明细表在有记录的池前插入跨列的分区标题行；单池页签不再插入标题行。
  - `GachaChart` 去掉最多 12 行的限制，按行数动态定高；每行第一行显示名称、第二行显示出金日期时间；平均线/均值改为每池独立。
  - 全部卡池时 `g_pity` 显示「分池」，避免把不同池的垫抽误相加；各池实际垫抽在出金段头与明细里。单池页签仍显示数值。
  - 页面内容超过窗口高度，`_page_gacha()` 现在返回 `_scroll_page()` 滚动页；明细表固定约 330px 高并在表内滚动，表头在离屏渲染下也使用不透明的 `#151a21`。
  - 新增 `_set_gacha_pool()`、`_gacha_pool_pity()`、`_clear_gacha_layout()`、`_gacha_group_head()`、`_gacha_table_row()` 供页签与分组刷新复用。
  - 新增页签、分组、180 天、出金日期等中英词条在 `sc/i18n_catalog.py`。
- 素材：`data/gacha_icons.json` 增加 `劳伦 -> char_laolun.jpg`、`骑士精神之谜 -> motive_qishijingshen.jpg`、`青春期之谜 -> motive_qingchunqi.jpg`，并记录 B 站官方视频来源；`tools/prepare_gacha_icons.py` 把四个动机卡面统一成 `MOTIVE_SOURCES` 配置（显示名、输出文件、封面 URL、裁剪框），再生成 128px JPEG。
- 测试：`tools/test_gacha_icons.py` 增加上述名字的解析断言；`tools/test_gui_actions_offline.py` 覆盖 5 页签、全部卡池的分区标题行（含 `columnSpan`）、单池无标题行、180 天截止（200 天前的记录只存不显示）、时间筛选、出金图分池和每池垫抽。`tools/preview_gacha_ui.py` 用离屏渲染生成 1600×1050 截图，检查全部卡池和单池布局。
- 边界：180 天限制只作用于抽卡页显示/统计，`data/gacha_history.json`、JSON/CSV 导出仍保留全部历史；`type` 字段只是不再显示。素材当时标注为官方公开物料（官方性与授权链未核实），权利归原权利人（Elementa/乐元素），仅本地展示。

## 2026-12-26 凌晨：破幕记录新增识别

- `tasks/gacha.py`
  - `merge_records_ex()` 返回 `(history, added, new_records)`；保留每个新增记录的 `n`（同名同秒的第 n 条），经受 `fix_names()` 重新计算 key 后再过滤掉被合并的条目。`merge_records()` 仍返回 `(history, added)`。
  - `group_new_pulls()` 按 `(time, banner)` 分组：组里 1 条=`single`（单抽），10 条=`ten`（十连），其余=`unknown`；真实历史里确认十连的 10 条记录共享同一秒。
  - `recognize_new_pulls(old_count, new_records)` 包装分组、汇总和报告：空旧档时 `first_sync` 只入库不推断；本次无新增为 `none`；报告头显示「组数 / 条数（单抽、十连、未识别）」，默认最多展开 60 组。
  - `scan_gacha()` 是新的详细入口，返回 `new_records` / `new_groups` / `new_mode` / `new_kinds` / `new_report` 等；`run_gacha()` 只是兼容包装，仍返回 `(added, history)`。扫描完成后日志直接打出新增识别结果。
  - `GachaScraper.next_page()` 增加一次重试；若页码被读成非当前页则不再点击，避免越页。
- 接入：GUI `do_gacha()` 改调 `scan_gacha()`，成功后在抽卡页顶部显示汇总、明细进日志；`daily.py::collect_gacha()` 改用 `merge_records_ex()` + `recognize_new_pulls()`。GUI 的新增汇总静态文案已加入中英词条。
- 已知边界（不是 bug）：破幕记录页本身写明查询约有 1 小时延迟；表格只有类型/名称/破幕类型/时间，没有「是否首次获得」，也没有单抽/十连标识。单抽/十连只能是按同池同秒条数推断；一页 OCR 漏掉一条十连会落入「未识别」，不硬判。
- 实机只读验证（2026-12-26 00:57–00:59，`tools/job_gacha_new_verify.py`；用临时存档副本，正式 `data/gacha_history.json` MD5 前后一致）：旧档 196 条 → 读 247 行 → 新增 55 条 → **46 组（单抽 45、十连 1、未识别 0）**。真实十连：`2026-12-25 00:39:32 · 固定剧目`（10 条，含 咯队长、汀思黎）。验证时限时独白停在 6/7 页，重试一次仍翻不过去（未能确认是页码 OCR 误读还是末页/点击问题），新增识别基于已读取页；正式存档未更新，保留 196 条以便用户下次刷新看到新增。结果 `logs/gacha_new_verify_result.json`。
- 测试：`tools/test_gacha.py`（merge_ex、同秒分组、单抽/十连/未识别、首次建库、跨池不混、汇总报告）全过；`tools/test_gui_actions_offline.py`（新增汇总渲染）与 `tools/test_gui_i18n_offline.py` 全过；隔离配置下 `tools/test_p0_offline.py` 全过。对当前用户 config 直接跑 P0 仍有既有的 2 条默认值断言（实战锻炼/一阶 vs 配置中的动机分析/auto），与本改动无关。
- 本次未做自动抽取，也未消耗任何抽卡道具；`daily.py` 的新增识别属于旧 `run_daily` 流程，当前 GUI 新每日计划未包含抽卡。

## 2026-12-26 凌晨：点击后的等待缩短

- 训练：`Trainer.wait_until` 默认轮询从 0.8s 调到 0.25s；去掉点副本卡片/分类/选阶后没有必要的固定等待，选阶改成直接等标题出现。`goto_todo_lilian` 用 `_click_text_until` 等页签/分类出现即点，合并了原先「等整页 OCR 一次、再 OCR 找字」的两轮。
- 战后：`run()` 不再自动调用 4 连拍 `settle_observe`；`AutoFight` 新增可选 `finish_on_done=True`，只在带「击败 n/n」目标的战斗（历练）里用目标数满 + 倒计时消失立即结束。默认关闭；旅馆仍走 12s 空窗，避免 boss 入场被误判 finished。
- 每日：`daily.wait_text_any()` 轮询页面标记；商店、漫游、签到、十四日推演、城中大事、侦探行令、抽卡等待中的 1–3s 固定等待改为条件轮询或缩短；邮件入口保留原有 2.2s 等待（无稳定通用标题词）。
- 验证：`python tools/test_p0_offline.py`（隔离配置）全过，`tools/test_fightdsl.py` 全过。2026-12-26 00:02–00:05 管理员作业 `tools/job_train_wait_probe.py` 做无消耗实机计时：只到动机分析选阶面板后 ESC，未领奖/未战斗；第一版 37.41s，合并等页签即点后 **33.98s**，其中待办事项/选分类段 11.72→8.99s。此前同起点到选阶面板约 35s（42.41s 是再点「进入历练」并等到战斗 HUD 的整段，不能直接比较）。日志 `logs/train_wait_probe.json`。
- 实机完整 1 轮（00:15:35–00:17:14，动机分析·auto，x30，消耗 30 精力）：结果 `['finished', 'claim:claimed']`，总 99.1s。分阶段耗时：首次进入 `enter_battle` 32.61s、战斗 28.69s（10/10 时日志「击败目标已满 10/10 → 结束战斗」直接返回，未等 12s 空窗）、战后回世界 4.11s（`settle_observe` 未调用）、领奖重进 30.99s、`claim_reward` 8.53s；领奖前面板精力 66，结算页消耗 30，最终回到世界。日志/结果见 `logs/train_full_verify_result.json`。
- 每日免费步骤实机（旧版 `run_daily` 的 mail/signin/fourteen/store/detective）：无异常，158s；邮件 43.8s、签到 26.1s（含回退十四日）、十四日 17.4s（重复一次）、商店 14.5s、侦探行令 56.4s；精力 36→37（未消耗），最终回世界；`logs/daily_free_verify_result.json`。
- 当前配置新每日计划为启动 + 自动日常 2 轮×60=120 精力；当前实机 37 精力，无法跑该计划或多轮（x30 两轮也需 60）。未用恢复道具，未跑 Gift/城中漫游奖励。
- 仍未实机复核：当前配置新每日计划（120 精力）与多轮。运行中的 GUI 仍是旧进程，需重启。

## 2026-12-25 上午：红藤小丑牌式策略与采集定位研究

- **红藤**：`tasks/vine.py` 增加 `score5(..., informants=, informant_values=, discards=, plays=, levels=)`、33 项 `INFORMANT_DEFS`、永久成长更新、`plan_shop_actions`；`read_shop_offers` 解析标题/描述/价格，`do_shop` 优先买知情者再买非散证升级；`VineAuto.reset_run` 重置状态；修复商店描述含「弃牌」被误判手牌（`is_hand_buttons`）；
  - 实机 09:13–09:29 一局第 8 回合成功：6/6、30000、消耗 30、空闲行程 266→236；前半段停在商店后续跑。日志 `logs/elev_job_vine_informant_test.log`、`logs/elev_job_vine_continue.log`。
  - 新测试在 `tools/test_vine_offline.py`（知情者计分、二进/双射、商店计划、商店文本误判等）。后续仍应力争用最新代码从开局完整跑一局（本次两段之间存在进程重启，续跑时人工 seed 了长风之冠）；购买后的线索滚动动画修正也需要下一局实机复核。
- **采集**：阅读 BetterGI `AutoPathing`/`AutoTrackPath` 源码，采用「小地图局部定位优先、失败/跳变回退大地图」思路；新增 `GatherCollector._locate_fast` 与 `RouteRunner(fast, recalibrate)`，`run_routes` 可选透传（默认关闭）。原因：实机相机跟随导致 W 世界方向在几分钟内改变，单次标定的长路线会走偏。测试见 `test_gather_offline.py`/`test_routes_offline.py`。
  - 用 B 站白砂/小罐螺视频帧做地图/小地图 SIFT 反查，确认白砂目标在教堂南区屋顶，小罐螺视频点约 (3585,3705) 不在 Gucia 403 节点中；按该坐标实机从 TP0401 走到 (约 3633,3717)，画面地标相符但 F 无拾取。**未写成预设。**
  - 09:32–09:44 用新导航走桥前区树篱侧 GM0207/0210/0209/0206/0204：7/7 路径点到达、0/5 拾取（764 秒），排除这些 2D 点可直接按 F；未保存新路线。
  - 视频评论确认金色=小罐螺；88s 帧金色光点在临河区约 (3585,3705) 的 PHARMACIE 庭院。09:57–10:12 试走 TP0401→该庭院，仅 1/4 个 goto 点到达，在 (3614,3704) 后被墙/花坛挡住（855 秒）；研究脚本收尾的 `Live._to_world` 调用错误导致未截图/F 拾取，不影响导航失败结论。未新增路线。
  - 详见 `docs/RESEARCH_GATHER.md` 第 0 节、`docs/GATHER_ROUTES_STATUS.md`。
- **参考**：BetterGI `babalae/better-genshin-impact`（只阅读源码/数据模型，未复制代码）；MaaSilverPalace 的知情者目录（只核对名称/效果语义，未复制 AGPL 代码）。

## 2026-12-25 夜间实机记录

- **希尔伯特旅馆**：
  - 02:05 从大厅续订 12/24 留下的 11/12 存档；最终确认 11/12 房间是 24 敌战斗，清完后走唯一「首领战斗」门进入 12/12，最终 boss（约 6988 血）约 35 秒击破；`交互后结算本局` → 退房离店。
  - 修复两处实机 bug：① 续订后角色离沙漏数米，左侧目标「开启战斗」被误当成 F 提示，反复按 F 不开战；`_start_prompt` 现要求两次命中或屏幕中/右部命中，并自动 W 一步走近。② 12/12 结算页含「获得礼宾卡 12」，旧弹窗判断一直点空白；新增 `_is_summary` 并在弹窗分支前处理，`classify`/`parse_settlement` 识别「退房离店」。
  - 完整结算并 F2 复核：周积分 **990→1490（+500）**；结算页 +500/+50/+100、催化剂 5、礼宾卡 12、纪念品 1。回世界/层级页正常。
  - 暂停→「保留进度」实测会保存并返回层级页（约 70 秒，仍显示续订/终止）；用于先退出当前房间修复 bug，再续订成功。
  - 层级页表：摩登时代 I +500（等级30）/ II +1,000（等级40，积分+150、印章+80）；辉煌岁月 I +200（等级20）/ II +500（等级30）；窃语与秘辛仅 I 解锁；III/IV 带锁。三个层级是开始页面右下角的三个选择，分别有首通奖励。
  - **难度 II 结果**：第一次（02:21–02:42）跑到 12/12 最终 boss；由于 boss 入场/加载只 3.5 秒无战斗 HUD，AutoFight 返回 finished，run_hotel 18 秒 unknown 后 ESC 结算，获得 **+900（1490→2390）**，没有打赢 boss。随后把 AutoFight 的“离战后确认”等待从 3.5 秒调到 12 秒，把 run_hotel unknown 容忍从 18 调到 60。
  - 第二次（02:43–03:11，约 28 分钟）12/12 完整通关，最终 boss 约 3 分 25 秒；结算退房离店后 F2 复核 **2390→3000**（名义 +1,000，封顶只入账 +610）。03:12 F2 再次确认 **3000/3000**，本周打满；截图 `shots/weekly_final.png`。日志：`logs/elev_job_hotel_prod_diff2.log`、`logs/elev_job_hotel_prod_diff2_run2.log`。
  - 补给房（4/10 层）免费回血桌已沿用；NPC「购买」未点。住宿激励：难度 II 层级页有奖励预览，且第 5 层清完后选门房会显示「（可选）消耗精力换取奖励 / 住宿激励」可选门（02:30:05 实测）；自动化不进入该门，未兑换。两者为待补测项。
- **地产**（详见 `tasks/rewards.py` / 文档）：
  - 定时收益必须用**手柄 Y**（键盘 Y/鼠标点徽标不可靠），领取后「当前可领取」→「mm:ss后可领取收益」；`rewards.estate_claim` 改为 Y 优先 + 鼠标徽标兜底并核对 UI。
  - 右上圆形 X 2/2 打开「协助总览」：倒计时中按 A 会警告「召回协助角色将中止协助，无法获得奖励」，必须 B 取消；自动化探测后取消，不提前召回。主页面有「协助完成，可领取奖励」时可领取；倒计时约至 11:36，尚未实测到完成态领取。
  - 01:52 实测：Y 领取成功 + X 探测协助（倒计时 09:43:54）→ B 取消 → 安全回世界/菜单。
  - 新增 `tools/test_estate_offline.py`；`daily.claim_estate` 与旧 `estate.claim_estate` 委托同一实现。
- **咖啡工坊**：01:37–01:39 第 7 关「理论与实践」实机 42 单、结算 20,000，领取消耗 20 空闲行程（281→261），回大厅；控火/奶泡正常。增加 `CoffeeRunner.select_stage(stage)` 与 `run_coffee(..., stage=1..7)`（左侧行选择 + 右侧标题核对，默认 None）；逐关点击探针已验证标题切换，尚未整局复跑指定关卡路径。各关标题旁消耗数字实测为 4/4/6/6/15/15/20。
- **红藤秘弈**：01:41–01:51 实机一局（时长约 10 分钟），现有策略层只买牌型升级，最终竞秘失败（最后可见画面为 回合 6/8、我方 683 对 2000）。失败页有 3/3 道具、可能 15,000、消耗 15；领取后空闲行程 262→247 并核对成功。胜率低，未改策略。
- **采集**：01:53–02:03 测试 GM0201（TP0201，最接近 2.8–3.2m，F 无提示）和 GM0527（TP0501，最接近 1.6m，F 无提示）；加上旧路线 0/3；均未拾取，未新增路线。详细表格见 `docs/GATHER_ROUTES_STATUS.md` 第 0 节。
- **离线测试**：`test_hotel_offline.py` 增补 sandglass 启动提示、退房离店 summary、`_is_summary`；`test_estate_offline.py` 新增；`test_runner_offline.py`、`test_coffee_offline.py`、`test_routes_offline.py` 等继续通过。这是本轮修改后的基线。

## 2026-12-25 晚：历练寻路改 W 小步（实机）

- 现状问题：开局快速移动落地后先按 F，再用沙漏模板多尺度找并居中，之后 0.08s W 小步；战后更是在原地 F/S/W + 模板扫视角，失败才回退菜单重进。2026-12-25 22:19 那轮第 1 轮战后约 2 分钟原地/模板无果，回退菜单重进才成功；第 2 轮约 4 分钟最终 `no_panel`。
- 处理：`Trainer` 新增 `_walk_steps_to_prompt` / `walk_to_hourglass_panel` / `_open_hourglass_panel`。快速移动落地后直接用 0.2s W 小步 + OCR 找「开启历练/领取奖励」，见提示按 F，最多 8 小步；失败才回退原有模板/转视角 `approach_hourglass_and_press_f`。战后领奖不再调用旧 `claim_after_battle`，直接 `enter_battle(claim_only=True)` 走菜单 → 同一副本 → 快速移动 → W 小步 + F。`claim_reward` 返回 False 时中止并返回 `claim_failed`。
- 实机：22:45 `动机分析` 快速移动落地后 W×1 出现提示，F 打开选阶面板；23:02–23:05 开一轮（W×2 开选阶，auto 四阶，10/10，`fight=75.57s`），回世界后重新传送，W×1 出现「领取奖励」，F 打开领奖面板（114/240），战后领奖路线 42.9s。测试用 ProbeTrainer 拦截 `claim_reward`，只截图/记录，未点选或领取，面板已 ESC 关闭，`领取奖励` 提示仍留在世界。
- 测试：`tools/test_p0_offline.py` 的 [4b]/[4c] 训练寻路用例通过；在默认配置隔离环境下整个 `test_p0_offline` 通过。直接使用当前用户 config 运行时，有 2 条既有的 GUI 默认值断言（期望 实战锻炼/一阶，当前为 动机分析/auto）不通过，与本改动无关。
- 现场注意：本次验证用直接脚本加载了新代码；当时正在运行的 CSP GUI（21:57 启动）仍是旧代码，需要重启 GUI 才会生效。截图为 `shots/postbattle_claim_panel_230527.png`，结果为 `logs/postbattle_walktest_result.json`。

## 环境

- Windows 10 / 11 64 位，Python 3.12（64 位）。
- 依赖见根目录 `requirements.txt`：

```bat
python -m pip install -r requirements.txt
```

- 游戏需以管理员权限运行；源码 GUI 用 `gui.bat` 启动（请求管理员），或从管理员终端运行 `pythonw gui\qt_app.py`。
- 首次运行会生成 `logs/`、`shots/`、`config.json`（均已 `.gitignore`，不提交）。
- 个人抽卡存档 `data/gacha_history.json` **不提交、不进公开包、不进自检硬性要求**。

## 目录结构

```
main.py                       CLI 入口
gui_launcher.py               EXE / --selftest 入口
gui/
  qt_app.py                   PySide6 主界面与全部交互
  qt_i18n.py                  静态控件双语转换
sc/
  game.py, w32.py, live.py    游戏窗口/截图/输入/OCR 封装
  actions.py, screens.py      画面识别、安全点击、OCR 归一化
  config.py, stop.py, hotkey.py, logbus.py, shots_cleanup.py
  i18n.py, i18n_catalog.py    界面双语
  game_lang.py                英文游戏 OCR → 中文规范标签
  routelib.py, worldmap.py    路线读写/站点选点/地图 SIFT 定位与投影
  mapsite.py, gucia.py, minimap.py, record.py, macro.py, ...
  vision.py, fightdsl.py, gp.py, uikit.py, padnav.py
tasks/
  daily.py, training.py, roaming.py, todo.py, gift.py, estate.py, teleport.py
  gacha.py, gather.py, gather_route.py, combat.py, combat_oksp.py, autofight.py
  vine.py, coffee.py, game_settings.py, launch.py, launch_task.py
  hotel.py, hub.py, runner.py, rewards.py     v0.2: 旅馆/F2 待办/每日流程与核对
routes/mistletoe_bridgehead.json   内置采集路线
data/                       地图、点位、图标映射、战斗策略（不含个人抽卡历史）
templates/                  画面识别模板
vendor/vgamepad-0.2.0       虚拟手柄（MIT，保留 LICENSE）
vendor/oksp_ref             简化战斗参考模板/权重（见 CREDITS）
gui/assets/                 图标、背景、抽卡缩略图
docs/                       用户文档、图片与本开发说明
tools/                      测试与开发脚本
ConvenientSilverPalace.spec PyInstaller 打包配置
```

## 架构概览

1. `Game`/`Live` 负责找到 `SilverPalace` 窗口、按 BASE 1538×870 归一化截图，并把基准坐标按实际窗口尺寸换算成屏幕坐标。
2. 每次发送输入/截图前 `ensure_foreground()` 会确认游戏在前台；不是前台时尝试切回，失败就抛错中止，避免输入落到其他窗口。
3. `Actions` 提供 OCR、文本查找与白名单点击（`safe_click_text` 只接受完整按钮词，降低误点风险）。
4. `gui/qt_app.py` 是六页外壳（概览/每日任务/抽卡记录/独立任务/日志/设置）。「每日任务」页只负责收集勾选/参数并渲染状态表；真正的流程在 `tasks/runner.py`。
5. `tasks/runner.py`（`DailyRunner`）按 `enabled_items(plan)` 顺序执行步骤，发出 `start/update/result/done` 事件（GUI 状态表 & 底部状态栏消费），每项对比预期与实际；写 `logs/daily_*.md/json` 报告。`tasks/hub.py` 封装 F2 待办页（页签、精力读取、旅馆每周积分）；`tasks/rewards.py` 封装地产与 F2 城中漫游奖励领取；`tasks/hotel.py` 是希尔伯特旅馆状态机。
6. `tasks/training.py` 返回 `claimed_costs`（结算页 OCR 的「消耗：N」）；`DailyRunner` 以它核对精力消耗，原始精力前后值只作为附带信息（自然恢复会改变读数）。
7. `sc/routelib.py` 管理路线 JSON 与站点数据；`tasks/gather_route.py` 回放预设（地图对齐 → 拖动寻找图钉 → 传送 → 闭环走位 → F 拾取）；结果逐路线返回 expected/collected 供 GUI 标红。
8. 后台状态轮询在独立线程中只做模板匹配；中文/异分辨率下若模板未命中，再用右下角 HUD 的局部 OCR（约 0.3 秒）识别世界画面，不阻塞界面。

## 运行与自检

```bat
python main.py selftest
python main.py daily --dry
python main.py routes
python main.py route_run mistletoe_bridgehead --dry
```

`gui_launcher.py --selftest`（冻结后使用 `ConvenientSilverPalace.exe --selftest`）只做导入、资源、OCR 和双语/路线自检并写 `logs/exe_selftest.txt`，不启动界面、不操作游戏。

## 自动测试

大多数测试为纯离线，不发送游戏输入；Qt 测试使用 offscreen 模式。以下测试在公开仓库内可直接运行：

```bat
set PYTHONPATH=%CD%
python tools/test_i18n_offline.py
python tools/test_routes_offline.py
python tools/test_gui_i18n_offline.py
python tools/test_gui_responsive_offline.py
python tools/test_gui_actions_offline.py
python tools/test_gather_offline.py
python tools/test_gucia_offline.py
python tools/test_worldmap_offline.py
python tools/test_minimap_offline.py
python tools/test_map_waypoint.py
python tools/test_p0_offline.py
python tools/test_vine_offline.py
python tools/test_todo.py
python tools/test_fast100.py
python tools/test_gacha_icons.py
python tools/test_screens_focus.py
python tools/test_fightdsl.py
python tools/test_runner_offline.py
python tools/test_gui_actions_offline.py
python tools/test_gui_i18n_offline.py
python tools/test_gui_responsive_offline.py
```

说明：

- 依赖本机实机截图/日志的测试会在缺少素材时自动跳过对应断言；纯函数与合成数据测试仍会执行。
- 公开仓库不包含 `shots/`、`logs/`、个人抽卡历史与 Gucia Library 数据。
- `tools/test_runner_offline.py`（v0.2）覆盖每日流程分发顺序、结果核对（完成/跳过/不符）、结算消耗与自然恢复、干跑、旅馆解析器。
- `tools/test_gui_actions_offline.py` 用真实 Qt 控件检查六页导航、每日任务勾选/参数持久化、父项门控、运行/干跑/单项分发、状态表与红色不符、独立任务采集结果标红、抽卡导入导出、设置与日志筛选。
- `tools/test_gui_i18n_offline.py` 检查英文界面无漏翻中文（含状态表动态文本）。
- `tools/test_gui_responsive_offline.py` 检验慢检测（0.4 秒）时界面定时器仍能在约 30 毫秒触发。

开发机上的额外测试夹具脚本（`job_*.py` 等）不随公开仓库分发。

## 实机验证记录（v0.2 开发中，2026-12-23 04:00 重置后）

- **希尔伯特旅馆**（04:29–04:32）：F2 → 旅馆页签读 80/3000 → 卡片 → 大厅 → 摩登时代层级 → 推荐搭档应用第 2 套（4 人）→ 登记入住 → 房间 1 战斗（简化模式 6/6）→ 催化剂/礼宾卡选中间卡 → 达到 1 间 → ESC → 退出战斗 → 确认 → 结算（每周报酬 +40、积分兑换 +10）→ 退出 → 右上角返回两次回大世界 → F2 旅馆页读 120/3000。**每周积分 80→120，用时 215.9s**。跨房间找门未验证。
- **地产**（04:33）：ESC 菜单 → 地产 → 「当前可领取」→ 领取成功（徽标消失/倒计时）。
- **F2 城中漫游**（04:34）：F2 → 城中漫游，领取 1 个已完成任务奖励、20 档活跃礼包；活跃度 0→50。页面任务：累计消耗 150 精力 / 释放 3 次绝技 / 送出 1 份礼物 / 通关 1 次希尔伯特旅馆 / 获取 3 个采集物。
- **送礼**（04:35）：同谋 → 上次档案 → 赠礼 → 事务所对话 → 礼物面板；选最低默契「永生花束 +200」，可接受次数 3→2，成功（82.8s）。
- **精力读取**：F2 的「城中漫游」页签不显示精力，「历练」页签右上角才显示 `X/240`；`hub.read_stamina` 切到历练页签读取。实测 144。
- **刷取体力**（04:39–04:43）：`DailyRunner` 单项 stamina：日常筹备·实战锻炼·一阶 ×1；简化战斗 10/10，战后原地领奖未打开面板（后退/走回/转视角兜底失败），自动回退菜单重进领奖成功；结算页「消耗：30」，结果 `['finished','claim:claimed']`。原始精力 144→115（自然恢复 +1），现以结算页消耗为准，不再误报。
- **采集路线**（04:45–04:48）：金枝槲寄生·桥前区传送/拖动/走位 3/3 路径点到达；3 个节点均未出现拾取提示（0/3，节点未刷新）；结果 expected 3 / collected 0 → 标红。

**晚间研究（20:08–21:01）**：旅馆肉鸽完整研究见 [`RESEARCH_HOTEL.md`](RESEARCH_HOTEL.md)。实机从摩登时代 难度 I 打到第 3 层：第 1 层按 F 开启简化战斗 → 选催化剂/礼宾卡 → 第 1 层门标签「战斗」，暂停菜单「脱离卡死」重置后正对门，直走进入第 2 层；第 2 层因长时间离开失败，失败页「重新挑战」恢复，走到沙漏按 F 战斗通过；第 2 层后的门同时有「战斗」「随机事件」标签，横移 0.7 秒后前进进入事件房（3/12，NPC 需靠近交互）。在事件房暂停 → 退出战斗 → 确认 → 住宿中止；进度计 2/12，周积分 120→170（+50），F2 复核 170/3000。结算页 OCR 的 +20 与周积分差 +50 不一致，后续需修正。

**夜间补充（22:50–00:04）**：日常筹备·动机分析·一阶此前因没有「快速移动」返回 `no_quickmove`；手动解锁后，单项 `stamina` 实机跑通：战斗 10/10、领奖 1/1、结算页确认消耗 30 精力。逐个打开 4 类 24 个普通副本地图核对：20 个有「快速移动」，仅资金筹集、腐化实验、狼王的狩猎、滚石的炮火只有「前往 / 追踪」。发现并修复两处选卡问题：多行网格中「前往」会错配到上一行副本（如选重力实验却进燃烧实验）；行装整顿实际是 8 张横向卡片、可左右拖动，腐化实验按钮还会被列表视口裁切。`DUNGEONS` 20→24，新增离线回归用例；所选目标未解锁时仍由运行时 `no_quickmove` 兜底。

**清晨旅馆复测（2026-12-24 05:39–06:31）**：用打包版用户客户端配置并点击「开始每日任务」验证 12 间 ×5 次旅馆计划。启动器与进入世界正常；首轮 05:43:28 进入简化自动战斗后，监测端启动的只读截图任务可能抢过焦点，导致「按住左键」状态丢失、角色只化解不出手，随后角色死亡/超时，客户端 05:46:09 报「旅馆异常：无法把游戏窗口切到前台，已停止发送输入」，本次 0 进度。此现象提醒：**战斗中不要启动会切换前台的作业**，只读截图/OCR 也可能干扰按键保持。
- 不打断战斗时手工实测：`AutoFight.run_simple` 可清完第 1、2 间（第 1 间 6/6 约 1 分 55 秒；第 2 间 6/6 约 2 分 45 秒）；战斗结束后仍是 催化剂选择 → 礼宾卡选择 → 选门。
- 选门需要实际操作：`ESC → 脱离卡死` 会重置到门厅并回正视角；第 2 间后的门厅同时有「战斗」「随机事件」门（门标签 x 坐标可作反馈）。用 A/D 横移把「战斗」标签移到屏幕中心线附近，再 W 前进可进入下一间；实测进入了第 3 间并直接触发 0/8 战斗。A/D 会让门标 x 大幅跳动（0.35 秒约 180–400px），简单连续闭环会在中心线两侧来回振荡，需要更稳的短脉冲/视觉门检测。
- **生命值跨房间保留**：进第 3 间时仍是 20/692，且进入后未操作很快战斗失败；失败页需点「终止并结算」→「确认」→ 住宿中止 →「退出」，现有 `run_hotel` 状态循环没有处理失败页（会原地等）。要完整 12 间必须接入回血（商店/事件的恢复生命值桌）或更强的防御，否则中途必败。
- 手动「重新挑战」可回到当前房间的 `room_idle`，但角色不在沙漏旁，仍需走到沙漏按 F，不能直接按 F。
- 此次从 2/12 进度结算：每周积分 170→220（+50），随后已退回大世界；当前每周 220/3000，未达到上限。没有点住宿激励、购买、充值或体力领奖等消耗入口。

**结论**：打包版每日任务目前不能无人值守刷满旅馆周积分；要满足「刷到 3000」至少还需可靠的多门选择/对齐、战斗失败处理与回血策略，并把 12 间 × 多次的时间预算纳入评估。

**未覆盖或待验证**：希尔伯特旅馆 5 层结算/住宿激励/12 层通关与自动门导航（当前实现仍为尽力而为）；红藤/咖啡完整实跑；关闭游戏（WM_CLOSE）实测；英文客户端逐屏 OCR；采集物刷新周期。

## 实机验证记录（v0.1）

2026-12-22 01:45–04:54，游戏客户端 1.0.1.16，中文客户端，通过真实 PySide6 界面（真实控件点击/勾选、真实后台线程）完成：

- **01:59–02:23（重置前）**：只读读取今日待办与回世界；默认 8 步每日流程；签到兼容修复后单步复测；任务页「日常筹备 / 实战锻炼 / 一阶 / 1 轮 / 30 精力」单独历练成功；抽卡页刷新 112 → 157 条；采集路线跨区传送并到达 3/3 路径点（节点未刷新）；干跑无操作。
- **04:05–04:16（04:00 重置后）**：默认 8 步完整执行。实测发现并随后修复：送礼任务在第 4 行导致步骤误跳过；活跃数字 70/90 的 OCR 漏读/截断。
- **04:18–04:19**：只读滚动探测，确认任务共 5 条；修复后 `read_roaming` 返回 5 条、活跃 70。
- **04:21–04:27**：送礼步骤修复后连续两次实机测试：第一次暴露 `/800` 丢失解析错误，修正后成功送出永生花束 +200（次数 3→2）。
- **04:27–04:45**：快速 100 分多段复测（最初一轮因驱动测试超时 520 秒被中止，属于测试脚本超时，不是产品异常；随后用 760 秒超时续跑）。修复后正确读取活跃 90，完成 1 轮历练、领奖并升至 150，按目标 100 停止。历次测试合计消耗约 120 精力。
- **04:45–04:46**：概览「一键」实测：已在世界时 4 秒检测到世界，执行勾选邮件并回世界（冷启动/登录分支未重跑）。
- **04:47–04:49**：城中大事补领（实验）扫描 9 个活动页，当前账号无可领奖励（0 次），正常回世界。
- **04:49–04:53**：每日抽卡记录录入：四个卡池 OCR，196 行，新增 39 条，存档共 196 条，约 210 秒，回世界。
- **04:53–04:54**：概览 → 任务页只读读取：自动只读滚动后读到 5 条，再点工具「回世界」成功。

**未覆盖或待验证**：英文客户端逐屏 OCR、采集物刷新后的 F 拾取、红藤/咖啡/自动战斗/战斗探测/观战采样的完整实机重跑、地图 tab 重做、城中大事实际领取分支；一键冷启动/登录链本轮未重跑。

**公开测试**：`tools/` 下 17 个测试文件在仅含 Git 跟踪文件的干净副本中全部通过（清空 `PYTHONPATH` 从副本根目录运行）。`test_gui_actions_offline.py` 覆盖所有工具/任务/每日/设置按钮按用户选择分发；`test_fast100.py` 覆盖礼物预览在缺少 `/800` 时的增量拆分；`test_todo.py` 覆盖滚动任务合并和垃圾行过滤。

## 打包

使用 PyInstaller，配置在 `ConvenientSilverPalace.spec`：

```bat
set SP_EXE_ADMIN=1
python -m PyInstaller --noconfirm --clean ConvenientSilverPalace.spec
```

产物：

- `dist\ConvenientSilverPalace\ConvenientSilverPalace.exe` 加 `_internal\`（整个文件夹分发）。
- `ConvenientSilverPalace.exe --selftest` 在管理员上下文运行自检。
- 发布压缩包命名：已发布版为 `CSP-v0.1-beta-win64.zip`；当前开发构建为 `CSP-v0.2-beta-win64.zip`（只压缩 `dist\ConvenientSilverPalace`，不含 `logs/`、`shots/`、个人配置或 `data/gacha_history.json`）。
- 公开构建的 spec 显式列出 `data/` 下的 4 个文件，**不会打包你的 gacha_history.json**。首次运行默认配置由 `sc/config.py` 生成。
- 不要把 `dist/`、`build/`、`logs/`、`shots/`、`config.json` 提交到 Git；`.gitignore` 已处理。

版本信息：v0.2 Beta（开发中）/ 2026-12-23；已发布基线为 v0.1 Beta / 2026-12-22；内部包入口 `ConvenientSilverPalace.exe`。计划任务兼容名仍为 `SilverPalaceAutoLaunch`（由 `python main.py launch` 首次注册）。

## 发布前检查清单

- 运行全部离线测试并通过。
- 构建后运行 `ConvenientSilverPalace.exe --selftest`，确认 `SELFTEST_RC=0`。
- 检查 zip 中没有 `logs/`、`shots/`、`config.json`、`data/gacha_history.json`、UID 截图。
- 更新 `README.md` 的验证状态、`docs/CHANGELOG.md` 和版本标签。
- 确认 `gh auth status` 登录正确账号，再创建 tag 与预发布版本。
