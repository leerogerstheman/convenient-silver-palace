# 采集路线 v2 后端实现说明（集成版）

分支 `feat/gather-route-v2`，基线 v1.3.0 `ea6a3f6`。本文件只描述**已实现**的后端；没有改游戏配置/用户 `routes/*.json`，没有操作游戏或桌面。所有实机结论需 lead 在 live 窗口独立取得。

> **2026-12-28 08:06 主代理实机补记（覆盖下文过时判断）**
>
> 后端已合入本地 `main`（`adecc48` + merge `c57d1fe`）；主代理随后在 `main` 又补了一次实机证据时序修正（见 §7），离线回归现为 **36 tests OK**。本轮由主代理独占实机键鼠/OCR 做了多轮验证，**08:03:43 取得一次严格正向实机验收：`status=completed, collected=1, target=picked, trigger=grab_left, qty_confidence=high`；背包由 ×58→×59。** 详情见 §8。此前负例与限制如下：
>
> - **路书/移动原型走通，但尚无成功采集。** 从 TP0001 传送落点 `3045.289,4970.186` 出发，v2 自动走过内圈铺装弧线、石拱廊和园路，到达教堂北区水泵花带；一张实拍帧 `_research/gather-routes-v2/live/p4_garden_scan/scan_50.jpg` 可见蓝白发光株。随后以 `proximity` 等策略运行的 P4 五目标得到 `not_reached(blocked)`×1、`no_gain(proximity_timeout)`×4、`collected=0`。这些是运行事实，不能叫路线验收成功。
> - **布客区**：修正转向速度反馈和 18ms 小侧向修正后，v2 从 TP0601 完整走到 GM0601/GM0602 两处，仍为 0 条严格获得。全景只见小型装饰蓝花；没有可归因于采集物的命中证据。
> - **桥前区**：新引擎从 TP0202 走到 GM0205、GM0208，各 F 两次无严格获得；继续时游戏断线（错误码 80），GM0211 未测到。重启并回到世界后完成上面的 P3/P4 实机。
> - **关键研究更正：看见青白发光株不等于已经会采。** 逐帧复核 P3/P4 后发现，右侧 `金枝槲寄生 ×1` 滚出之前角色有短促主动出手/金色划击特效；之前视频报告的“走近自动拾取、无需左键”是稀疏取帧漏检。详细更正见 `_research/gather-routes-v2/phase1/p4_attack_correction.md`。因此 §2 把 `proximity` 当作最可能成功写法的文字已经过时；它是**探测/等待动作**，不是已证实的采集动作。
> - **早期攻击尝试未验收，后由 08:03 正向证据补齐。** 主代理原地试过 F、长按/短点左键、结合 W/S/D 位移与转身、以及多次短点；也打开游戏“背包→其他材料”只读核对，`金枝槲寄生` 在早期短点测试前后均显示 `×58`。那些负例说明没瞄准/贴足/时机不对不等于目标不可采；不能断言“已采/刷新/机制不对”。最终成功手法见 §8。
> - 研究草稿/证据均为本地，不随仓库发布；含 UID 或私有画面的原始帧不要提交。当前没有新的可发布预设，不应将 `routes/mistletoe_boutique_circle.json` 或研究目录的 Mistletoe 草稿列为已验证路线。

## 1. 完成内容（可直接用）

