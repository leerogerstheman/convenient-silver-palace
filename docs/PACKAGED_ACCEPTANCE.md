# 打包后 exe 验收（`test_packaged_acceptance.py`）

本文独立说明「五项发布收尾」第 3 项：对 **PyInstaller one-folder 打包产物**做静态审计和真实桌面运行验收。它验收的是复制到隔离 staging 后启动的 `ConvenientSilverPalace.exe`，不是源码进程、离屏 Qt 窗口或源码单测。工具只提交测试脚本与本文档；原始证据在仓库之外的 `F:\bsp\_research\release-five\packaged`。

> 日期：2026-12-26（本机时间）。被测基线源码 `c3057e8`。本项没有执行任何 `pip install`、驱动安装/卸载、真实游戏启动或账号操作，也没有改生产 `dist`、真实 `_internal/config.json`、存档或 D2 的 worktree。

## 0. 结论摘要（先读）

- **正式 clean baseline full 判定：FAIL（exit 2），本项阻塞发布，不能写成“打包验收通过”。** `reports\clean-baseline-full\summary.json`：46 checks，44 通过，2 失败；static 10/10、native 10/10、web 24/24 全部通过，失败的只有 `soak.completed_target_without_crash_or_hang` 与 `soak.all_page_theme_visits_valid`。soak 计划 **1800 s**，实际仅 **1307.109 s**（约21分47秒）就因被测主进程消失而提前结束：`targetMet=false, aliveAtEnd=false`，**没有跑满30分钟**。
- **真实的主题/配置不一致（主进程仍在时观察到）**：第6轮点“黑夜”后写盘为 dark，首访设置页暗色截图通过；但约9秒后（`config.json` mtime `2026-12-27 00:04:30`）隔离配置实际变为 `"theme":"light"`，随后概览/每日/抽卡/独立任务四个目标为 dark 的访问各重试15次仍持续得到亮色（mean 145.956 / 177.123 / 178.718 / 174.624→174.849），而同一时刻 UIA 报告的是正确的页面 Document 与标记。第6轮 logs 重试至第12次时配置又回到 dark（mtime `00:14:34`）、暗色均值19.217并通过；mid-soak F8 也真实收到。第7轮请求切到 light 时 `saved=false, configNow=dark`。**这不是工具亮度阈值误报，也不是像素空图：配置值、文件改写时间、截图亮度、UIA 页面身份四类证据交叉一致。** 控制器在这些时点没有发出任何额外主题点击（事件流只有每轮开头一次主题动作）。
- **提前退出**：第7轮抽卡页第一次尝试只抓到暗色旧画面（目标 light），下一轮询窗口/控件已消失（`element not found`），随后 `process_dead @ elapsed 1307.109 s`。`cleanup.exitCode=0`、`killedOnTimeout=[]`、`warnings=[]`，不是控制器杀死，也不是非零崩溃码；是正常退出语义下的提前消失。仅凭本项无法断定是应用自身主动退出还是被外部优雅关闭，未取得应用崩溃转储/错误日志；需由产品方结合复跑定位。`target_not_met` 与 `not_alive_at_end` 是客观结果，总体 FAIL 不依赖归因。
- **仍可成立的局部结论**：干净重建的 asInvoker 包能默认原生启动；Web 首轮24条全部通过，冻结 exe 确实从 staging 加载包内 HTML 六页，初始主题切换/持久化、F8 回执均真实。以上只说明启动/首轮页面，不可抵消持续运行的主题回退与提前退出。
- 历史旧 spike 基线 `baseline-short` 仍是 PASS（43 checks、实际125.031 s），但它不是干净基线、只跑到约2分钟，不能作为本次 clean full 的通过依据。管理员实际运行、真实游戏连接/任务仍 UNVERIFIED。完整证据与逐项判定见 §4–§8。

## 1. 被测产物、构建来源与旧证据边界

| 角色 | 目录 | 文件数 | 字节数 | 结论 |
|---|---|---:|---:|---|
| 旧基线（只作历史参考） | `F:\bsp\_research\release-five\packaged\baseline\dist\ConvenientSilverPalace` | 3285 | 723,378,600 | spike venv 构建，`base_backend_deps.pth` 注入全局包，**不是干净发布基线** |
| D1 干净原件（未改动） | `F:\bsp\_research\release-five\deps\isolated-build\src\dist\ConvenientSilverPalace` | 见下 | 见下 | venv-clean 构建；D1 自检后在原件内留下运行日志 |
| **本项 clean baseline（full 被测对象）** | `F:\bsp\_research\release-five\packaged\clean-baseline-build\dist\ConvenientSilverPalace` | **3277** | **682,059,965**（650.46 MiB） | 本项从 venv-clean 重新构建的 asInvoker 干净包，**full 全部运行证据来自它** |
| 管理员 manifest 探针（只做静态） | `F:\bsp\_research\release-five\packaged\admin\dist\ConvenientSilverPalace` | 3285 | 723,378,600 | 旧 spike 环境上的 `SP_EXE_ADMIN=1` 探针，只证实 manifest 与静态审计，不代表管理员运行通过 |

- D1 干净原件在其自检前清单为 3277 文件 / 682,059,965 bytes（`deps\reports\onefolder-inventory-clean-summary.json`、`onefolder-inventory-clean.txt`）。D1 selftest 在原件生成 `_internal\logs\exe_selftest.txt`（1914 bytes），故现在直接数是 3278 文件 / 682,061,879 bytes。**本项没有删除或改写 D1 原件及其自检日志**；该日志属于 D1 证据，不是发布包应携带的文件。
- 为取得既干净又可复现的验收对象，本项把 D1 `isolated-build\src` 的源码快照（不含 D1 的 `build/`、`dist/`）复制到 `packaged\clean-baseline-build\src`，用 `F:\bsp\_research\release-five\deps\venv-clean\Scripts\python.exe`（Python 3.12.10）和该环境的 PyInstaller 6.22.3 / hooks 2026.11 **重新执行一次 asInvoker one-folder 构建**。未设置 `SP_EXE_ADMIN` / `SP_EXE_CONSOLE`，未安装任何包。构建日志：`F:\bsp\_research\release-five\packaged\clean-baseline-build\logs\build.stderr.log`（以及 stdout/pid）；实际结果与 D1 自检前清单逐字节一致：3277 文件、682,059,965 bytes。可据此排除 D1 自检残留、spike venv 全局包和个人运行文件。
- 本项重建 exe：`ConvenientSilverPalace.exe` 7,627,322 bytes，SHA-256 `e5e1bcbda405839121897c1b906c2bce8eedba894ad55e7c7030c5f4cd40e191`。由于 PE 构建时间戳/构建路径不同，其哈希与 D1 原件及旧基线不同是预期的；判断是否同一发布内容以源码快照、venv 和完整文件清单为准。
- D1 源码归档 `F:\bsp\_research\release-five\deps\isolated-build\source-c3057e8.zip` SHA-256 `a825d2622638674c42a5d92f49c9b20f79d644e523b9a7ba9d6456fd8d84a008`。D2 的 `footprint\builds\*`（含后来的 `baseline_clean` / `candidate_final` 等）**本项一次也没有运行或用作通过依据**；最终优化包合并后由 lead 用同一工具复跑。

