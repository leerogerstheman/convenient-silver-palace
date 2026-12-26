# 打包后 exe 验收（`test_packaged_acceptance.py`）——非侵入式 v2

> 2026-12-27 整改。v2 已删除旧版会抢占用户前台、置顶窗口、发送系统键鼠或用屏幕抓取像素的整条代码路径。本文 §1–§8 是**现行工具**的安全边界、用法、验收口径与本次证据；v1 在 clean baseline 上的历史结果保留在文末“附录 A”，只作追溯，不能当作 v2 的工具结果或最终 twin 包的结论。
>
> 本机 v2 自检对象不是旧 clean baseline c3057e8，也不是 02:17 时的旧 2fa3 candidate，而是 lead 用 hardening 分支同一源码构建的 asInvoker 测试孪生包：`F:\bsp\_research\v1-release\build-twin\dist\ConvenientSilverPalace`（556 文件 / 566,431,558 bytes，exe SHA-256 `41fd920e444407091d34ef5bc6543e172b356992817940cc6697de64130e2150`）。

## 1. 先行结论（2026-12-27）

- **工具整改完成**：`AppSession` 用 `CreateDesktopW` 创建独立桌面 `WinSta0\CSPAccept-<pid>-<mode>-<n>`，再用 `CreateProcessW` 的 `STARTUPINFO.lpDesktop` 把 staging 副本放到该桌面。**不切换桌面、不调用任何前台/置顶/焦点 API、不向用户桌面创建窗口；独立桌面创建失败时直接失败，没有回退到用户桌面的路径。** 脚本源码里已不存在旧版 `ensure_foreground`/`click_owned`/`bring_own` 以及 pywinauto `click_input`、`keyboard.send_keys`、Pillow `ImageGrab` 等调用（见 §3 安全边界与 §8 对照）。
- **交互只用控件自己的 UIA Pattern**：先查元素支持的 Pattern，按 `Invoke → Toggle → SelectionItem → LegacyIAccessible DoDefaultAction` 选择并记录 `patternUsed`。隔离探测证明：原生侧栏 CheckBox 同时列出 Invoke/Toggle/LegacyIAccessible，**Toggle 返回成功但页面没变；Invoke 真实切页**；HTML 的“白天/黑夜”按钮同样支持 Invoke。故工具优先 Invoke，smoke 中六次导航与两次主题切换全部 `patternUsed=Invoke`。
- **像素只用 PrintWindow(PW_RENDERFULLCONTENT=2)**：离屏 32-bit DIB，区分 `capture_api_failed`/`window_unavailable`（粗类 `capture_failed`）与 `frame_blank_black`/`frame_blank_uniform`、旧主题残留（粗类 `app_not_repainted`）。本机实测 `PrintWindow(0)` 对该构建**始终全黑**（mean=0/std=0），已被探针证实并弃用；`PrintWindow(2)` 在 native 与 WebEngine 窗口都返回有效图。
- **F8 只用窗口定向 PostMessage**：`PostMessageW(自己的隔离桌面顶层窗口, WM_KEYDOWN/WM_KEYUP, VK_F8, lParam)`，不注册、不模拟系统键盘。它走应用窗口内 `keyPressEvent → request_stop("F8")` 的路径；空闲时应用按现有源码记录 **warn 级“当前没有运行中的任务”**（不是旧全局热键回调的 info 级“收到 F8”）。本次 smoke 实际观察到该日志新增与警告计数 +1，并把它作为 F8 回执，计入 expected；error=0、unexpected=0。**全局 RegisterHotKey 的 F8 回调/真实键盘路径未测试**（见 §7）。
- **防抢焦点自检/监控生效**：整个 smoke（含静态哈希）由只读线程每 0.2 s 采样用户桌面 `GetForegroundWindow`/`GetCursorPos`/顶层 z-order。基线前台是 DeepSeek Harness（hwnd 4262078、pid 15028，不属于控制器或被测进程）；**268 个样本中前台变化 0、属于本工具/被测进程的前台样本 0、用户桌面上本工具/被测进程窗口 0、置顶窗口 0；光标始终 [1252,645]，顶层窗口序列变化 0，监控错误 0**。任一安全 gate 失败都会使总 verdict 为 FAIL。
- **工具自检短 smoke：PASS（exit 0），52/52 checks，但这不是正式 30min full。** 参数 `--profile short --short-soak-seconds 20 --soak-dwell 1 --sample-seconds 2`；计划 20 s、实际 21.985 s；五次访问 5/5 接受，无失败；57.67 s 内完成 static → native → web → soak。证据：`F:\bsp\_research\v1-release\runs\acceptance-safe-smoke\twin-short-20s-3\summary.json`。
- **未运行 30min 全量**：按要求留给 lead。smoke 运行期间 lead 的旧候选 `runs\soak-final`（另一 CSP 实例）仍在跑，因此 twin 的进程打印了已知环境告警“全局 F8 注册失败（可能被其它程序占用，err=1409）”；它被归入 `knownEnvironmentWarnings`，不掩盖错误；窗口定向 F8 不依赖该全局注册，仍真实收到空闲回执。
- **唯一有意调整的旧门禁是静态清单文件数下限**（已获 lead 同意）：D2 裁剪后的正式候选约 556 文件（旧 3277），旧 `len(records) > 1000` 失效。现改为 `len(records) >= 500` **加**数量/唯一路径/逐行哈希格式/哈希清单逐项相等/摘要复算的完整性证明（§5）。主题、页面、六页、存活/卡死、访问数、时长等阈值**一个也没有放宽**。
- **最终 twin 的正式 `--profile long`（30min）及管理员上下文、真实游戏等仍未由本工具证明**，见 §7。
- **已知资源观察（不得称为无泄漏）**：lead 的 UIA 长测中主进程 handles 呈线性增长（预热后 RSS 稳定但 handles 增长明显）；不阻塞功能，但属待研究问题。本次 20 s smoke 仅有 7 个资源样本，太短，不能证实或排除该趋势；须以正式 full 的 soak 原始样本与 handles 首末/最大/趋势为准。