- **v2 schema**：`sc/route_schema.py`，严格检查必填/类型/范围/执行原语与 step 顺序，同时保留未知的**非执行**可选字段（顶层、target、step、policy 未知键）并记 warning，不会因未来元数据把文件判死。未知 `op/method/mode/key`、NaN/布尔当数字、`hold_left` 前无 anchor look、pickup 后还有 step 等直接拒绝（`RouteValidationError`）。
- **v1 兼容**：schema 1 仍按原 validator；`compile_route()` 在内存把旧 `waypoints` 编译为 `targets[steps: move→pickup]`，保留顺序、`tol`、`gatherable` 语义；不写回旧路线、不把旧 `verified` 当 v2 自动验证。`SCHEMA=1` 保留；旧 `RouteRunner` 类未改（旧单测直接 FakeRunner 仍过）；`run_routes()` 的实际采集路径改走新引擎，`collect=False` 走旧 walk-only。`record_route` 保留旧实现（仍是自动走位录制，未改造成人工示教）。
- **新引擎**：`tasks/gather_v2_engine.py`，真实动作 `move(walk)`、`look(相对鼠标 dx/dy，可选 anchor 模板)`、`pickup(method=interact|hold_left|proximity)`、`wait`、`raw_key(key,hold_ms)`；闭环大地图/小地图定位回退、首个 W/S/A/D 1s 朝向量取（后续用位移反馈 `HeadingTracker` 更新）、传送后用大地图核对 landing、每 target 墙钟/脉冲预算、blocked/path_gap/localization_lost 分类、每 target 结果。
- **严格证据**：`sc/pickup_evidence.py`。强证据=新出现的 `物品别名 + xN`（4 种材料的已知 OCR 混淆、英文、大小写、乘号/空格）；“只有物品名/已采集完成”等弱行只用于 hold 的待复核；基线旧 toast 的 episode id 永不计；同一 toast 连续帧合并（漏 1 帧以内，miss gap 默认 700ms），消失后再次出现才是新 event；数量取样本众数（1 vs 8 抖动取 1），只出现一次标 `qty_confidence=low`。`collected=Σ唯一 event qty`，不是按 target 数粗加。
- **F / hold_left**：`interact` 发 F；`hold_left` 必须有本 target 内此前 `look` 用 anchor 验证成功（否则运行前 `aim_unverified`，**绝不发鼠标键**）；鼠标按下→保持→finally 松开，按下前、等待期和出错/停止时均安全释放。hold 的弱“已采集完成”只记 `inconclusive`、units=0、run `needs_review`，绝不变成 picked。
- **proximity / 被动自动采集（按 lead 新视频证据加入）**：
  - `pickup.method:"proximity"` **不发 F、不发鼠标、不发 ESC**，只在有限 `wait_ms`（默认 policy `proximity_wait_ms=1500`，可覆盖；`attempts` 固定 1）内等待/轮询，只认严格新数量 toast；无证据则 `no_gain reason=proximity_timeout`，不凑数。
  - 每个 `expected_units>0` 的 target 在开始会建立 target 级 `ToastTracker` + 基线（两次 OCR，默认隔 500ms）。此后在 **move 每个脉冲循环前后、look 移动/等待后、wait 每 poll 分片、raw_key 松键后、pickup 基线读帧期间**都会监测新获得事件（`_passive_probe`）。
  - 一旦出现当前 target 物品的新强数量 episode，立刻**停止发后续输入**（不再做该 target 的 F/hold/pickup step），按新事件结算 `status=picked, trigger="passive_auto"`，同时保留证据帧/OCR/journal。即便路线写的是 `method:"interact"`，若在走进花坛的 move 中已自动采集，F 也不会补按。
  - `method:"proximity"` 的显式 pickup 若等到强事件，`trigger="proximity"`、`methods=["proximity"]`、attempt `input_sent:false`。`look` 无 anchor 可执行，结果为 `observed` / `experimental:true`，不阻止普通 move→pickup 路线；只有 hold 需要 anchor。
- **输入租约**：`sc/input_lease.py`。`OwnedInput` 记录 held keys/buttons；每次新 down 前 `sc.stop.check()`，等待 ≤100ms 分片，`tap/mouse_hold` finally 松，`release_all()` 幂等；停止后只允许松键/松鼠标，不再发 ESC/F/移动（例外见 §4）。F8 停止在 move/hold/F 轮询/等待时均验证。
- **journal/证据/恢复**：`sc/route_session.py`。每次实机 run 在 `logs/route_runs/<run_id>/`（或 `--session-dir` 根目录）生成：
  - `manifest.json`：run_id、route id、route_digest、开始时间/epoch、policy、engine 版本
  - `journal.jsonl`：append-only 事件（seq/ts/kind）：positions、move_pulse、input_down/input_up、look_result、raw_key_done、pickup_input、gain_observation、weak_observation、passive_gain_observation、target_committed/target_finished、run_finished 等
  - `state.json`：原子快照（status/targets/confirmed_units/committed_event_ids/need）
  - `ocr/<label>.jsonl`：每帧 OCR 行+score+box
  - `frames/*.jpg`：pickup 基线/命中/弱证据帧、anchor look 帧、raw_key 松键后证据帧、passive 命中帧（若有 frame；带现有 UID mask 开关）
  - `result.json`：最终结构化结果（与 `run_routes` 返回同形）
