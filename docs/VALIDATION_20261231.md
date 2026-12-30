# 2026-12-31 夜间实机验证记录

> 会话：lead（`session-99724d40-2b0c-4ffd-8b4a-3c9112a5ee0a`）  
> 账号当前角色 UID 尾部已从报告/截图中遮去；不复制完整账号资料。  
> 启动日志显示游戏版本 **1.0.1.21**；时间均为 Asia/Shanghai。  
> 本记录只把当次真实游戏画面、OCR 与任务报告记为实机结果；离线测试不在此表冒充实机。

原始证据目录：`F:\bsp\_research\validation-20261231\`（含完整 OCR/JSON/PNG，体积较大且含 UID，默认不入库）。

## 结果速览

| 项目 | 本轮结果 | 核心证据 |
|---|---|---|
| V01 识别基线 | **部分通过**；当前世界能识别，但 7 个状态模板全部未达阈值、靠 OCR 回退；同时发现并修复诊断自身的 DPI 截图错位 | `v01_live_diagnose_dpi.json`、`map_m_probe_result.json`；单测 `test_recognition_doctor_offline.py` |
| V02 抽卡提前停翻页 | **通过（有新增分支）**：真实破幕页 OCR 105 行，前三池在首张整页旧档提前停；第四池无旧档按原逻辑读到底；临时存档 251→312（新增 61，34 组），正式存档 SHA-256 前后一致 | `v02_gacha_verify_result.json`、`gacha_history_verify_copy.json` |
| V03 x60 下一轮记账 | **部分通过；账务证据门槛未通过**：等自然恢复到60后单条固定1轮x60实机完成，选档确为「消耗x60获取2倍奖励」，结算截图有「双倍」标记、底价显示30、净体力60→0；但OCR消耗读数=None/missing，原始`claimed_cost_evidence`为`trusted:false`，代码却回填`claimed_costs=[60]`且Runner仍报ok。见§10 | `v03_x60_result.json`、`v03_x60_task.log`、`v03_settlement_x60.png/.json` |
| V04「再来一次」两轮 x30 | **任务回退成功，但目标续战路径未通过**：两轮完整、领奖 2/2、结算合计 60、实测 94→35（期间自然恢复约 +1）；两轮间未进入 `again`，OCR 帧里只有「退出历练」，但同帧截图实际可见低对比的「再来一次」。任务走了原有「退出→世界→原地 F」。 | `v04_runner_result.json`、`v04_runner_task.log`、`shots/settle_cost_ok_20261231_024932_648.png`、`settle_cost_ok_20261231_025116_635.png` |
| V05 边界 | 未执行：需至少 2 轮对应精力；今晚总资源只够 V04 两轮 x30 或 V03 单轮 x60，两条均已按预算消耗，不能用0体力制造结论 | — |
| V06 咖啡多局 | **部分通过并修复实机缺陷**。见下节 | `v06_attempt1_failure_result.json`、`v06_attempt2_after_fix_result.json`、截图 |
| V07 红藤独立多局 | **部分通过，发现并修复退出缺陷**：按归一化的显式配置 `runs=2, claims=1, 红蔷薇` 真机完整打了两局（第1局失败、自动重新挑战，第2局成功）；两局结算的消耗数OCR均缺失，保守未领奖，runner如实 `mismatch`。第二局成功后的结算只有「跳过/领取奖励」，旧退出口停在结算；修复后真机点「跳过」回世界成功 | `v07_vine_result.json`、`v07_vine_task.log`、`vine_skip_exit_live_result.json`、`v07_vine`/`vine_skip_exit_live`日志 |
| V08 独立咖啡多局 | **部分通过**：`normalize_independent_cfg` 的 `runs=2, claims=1` 经独立任务同款执行器真机连续完成2次营业（12+13=25杯），修后的「跳过并退出」两次生效回大厅/世界；运行时空闲行程2<20，规则不领奖，claimed0/1、runner如实mismatch。完整「两局一领」仍受空闲行程不足限制 | `v08_independent_coffee_result.json`、`v08_independent_coffee_task.log`、`v08_coffee_result.png` |
| V09 多副本/auto60 | 未执行完整计划；两轮不同副本/auto60需额外资源，不用假对象结果充当实机 | — |
| V10 月卡首登 | **04:00后自然出现首屏月卡图例并已抓帧**（剩余天数26、点击领取）；但随后的F2只读体力探针意外越过/关闭了该层，未能观察两段提示的完整自动点击链路，仍不记全通过 | `live_status_raw.png`（04:00:35月卡图例帧）、`logs/elev_job_lead_status.log` |
| V11 错误码 80 | 本轮未自然发生，不能主动断网；保持「部分实机」 | 上一轮归档 |
| V12 动机图标 | 离线图标测试通过；当前真实破幕页已只读打开并读到 312 条回放副本，但没有逐项核验真实客户端中的每张缩略图像素 | `v12_gacha_icons.log`、`v02_gacha_verify_result.json` |

## 1. 启动与只读识别

- 用 `tools/elev_run.py tools/job_coord_relaunch_game.py` 经计划任务启动；日志记录游戏进程、启动器版本号，最终 `world=True`，世界 OCR「寄予往世之歌 / 拿回戏服 / 抓取 / 观察 / 召唤马匹 / 功能轮盘」。
- 首次 `diagnose --json`（非管理员 125% 缩放会话）读到 1536×864 虚拟尺寸，BitBlt 实际抓进桌面边条，截图错位，7 个模板低分，状态 `unknown`，仅 OCR 偶然见到世界角色提示。**这是诊断程序自身的 DPI 问题，不是游戏 UI 改了。**
- 修复：`sc/recognition_doctor.diagnose_live` 在 `Game.frame(focus=False)` 前调用进程内 `w32.set_dpi_aware()`；不聚焦、不输入。`test_recognition_doctor_offline.py` 增加顺序断言，8 项通过。
- 修复后真实帧规范为 1538×870，`screen=world`，OCR 候选：「寄予往世之歌、拿回戏服、抓取、观察、召唤马匹、跳跃、冲刺、缓行、功能轮盘…」。七个模板分数：loading 0.250/0.80、world_minimap 0.355/0.65、world_hud 0.249/0.85、menu_city_events 0.545/0.90、menu_page2_tag 0.570/0.85、agenda_title 0.414/0.88、roaming_header 0.375/0.88，**均未命中**。当前世界判定完全依赖 OCR 回退；模板漂移风险被证实但本轮没有擅自改模板。
- 同为只读的 `F2` 读取：02:41 精力 93；02:46 为 94；V04 起跑时 94；03:02 为 37。F2 读后能回世界。

## 2. 抽卡记录提前停止翻页（V02）

- 对正式 `data/gacha_history.json` 只读复制到研究目录；测试进程把 `gacha.load_history/save_history` 指向**研究副本**，并非改正式存档。
- 真机进入破幕记录后：限时剧目 6/31 页、限时独白 12/14 页、固定剧目 3/19 页，分别在第 6/12/3 页发现整页都属于旧档，`early_stopped=true, stop_reason=matched_history`；固定独白旧档无该池记录，正常策略读 1/1 页，`last_page` 且有 `early_stop_blocked`，是保守回退不是失败。
- 本轮完整读到 105 行，旧档 251 条，合并后研究副本 312 条：新增 61 条、34 组（31 单抽+3 十连，未识别0）。这证明的是**有新增时在首张整页旧档停止**；「完全无新增只读第1页」没有在实机重复，因为账号确有新增。
- 正式存档 SHA-256 `5d6ca1bf…3fb7` 前后相同；测试未改用户正式历史。

## 3. 刷取体力（V04）

- 真机 `DailyRunner` 仅启用「刷取体力」，一条固定计划「日常筹备·实战锻炼·一阶、单倍30、2轮、保留0、不足/失败停止」。没有改 `config.json` 的计划。
- **第一轮**：02:48:22 进战→finished→回世界→传回原副本（重进路径 F2→…）；02:49:32 领奖结算「历练成功…消耗30」，F2读数从94到65。日志：`结算页未见「再来一次」→ 回退「退出历练」`，随后**原地 F** 进入第二轮，没有按 F2/卡片/传送。`_again_attempts/reentries` 实际未发生。
- 复核 `shots/settle_cost_ok_20261231_024932_648.png`：画面底部右侧确实有灰白、低对比的「再来一次」按钮，OCR未读到。下一轮真正进入战斗、完成并领奖。
- **第二轮**：02:50:01 finished，02:51:16 领奖结算「历练成功…消耗30」；从65到35。报告汇总「战斗完成2/2，领奖2/2；结算页确认消耗60（预期60）；实测精力94→35（净减少59），期间自然恢复约+1」，status=ok，收尾世界true。
- 结论分层：**两轮完整历练/领奖/精力账实机通过，原有回退可用；V04 所要求的「再来一次」直接续战本次未通过**。`DailyRunner` 只看总轮数/领奖/费用，仍给 ok，因此验收矩阵必须另看任务日志/原始计数；不能把报告 ok 误写成 again 已验证。可能原因是结算页淡入/按钮由灰变亮晚于 OCR 取帧，需另窗复测并考虑有界等待；本轮无足够精力复测，不盲改训练主流程。

## 4. 邮件与咖啡修复（本轮代码改动同时在实机验证）

### 4.1 邮件进入每日任务

- 用户配置 `config.json`：`daily.auto_sub.mail=true`；`steps.mail=true`；`steps.signin=false`；`steps.fourteen=false`。原生每日页「自动日常」增加「领取邮件」子项，网页每日页同步；旧配置缺 mail 缺省关，避免改变历史计划。每日 runner 物品顺序为 `launch → mail → auto.stamina → auto.vine → auto.coffee → gift → reward.* → hotel → end.*`（只执行勾选项）。
- 实机 `DailyRunner` 仅启用 `auto.mail`：03:03:10 世界→主菜单；03:03:23 邮件页打开（`shots/daily_mail.png`，OCR「邮件 15/1000…」）；03:03:34～03:04:04 点击 `领取全部` 4 次；03:04:11 回到菜单→世界；结果 `ok：「邮件页已打开，点击领取 4 次，已回到世界」`，结束耗时74s。邮件只领取、不删除。
- 旧 `run_daily` 的默认 enabled 集不再含签到/十四日推演；旧配置默认 `steps.signin/fourteen=false`。原生/网页/英文目录、runner/config 的离线回归通过（见 §6）。

### 4.2 咖啡两局揭露真实结算按钮缺陷并修复

- **实机尝试1**：`DailyRunner auto.coffee runs=2 claims=1`，02:52:11起。第1次营业完整走完23杯，结算领奖成功：空闲行程 20→0（claimed=1），判定 `mismatch/cost` 确认。随后第2局开始前遇到结算页退出失败：`咖啡工坊：结算退出后未回大厅`；保留截图 `v06_attempt1_settlement_skip_exit.png`/`shots/coffee_err_final.png`，OCR完整：「营业完成｜获得道具｜1/1｜有营业奖励需要耗费空闲行程领取，可能获得｜20000｜消耗：20｜跳过并退出｜重新挑战｜领取奖励」。当时预算已0，按钮是合并的**「跳过并退出」**，旧代码只尝试精确「跳过」/「退出」，不识别该标签；这是真实多局路径才暴露的缺陷。第1局已完成且已领1次，第二局未完成，`stop=error`。
- **修复** `tasks/coffee.py`：新增 `_click_skip_exit()` 仅精确匹配「跳过并退出」或旧「跳过」，结算、退出与错误恢复均走该助手；不点「领取奖励」「重新挑战」，不点说明文字。`test_coffee_skip_exit_offline.py` + 原有咖啡/事故回归通过。
- **实机尝试2（修复后）**：源进程恢复旧结算页，02:58:46 成功点「跳过并退出」→大厅→开始制作；第1次本次营业完成约12杯，因空闲=0、消耗20无法核对，按设计不领奖并跳过退出；然后从大厅自动开始第2次营业，完成13杯，同样不领奖，03:01:48再次点「跳过并退出」→大厅→退出到世界。`stop=done, won=True(两局), completed_runs=2/2, served=25, claimed=0, world=True`。Runner如实报 `mismatch`（领奖0<预算1），不是静默成功。
- **结论**：修复后连续2次完整营业、预算耗尽后的正确跳过与回世界已实机证明。由于首次尝试已把20空闲行程用于唯一一次领奖，第二次无法再演练「同一进程内两局且领奖1次」；V06 记部分通过，不宣称全项一次跑通。计划/领奖预算状态机和实际经济不足的 `mismatch` 都有现场证据。

## 5. 新开的地图研究与当前待验

- 用户要求另开的对话：**银宫地图传送与采集研究**（session-95d90f49-b95e-4669-a1b7-bfb604ce7cc2）。它独立研究并提交报告 `docs/RESEARCH_MAP_TELEPORT_GATHER.md`，主会话把结果 cherry-pick 入 main：`sc/map_intel.py` 只读准入、`sc/gather_verdict.py` 采集判定、两个离线测试（52+22断言）与只读探针。
- 关键结论：原生 M 地图不能照搬第三方 Gucia 图标色；同是蓝色，可能是图钉/事件；只有实际详情面板出现独立「快速移动」且目标匹配才放行，楼层图和「最近图钉+追踪」确认不自动点。本轮地图 `map_intel` 只是旁路只读模型，**未替换稳定任务入口**。
- 采集：严格正向只能看动作后的新 `物品×N` toast；「模型消失」最多是未确认，不计数也不重试。历史 12-28 已有一次 `grab_left` 长按期间读到 `金枝栅寄生x1` 并人工背包+1 的正向；12-26 的「0次」是旧结论。小罐螺尚无本账号自动采集成功证据；「靠近自动采」与用户描述/部分玩家说法有冲突，作为待实机观察，不能先当稳定机制。
- **M 键本轮实测（R1 仅地图导航，无传送/无追踪点击、无资源消耗）：** 世界HUD→按 M→OCR「临河区｜43/240+｜探索度90.17%｜数探事务所｜及时报亭…」，`sc.map_intel.read_map_surface` 判 `surface=map, layer=ground, panel_kind=none`，`decide_map_action` 为 `TARGET_REQUIRED / allow_click=false`；再按 M→回到含「抓取/观察/缓行/功能轮盘」的世界HUD。探针第一次启动时因对 `Live.texts()` 返回 tuple 误用属性而异常，地图保持打开；随后按只读探针核对该帧确为临河区地面图，再完成关图，未把错误帧当结果。
- **原生图钉实测：** 对实时 M 帧做蓝色连通域后点 `(218,237)` 的四尖星：右侧面板 OCR「思维图钉｜爵区莫戈街临河区｜侦探在思维中锚定的地点，该区划的关键枢纽。｜快速移动」；`map_intel` 判 `panel_kind=pin, quickmove_button=true, go_button=false, track_button=false`。只选框未按「快速移动」，ESC 后回世界。
- **原生其它入口实测：** 白环菱形 `(1255,451)` →「环流水道｜爵区白日大道教堂北区｜…将马匹带到此处，可以乘着液态白银的环流快速移动。｜快速移动」；紫色六边徽章 `(1404,343)` →「逃犯的计谋｜爵区白日大道教堂北区｜…可获得奖励：…消耗精力：30｜快速移动」。两者 `panel_kind=entry, quickmove_button=true`，均**不是**“点击以追踪”类，未点击快速移动。早期两次点空气（坐标偏了）未弹面板，已由像素定位后重测，不当作追踪证据；未在本帧成功命中纯追踪事件，因此「点击以追踪」及取消行为仍只有旧实机日志/模型离线证据，不宣称本轮实测追踪。
- **四项入口结论：** 当前 M 地图实测到通用图钉/入口的传送许可，但没有在本日这帧找到以『红藤秘弈』命名的玩法图标；不随机点图标当保底。稳定 ESC 活动详情→快速移动，历轮实机成功；M 作为未来可选层需继续验证红藤专属入口/落点与各玩法解锁条件，暂不替换任务入口。旅馆/咖啡无直连证据；刷体力仍需选副本详情而非乱点探索事件。

## 6. 本轮改动的离线验证

- `test_recognition_doctor_offline.py`（含 DPI 顺序断言）通过；`test_daily_mail_offline.py` 通过；`test_coffee_skip_exit_offline.py` 通过。
- 回归通过：`test_runner_offline.py`、`test_web_daily_offline.py`、`test_gui_actions_offline.py`、`test_gui_i18n_offline.py`、`test_daily_coffee_runs_offline.py`、`test_coffee_incident_20261228_offline.py`、`test_daily_round_auto_offline.py`、`test_stamina_plan_offline.py`、`test_p0_offline.py`。
- 地图/采集：`test_map_intel_offline.py` 52 断言、`test_gather_verdict_offline.py` 22 断言及历史截图离线探针通过。
- 环境限制：系统 Python 缺 `PySide6.QtWebChannel`，`test_web_daily_ui_offline.py` 未跑；已做 `node --check web/daily.js`，网页 bridge/plan 的纯逻辑回归通过。原生 Qt 离屏测试通过。
- 未重新打包/部署安装版；本轮实机由源码脚本调用，安装版仍为之前 v1.4.2。未操作抽卡/充值/购买/充值货币；会消耗的只有用户已授权的历练精力60、咖啡空闲行程20；未改正式抽卡存档。

## 7. 红藤多局实机（V07）与退出修复

- 03:05:47～03:13:34 第1局：红蔷薇，自动对局至 `竞秘失败`，完整1局；结算 OCR「竞秘失败…获得道具1/4…消耗：（缺数字）…退出/重新挑战/领取奖励」，`claim_result` 保守记 `no_cost` 未点领取。仍自动点「重新挑战」进入第2局，证明失败后继续多局的状态机实机工作。
- 03:13:40～03:33:32 第2局：完整约20分钟，最终「竞秘成功」，获得道具1/15，空闲行程约1/300；`claim_result` 因消耗行OCR缺失 `no_cost` 不领奖，runner `claimed=0/1, done=2/2` → `mismatch`，预算没超、也没有虚报领奖。该账号没有足够空闲行程/可读成本证据，不把未领奖写成通过全部 V07。
- **新缺陷：** 返回 `world=False`。真实结算页OCR为「竞秘成功｜获得道具｜1/15｜…｜跳过｜领取奖励」，没有「退出」，旧 `VineAuto.exit_activity` 的结算分支只处理独立的「退出」按钮，ESC也不离开。新补丁：在成功/失败结算画面，若精确按钮是「跳过」则只点它一次（绝不碰领取奖励/重新挑战），再继续安全退出。
- `test_vine_skip_exit_offline.py` 及既有 `test_vine_offline.py` 全过。随后源进程 `tools/job_lead_recover_vine.py` 对仍留着的真结算页运行修复后的 `exit_activity`：03:35:59点「跳过」→03:36:28 读回世界HUD，`RESULT True`；03:36:51 F2复核体力43。证明补丁在真实现场生效，无重开/重新领奖/补扣。

## 8. 独立任务咖啡两局（V08）

- 03:42:07起，`runner.normalize_independent_cfg({"coffee":{"runs":2,"claims":1}})` 得 canonical `{runs:2,claims:1}`，交给独立任务同款 `DailyRunner` 仅启用 `auto.coffee`。这验证了独立配置归一化+执行内核；本轮启动的是同名驱动脚本，不是点开安装版 GUI 的独立页按钮（源码GUI离屏持久化测试另过）。
- 第1局 03:43:00～03:44:15 完整12杯；因空闲不够/无可核领奖，按钮按真实画面「跳过并退出」→03:44:21大厅；03:44:25自动开始第2局，03:44:29～03:45:49完成13杯（累计25）；03:45:49日志「无法核对领奖消耗（空闲=2 消耗=20），跳过领奖」→点「跳过并退出」→03:45:54大厅→退出；03:46:17结果 `stop=done,won=true,requested2/completed2,claimed0,served25,world=true`，runner如实 `mismatch`（0/1）而不是假装。
- 与V06共享内核但入口/参数独立已验；无法在本轮空闲行程余额2时验证再领1次，领奖资源不足不是自动扣款；不再花更多现实等待换游戏资源。

## 9. 04:00跨日自然事件（V10 部分）

- 04:00:35 仅调用只读状态的 `job_lead_status.py` 时，首帧保存 `live_status_raw.png`：水墨金背景、中央月卡卡面、文字「剩余天数：26」「点击领取」。这是昨天登录前没有、跨04:00日常重置后自然出现的月卡首登图例，非人为制造；OCR片段「剩余天数：26｜米｜闲｜路｜点击领取」不完整但截图清楚。
- 接着该脚本为读体力调用 `hub.read_stamina`：F2后读到47，关闭后世界OCR已恢复且有「汀思黎+50/厄甚栗+50/…默契度+50」等提示，月卡层不再在屏。因为这一步不是设计好的 V10 状态机探针，没能在第一层用 `MonthlyCardFlow` 自动点击并抓第二层「获得月卡资源」，也无法确认刚才的弹层是被跳过/已领还是延后；故只记**自然图例阶段实机观察到**，不冒充实机端到端通过。后续不人为重登制造，等再自然触发/按需另验。
- 04:01 F2 读精力47；自然恢复+跨日无满额重置。测试以来未充值、未购买、未消耗货币，邮件领取仅正常领取已到账附件。

## 10. V03 真机 x60 单轮与记账证据核对

- 05:19:03 F2 自然恢复到60；起跑前 `hub.read_stamina`=60确保不靠未来恢复预支。05:19:12～05:22:36 用真 `DailyRunner` 仅刷取体力，计划 `日常筹备·实战锻炼·一阶 / 固定1轮 / cost=60 / reserve=0`，未改用户配置。
- 选阶面板05:20:38读60，进入战斗 finished，05:21:46回沙漏→05:21:57实际点选「消耗x60获取2倍奖励」→05:22:01领取→结算「历练成功」。截图 `v03_settlement_x60.png` 可见 `双倍` 角标多个、奖励格子是双份、底部「消耗：[icon] 30」（正常结算动画末尾）；与本机原始记录同时保存。
- OCR原始文本：「历练成功 | 获得 | 双倍 | 双倍 | 双倍 | 双倍 | 1600 | 150 | 1600 | 150 | 消耗： | 退出历练 | 再来一次」。`_record_settlement` 判 `reading=None, trusted=false, status=missing, suspicious=true, double_badges=4`，存证 `v03_settlement_x60.json`。这一次 OCR 连底价30都没读到，虽然截图肉眼可见。
- `Trainer` 原样返回：`claimed_costs=[60]`, `claimed_cost_evidence[0].reading=null, trusted=false, converted=false, status=missing`, entry `cost_settled=60`。也就是 60 是由「缺读数时回填预期值」进入claimed_costs，**不是由结算OCR核对出来的60**。
- `DailyRunner` 结果：`ok：「战斗完成1/1，领奖1/1，结算页未读到消耗；实测精力60→0（净减少60）确认消耗60（预期60）」`。运行后确实回到世界、F2实际0，所以**选档x60、实际扣费约60/轮、基础显示价30而双倍发放的现象有真机实证**；但本矩阵 V03 明文要求「核对结算页30基础价 + 至少两个双倍 → …；证据不全仍报mismatch」，此轮证据不全却判ok，验收严格口径下**不能记通过**。这是下一步应修的账务/证据门（应把缺失读数与靠净值确认分开，或先改进低对比成本行OCR后重验），不在疲惫时盲改P0。
- 本次消耗后体力0；这是今晚最后一次消费性历练。V05/V09未在今晚完成完整实机，不用模拟结果冒充；自然恢复的时间成本不应再为凑表扩大。