## 2. 如何复跑（含 30min 正式证据路径参数）

控制端固定解释器（已含 pywinauto/psutil/Pillow/pywin32/pefile；无需安装）：

```powershell
$py = "F:\bsp\_research\release-five\deps\venv-clean\Scripts\python.exe"
Set-Location F:\bsp\_research\v1-release\wt\acceptance

# 只读静态审计（不会启动 exe；exit 0 只代表静态 gate 通过）
& $py -X utf8 tools\test_packaged_acceptance.py `
  --app-dir "F:\bsp\_research\v1-release\build-twin\dist\ConvenientSilverPalace" `
  --evidence-dir "F:\bsp\_research\v1-release\runs\acceptance-v2-smoke\audit" `
  --profile audit

# 本次工具自检短 smoke（约 1 分钟；不是验收结论；复跑请换新目录）
& $py -X utf8 tools\test_packaged_acceptance.py `
  --app-dir "F:\bsp\_research\v1-release\build-twin\dist\ConvenientSilverPalace" `
  --evidence-dir "F:\bsp\_research\v1-release\runs\acceptance-safe-smoke\twin-short-20s-3" `
  --profile short --short-soak-seconds 20 --soak-dwell 1 --sample-seconds 2

# 正式 30min full（lead 运行；每次给全新 --evidence-dir；建议路径如下）
& $py -X utf8 tools\test_packaged_acceptance.py `
  --app-dir "F:\bsp\_research\v1-release\build-twin\dist\ConvenientSilverPalace" `
  --evidence-dir "F:\bsp\_research\v1-release\runs\acceptance-v2-30min-twin\evidence" `
  --profile long --soak-minutes 30 --soak-dwell 10 --sample-seconds 5 `
  *> "F:\bsp\_research\v1-release\runs\acceptance-v2-30min-twin\controller.log"
```