- **CLI**（`main.py`）：
  - `python -X utf8 main.py route_validate <id|path>`：离线校验/编译，输出 digest、targets、steps、warnings；坏文件 exit 1
  - `python -X utf8 main.py route_migrate <id> [--out 新路径]`：输出/写新 schema 2 JSON，**不覆盖已有文件/原路线**；不传 `--out` 打印 stdout
  - `python -X utf8 main.py route_run <id[,id]> --dry`：离线校验/摘要（在 attach/管理员检查之前处理）
  - 实机：`python -X utf8 main.py route_run <id>`（旧管理员/F8/游戏 attach 流程保留；route_run 现在调用 v2 引擎）。`--need N` 支持；`--resume <run_id|run目录>` 显式恢复；`--session-dir <根目录>` 换 run 证据根；结果终端打印 target 状态/证据路径。
- 打包列表：`ConvenientSilverPalace.spec`/`gui_launcher.py` 已加入新模块。

## 2. v2 路线格式示例（历史 proximity 演示，采集动作已被新证据推翻）

> **请先读文首 07:40 实机补记。** 下面保留为 schema 用法示例；`proximity` 只应作为“零输入观察窗口”，不应当作金枝槲寄生的采集手段。GM0601/2 实走也无获得；视频动作的新结论是必须命中发光株，而 v2 尚无经实机证实的瞄准+攻击执行器。

```json
{
  "schema": 2,
  "id": "gm_book_zone_demo",
  "name": {"zh": "金枝槲寄生 · 示例", "en": "Golden Mistletoe · demo"},
  "material": {"id": "gather_mistletoe", "zh": "金枝槲寄生", "en": "Golden Mistletoe"},
  "region": {"zh": "布客区", "en": "Boutique"},
  "origin": "manual", "recorded": false,
  "targets": [
    {
      "target_id": "GM0601", "item_id": "gather_mistletoe", "expected_units": 1,
      "steps": [
        {"op": "move", "to": [1234.5, 2345.6], "tol": 1.5, "mode": "walk", "max_sec": 30},
        {"op": "pickup", "method": "proximity", "wait_ms": 1500}
      ]
    }
  ]
}
```

（坐标/Target 名仅为格式示例，不是已验证路线；不要把该文件放进用户 `routes/` 当作可用预设。真正路线由 lead 按实机录点编辑。）

- 若路线用原来的 `interact`，引擎同样会在 move/look/wait 中被动监测：走进即触发的 toast 会被抓为该 target 的 `passive_auto`，不会补按 F。
- `proximity` 超时未出现强 toast → `no_gain` / `reason:"proximity_timeout"`；若路线有多个 target，后续仍按 policy 继续，不会伪装成已采。
- 路线若只需从当前位置起步，可省略 `start`；需要传送时用 `start.teleport {pin_id,pos,landing?}`。`landing` 可省略（记录 observed）；写了则按 2D 半径核对。
- `raw_key` 白名单仅 `w,s,a,d,shift,space,ctrl`（用于冲刺/跳跃等已录动作）；松键为 finally，然后才捕获 OCR/帧并写 `raw_key_done`。`look` 无 anchor 允许（observed）；有 anchor 且不匹配/缺模板则 target `aim_unverified`。
- 完整字段/默认见 `sc/route_schema.py` 的 `POLICY_DEFAULTS`/`STEP_OPS`；未知可选项仅 warning 并保留 `_extra`/`_unknown`，不执行。

## 3. 结果与证据口径

run：`ok`（旧兼容）, `status ∈ completed|partial|needs_review|stopped|failed`, `reason`, `error`, `collected`（=confirmed units）, `need`, `expected`, `picked`, `missed`, `failed`, `targets[]`, `run_id`, `evidence_dir`, `resumed`, `held_inputs_released`, `release_errors`, `warnings`。

target：`status ∈ pending|picked|inconclusive|no_gain|not_reached|aim_unverified|ui_blocked|not_attempted|reached_walk_only`；`reason`（`blocked/budget/step_limit/path_gap/localization_lost/anchor_missing/anchor_mismatch/aim_unverified/proximity_timeout/...`）；`trigger ∈ interact|hold_left|proximity|passive_auto`；`units_confirmed`、`qty_confidence`、`event_ids`、`methods`、`attempts[]`、`evidence[]`、`steps[]`。`steps[]` 里 move 带 pulses/position，look 带 anchor/score/aim_verified，pickup 带 attempts（每次输入/弱/无获得），raw_key 带 evidence_frame/post_release_ocr_recorded。