## 2. 如何为任意 `--app-dir` 复跑

固定解释器（干净控制端，已含 pywinauto/psutil/Pillow/pywin32/pefile/rapidocr；不需要安装）：

```powershell
Set-Location F:\bsp\_research\release-five\wt\packaged
$py = "F:\bsp\_research\release-five\deps\venv-clean\Scripts\python.exe"

# 只看命令/默认值：--soak-minutes 默认 30.0，long profile 即全量
& $py -X utf8 tools\test_packaged_acceptance.py --help

# 任意 one-folder 目录（或目录内 exe 的完整路径）；证据目录必须与 app-dir 分离
& $py -X utf8 tools\test_packaged_acceptance.py `
    --app-dir "F:\path\to\final\ConvenientSilverPalace" `
    --evidence-dir "F:\bsp\_research\release-five\packaged\reports\my-final-full" `
    --profile long

# 管理员/UAC 尚未人工确认时，可只做只读静态审计（不会启动 exe）
& $py -X utf8 tools\test_packaged_acceptance.py --app-dir "<admin-package>" --evidence-dir "<new-dir>" --profile audit
```

| 选项 | 行为 / 实测使用 |
|---|---|
| `--app-dir` | one-folder 目录或其中 `ConvenientSilverPalace.exe`；工具只读取原件（清点哈希、复制）。 |
| `--evidence-dir` | 所有报告、截图、运行时副本都写到这里；不得等于、包含或位于 `--app-dir` 内，也不能被 `--app-dir` 包含。已存在目录会追加/覆盖同名阶段报告，**每次正式验收请给新目录**。 |
| `--profile audit` | 只跑 10 条 `static.*`：全量 SHA-256、web 白名单、QtWebEngine 负载、敏感/运行文件、PE manifest。不启动 exe。退出码 0 仅表示静态 gate 通过，**不是运行通过**。 |
| `--profile short` | static → 真实只读游戏探测 → native → web → soak。soak 默认 75 s；可用 `--short-soak-seconds`、`--soak-dwell`、`--sample-seconds` 调整。历史旧基线用了 125 s / dwell 8 / sample 5。 |
| `--profile long`（本项 full） | 同上四段；soak 计划值 = `--soak-minutes`（**默认 30.0 → 1800 s**），每页停留 `--soak-dwell`（默认 10 s），采样 `--sample-seconds`（默认 5 s）。本项显式传 `--soak-minutes 30 --soak-dwell 10 --sample-seconds 5`，参数原样记入 `summary.json.arguments`。 |
| `--keep-staging` | 默认每段结束删除 `_staging\<stage>`；加此开关保留 650 MB 级副本供排查。 |
| 退出码 | `0` PASS；`2` FAIL（任一 gate 失败或异常）；`3` BLOCKED（例如非提权会话下运行 requireAdministrator 清单的包，拒绝触发 UAC）。 |

执行模型与安全边界：

1. 每段把整个 `--app-dir` 复制到 `<evidence-dir>\_staging\<stage>\bundle`，把工作目录设为同一 staging 下单独的 `cwd`。启动的是**副本 exe**；发布原件、真实配置、真实存档不会被进程写入。`native` 段证明普通启动不会在副本生成 config；`web`/`soak` 段在副本生成 `_internal\config.json`、`logs/`、`shots/`，停止后差异复制到 `<stage>\runtime_outputs\`，staging 删除（本次默认不保留）。
2. 启动环境经 `sanitized_env()`：清掉 `SP_WEB_UI`、`CSP_WEB_UI`、`SP_EXE_ADMIN`、`SP_EXE_CONSOLE`、`SP_GUI_TEST`、`SP_NO_HOTKEY`、`SP_EXE_DATAROOT`、`QTWEBENGINE_REMOTE_DEBUGGING`、`QTWEBENGINE_CHROMIUM_FLAGS`、`QTWEBENGINE_DISABLE_SANDBOX`、`PYTHONPATH`、`PYTHONHOME`。仅 `web`/`soak` 额外设 `SP_WEB_UI=all`；`native` 不设。
3. **没有远程调试/注入**：不传 `--remote-debugging-port` 或 Chromium flags，不连 CDP、不注入 JS。进程身份、映射模块用 psutil 只读查询；交互用 Win32 窗口激活、pywinauto UIA 点击、Pillow 截屏。`QTWEBENGINE_*` 调试变量即使控制端继承也会被剔除；`web.no_remote_debugging_env_or_cmdline_flag` 核对实际 cmdline 无 `remote-debugging`。
4. 只按 F8（安全停止/空跑等待），**刻意不按 F5/F6**（F5 会尝试开始每日任务并请求提权，F6 会启动干跑）。不点击任务按钮；不启动、不聚焦、不输入真实游戏，只读枚举进程名/窗口标题/路径。只读探测保留在 `<evidence-dir>\game\readonly_probe.json`。
5. 清理：`AppSession.stop()` 先终止自己启动的进程及递归子进程，超时则 kill；再只清理可执行路径位于**本段 staging bundle** 内的残留，不碰其它 CSP 实例。报告里的 `cleanup.exitCode=15` 是测试结束主动终止被测进程的退出码，不是崩溃；`aliveAfterCleanup=false`、`killedOnTimeout=[]`、`warnings=[]` 才是清理判定。证据显示 6 个 `QtWebEngineProcess.exe` 正常随主进程退出。
6. 全局 F8 是 Win32 `RegisterHotKey` 单实例资源：同一桌面第二个 CSP 实例会打印已知环境警告 `全局 F8 注册失败（可能被其它程序占用，err=1409）…`，且系统此时把 F8 交给先注册者。**正式验收应在没有别的 CSP/自动化占用前台的空闲桌面运行**；工具把该已知警告与页面错误分开计，但 F8 实际回执仍必须观察到，绝不以源码推断代替。

## 3. 工具修订与自检记录（均不是验收 PASS 依据）

- 初版已在旧基线上跑过 `baseline-short`。续跑先保存三份旧 `short` 报告原文，再用派生只读脚本 `packaged\scripts\audit_evidence.py` 重算像素并复看字段；旧报告未被改写（只新增 `review_by_rerun.txt`）。
- 本轮先复跑一次自检短 soak（`--short-soak-seconds 20 --soak-dwell 1 --sample-seconds 2`，计划值并非正式 profile）。该次 20 s 自检通过后，又在同一干净包上尝试 full；约第 117 s 的 `logs dark` 访问暴露了测试工具自身的时序缺陷：主题重载期间 UIA 一度报出 logs 文档/标记，旧代码保留早期 `all_markers=True`，结果把**实际仍停在设置页**的截图命名为日志页，而随后缺少“警告/错误”计数器又被误记为产品失败。该次运行由本项主动终止（只终止自己的控制树与 staging 进程），目录**改名为 `reports\_aborted_clean-baseline-run1` 保留现场**；它没有 `summary.json`，**不是 FAIL 也不是 PASS，只是工具调试证据**。独立 OCR 复核 `review_ocr_run1_aborted.json` 记录了 `cycle002_logs_dark.png` 实际 OCR 为设置页；原始进展/样本/17张PNG留存（16次已接受访问+1张初始图；OCR逐页复核其中16张访问图）。
- 修复（更严格，不是放宽）：每次访问要求预期 Document 标题、页面标记、主题控件（日志页还必须出现实时“警告 N/错误 N”）在**连续两次 UIA 快照**中完整存在；截屏后再查一次最终 UIA 状态，必须仍是该页且亮度符合主题；不符合就重新点击并记录到每条 visit 的 `attempts`，最多 5 次仍不符才记失败。另新增 live 进程的 exe 路径/SHA-256/映射模块身份证据、采样趋势统计（每小时最小二乘斜率、10 个等样本桶均值）和 summary 的 soak 摘要。`web` 六页阶段同样改用稳定快照并以截屏后的最终标记计算 gate。
- 第一次修复后，在 D2 正在跑其 footprint 试验时做了一次 75 s 自检：该自检因桌面已被另一个 CSP 实例占用全局 F8（`err=1409`，web 与 soak 的 F8 回执未到）而 `VERDICT FAIL exit=2`，10/10 页面访问本身有效；目录保留为 `reports\_toolcheck-smoke-hardened-contended-FAIL`，**不作为产品失败或验收结果**。它说明并发实例会干扰 F8，因此正式 full 只在没有别的 CSP 进程的空闲窗口启动。
- 随后第二次 full 正式尝试（23:35:20 启动）前5轮正常；约第8分钟 D2 又启动 `footprint\runs\candidate_final_web_t1` 等新一轮试验，用前台自动化反复覆盖屏幕。工具新增的截屏后校验在 cycle6 `gacha dark` 正确发现所得图片均值约210.8、不是本窗口暗色图，连续5次重试都未取得可信画面后记 `visit_not_accepted`。该次由本项于23:44:51只终止自己的控制树与 staging 进程，目录保留为 `reports\_aborted_clean-baseline-run2-contended`，**没有最终 summary，不是验收结果**。原始临时图 `cycle006_gacha_dark.png` 的 OCR 可见叠入其它窗口内容，见 `reports\_aborted_clean-baseline-run2-contended\soak\screenshots`；同次共有36次已接受访问（36张有效访问图，另有1张初始图与1张被拒绝图，共38张PNG）可作工具重试有效性的旁证。
- 第三次加固（只提高证据可信度，不放松阈值）：`take_screenshot()` 仅在 Grab 前后 `GetForegroundWindow()` 都是本窗口时才保存/返回图片，否则丢弃重试；soak 每访问最多15次尝试，失败尝试写入 `attempts`。之后正式 full 于23:57:09启动；启动前及运行抽查（含 cycle6 异常前后）均未见其它 CSP 实例，只有本项 staging 的 exe/QtWebEngine 进程，F8 在 web 轮与 soak 轮均真实收到且日志警告/错误计数为0。因此最终 full 的主题异常与提前退出不能归因于 smoke 时的 D2 并发/抢焦点；`take_screenshot` 前后前台校验也在最终报告中留痕（失败尝试 `screenshotError=None`，说明取得了前台本窗图，只是主题内容与目标不符）。
- 交付脚本只使用标准库及项目已有第三方包；不联网下载模型/依赖；RapidOCR 仅用于本项**事后派生复核**截图，不是工具验收门槛。

## 4. 证据总表与实测结果

证据根：`F:\bsp\_research\release-five\packaged\reports`（下列相对路径均相对它）。

| 证据目录 | 对象 / profile | 判定 | checks | 实际 soak | 说明 |
|---|---|---|---:|---|---|
| `baseline-short\summary.json` | 旧 spike 基线，short（控制器也是 spike venv） | **PASS**，exit 0 | 43/43，`failedChecks=[]` | 计划 125.0 s，实际 **125.031 s**（dwell 8 s，sample 5 s） | 历史参考；只证明旧包当时行为，**不能当干净基线** |
| `admin-audit\summary.json` | admin 探针，`--profile audit` | 静态 **PASS**，exit 0 | 10/10 `static.*` | 未运行 | manifest=`requireAdministrator`；`actualAdminRuntime.status=NOT_TESTED…` |
| `admin-launch-attempt\launch_attempt.json` | admin 探针普通完整性直接 CreateProcess | 被 Windows 拒绝 | — | 无进程 | `WinError 740 ERROR_ELEVATION_REQUIRED`；无 UAC 弹窗/无进程/原目录无新增文件 |
| **`clean-baseline-full\summary.json`** | **本项重建 clean asInvoker 基线，full=`long`** | **FAIL**，exit 2 | 44/46 通过；`failedChecks` 2 条（均 `soak.*`） | 计划 1800.0 s，实际仅 **1307.109 s**（dwell 10 s，sample 5 s；提前退出、未达目标） | **正式验收结论=FAIL**；静态/原生/首轮web全过，长稳主题回退并提前退出；报告/截图/原始样本均在此目录 |
| `_aborted_clean-baseline-run1\` | 同干净包，修复前首次 full 尝试 | 中止，非验收 | 无 summary | 中止时约 166 s | 保留工具缺陷现场与 OCR 复核；**不计入结果** |
| `_aborted_clean-baseline-run2-contended\` | 同干净包，第二次 full 尝试，与 D2 新一批试验并发 | 中止，非验收 | 无最终 summary | 中止时约9分钟（前5轮完整+部分第6轮） | 保留工具拒绝外部覆盖截图/主动终止现场；**不计入结果** |
| `_toolcheck-smoke-prehardening-PASS\` | 同干净包，自定义 20 s 自检 | 工具自检 PASS | 46/46（当时版本） | 22.328 s / 计划20 s | 非正式 profile，不作验收 |
| `_toolcheck-smoke-hardened-contended-FAIL\` | 同干净包，自定义 75 s 自检，与 D2 试验并发 | 自检 FAIL（F8 外部占用） | 有失败 gate | 75.0 s | 10/10 页面 OK；F8 因 err1409 未到；非验收 |

`summary.json` 的 `failedChecks=[]`、每个 `checks[].ok=true` 与退出码 0 三者一致才算正式 PASS；各阶段细分在 `static\static_audit.json`、`native\native_report.json`、`web\web_report.json`、`soak\soak_report.json`，原始逐次访问在 `soak\soak_events.jsonl`，原始资源样本在 `soak\soak_samples.jsonl`。正式 full 的派生只读复算见 `clean-baseline-full\review_derived.json` / `review_derived.txt`（不改写任何原始报告）。

### 4.1 旧 `baseline-short` 实读（保留的历史结果）

- 退出 0、`verdict=PASS`、43 检查全部通过、`failedChecks=[]`；`startedAt 2026-12-26T22:39:39+08:00`，总耗时 166.31 s；控制器 `F:\bsp\_research\webengine-spike\venv\Scripts\python.exe`（即被 `.pth` 注入的 spike 环境），appDir 为旧 `baseline\dist`。其 soak `status=PASS, allPassed=true, targetMet=true, actualSeconds=125.031, cyclesCompleted=2, visits=12/12, failures=[]`。
- 旧 short soak 的 14 个样本全部存活且 `hung` 计数 0；主进程 RSS 329.81→407.06 MB、子进程 RSS 合计 86.16→561.53 MB、主进程 private 818.99→1143.93 MB、句柄 2790→3095、线程 121→118、子进程数 1→6；日志警告/错误均 0，2 次主题切换持久化成功，mid-soak F8 实际收到。**只有 125 s（约2分钟），增长主要包含按页创建 6 个渲染器的预热**，不能据此判断长期稳定，也不能外推到干净包；它只说明旧包当时能启动、六页可点、阈值内通过。
- 报告当时的 `unverified` 四项：真实游戏连接/任务、未按 F5/F6、JS console 未抓；旧报告自身 limitations 还说明 asInvoker 只测普通权限及有限窗口不证明无泄漏。新 full 重新审视并仍保留这些边界，见 §6–§7。

### 4.2 clean baseline full：静态审计（10/10 PASS）

- 文件清单：**3277 文件、682,059,965 bytes**；`bundleDigest=12e7104542489480f25b275dd44052fd9fed5ccba4a947a7bcf92a81c918efd7`；逐文件哈希在 `static\file_inventory.jsonl` / `static\hashes.sha256`。exe 7,627,322 bytes、SHA-256 `e5e1bcbda405839121897c1b906c2bce8eedba894ad55e7c7030c5f4cd40e191`，与构建输出一致。
- `_internal\web` 恰为白名单 34 个文件（14 css/16 js/6 html 等按清单计数），无缺失、无额外、无嵌套；包含 `overview/daily/gacha/independent/logs/settings` 六份 html 与它们依赖的 bridge/theme/backdrop。`.html=6`、`.css=14`、`.js=16` 也体现在扩展统计。
- QtWebEngine 负载齐全：`PySide6\QtWebEngineProcess.exe`、`Qt6WebEngineCore.dll`、`Qt6WebEngineWidgets.dll`、`Qt6WebChannel.dll`、`qtwebengine_resources.pak`、`icudtl.dat`、`v8_context_snapshot.bin` 等全部 present；locales 仅 `en-GB.pak,en-US.pak,zh-CN.pak`；无 debug/DevTools 资产。包内没有 `config.json`、抽卡个人存档、`.log`、`logs/shots` 目录、research/tools 等泄漏文件；谱系来自 venv-clean 构建，文件数/字节与 D1 自检前清单一致，不含旧 spike venv 的全局包污染。
- PE `RT_MANIFEST`（资源类型24）解析成功，`requestedExecutionLevel=asInvoker uiAccess=false`，PE x64 subsystem GUI(2)。控制端 `controllerElevated=false`；UAC 策略 `EnableLUA=1, ConsentPromptBehaviorAdmin=5, PromptOnSecureDesktop=1, FilterAdministratorToken=1`。静态对帐 `actualAdminRuntime=not_applicable_asInvoker`。

### 4.3 clean baseline full：native 默认原生（10/10 PASS）

- 不设 `SP_WEB_UI`，启动副本 `pid=39300`，窗口标题 `Convenient Silver Palace · 每日助手`，4 s 级到窗（启动记录见报告），进程存活、`hung=false`（当时主进程 RSS 198,971,392 bytes、1945 句柄、34 线程、0 孩子）；UIA 有 `实时画面/快捷操作/当前任务` 等原生控件，`documents=[]`、无 `QtWebEngineProcess.exe` 子进程、无 Web 主题控件 → 默认走原生 Qt，而非被 HTML 替换。
- 原生 UIA 显示 `普通权限=True`、`管理员：否=True`、`管理员：是=False`，与控制端非提权一致。截图 1625×1100，平均亮度 21.209、最大通道标准差 27.721（非空非纯色），见 `native\native_overview.png`、`native\uia_native_overview.txt`。
- 普通启动后副本没有 `_internal\config.json`（`configExistsAfter=false`），仅在隔离副本创建空的 `_internal\logs`、`_internal\shots`；`runtimeChanges.createdFiles=[]`。`cleanup.exitCode=15, aliveAfterCleanup=false, warnings=[]`，无残留。

### 4.4 clean baseline full：web (`SP_WEB_UI=all`) 真实打包 WebEngine（24/24 PASS）

启动副本 `pid=40436`，exe 路径 `...\clean-baseline-full\_staging\web\bundle\ConvenientSilverPalace.exe`，工作目录为同一 staging 的空 `cwd`；到首窗 4.0 s，首份 HTML Document 出现 0.406 s，首个子进程 `QtWebEngineProcess.exe pid=35360` 立即出现。驱动方式是从**原生 Qt 壳的侧栏**逐页点击，再读取 Chromium 无障碍树；每页标题、三组页面专属标记、主题控件、fallback 短语与真实截屏同时核对：

| 页（点击侧栏） | UIA 实际 Document 标题 | 页面标记（运行时逐项） | 切页耗时 s | 暗色截图 mean / maxStd | 截图 |
|---|---|---|---:|---|---|
| 概览 | `概览 · Silver Palace` | 实时画面 / 快捷操作 / 游戏窗口 | 0.078 | 25.492 / 33.342 | `web\screenshots\00_overview_dark.png` |
| 每日任务 | `每日任务 · Silver Palace` | 今日流程 / 预期与实际 / 运行日志 | 0.593 | 24.769 / 30.063 | `01_daily_dark.png` |
| 抽卡记录 | `抽卡记录 · Silver Palace` | 出金记录 / 抽卡明细 / 最近高星 | 0.360 | 23.481 / 23.819 | `02_gacha_dark.png` |
| 独立任务 | `独立任务 · Silver Palace` | 采集路线 / 单项执行 / 其他工具 | 0.375 | 24.704 / 27.783 | `03_independent_dark.png` |
| 日志 | `运行日志 · Silver Palace` | 打开日志目录 / 界面就绪 / 运行日志 | 0.438 | 19.214 / 21.689 | `04_logs_dark.png` |
| 设置 | `设置 · Silver Palace` | 界面外观 / 本地存储 / 常规 | 0.438 | 22.393 / 23.966 | `05_settings_dark.png` |

所有页 `fallbackPhrases=[]`（没有“加载失败/回退原生/已回退/不可用”），`白天`/`黑夜`按钮与主题分组控件存在，`alive=true, hung=false`。各页 UIA 原文在 `web\uia\*.txt`。这些 Document 标题与页面专属标记只可能来自实际渲染的本地 HTML，而运行证据进一步锁定**渲染者就是隔离副本里的冻结 exe 与其捆绑运行时**：

- 主进程实测 `psutil` exe = `...\_staging\web\bundle\ConvenientSilverPalace.exe`，cmdline 仅该副本路径；`sourceExeSha256 == stagedExeSha256 == e5e1bc…e191`（gate `web.main_process_is_the_staged_copy_with_source_hash`）。
- 同一存活主进程在 staging 根下映射了 **60 个**模块，包含 `Qt6WebEngineCore.dll`、`Qt6WebEngineWidgets.dll`、`Qt6WebChannel.dll`、`Qt6Core.dll`、`Qt6Quick.dll`、`python312.dll` 及 `QtWebEngineCore.pyd` 等（完整名字见 `web_report.json.processIdentity`）；初始渲染子进程 `pid=35360` exe = `...\_staging\web\bundle\_internal\PySide6\QtWebEngineProcess.exe`，其下另有 24 个映射模块且包含 `Qt6WebEngineCore.dll`。即 **冻结主程序本身加载并运行了包内引擎和包内 HTML**，不是本机 Python 源码、不是离屏探针、更不是旧 `baseline-short` 截图复用。
- 六页后仍有 6 个 `QtWebEngineProcess.exe` 孩子（每页独立渲染进程），`childCount=6`；主进程与子进程 exe/cmdline 全部指向本段 staging；最终主进程 `alive=true,hung=false`，RSS 416,350,208 bytes、3133 句柄、125 线程，子进程 RSS 合计 561,463,296 bytes。六个孩子（pid 35360/12608/18280/35232/11272/29000）分别约 86.78/99.74/83.59/85.74/82.23/97.37 MB。单次启动结束由工具清理，`cleanup.exitCode=15, aliveAfterCleanup=false, killedOnTimeout=[], warnings=[]`，未留下自己的进程。
- 副本差异：`createdFiles=["_internal/config.json"]`，`createdDirs=["_internal/logs","_internal/shots"]`，`modifiedFiles=[]/removedFiles=[]`；只发生在 staging 副本，交付/重建源目录未写入。`runtime_outputs` 保留副本生成的配置与日志供核对。
- **主题切换是真实 HTML UI 行为**：切换前副本没有 config；在 HTML 设置页点 `白天` 后，隔离配置持久化为 `{"ui":{"theme":"light"}}` 对帐 `lightConfigAfter=light`，截图 `web\screenshots\settings_light.png` 平均亮度由 22.393 升到 **178.888**、std≈97.1；再点 `黑夜` 后配置回 `dark`，`settings_dark_restored.png` 平均亮度回 **22.417**、std≈24.1。两个按钮 `click_ok=true`，转换期间 Document 仍为 `设置 · Silver Palace`。亮度阈值与实际配置双层验证，排除只改 CSS 缓存或只改配置不重绘。
- **F8 为真实停止热键回执**：在前台为本窗口时发送 F8；`foregroundBefore=true, foregroundAfter=true, sent=true, receivedTextPresent=true`。日志 UIA 实际出现 `警告 0`、`错误 0`、`界面就绪 · F5 开始每日任务 · F6 干跑 · F8 停止任务`、`收到 F8（当前没有运行中的任务）`、`显示 3 / 3 条`；`knownEnvironmentWarnings=[]、unexpectedWarningCount=0`。F8 后仍是 `运行日志 · Silver Palace` HTML 文档，`logs_after_f8.png` 非空。未按 F5/F6、没有任务启动或账号请求。
- 9 张 web 阶段截图（六页暗色、`settings_light.png`、`settings_dark_restored.png`、`logs_after_f8.png`）经 Pillow 重算：9 张全部 1625×1100、互不重复、均非空（均值范围 19.214–178.888，最大通道标准差最小 21.689）；经派生 OCR/亮度复核，9 张的明暗均与预期一致，其中 8 张 OCR 命中页面专属关键词；`settings_light.png` 的 OCR 只读出16段低信息量通用词、未命中设置专属关键词（亮色图的OCR局限，不等于空图），该页身份由工具原始 UIA `web\uia\90_settings_light.txt`、Document 标题、配置 light 与像素亮度变化共同证明。

### 4.5 clean baseline full：长稳 soak 实测 —— FAIL（主题异常 + 提前退出）

原始报告 `reports\clean-baseline-full\soak\soak_report.json`，逐次访问 `soak_events.jsonl`，63行资源样本 `soak_samples.jsonl`；派生只读复核 `review_derived.json` / `review_derived.txt`、`review_ocr_final.json`。

**总体指标**

| 指标 | 实测 | 判定/说明 |
|---|---|---|
| 计划/实际 soak | plannedSeconds **1800.0**，dwellSeconds 10.0，sampleSeconds 5.0；actualSeconds **1307.109**（wallDuration 同） | `targetMet=false`：少跑 **492.891 s**，未完成30分钟 |
| 结果 | `status=FAIL, allPassed=false, targetMet=false`；`failures` 共11条 | 总体 FAIL，exit2 |
| 存活/卡死 | `aliveAtEnd=false, hungAtEnd=null`；63个样本中62个alive、1个alive=false（最后1307.109s）；`samplesHung=0` | 前约21分47秒存活且无卡死样本，最后观察到进程消失；不是 hung |
| 主进程退出 | `cleanup.exitCode=0`，`killedOnTimeout=[]`，`warnings=[]`，`aliveAfterCleanup=false`；stop时已无该PID | 工具没有杀它；退出码0是正常退出语义，不是非零崩溃码。触发原因未定位（可能应用主动退出或外部优雅关闭），不夸大为“崩溃”也不断言纯属外部 |
| 轮次/访问 | `cyclesCompleted=6`；记录访问 **40**，达标 **32**，未达标 **8**（失败明细11条，含非访问项） | 第6轮有4个暗色页失败但logs最终恢复；第7轮在gacha/independent间进程消失 |
| 日志警告/错误 | 最后观测 `warningCount=0, errorCount=0`，`unexpectedWarningCount=0`，`knownEnvironmentWarnings=[]`（全部已接受logs访问见原始字段） | 主题/退出问题没有以应用日志 warn/err 报出；不是日志计数漏抓导致误判 |
| soak 内 F8 | cycle6 logs dark 接受后 `elapsed=1005.921 s`（00:14:38）发送：`sent=true, receivedTextPresent=true, ok=true` | 全局F8在本项进程手中时回执真实；无外部抢占告警 |
| 清理/原件 | `cleanup` 见上；`runtimeChanges.createdFiles=["_internal/config.json"]`、createdDirs logs/shots、modified/removed=[]；`runtime_outputs` 已归档副本配置 | 重建源目录仍3277文件/682,059,965 bytes、无 config/logs/shots 残留；最终无本项exe/QtWebEngine进程 |

**主题切换与回退时间线（关键缺陷证据）**

| 轮次动作时刻（本地时间） | 期望 | 点击返回/配置观测 | 结果 |
|---|---|---|---|
| cycle1 23:57:58 | light | click成功，saved=true, config=light | 该轮页面亮色且正常 |
| cycle2 23:59:12 | dark | saved=true, config=dark | 正常 |
| cycle3 00:00:42 | light | saved=true, config=light | 正常 |
| cycle4 00:01:55 | dark | saved=true, config=dark | 正常 |
| cycle5 00:03:08 | light | saved=true, config=light | 正常；cycle5结束约00:04:20 |
| cycle6 00:04:21 | dark | saved=true, config=dark；00:04:23 settings暗色截图 mean22.393、UIA设置页标记正确 → **通过** | 首访正常 |
| cycle6 00:04:30起 | dark | 隔离副本 `_internal\config.json` 的 mtime=`00:04:30`、内容 `ui.theme="light"`（运行中读回；runtime_outputs保留的最终版本 mtime为`00:14:34`dark）；控制器此间只在dwell采样，**没有主题点击** | 隔离配置/页面在无控制器主题命令时变为亮色（写入来源待查） |
| cycle6 overview | dark | 15次尝试 clickOk=true、Document/标记/主题控件均正确；截图mean恒 **145.956**（亮色概览），15次`brightnessMatchesTheme`不成立 | **失败**，未接受为证据；末次尝试图留磁盘 `cycle006_overview_dark.png` |
| cycle6 daily | dark | 15次点击/页面均正确；mean恒 **177.123**（亮色每日） | **失败**；`cycle006_daily_dark.png` |
| cycle6 gacha | dark | 15次点击/页面均正确；mean **178.717→178.717**（亮色抽卡） | **失败**；`cycle006_gacha_dark.png` |
| cycle6 independent | dark | 15次点击/页面正确；mean **174.624→174.849**（亮色独立） | **失败**；`cycle006_independent_dark.png` |
| cycle6 logs | dark | 多次重试后第12次尝试被接受：mean **19.217**、Document运行日志、warn0/err0；此时运行时配置已回到 dark（最终config mtime `00:14:34`） | 接受；但前4页失败已成立。随后mid-soak F8实际回执 |
| cycle7 00:14:59 | light | clickOk=true但 **saved=false, configNow=dark**（写盘/生效失败） | `theme_toggle` 失败；实际仍暗色 |
| cycle7 overview | light | 15次均mean **25.492**（暗色概览，目标亮） | **失败**；`cycle007_overview_light.png` |
| cycle7 daily | light | 15次均mean **24.769**（暗色每日） | **失败**；`cycle007_daily_light.png` |
| cycle7 gacha | light | 第1次文档/标记/后验失败，截图mean23.479暗色；之后点击找不到控件（窗口已消失） | **失败**；`cycle007_gacha_light.png`为进程消失前最后画面 |
| cycle7 independent | light | 访问前 `sess.alive()=false` | `process_dead @1307.109s`，循环终止；`target_not_met`、`not_alive_at_end` |

补充说明：cycle2 overview 曾一次 `documentSeen=false`（当时仍是上一页每日），下一次点击正常；cycle6 logs 试了12次最终在暗色真实渲染时接受。两者证明重试是“等页面/主题稳定再取证据”，不会用失败图凑通过。所有失败访问的 `rec.screenshot=None`、`rec.ok=false`、`error="page did not remain a stable complete render after retries"`；完整逐次 attempts 在 `soak_events.jsonl`。其中 cycle6 概览/每日/抽卡/独立与 cycle7概览/每日的失败尝试均显示 `postScreenshotPage=true, postScreenshotDocument=true`、markers/themeControls/logCounters均true、fallback=[]，仅亮度与目标主题不符；cycle7 gacha第一次在截图后窗口已不在。不要把这些“页面身份正确但主题错误”误写成加载了源码或页面打不开。

**内存/句柄/线程/子进程实测（资源趋势）**

63个样本：index0–60在 elapsed约5.234–401.296 s（连续、约每5 s，首段含启动预热）；index61在 **1011.843 s**（cycle6 logs恢复暗色被接受后dwell）仍存活；index62在1307.109 s为已退出（rss等为None/0，不计入范围统计）。所以“首401秒+约1012秒一点”有数据；401–1011 s 与1011–1307 s大部分时间因访问失败/重试没有进入采样，**不是全程连续曲线**。报告统计取所有alive数值样本（62个）。

| 指标（主进程除注明） | 首值@5.2s | 峰值@观测窗 | 首段末@401.3s | 晚点@1011.8s | 首→末alive变化/备注 |
|---|---:|---:|---:|---:|---|
| RSS MB | 329.89 | **410.62** | 408.12 | 379.43 | 总+49.5 MB；约3min后大致在390–410 MB平台，晚点回落到379 |
| Private bytes MB | 819.62 | **1189.52** | 1189.52 | 956.04 | 总+136.4 MB；前3min上升后1090–1190间波动，晚点956 |
| 子进程RSS合计 MB | 86.05（1个） | **621.45** | 621.45 | 612.41 | 预热创建6个引擎后约580–612 MB附近；仍非30min完整证明 |
| 句柄 | 2805 | **3132** | 3129 | 3118 | 预热到约3110后基本平台，峰值3132；总+313 |
| 线程 | 121 | **122** | 121→约117 | 117 | 范围117–122，末值117，无持续增长 |
| 子进程数 | 1 | **6** | 6 | 6 | 每页一个渲染器，约80s后稳定为6直到结束 |

工具按全体样本做了最小二乘每小时斜率（见 `soak_report.json.resourceStats.*.trend`，单位原始值）：主RSS **+209.42 MB/h**、private **+1120.05 MB/h**、子进程RSS **+1862.93 MB/h**、句柄 **+1050.49/h**、线程 **-8.97/h**。这些全窗斜率被前80秒“从1个渲染器扩到6个”的预热强拉高，且末桶跨越大段未采样时间，**不能当作稳态泄漏速率**；等样本十分位桶均值更直观：主RSS MB `[345.19,362.25,387.18,399.81,408.80,392.70,390.60,398.21,395.87,396.69]`，子进程合计 MB `[157.30,411.57,551.59,561.19,572.67,579.78,588.57,589.61,594.15,603.66]`，句柄 `[2849.0,3027.17,3112.33,3110.83,3112.86,3107.67,3108.83,3123.17,3124.33,3126.29]`，线程 `[121.33,120.0,118.33,117.5,117.57,117.0,117.17,119.33,119.17,119.29]`。读法：前3分钟主要是预热成本，之后观察到的窗口没有持续失控的RSS/句柄飙升，但晚段采样稀疏且进程在21分47秒消失，**本项不签“无泄漏/30分钟稳定”**；发布内存门限应结合产品阈值并在修复后重跑完整30min。

**截图真实性复核**

- `soak\screenshots` 共40张PNG：1张启动初始暗色概览（`cycle00_overview_dark.png` mean25.492）+ **32张已接受访问** + **7张被拒绝但仍留盘的失败尝试图**。所有40张非空非纯色；派生OCR对全部40张均识别出与文件名预期一致的页面关键词。
- 32张已接受访问图 + 初始图的亮度均与当时目标主题一致（暗色<80、亮色>100且std阈值）。7张拒绝图恰为：`cycle006_{overview,daily,gacha,independent}_dark.png` 实际亮色（mean145.956/177.123/178.718/174.849，std约97–108），`cycle007_{overview,daily,gacha}_light.png` 实际暗色（mean25.492/24.769/23.479，std约30–33）。它们留在磁盘是为了审计“看到了什么”，**不是通过证据**；`soak_report.visitsOk=32`、`failures`及事件 `ok=false/screenshot=null`已排除。
- 这些像素结果与工具未改写的旧图判读一致：同一包同样的亮/暗均值基线（如暗色概览25.49、亮色概览145.96、暗色日志19.21、亮色日志约178）在旧 `baseline-short` 与本次 clean full 首轮重现，说明不是显示器/截图通道整体失真，而是运行到后段主题状态真的翻转。



## 5. 管理员上下文（UAC）核对与边界

- `ConvenientSilverPalace.spec` 中 `ADMIN = os.environ.get("SP_EXE_ADMIN", "0") == "1"`，并把 `uac_admin=ADMIN` 交给 PyInstaller EXE 构参。旧 `admin` 构建日志出现 `Building because uac_admin changed`，其 manifest 与 baseline 差 11 bytes 左右，符合只改清单。
- 原始证据保留：`F:\bsp\_research\release-five\packaged\logs\manifest_probe.txt`（含旧 baseline asInvoker 与 admin 两个 exe 的完整 RT_MANIFEST 原文、SHA-256）；本项又对 admin 目录跑 `--profile audit`，新证据 `reports\admin-audit\static\embedded_manifest.xml` 与 `static_audit.json`：

| 项 | clean 重建基线（实测运行） | admin 探针（只静态） |
|---|---|---|
| exe SHA-256 | `e5e1bcbda405839121897c1b906c2bce8eedba894ad55e7c7030c5f4cd40e191` | `b89fd7c6fe4eed39b56a7071631d4b068fba8fb5509ce50238cbc67dd7e7c082` |
| 大小 / 清单 | 7,627,322 bytes；3277 文件 / 682,059,965 bytes | 7,780,363 bytes；3285 文件 / 723,378,600 bytes（旧 spike 环境探针） |
| RT_MANIFEST | `requestedExecutionLevel="asInvoker" uiAccess="false"` | **`requestedExecutionLevel="requireAdministrator" uiAccess="false"`**，资源类型24、`uac_marker_present=true`、subsystem=2 |
| 实际运行 | 普通完整性实测运行（full 总判定 FAIL，见§4.5）：原生标签“管理员：否/UIA”与实际一致，无管理员权限 | **未运行为管理员**：无提权会话、无人工确认 UAC，工具 runtime profile 在非提权下直接拒绝（exit3），不弹 UAC。 |

- 普通完整性下对 admin 探针的额外非破坏尝试（`packaged\scripts\probe_admin_launch.py`）：控制端 `IsUserAnAdmin()=false`，用 `subprocess.Popen`→`CreateProcessW` **直接**启动原 admin exe（不 ShellExecute、不 runas、不计划任务、不改注册表），OS 在创建进程前拒绝：`winerror=740 ERROR_ELEVATION_REQUIRED`（“请求的操作需要提升”），`processCreated=false`、`matchingTargetProcessesAfter=[]`、`newPidsDelta=0`、原 `admin\dist\ConvenientSilverPalace` 旁无新增文件。见 `reports\admin-launch-attempt\launch_attempt.json`。这只是一次被拒记录，**没有管理员运行、UI、任务或权限边界结论**；也没有绕过 UAC。
- admin 探针构建自旧 spike 基线（3285 文件，与旧 baseline 同环境），仅用于核对 manifest；它不是本项 clean 重建产物。若发布策略要求 `requireAdministrator`，需另建清洁 admin 包并由能人工确认 UAC 的 lead 在已提权桌面实跑；本项没有对任何管理员版做运行验证（asInvoker 清洁基线的 full 本身也因§4.5问题 FAIL），不得写成“管理员版通过”。

## 6. 真实游戏只读探测与未验证路径

- 旧 baseline-short 与本次 full 的 `game\readonly_probe.json` 都是只读快照（psutil 进程名/exe/cmdline + Win32 枚举可见窗口标题/类）。本次 full 快照时间 2026-12-26T23:57:12+08:00：`realGameRunningObserved=false`，`matchingRealGameProcesses=[]`、`matchingRealGameWindows=[]`；`silverPalaceLikeProcesses` 只有常驻 `SilverPalaceLauncherGlobal.exe` 与 `SilverPalaceMonitorGlobal.exe`（没有 `SilverPalaceClient-Win64-Shipping.exe`，也没有真实游戏窗口；旧报告当时还见到 D2 的其它 CSP 测试窗口/进程，它们按名字子串列出但不被当成真实游戏）。工具不把启动器/监控进程的存在推断为游戏在线。
- 因而 **真实游戏 connected 状态识别、游戏任务实际执行（每日/抽卡/战斗/账号数据变更）为 UNVERIFIED**。full 的原生/HTML 页面在无真实游戏下展示的是待机/未连接的真实实际状态；F8 回执也是“当前没有运行中的任务”。没有为了凑通过去启动真实客户端、登录账号或点击任务。
- 真实游戏专属风险（游戏更新改变 UI/进程名、实际 OCR/地图/输入、权限弹窗、账号选择、任务副作用）无法由本项任何 PASS 覆盖，需要经授权的实机验收或明确以离线/合成方式另行验证。

## 7. 逐项结论、限制与发布意义

| 项目 | 结论 | 依据 / 边界 |
|---|---|---|
| clean 重建包来源、清单、白名单、敏感文件、QtWebEngine 负载 | **PASS**（静态10/10） | §4.2；3277/682,059,965；不包含旧 spike 全局包注入与 D1 自检日志 |
| 默认原生启动（asInvoker 普通权限） | **PASS** | §4.3；真实冻结 exe、无 WebEngine 子进程/Document、原生控件与截图 |
| 打包 exe 实际加载捆绑 HTML 六页 | **PASS** | §4.4；六页 Document+标记+六渲染器；主进程 exe/哈希/映射模块与渲染器 exe 均在 staging；非源码非旧图 |
| HTML 内主题切换、配置持久化、实际重绘回到暗色 | **PASS** | §4.4；config light/dark 与三张截屏亮度真实变化 |
| F8 空闲停止回执（原生壳+Web page） | **PASS（无外部抢占时）** | web 与 full soak 中实际收到；警告0错误0。并发第二个 CSP 可占全局 F8（err1409）→环境限制，正式验收须空闲桌面 |
| full long soak 跑满计划、全程存活不卡死 | **FAIL** | 仅1307.109 s < 1800；主进程提前消失（exit code0，原因未定位）；无hung样本，工具未杀。见§4.5 |
| 每轮六页+明暗主题访问、日志警告/错误 | **FAIL（访问层）**；已接受访问的日志warn0/err0 | 40次记录中32次接受、8次未达标；第6/7轮主题回退导致7页视觉不符，日志计数本身0错误。见§4.5 |
| 内存/句柄趋势是否泄漏或达发布阈值 | **UNVERIFIED；30min稳定性 FAIL** | 前401s观察为预热后平台+波动，晚段采样稀疏、未跑满；无泄漏证明，也未设产品内存阈值。见§4.5 |
| 管理员上下文实际启动、UI、提权任务 | **UNVERIFIED** | 只证实 admin 探针 manifest=requireAdministrator 与普通启动被拒 WinError740；本项 full 为 asInvoker |
| 真实游戏在连时识别与实际任务 | **UNVERIFIED** | 探测时真实客户端未运行；未启动/未点击任务 |
| F5 每日任务、F6 干跑、任何账号写操作 | **NOT TESTED / UNVERIFIED** | 明确不按、不点；不拿源码/离屏测试冒充 |
| JS console 报错捕获 | **NOT CAPTURED / UNVERIFIED** | windowed 正式包无控制台，本项不加远程调试；以 UIA 文本、应用日志计数、截图像素为据；不排除未显示的前端控制台消息 |
| 无 Python/无 VC++ 运行时的干净机/另一台机器 | **本项未验证** | 本机实测的是冻结 one-folder 副本与包内运行时身份；跨机环境属 D1/发布部署项，不能从本机局部运行结果外推（且 full 已 FAIL） |
| D2 优化候选/最终发布包 | **未由本项验收** | 本项只验 clean c3057e8 重建基线；lead 合并后用同一脚本对最终包重跑，旧证据不得冒充最终包结果 |

## 8. 发布意义、阻塞项与后续动作

**结论：clean baseline c3057e8 的 asInvoker 冻结包本次 full 验收 FAIL，作为发布门禁应保持未通过，不能把静态/原生/首轮网页的通过扩大为“打包版稳定可发布”。**

已由实测确认可用的部分：干净 venv 重建包文件谱系正确、无个人/自检残留；冻结 exe 默认原生启动；`SP_WEB_UI=all` 首轮真实加载六页并映射包内Qt引擎；初始明/暗主题切换持久化；F8可收到；首段资源增长与6渲染器预热吻合、之后短时间内未继续恶化。这些是后续修复回归的正面基线。

**仍阻塞发布/必须处理的事项（按优先级）**

1. **主题持久化与UI一致性（产品缺陷，full直接失败项）**：重复运行到第6轮出现隔离配置从 dark 被改为 light、实际页面与目标主题相反；第7轮切 light 写入失败且配置仍 dark。可能涉及主题状态/配置保存被其它页面或延迟回调覆盖。需要产品方复现最短步骤、定位写入来源、修复后以同一工具在干净桌面重跑；本项只做验收不改产品代码。复现证据链：`soak_events.jsonl` 的 theme/visit attempts、`soak_samples.jsonl` 时间线、`soak_report.json.failures`与每轮 themeToggles、保留的 rejected PNG、运行时 `config.json` mtime/最终值、OCR复核 `review_ocr_final.json`。
2. **长稳提前退出原因未定位（发布阻塞）**：主进程在约1307 s以退出码0消失，导致计划1800 s未跑满；可能是应用主动退出或被外部优雅关闭。应取得应用退出日志/转储、在无其它自动化干扰的干净桌面复跑确认是否再现；在跑满30min且全程存活前，稳定性门禁不得放行。本项 full 启动前及运行抽查未见 D2 footprint 应用；没有证据把它归因于已知的 D2 测试并发，也不能排除外部优雅关闭，需进一步取证。
3. **管理员上下文仍 UNVERIFIED**：只有 admin 探针静态 manifest=`requireAdministrator` 与普通启动被拒 WinError740。若发布清单用管理员，需另建清洁 admin 包并由人工确认 UAC 后在提权桌面对真实 admin 产物跑 full；不得用 asInvoker 的静态/运行结果代替。若最终改成 asInvoker，也须修改发布预期并保留普通权限测试。
4. **真实游戏连接与任务未验证**：没有真实客户端在线，也未运行F5/F6或账号写操作；实机 connected/任务属于上线前的另行验收范围，不能由UI页面/F8空闲回执推断。JS console未抓仍需以已知限制披露。
5. **最终发布包不是本项被测对象**：D2 优化候选/最终包（本项未运行）可能改变体积、启动或渲染器内存；lead 合并后必须用本工具对最终二进制重新跑 `--profile long`（若工具或产品改了主题路径，先复测短循环再跑满30min）。本项旧 `baseline-short` 只留作历史；D1原件未被改写；不得把本次 clean 基线首轮 web PASS 当成最终候选 full PASS。

修复后最低复验标准：static(10)+native(10)+web(24)+soak两条全部通过，最终 `verdict=PASS exit0, failedChecks=[]`，soak `actualSeconds>=1800, targetMet=true, aliveAtEnd=true, hungAtEnd=false, samplesHung=0, visitsOk==visitsTotal, failures=[]`，且保留原始样本/截图供复核；若再次出现主题/退出异常，继续按 FAIL 报告，不调整阈值掩盖。

## 9. 关键证据索引（绝对路径）

- 正式 full 总报告：`F:\bsp\_research\release-five\packaged\reports\clean-baseline-full\summary.json`（**VERDICT FAIL exit2**）。
- 正式 full 派生复核（只读、非工具原始输出）：`F:\bsp\_research\release-five\packaged\reports\clean-baseline-full\review_derived.json`、`review_derived.txt`、`review_ocr_final.json`、`review_runtime_timeline.json`。正式 full 分段：`...\clean-baseline-full\static\static_audit.json`、`native\native_report.json`、`web\web_report.json`、`soak\soak_report.json`；耗时明细：`soak\soak_samples.jsonl`（每个样本含时间戳/elapsed/RSS/private/children Rss/句柄/线程/CPU/存活/hung）、`soak\soak_events.jsonl`（主题、每次 visit 的 attempts/标记/截图哈希/警告）。截图：`web\screenshots\*.png`、`soak\screenshots\*.png`、`native\native_overview.png`。
- 旧证据原文：`F:\bsp\_research\release-five\packaged\reports\baseline-short\summary.json` 及同目录各阶段原始报告/截图；本项仅追加只读重算 `review_by_rerun.txt`。旧控制器 `logs\accept_baseline_short.*.log` 保留。
- 重建构建：`F:\bsp\_research\release-five\packaged\clean-baseline-build\logs\build.stderr.log`、`build.stdout.log`、`build.pid`；产物 `...\clean-baseline-build\dist\ConvenientSilverPalace`。D1 原件与其报告保持原样：`F:\bsp\_research\release-five\deps\isolated-build\src\dist\ConvenientSilverPalace`、`deps\reports\onefolder-inventory-clean*.json/txt`、`deps\reports\packaged-selftest.out.log`。
- 管理员：`F:\bsp\_research\release-five\packaged\logs\manifest_probe.txt`（原始）、`reports\admin-audit\summary.json` / `static\embedded_manifest.xml` / `static\static_audit.json`、`reports\admin-launch-attempt\launch_attempt.json`、`scripts\probe_admin_launch.py`。
- 正式 full 运行日志：`F:\bsp\_research\release-five\packaged\logs\accept_clean_full.stdout.log`（含全部 PASS/FAIL 行与 VERDICT FAIL exit=2，stderr为空0字节）/ `.stderr.log` / `.pid`；soak副本生成物归档：`reports\clean-baseline-full\soak\runtime_outputs\_internal\config.json`（最终 dark、mtime 00:14:34），staging已清理。自检/中止诊断：`reports\_aborted_clean-baseline-run1\`（含 `review_ocr_run1_aborted.json`）、`reports\_aborted_clean-baseline-run2-contended\`、`reports\_toolcheck-smoke-prehardening-PASS\`、`reports\_toolcheck-smoke-hardened-contended-FAIL\`、`logs\clean_full_run1_aborted_stop.json`、`logs\clean_full_run2_aborted_stop.json`。派生分析脚本保留在 `F:\bsp\_research\release-five\packaged\scripts\`（不在产品树内，不参与运行）。
- 复跑工具与文档（提交在分支）：`F:\bsp\_research\release-five\wt\packaged\tools\test_packaged_acceptance.py`、`F:\bsp\_research\release-five\wt\packaged\docs\PACKAGED_ACCEPTANCE.md`。