- `--evidence-dir` 是必须保存和回报的路径参数：所有报告、截图、只读桌面监控流 `safety\desktop_monitor.jsonl` 与 `safety\safety_summary.json`、每段 `runtime_logs\stdout.log|stderr.log`、隔离副本都在其下；不得与 `--app-dir` 相交，正式验收每次用**新目录**。
- `--profile long` 的 soak 计划值默认即 `--soak-minutes 30.0`（1800 s）、`--soak-dwell 10`、`--sample-seconds 5`；smoke 的 20 s/1 s/2 s 只用于验证工具可用，不得作为发布通过依据。
- 退出码：`0` PASS；`2` FAIL（任一 gate 失败/异常/安全自检失败）；`3` BLOCKED（如非提权会话运行 requireAdministrator 清单的包，工具不触发 UAC）。

## 3. 安全边界（实现与不可越过之处）

1. **启动隔离**：每段将 `--app-dir` 复制到 `<evidence>\_staging\<stage>\bundle`，工作目录为同段 `cwd`；在 `CreateDesktopW(..., 0x000F01FF)` 新建的桌面上启动副本 exe。`CreateProcessW` 显式传入**独立构造的 Unicode 环境块**（不是 `Popen(env=...)` 的局部字典），已剔除 `SP_WEB_UI/CSP_WEB_UI/SP_EXE_ADMIN/SP_EXE_CONSOLE/SP_GUI_TEST/SP_NO_HOTKEY/SP_EXE_DATAROOT/QTWEBENGINE_*调试变量/PYTHONPATH/PYTHONHOME`；仅 web/soak 加 `SP_WEB_UI=all`。隔离探测实际读到子进程环境 `SP_WEB_UI=all` 且无远程调试变量。
2. **绝不调用**（脚本已无这些可执行调用）：`SetForegroundWindow`、`SetWindowPos`、`BringWindowToTop`、`AttachThreadInput`、`ShowWindow`、`SetFocus`、`SetWindowLong*` 改窗口样式、`SwitchDesktop`、`click_input`、`type_keys`、`send_keys`、`keyboard.send_keys`、`SendInput`、`mouse_event`、`keybd_event`、`SetCursorPos`、`ImageGrab` 等。控制器只对**自己创建的隔离桌面窗口**做 UIA Pattern、`PrintWindow`、窗口定向 `PostMessage`/`SendMessageTimeout`（`WM_NULL` 存活探测）。
3. **用户桌面只读监控**：`DesktopSafetyMonitor` 只读调用 `GetForegroundWindow`、`GetCursorPos`、`EnumWindows`、`GetWindowThreadProcessId`、`GetWindowTextW`、`GetClassNameW`、`GetWindowRect`、`GetWindowLongPtrW`、`IsWindowVisible`、`IsIconic`、`DwmGetWindowAttribute`。不入队输入、不激活、不修改任何其它进程。
4. **前台自检**：开始任何 runtime 阶段前，用户桌面基线前台必须存在且不属于控制器/将被测进程；否则写 `safetyBlocked` 并 exit 2，不启动 exe。运行中若前台变成控制器、被测 exe 或其子进程，或用户桌面出现属于这些进程的可见顶层窗口/置顶窗口，或前台偏离基线（外部切换也算桌面不稳定）→ 对应 `safety.*` gate 失败。正式 full 请在空闲桌面运行；用户自己切窗导致的安全 gate 失败应重跑，不能解释为产品通过。
5. **F8 的边界**：只向自己进程在隔离桌面的顶层窗口投递 `WM_KEYDOWN`/`WM_KEYUP`；`lParam` 按文档带重复计数/扫描码，`keyDownPosted/keyUpPosted/sent` 与 Win32 错误码入报告。没有注入系统键盘、没有全局热键模拟、没有对用户桌面任何窗口发消息。守卫：绝不调用 F5/F6；唯一触发任务开始/环境自检/干跑等 HTML 按钮不会被本工具激活（只挑原生侧栏 CheckBox 与精确文本“白天/黑夜”的 HTML Button）。
6. **清理**：只终止 `AppSession` 自己创建的进程树与其 `bundle` 目录下的残留，随后关闭进程句柄与隔离桌面句柄；不碰其它 CSP 实例。smoke 三次启动均为 `exitCode=15`（主动终止），`aliveAfterCleanup=false`、`killedOnTimeout=[]`、`warnings=[]`，`handlesClosed={processHandle:true,desktopHandle:true}`。`stdout.log/stderr.log` 由 `STARTF_USESTDHANDLES` 重定向保存；此窗口化 PyInstaller 构建 smoke 中两份都是 0 字节（无控制台输出），若早期退出会把尾部拼入错误。
7. **隔离桌面依赖交互式窗口站 WinSta0 与桌面创建权限**；非交互服务/被限制的环境会 `CreateDesktopW` 或启动失败并记 ERROR/FAIL，工具不会退回用户桌面。