- `picked` 只来自：① 本 target 显式 F/hold 输入窗口内的**新严格**item×N；或 ② 本 target 监测到的新的严格 item×N（passive_auto/proximity）。弱名称、弱“已采集完成”、旧基线 toast、其他物品、xN 以外的场景文本都不算。
- `no_gain` 只是“本次没看到新获得证据”，不代表已采/未刷新；`inconclusive` 是 hold 弱证据待复核，`units=0`；`not_reached` 是移动失败（不执行后续 pickup），`not_attempted` 是 stop/need/前序失败跳过。`passed`/`failed` 不自动写入路线 JSON；`verification.auto` 仅读，不被运行器改。
- 成功时 `target_committed` 先 append+fsync journal，再写 state；state 后写下一 target。崩溃在提交前可能重试该 target（at-least-once），不会在进程内双计；`--resume` 仅在未 finished、digest 相同、未超过 `max_resume_age_s`（默认 7200s）时接受，并按“从起点重走：对已提交 target 只重放 move 步骤、跳过 anchor/pickup/wait/raw_key 动作，不重计旧 event id”恢复（新事件 id 会重新计数）。被拒绝的恢复会返回 failed（error `resume_rejected:...`），绝不改写旧 run 文件。旧 run 若异常中断，新 run 不会自动续跑。

## 4. 已知范围/未完成项（务必看）

- **未做实机**：本会话遵守约束，没有操作游戏/桌面/实机键鼠；`RealLiveIO`、`LiveLocator`（复用旧 `GatherCollector._map_position/_teleport_pin`）、F8 真实链路、OCR 真帧时序只经过静态/离线 Fake 验证。实机首次运行请 lead 小窗口盯着。
- **传送路径**：v2 的 start.teleport 调旧已验证的 `GatherCollector._teleport_pin`（真实地图 SIFT/拖动/点击/快速移动）。该旧路径内部有些 `time.sleep`/等待不是 100ms 分片；F8 后 w32 门禁会阻止新的点击，不会留下按住的键，但**传送过程中 F8 生效延迟可能大于 100ms**。引擎自己的 move/pickup/hold/wait/raw_key 路径均分片检查。
- **未接入 live_input 锁**：v2 执行器没有获取 `logs/live_input.lock`/进程互斥；运行前请勿同时开 GUI/CLI/另一条路线（当前只靠调用方避免并发）。
- **UI 仅最小兼容**：Qt/Web 仍按 `run_routes` 的 legacy 聚合字段显示 expected/actual/ok/error；新 `status/trigger/targets[]/evidence_dir` 已写入返回值与 `result.json`，但 Qt/Web 的逐 target 表和证据按钮**未实现**（下一对话/后续 UI 工作）。
- **未实现 `route_learn`/手动示教录制**：本轮冻结范围没包含；`record_route` 仍是旧自动直线录制。人工录点目前用 lead 的实机/地图结果手写 v2 JSON 后 `route_validate` + `route_run`。
- **move 只支持 `walk`**：其余 `mode`（jump/sprint/climb/fly/swim/glide）schema 白名单未开，发送即校验失败；需要跳跃/冲刺可用 `raw_key`（白名单键），它不是 3D 寻路。无自动绕障/卡死脱困/A*；blocked 后按 policy 跳过或停止。
- **hold_left** 仍实验性：anchor 模板只是画面一致性验证，不等于目标可采；没有实机成功 hold route 前 UI 不应宣称支持。长按默认 4000ms、wait 8000ms 可配置；弱完成只待复核。
- **`look` 无 anchor** 只是相对鼠标移动 + 等 settle，标记 observed/experimental，不能作为 hold 的瞄准依据；锚点模板匹配对分辨率/语言/画面设置敏感，失败会 fail closed。
- **`verification`/route promotion** 没有 CLI 自动写回功能；按原路线保留人工维护。旧 `route_record` 与 `test_routes_offline` 的旧路径未改，避免破坏兼容；`run_routes` 实机 path 变更只由本轮测试与 dry 验证覆盖，未做纯实机旧三连回归。
- 测试是 FakeIO/虚拟时钟：36 个新测试通过不等于实机成功率；真实 OCR 延迟/交互范围/刷新/长按完成提示需 lead live 验证。主代理已做真实链路 smoke/行走/负例（§7），并有一次严格正向的实机验收（§8）；不代表所有点位/刷新周期均已验证。