## 4. 截图、主题与 F8 的验收口径（不放松）

- **截图通道**：`PrintWindow(hwnd, hdc, 2)` 将整窗画进 `CreateCompatibleBitmap` 32 位 DIB，再 `GetDIBits` 转 RGB PNG；全程不读取屏幕像素、不要求窗口在前台或可见于用户桌面。探针：native mean=21.161/maxStd=27.542；web 初始 mean=25.444/maxStd=33.198；`PrintWindow(0)` 对同窗全黑 mean=0/std=0 → 明确弃用。
- **失败分类**（报告逐次留痕）：`captureStatus` 取 `ok | app_not_repainted | capture_failed`；精确类为 `capture_api_failed`（PrintWindow 返回 0/GetDIBits 不足行/异常）、`window_unavailable`（窗口不存在、隐藏、最小化、cloaked、空矩形）、`frame_blank_black`/`frame_blank_uniform`（PrintWindow+GDI 成功但整帧全黑或近均匀空白），以及画面有效但亮度不匹配目标主题的 `app_not_repainted`（陈旧/错帧）。`app_not_repainted` 的判定前提是本会话早先已由同一 `PrintWindow(2)` 通道取得非空图（smoke 的 native/web/soak 初始截图均非空）。
- **Pixel gate** 保持：`maxStd > 3.0 and mean > 1.0` 为非空；暗色目标 `mean < 80`、亮色目标 `mean > 100`，主题相对变化仍要求 `light > base+40`、`dark < light-40`；六页仍要求 UIA Document 标题、3 个页面专属标记、白天/黑夜按钮与主题分组，且连续两次完整快照 + 截图后复验页面与亮度和配置持久化。soak 仍每访问最多 15 次尝试，每次 `attempts` 记 `captureStatus`、`captureClass`、`screenshotMean`、`screenshotError`、post 状态；`visit_validation`/`visit_not_accepted` 的失败条件、阈值、15 次上限、`allPassed` 条件全部保留。
- **F8 gate 名称保留** `web.native_shell_F8_received_idle_stop_logged`，但回执证据由旧“收到 F8”改为当前构建在窗口内 F8 空闲路径实际输出的“当前没有运行中的任务”+ 警告计数增加；`web.logs_no_unexpected_warning_or_error` 要求 error=0 且 `unexpectedWarningCount=0`。`classify_log_warnings(names, expected_f8_idle=N)` 只把两类计为已知/预期：① 另一 CSP 已占全局 F8 的 err=1409 环境告警（原文照录 `knownEnvironmentWarnings`）；② 已由自身回执确认的 N 次窗口定向 F8 空闲告警（`expectedF8IdleStopWarnings`）。其它任何 warn 仍会使访问/阶段失败，soak 末尾的 `allPassed`、`failures=[]`、`targetMet`、`aliveAtEnd`、`hungAtEnd`、访问数及 planned/actual 时长条件未改。
- **soak F8** 仍只在 `logs` 页、时间和条件满足时执行一次，并写 `f8Events`/`soak_events.jsonl`；smoke 在 cycle1 elapsed≈20.766 s 触发并收到回执（`warningCount=2, expectedF8IdleStopWarnings=1, unexpectedWarningCount=0, errorCount=0, ok=true`）。