## 5. 自测（全部从 %TEMP% 以 `python -B -X utf8`、`PYTHONUTF8/IOENCODING=utf-8` 跑，无真实键鼠）

在 worktree 根或 `tools/` 相对：

```text
python -B -X utf8 tools/test_gather_v2_offline.py        # 32 tests OK, exit 0
python -B -X utf8 tools/test_routes_offline.py           # test_routes_offline OK, exit 0 (gucia skip as local lib absent)
python -B -X utf8 tools/test_gather_offline.py           # ALL GATHER OFFLINE TESTS OK, exit 0
python -B -X utf8 main.py route_validate mistletoe_bridgehead   # ok true; schema 1→2; targets 3; steps 6; exit 0
python -B -X utf8 main.py route_run mistletoe_bridgehead --dry  # ok true; dry true; no game attach; exit 0
python -B -X utf8 main.py route_migrate mistletoe_bridgehead --out <temp_new.json>  # writes new v2, no overwrite; exit 0
```

新测试覆盖：v1 编译/顺序/尾随 goto/不写原文件、重复 target_id、未知可选字段 warning、unknown op/mode/method/key/NaN/布尔/step-after-pickup 拒绝、proximity schema/attempts、严格 parser/中文英文/空格乘号/误读防误报、基线旧 toast、重复帧、漏帧、关闭后新 event、qty 众数/低置信、多事件、F 延迟成功/无 toast/重试/弱名称不计、x2 单位、hold 缺 anchor 不下按、anchor 匹配成功、hold 弱完成待复核、look 无 anchor observed、raw_key 松键后证据、blocked、标定（W 1s 到朝向+闭环）、localization_lost、not_world 不发危险键、OwnedInput stop 松键/拒绝新输入、F/移动/等待中 stop、resume 跳过已提交动作、finished/digest mismatch 恢复拒绝且不改旧结果、passive auto 在 move/look/wait 期间命中且无 F/mouse 输入、proximity 命中/超时/弱文本不计。

## 6. 修改文件

新增：`sc/route_schema.py`、`sc/pickup_evidence.py`、`sc/input_lease.py`、`sc/route_session.py`、`tasks/gather_v2_engine.py`、`tools/test_gather_v2_offline.py`、`IMPLEMENTATION_NOTES.md`。
修改：`tasks/gather_route.py`（run_routes 接新 engine、dry 编译校验、resume/session_root 参数）、`sc/routelib.py`（v2 validate dispatch、v2 summary）、`main.py`（route_validate/route_migrate、route_run --resume/--session-dir、离线 dry、精简结果输出）、`ConvenientSilverPalace.spec`、`gui_launcher.py`、`.gitignore`（纳入新离线测试）。

## 7. 主代理合并后的实机修补与复测（2026-12-28）

- `tasks/gather_v2_engine.py`
  - `_ensure_heading` 把标定出的实际速度写回 `self._speed`，不再沿默认 10 估算。
  - `_update_heading` 用 `self._speed * moved / planned_distance` 反馈，且传入本脉冲的规划向量和规划距离；修复双键串行脉冲越走速度估计越衰、后续按错时长的问题。
  - `_plan_pulse` 的最小转向时间 60ms→18ms，保留长直路的小侧向修正，避免一轮轮丢掉误差后蹭墙。
- `sc/route_schema.py`：新增 `pickup.method:"grab_left"`（最多 2 attempts，`hold_ms` 可设；120ms 是短点，不是 proven 的采集键位）。它走 `OwnedInput` 的鼠标 down/up，仅认提交后的严格新 `item×N`。**实机短点目前 0 条严格获得，故只能列为待验证动作，不能标成“普通攻击已实现”。**
- `sc/input_lease.py` / `tasks/gather_v2_engine.py`：`OwnedInput.mouse_down/mouse_up` 支持在长按期间继续 OCR；`grab_left` 的 hold 期间发现严格新获得会先留证据、发 `gain_observation phase="during_hold"`，再在 finally 松键。修复原因是既有实现等长按全部结束才 OCR，若快捷获得条在按住期间出现并消失，实机已有获得也可能被记成 `no_gain`。此修正只解决证据时序，不证明左键长按就是采集动作。
- `tools/test_gather_v2_offline.py`：新增朝向速度不衰减、保留小侧向修正、`grab_left` 仅鼠标且需严格获得、长按期间 toast 出现且结束时已消失仍能记账等回归；共 **36 tests OK**。
- 真实链路 smoke：`live/v2_runs/20261228-060507-smoke_gather_v2_move_c7-f0fb`、`...060645...c8-0dbd` 均 completed；P4 完整试跑 `...065013-mistletoe_church_north_gardens-0834`；布客完整走到两点 `...062106-mistletoe_boutique_circle-9a30`；桥前网络中断 `...063811-mistletoe_bridgehead-4e10`。不要只凭数量填路线通过。
- 游戏操作仅经键鼠/OCR/游戏自身地图和背包界面；没有读写游戏内存/改游戏文件。用户账号 UID 与原始帧只留本地。

## 8. 首次正向实机验收：蓝白发光株 ×1（2026-12-28 08:03:43）

- **证据目录**：`F:\bsp\_research\gather-routes-v2\live\v2_runs\20261228-080326-probe_p4_cyan_close_and_hold_attack-3dcb`（manifest/journal/ocr/frames/result/state 齐）。`result.json`: run `completed, ok=true, collected=1`; target `P4_real_cyan_upright_01` `status=picked, trigger=grab_left, units_confirmed=1, qty_confidence=high, event_ids=[t00-evt-0001]`。journal 08:03:43.014 `gain_observation phase=during_hold, raw=金枝栅寄生x1, qty=1`（OCR 把“槲”误作“栅”，严格别名解析归一），证据帧 `frames/t00-s02-a1-gain-held.jpg`。画面右侧清楚显示蓝白图标 `金枝槲寄生 ×1`，角色伸手、手旁白色环状光效；原先位于前方花带的亮蓝白直立发光株已不在原位。
- **独立库存核对**：成功后打开游戏“背包→其他材料”，同一蓝白果穗图标选中详情读数为 `×59`；此前 07:20、07:32 两次只读检查均为 `×58`。读后截图 `live/p4_inventory/after_attack_probes.png`，归档 `live/verified_inventory_x59_20261228-080504.png`；命中画面归档 `live/verified_pickup_gain_x1_20261228-080343.jpg`。没有用奖励/任务/其他物品冒充。
- **实机成功动作**：先在道路上通过慢速环视找到右侧橙粉花带中的**竖直、饱和青蓝/冷白发光株**；用鼠标相对转向让目标落在准星附近（最终证据 `live/p4_aim38/p4_aim38_20.jpg`，青白目标原图坐标约 x975,y512；扫描图 `live/p4_garden_scan/scan_38.jpg`）。正向 W 走 500ms 再次截图，目标仍居中且更大（`...walk500-0ea8/frames/t00-s00-raw-w.jpg`）；再 W 走 300ms 到近身（该 run 的 `t00-s00-raw-w.jpg` baseline 可见其很近）。随后 `pickup.method=grab_left, hold_ms=1800, attempts=2, wait_ms=5000`，**只在按住期间** OCR 即读到新严格获得，第一次尝试即成功并释放。无需 F、右键或等待自动拾取；不要照抄早期“proximity”。按键语义按 HUD 为左键“抓取”，动作是持续短程抓取/出手，不把它再误称为已证的普通攻击。
- **为什么这次被记到**：提交 `62148d0` 让 `OwnedInput.mouse_down` 保留按键并由引擎在按住期间反复读帧；新 toast 在按键尚未松开时已出现，旧实现要松键后才 OCR 会漏记。该正向 run 的 journal `input_down < gain_observation < input_up`；`frames/...gain-held.jpg` 是按住期间留存的原始命中画面。
- **路线化边界**：本次是“实机视觉闭环定位 + v2 动作执行”的正向探针，不是从固定传送点一键开始的完整发布预设。已验证可复用的要素是：到目标区域→目视找到蓝白直立发光株并转向居中→分小段 W 靠近并逐步截图确认目标变大且在正前→近身按住左键最长1.8s，同时严格监测 toast→成功后立即松键、结果/库存双证据。不同机器视角灵敏度、目标距离/遮挡与刷新仍需路线录制；当前未将研究探针放进 `routes/`，也不声称其余节点或每日刷新验证完成。