## 5. 静态清单完整性门槛的调整（经 lead 同意）

- 旧：`len(records) > 1000 and total > 0`。这是为 3277 文件的 clean baseline 写死的规模假设。
- 新（`static.inventory_sha256_complete`）：`len(records) >= 500 and totalBytes > 0`，并且写入后的 `static\file_inventory.jsonl` 与 `static\hashes.sha256` 必须通过 `static_audit.json.inventory.proof` 各项：
  - `countMatchesFilesOnDisk`：inventory 行数 == 实际遍历文件数 == records 数；
  - `uniquePathsMatchRecordCount`：unique path 数 == records 数；
  - `hashesFileLineCountMatches`：hash 文件行数 == records 数；
  - `allSha256WellFormed`：每条 `sha256` 都存在且为 64 位小写十六进制；
  - `hashesFileEntriesMatchInventory`：hash 文件逐行 `<sha256> *<path>` 与 inventory 逐项一致；
  - `inventoryDigestRecomputedMatches`：从写出的 inventory 重算摘要 == `bundleDigest`；
  - 同时 `totalBytes` 为全部文件大小之和，`totalFiles` 为实遍历文件数（报告保留）。
- 实测：twin **556 文件 / 566,431,558 bytes**，`bundleDigest=a2c6ce7c5fe18ed90fd339899c70c72cf5c6e72a2b43bda0816b04fb21a91ecf`，`inventory.complete=true`，10/10 static PASS。旧 clean baseline 的 3277 文件 / 682,059,965 bytes 记录（附录 A）在旧阈值下曾通过，该历史数量不被改写。调整只影响“文件数下限”这一过时规模假设；没有删除完整性检查，也没有改主题/页面/存活/时长等任何运行时验收。

## 6. 本次实跑证据（twin，工具自检非正式结论）

证据根：`F:\bsp\_research\v1-release\runs\acceptance-safe-smoke\twin-short-20s-3`；控制器日志 `...\acceptance-safe-smoke\twin-short-20s-3.log`。

| 阶段 | 结果 | 关键实测 |
|---|---|---|
| static | 10/10 PASS | 556 文件 / 566,431,558 bytes；34 个 web 白名单精确；引擎负载齐；locales 仅 en-GB/en-US/zh-CN；无 debug/DevTools；无 config/logs/shots/研究残留；manifest=asInvoker；exe SHA-256 `41fd920e…2150` |
| 安全基线 + native | 1 + 10 PASS | 基线前台 DSH；native `pid=33700`、隔离桌面 `CSPAccept-41196-native-936661`；无 HTML Document（`documents=[]`）、无 QtWebEngine 子进程；原生控件 实时画面/快捷操作/当前任务 齐；管理员标签=否；PrintWindow(2) mean=21.154、maxStd=27.527；副本无 config 生成、有隔离 logs/shots |
| web | 24/24 PASS | `pid=24256`；初始 Document 0.687 s；6 页依次 概览/每日任务/抽卡记录/独立任务/日志/设置 全部 UIA 标记齐、`patternUsed=Invoke`；暗色 mean：概览25.437、每日24.714、抽卡23.426、独立24.649、日志19.701、设置22.339；主题 设置暗22.339→亮235.906→暗22.362，config light/dark 持久化 True/True，`lightCaptureStatus=ok`、`darkCaptureStatus=ok`；F8 `sent=true`（PostMessage WM_KEYDOWN/UP），0.172 s 后 UIA 出现“当前没有运行中的任务”，警告2（1 条 err=1409 已知环境 + 1 条预期 F8 空闲）、错误0、unexpected 0；6 个渲染器存活；清理 exit15、无残留 |
| soak | 2/2 PASS | 计划20.0 s、实际21.985 s；cycle1、访问5/5、失败0；样本7/7存活、hung0；全部 theme/page 访问通过；mid F8 在 elapsed≈20.766 s 回执成功（warnings2/expected1/unexpected0/error0）；最终配置 light；清理 exit15、无残留；`allPassed=true`、`targetMet=true`、`aliveAtEnd=true`、`hungAtEnd=false` |
| 安全监控 | 5 条 safety gate 全 PASS（另有启动前基线 1 条） | 266 samples / 0 error / 0.2 s 间隔；基线=终态前台 hwnd 4262078 pid 15028 `DeepSeek Harness.exe`；`foregroundChanges=0`、`foregroundEverOwnedByHarnessSamples=0`、`ownWindowsOnUserDesktopSamples=0`、`ownTopmostWindowSamples=0`、`cursorStable=true`（[1252,645]）、`zorderStable=true`；`desktopSafety.cursorPositions` 说明全程未动光标 |

- 合计 **52 checks 全 PASS，failedChecks=[]，VERDICT PASS exit=0**，耗时 57.67 s（含静态哈希 556 文件）。这是 short 自检，不是正式验收结论。
- 相关原始文件：`summary.json`、`safety\safety_summary.json`、`safety\desktop_monitor.jsonl`、`static\static_audit.json`、`native\native_report.json`、`web\web_report.json`、`soak\soak_report.json`、`soak\soak_events.jsonl`、`web\screenshots\*.png`（9 张）、`soak\screenshots\*.png`、每阶段 `runtime_logs\stdout.log|stderr.log`。
- 隔离探针（整改前对旧 final-integrated 候选的短探针，不参与验收结论；证明机制可用）：`F:\bsp\_research\v1-release\runs\acceptance-safe-probe\probe2_result_web.json` 记录了 487 个 0.1 s 监控样本、`foregroundChangedSamples=0`、`foregroundOursSamples=0`、`cursorStable=true`、`zorderTopChangedSamples=0`、`userDesktopWindowsOfOurs=[]`；同批 `probe_native_wmi.log`/`probe_web_wmi.log` 记录 Toggle 无效/Invoke 有效、PrintWindow(2) 有效而 PrintWindow(0) 全黑。按 lead 指示，正式 twin 证据不用旧候选，故该探针只作机制旁证。

## 7. 限制、剩余风险与未验证

- **未跑 30min full**：最终 twin 的长稳/内存/句柄/六页×明暗主题循环是否通过、是否跑满 1800 s、`aliveAtEnd=true` 等，必须由 lead 用 §2 的 long 命令在全新证据目录复跑；本文件不把 20 s 自检当发布依据。以上所有 smoke 数值不能外推到 1800 s。
- **F8 全局路径未验证**：窗口定向 F8 验证的是应用“窗口内 F8/停止”兜底路径（应用日志自己承诺“全局 F8 注册失败仍可用窗口内 F8/停止按钮”）；全局 `RegisterHotKey` 回调 `on_hotkey_stop`（旧版会记 info“收到 F8”）与真实键盘/真实全局热键投递不在本无系统键鼠工具的验证范围，属已知未验证项。若未来要求验证全局热键，必须另行获得真实键盘/明确授权，不能由本工具推断。
- **UIA Pattern 依赖被测控件实现**：若 Qt/Chromium 未来版本不再支持 Invoke/Toggle/SelectionItem/LegacyIAccessible，或 Invoke 行为改变，工具会失败并写明 `supportedPatterns`/`error`，不会回退到鼠标键盘。本次探针发现 Qt 可勾选按钮的 Toggle 可能只改状态不触发 click，故 Invoke 优先；这是探针结论，不是普遍保证。
- **PrintWindow 的局限**：依赖 DWM 合成与窗口在隔离桌面可见（非最小化/非 cloaked）。若整帧全黑/均匀空白，工具只能判定“通道已在此前验证可用，但本帧应用侧未呈现可抓内容”（`app_not_repainted`），不能进一步区分是应用没绘制还是 DWM 没合成该帧；无论哪种都不会被接受为有效截图。纯 `PrintWindow(0)` 在本构建永远全黑，不能拿来做回退；其它抓取方案的切换需要重新隔离验证。
- **前台安全 gate 对桌面活动敏感**：用户/其它自动化在正式运行中切换活动窗口或抢焦点，会让 `safety.user_foreground_unchanged_throughout` 失败并导致总 FAIL（报告会记 `foregroundChanges`）。这不是产品缺陷，需在空闲桌面重跑。光标/z-order 的变化只记录在 `desktopSafety.cursorStable/cursorPositions/cursorChanges` 与 `zorderStable/zorderChangeEvents` 并做摘要，不单独作为硬 gate（用户移动鼠标/开合窗口不代表本工具发送了输入）。
- **隔离桌面只在交互式 WinSta0 下验证**：需要创建桌面与窗口的权限；会话 0/服务/锁屏/受限令牌环境可能 `CreateDesktopW/CreateProcessW` 失败（ERROR/FAIL，explicit no fallback）。管理员 `requireAdministrator` 包在普通令牌下仍直接 BLOCKED exit3，不弹 UAC；管理员上下文、真实游戏在连任务、F5/F6、JS console、跨机运行均未由本工具证明。
- **UIA/PrintWindow 读到的窗口在隔离桌面**：用户在测试期间看不到被测窗口（这正是安全边界）；测试期间被应用的事件循环/渲染器行为等同于可见窗口，但任何依赖真实前台激活、真实键盘焦点或系统输入法的功能不在本验收范围。
- **其它 CSP 实例**：若运行验收时已有别的 CSP 在用户桌面，被测实例的全局 F8 注册会得 err=1409（已知环境告警，正文不当作页面错误）；窗口定向 F8 仍独立工作。为减少干扰，正式 full 建议在没有其它 CSP/自动化占用桌面的窗口运行。

## 8. v1 → v2 变更对照（便于审查）

| 项目 | v1（附录 A 的历史结果所用） | v2（现行） |
|---|---|---|
| 启动位置 | 用户桌面，Popen，再 `ensure_foreground`/置顶/前台 | 新建独立 WinSta0 桌面，`CreateProcessW(lpDesktop)`，无激活、无桌面切换 |
| 操作控件 | 前台成功后 pywinauto `click_input` 坐标点击 | 控件自身 UIA Pattern（优先 Invoke），记录 `patternUsed` |
| 截图 | 抢前台后 Pillow `ImageGrab` 屏幕区域 | `PrintWindow(PW_RENDERFULLCONTENT)` 离屏 DIB，逐帧分类 |
| F8 | 抢前台后 `keyboard.send_keys("{F8}")`（全局热键路径，info“收到 F8”） | 仅窗口定向 `PostMessage WM_KEYDOWN/UP VK_F8`（窗口内路径，空闲 warn“当前没有运行中的任务”） |
| 防抢焦点验证 | 截图前后要求本窗口在用户前台（本身就是抢占） | 前台必须始终是外部用户窗口；0.2 s 只读监控 foreground/cursor/z-order + 安全 gates |
| 静态清单门槛 | `len(records)>1000`（3277 文件基线） | `len(records)>=500` + 逐项完整性证明（556 文件 twin 通过） |
| 日志 | DEVNULL | 每阶段 `runtime_logs\stdout.log|stderr.log` 显式重定向、大小/尾部入清理报告 |

# 附录 A：v1 旧版工具的历史证据（已被 v2 取代，仅追溯，不可作为现行工具或最终 twin 的结论）

> 下面 §4–§9 原文保留 v1 时代在 clean baseline c3057e8 上的记录：v1 的 full 当时判 **FAIL（exit 2）**，只有 static/native/web 通过、soak 因主题回退与约 1307 s 提前退出未跑满 1800 s。该运行依赖已删除的抢前台/系统键鼠/屏幕抓取路径，**v2 不会重现这些操作，也不应引用这些数值作为 twin 的验收结果**；保留仅为产品问题追溯和旧证据审计。旧 §0–§3 的用法/安全描述已由上文 §1–§8 取代，不再有效，不再保留。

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
