# 发布部署说明：运行时依赖与两种启动方式

面向发布负责人、打包人员和想从源码试用 HTML 前端的开发者。用户操作见 [README](../README.md) 与 [USER_GUIDE](USER_GUIDE.md)；HTML 页面/桥接设计见 [WEB_UI](WEB_UI.md)。本文只讨论**依赖、打包产物与部署路线**。

> 结论：**正式发布以 one-folder 发布包为主路线**，Python、Qt 6.12.1、Qt WebEngine 以及全部 Python 第三方包都随包捆绑，终端用户不装 Python、不跑 pip、不单独安装 WebEngine，也不需要安装 Visual C++ 可再发行组件。源码运行是给开发者/试用者的第二条路线：用专用 64 位 Python 3.12 venv 安装 `requirements.txt`，**绝不改动**系统 `D:\Python312`。两条路线下默认界面仍是原生 Qt Widgets；HTML 前端始终由 `SP_WEB_UI` / `CSP_WEB_UI` 按进程显式开启。

## 1. 两条受支持的路线

| | A. 主路线：one-folder 发布包（终端用户） | B. 源码试用/开发：专用 venv |
|---|---|---|
| 适用对象 | 普通玩家、正式发布 zip | 开发者、想修改/调试界面的人 |
| Python | **不需要**；`_internal\` 自带 CPython 3.12 运行时 | 需要 64 位 CPython 3.12（仅用于创建 venv） |
| 依赖安装 | **不需要 pip**；运行时全部在包内 | 仅在该 venv 内 `pip install -r requirements.txt` |
| Qt / WebEngine | 包内自带 Essentials + Addons + WebEngine 6.12.1 全套 | 按 `requirements.txt` 精确锁定 6.12.1 套件 |
| 默认界面 | 原生 Qt Widgets（不加载 WebEngine） | 原生 Qt Widgets（不加载 WebEngine） |
| 开启 HTML | 仅本次进程设置 `SP_WEB_UI` / `CSP_WEB_UI` | 同左（在装有 WebEngine 的 venv 中） |
| 失败时 | 未启用/加载失败逐页回退原生并写 warning | 无 WebEngine 的解释器照常原生启动；设置开关也逐页回退 |

主路线选它的理由：新 HTML 前端只在设置环境变量后才加载，但所需 WebEngine 运行时体量大（三个 PySide6 wheel 安装后约 650 MiB，且 sdist/二进制扩展多），让终端用户自行 pip 安装既增大支持成本，也容易落入本机 `D:\Python312` 这种多版本混杂状态。one-folder 包把已验证的一套运行时冻结交付，端用户零安装，也不会看到 Qt/pip 版本冲突。

## 2. 路线 A：终端用户运行发布包

正式发布包由 `ConvenientSilverPalace.spec` 经 PyInstaller 以 one-folder 形式构建（打包配置由发布打包工作项维护，本文不修改它）。目录结构：

```text
ConvenientSilverPalace\
  ConvenientSilverPalace.exe      启动入口
  _internal\                      CPython 3.12、PySide6/Qt、WebEngine、业务依赖、web\ 静态资源…
```

- 解压后保持整个文件夹完整，**不要只复制 exe**，也不要删 `_internal\`。
- 直接双击 `ConvenientSilverPalace.exe`：默认原生 Qt 界面，不创建 WebEngine 进程。
- 想试用本地 HTML 页面时，只需在启动它的终端/快捷方式里为本进程设置开关后重启程序：

```powershell
# PowerShell：本次终端里的进程生效，不写 config.json
$env:SP_WEB_UI = "overview"        # 单页；all=六页，或 logs,daily,settings…
Start-Process .\ConvenientSilverPalace.exe
# 想恢复纯原生：Remove-Item Env:SP_WEB_UI（或关掉该终端）
```

```bat
:: cmd.exe
set SP_WEB_UI=all
ConvenientSilverPalace.exe
```

- 页名：`overview`、`daily`、`gacha`、`independent`、`logs`、`settings`；`all` 全部六页；`off`/`0`/`none`/`false`/未知值忽略。`CSP_WEB_UI` 是别名，同时设置时 `SP_WEB_UI` 优先。开关不写入 `config.json`。
- 按包内文件与 PE 导入审计，终端用户不需要安装：Python、pip、PySide6-Essentials/Addons/WebEngine、OpenCV、onnxruntime、VC++ Redistributable（未在全新无 VC++ 的虚拟机实测）。
- 系统要求：64 位 Windows 10/11。包内自带 VC++ 运行库（`VCRUNTIME140*.dll`、`MSVCP140*.dll` 等随 Python/Qt 复制）；Windows 10/11 自带的 UCRT（`api-ms-win-crt-*`、`ucrtbase.dll`）和系统 DLL（kernel32/user32/d3d11/dxgi 等）不属于 Python 包。不支持在精简掉这些组件的旧系统或不完整系统上运行。
- 包内 `vendor\vgamepad-0.2.0\` 含 vgamepad 的 MIT LICENSE、客户端 DLL 及 ViGEmBus 安装 MSI；虚拟手柄类任务所需的 **ViGEmBus 内核驱动**是独立系统组件，不属于 Python/HTML 前端依赖，也不会由 HTML 前端启用动作安装。发布前如需在干净机器使用虚拟手柄功能，请另行确认驱动安装与 UAC 流程。

## 3. 路线 B：从源码试用（独立 venv，不装全局）

前置：64 位 CPython 3.12（本仓库在 3.12.10 x64 上验证）。推荐直接让脚本创建项目内被 `.gitignore` 忽略的 `.venv\`：

```powershell
# 在仓库根目录；只需普通的用户权限
powershell -NoProfile -ExecutionPolicy Bypass -File tools\setup_source_venv.ps1
```

脚本行为：仅用基础解释器执行 `python -m venv` → 在 venv 内安装 `requirements.txt` → 运行 `tools\check_runtime_deps.py --require-web` 自检。它不升级/卸载/安装基础解释器的任何包。若 `py -3.12` 不可用，可显式传 `-PythonExe "C:\Path\To\Python312\python.exe"`；也可传 `-VenvDir D:\csp-venv` 放到仓库外。

手动等价命令（必须注意 vgamepad 的环境变量，原因见 §5）：

```powershell
$repo = "F:\bsp\silverpalace"                 # 你的仓库路径
& "D:\Python312\python.exe" -m venv "$repo\.venv"
$env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = "true"   # 只让 vgamepad 不调用 msiexec 安装驱动
& "$repo\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "$repo\requirements.txt"
& "$repo\.venv\Scripts\python.exe" -X utf8 "$repo\tools\check_runtime_deps.py" --require-web
```

运行源码（`gui.bat`/`run.bat` 使用的是 PATH 里的 `python`，并不保证指向 venv；验证部署请直接用 venv 解释器）：

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 gui_launcher.py                         # 默认原生，不加载 WebEngine
$env:SP_WEB_UI = "overview"                           # 仅本进程；关闭终端或删除变量即恢复默认
& $py -X utf8 gui_launcher.py                         # 仅 overview 走本地 HTML
```

自检工具可以随时只读运行：

```powershell
& $py -X utf8 tools\check_runtime_deps.py             # 原生可用即 PASS；WebEngine 缺失只报 UNAVAILABLE
& $py -X utf8 tools\check_runtime_deps.py --require-web  # 要求 HTML 也可用，缺/坏/版本不齐则 exit 1
& $py -X utf8 tools\check_runtime_deps.py --json      # 机器可读，供 CI/验收留档
```

退出码约定：`0` = 原生运行时就绪（加 `--require-web` 时 HTML 也就绪）；`1` = 原生依赖缺失/版本不符，或 `--require-web` 下 WebEngine 不可用。脚本只读取包元数据并做导入检查，不启动 GUI/游戏/WebEngine 浏览器进程，不读写 `config.json`、抽卡存档、日志或截图。

## 4. 依赖清单与版本口径

运行时第三方导入（对 `gui/`、`sc/`、`tasks/`、入口脚本共 70 个 `.py` 做 AST 审计）与 `requirements.txt` 对应关系：

| 运行时用途 | 发行包/约束 | 说明 |
|---|---|---|
| 原生界面 | `PySide6-Essentials==6.12.1` | `QtCore`/`QtGui`/`QtWidgets`；传递拉取 `shiboken6==6.12.1` |
| HTML/WebChannel | `PySide6-Addons==6.12.1` | `PySide6.QtWebChannel`（仅在启用页面的 host 中懒导入） |
| HTML 引擎 | `PySide6-WebEngine==6.12.1.140` | `QtWebEngineCore`/`QtWebEngineWidgets`、`QtWebEngineProcess.exe`、Chromium resources/locales |
| OCR/视觉 | `opencv-python>=4.10,<5`、`numpy>=1.26,<3`、`Pillow>=10`、`rapidocr_onnxruntime>=1.4.4`、`onnxruntime>=1.17` | `onnxruntime` 也是 rapidocr 的传递依赖，显式列出便于观察版本 |
| 系统/输入/窗口 | `psutil>=5.9`、`pywinauto>=0.6.8`、`pywin32>=306` | `pywin32` 提供 `win32api` 等；`pywinauto` 传递拉取 `comtypes`、`six` |
| 虚拟手柄 | `vgamepad>=0.2.0`（仅 sdist） | **运行时实际导入的是 `vendor/vgamepad-0.2.0` 副本**；见 §5 |
| 其他传递包 | `rapidocr_onnxruntime`/`onnxruntime` 等带入 | `pyclipper`、`Shapely`、`PyYAML`、`tqdm`、`flatbuffers`、`protobuf`、`packaging`、`colorama` 等 |

**Qt 必须成套使用**：`PySide6-WebEngine 6.12.1.140` 的元数据要求 `PySide6_Addons==6.12.1`，后者要求 `PySide6_Essentials==6.12.1`，后者要求 `shiboken6==6.12.1`。因此不能只升级其中一个；`requirements.txt` 精确锁定这三个发行包，`shiboken6` 由其传递锁定。`tools/check_runtime_deps.py` 会核对 `shiboken6` 与 Essentials 是否相同、实际 `qVersion()` 是否等于 Essentials 版本。`PySide6` 元包（轮子集合）本身不需要安装。

非 Qt 依赖保留范围约束而不是逐项死锁，以便在干净环境解析到当前官方兼容版本。2026-12-26 在全新 venv 的实际解析结果与验证记录见交付报告与证据目录；升级任一 Qt 组件或大版本前请重新执行干净安装与自检。

## 5. 干净安装必须知道的坑：vgamepad 会调用 msiexec

`vgamepad 0.2.0` 在 PyPI **只有 sdist、没有 wheel**，其 `setup.py` 在 pip 的构建/元数据阶段检测 ViGEmBus 注册表项，未识别到时执行：

```text
msiexec /i ...\vgamepad\win\vigem\install\x64\ViGEmBusSetup_x64.msi
```

这会弹出 UAC/安装界面，甚至安装/修复一个内核驱动；即使机器上已有驱动，其注册表探测也可能识别不到而再次触发。它不是无人值守的 Python 依赖安装行为。上游在 `vendor/vgamepad-0.2.0/README.md`（以及 PyPI sdist 自带的说明）明确给出跳过方法：**在运行 pip 的同一环境设置 `VGAMEPAD_SKIP_VIGEMBUS_INSTALL=true`**。`tools/setup_source_venv.ps1` 默认就是这样做的；手动安装请照 §3 设置。该环境变量只影响 pip 安装阶段，不改变 CSP 功能。

- CSP 的 `sc/gp.py` 会把 `vendor/vgamepad-0.2.0` 插到 `sys.path` 最前再 `import vgamepad`，所以业务实际用的是仓库内副本；`requirements.txt` 里的 `vgamepad` 行仅为保留上游 pip 包/驱动钩子的显式入口与版本记录。自检把它标成 optional pip metadata，缺失只警告；即使不装这个 pip 包也不会让 HTML 前端不可用。
- 驱动本身是虚拟手柄任务的系统前提；本文与 HTML 前端默认路径都不要求安装它。脚本的 `-InstallVigemDriver` 是为明确想尝试上游 MSI 的人保留的显式开关，发布验证未走该分支。
- 不要从本机既有研究 venv（如 `_research\webengine-spike\venv`）直接充当发布构建环境：它的 `site-packages\base_backend_deps.pth` 把 `D:\Python312\Lib\site-packages` 注入 `sys.path`，里面混有多个互相覆盖的 OpenCV 发行版及不同版本的 Pillow/onnxruntime 等；用它构建会把全局包带进产物。发布构建必须用按本文新建的专用 venv。

## 6. 依赖自检与验收命令

```powershell
# 1) 完整源码 venv（按 requirements.txt 装齐）——实际输出 native=READY html=READY -> PASS，退出码 0
& .\.venv\Scripts\python.exe -X utf8 tools\check_runtime_deps.py
& .\.venv\Scripts\python.exe -X utf8 tools\check_runtime_deps.py --require-web   # 同样 exit 0
& .\.venv\Scripts\python.exe -X utf8 tools\check_runtime_deps.py --json         # 机器可读

# 2) 仅原生依赖的干净 venv（从 requirements 去掉 Addons/WebEngine 两行）——实际输出 native=READY html=UNAVAILABLE -> PASS，exit 0
& .\.venv-native\Scripts\python.exe -X utf8 tools\check_runtime_deps.py
#    同一解释器加 --require-web 实际 exit 1（说明为什么不能在该环境启用 HTML）

# 3) 上游只读契约（隔离 temp 配置/合成数据；不启动真实游戏）
$env:QT_QPA_PLATFORM = "offscreen"; $env:PYTHONIOENCODING = "utf-8"
$out = "F:\bsp\_research\release-five\deps\evidence\contract-no-engine"
& "D:\Python312\python.exe" -X utf8 -B tools\test_web_integration_offline.py --child no-engine --out $out
#    实际 PASS no-engine (21 checks), exit 0：默认无开关原生；SP_WEB_UI=all 六页逐页回退 + 6 条 warning；原生日志/控件可用；无 WebEngine 模块被导入
& "F:\bsp\_research\release-five\deps\venv-native\Scripts\python.exe" -X utf8 -B tools\test_web_integration_offline.py --child no-engine --out $out-clean
#    实际同样 PASS no-engine (21 checks), exit 0（没有全局包污染的干净原生 venv 复验）
& .\.venv\Scripts\python.exe -X utf8 -B tools\test_web_integration_offline.py --child default --out $out-default
#    实际 PASS default (30 checks), exit 0：即使解释器带 WebEngine，不设开关也绝不导入 PySide6.QtWebEngine* / gui.web_host / gui.web_pages
$env:QTWEBENGINE_CHROMIUM_FLAGS = "--disable-gpu --no-sandbox"
& .\.venv\Scripts\python.exe -X utf8 -B tools\test_web_integration_offline.py --child alt-env --out $out-alt
#    实际打印 PASS alt-env (18 checks) 且 evidence json ok=true；见下方退出码说明
```

说明：

- `test_web_integration_offline.py` 的 `--child` 单模式入口会自建临时目录、临时 `config.json`、合成抽卡存档/路线并替换后台执行边界，不触碰真实用户数据。上面显式设置 `QT_QPA_PLATFORM=offscreen`，不会弹出真实窗口；`--child default/no-engine/alt-env` 只运行相应模式，完整脚本的其余子模式（六页逐页场景、all、en 等）属于集成验收，不在本部署项重复执行。
- **alt-env 的离屏退出码**：在 `QT_QPA_PLATFORM=offscreen` + `QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu --no-sandbox"` 下，CSP_WEB_UI=overview 真实加载了 `csp://app/overview.html?theme=dark`，`document lang=zh-CN ready=1`，QWebChannel 恰为 `cspOverview + cspTheme`，桥响应正常，并生成非单色页面截图（1072×796，286 个抽样颜色）与整窗截图；但进程在写完 evidence、打印 PASS 之后的 Qt/Chromium 析构阶段以 `-1073741819`（0xC0000005，Windows 事件日志指向 `Qt6Quick.dll`）退出。去掉上述 Chromium flags 重跑仍旧 `-1073741819`，且离屏页面截图退化为单色。故离屏 alt-env 只能证明“WebEngine 能在干净 venv 启动、加载并渲染/通信”，不能把该次进程退出码当作 0；正常桌面 QPA（windows）下的启用路径退出码与整轮 11 子模式验收属于集成/实机验收范围，本项未重跑，见交付报告“未验证项”。
- 该测试的 `_prepare_child` 对 venv 解释器会把基础解释器的 site-packages 追加到 `sys.path` 末尾（研究环境遗留），因此“干净安装”的证据以全新 venv 的 pip 日志、`pip check`、`pip freeze` 与独立自检为准，而不是仅凭集成测试通过。
- 本机 `D:\Python312` 的独立自检实际是 **exit 1**：原生模块全部可导入（Qt 6.12.1、cv2 4.10.0 等），但 `pip` 元数据显示全局同时存在 `opencv-python 5.0.0.93`（超出 `>=4.10,<5`）、`opencv-contrib-python 4.11.0.86`、`opencv-python-headless 4.10.0.84` 三套互相覆盖的 OpenCV，故自检把它标为不符合 requirements 的环境。它只适合当“缺 WebEngine 的回退测试解释器”（上游 no-engine 用例 exit 0），不是受支持的源码安装环境，也不要去修它。自检的 `native=READY, html=UNAVAILABLE -> PASS (exit 0)` 语义由本项新建的干净 `venv-native` 验证。

## 7. 构建发布包（打包工作项使用；此处给出依赖环境口径）

`ConvenientSilverPalace.spec` 由发布打包工作项独占维护。依赖侧要求构建环境是**全新专用 venv**（不是 spike venv、不是全局 Python），并记录构建工具版本于 `requirements-build.txt`：

```powershell
$repo = "F:\bsp\silverpalace"
& "D:\Python312\python.exe" -m venv "$repo\.venv-build"
$env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL = "true"
& "$repo\.venv-build\Scripts\python.exe" -m pip install --disable-pip-version-check -r "$repo\requirements-build.txt"
& "$repo\.venv-build\Scripts\python.exe" -X utf8 tools\check_runtime_deps.py --require-web
$env:SP_EXE_ADMIN = "1"        # 按现有发布约定；控制台调试可设 SP_EXE_CONSOLE=1
& "$repo\.venv-build\Scripts\python.exe" -m PyInstaller --noconfirm --clean ConvenientSilverPalace.spec
```

> **v1.0.0 起沿用的发布规则**：spec 默认 `SP_EXE_ADMIN=1`，正式 exe 的 PE 清单必须是 `requireAdministrator`；只有需要在不弹 UAC 的会话里自动测试时，才为**独立测试孪生包**显式设置 `SP_EXE_ADMIN=0`。自动验收使用 `tools/test_packaged_acceptance.py` 在新建的私有 Windows 桌面上运行隔离副本，不再在用户桌面抢前台或发真实键鼠。spec 只按运行时白名单收集 `vendor`：vgamepad 运行时与 ViGEmClient DLL、OK-SP 的 5 个 HUD 模型数据；MSI 安装器、上游测试和源码副本留在源码树，不进发布包。`licenses/verify_third_party_licenses.py` 的随包清单与哈希在最终构建后核对。v1.1.0 起 vendor 白名单在打包时显式排除 `__pycache__`、`.pyc`、`.pyo`。

产物仍在 `dist\ConvenientSilverPalace\`（`ConvenientSilverPalace.exe` + `_internal\`）。打包后至少核对：

- `_internal\PySide6\` 存在 `QtWebEngineProcess.exe`、`Qt6WebEngineCore.dll`、`Qt6WebEngineWidgets.dll`、`Qt6WebChannel.dll`、`resources\icudtl.dat`、`qtwebengine_resources*.pak`、`v8_context_snapshot.bin` 及所需 `translations\qtwebengine_locales`；
- 不含 DevTools/debug pak、无关 locale、`tools\`、`logs\`、`shots\`、`config.json`、`data\gacha_history.json`（spec 已做过滤，打包后复验）；
- 不含从全局环境混入的另一套 OpenCV（查看 `_internal\cv2\version.py` 与 `cv2` 目录下的 DLL 是否只对应一个发行版）；
- 在干净用户环境（或至少移走 PATH 中的 Python、在包目录内）启动 exe 验证原生与 `SP_WEB_UI` 两种模式；`ConvenientSilverPalace.exe --selftest` 只覆盖模块导入/OCR/基础自检，不能替代 WebEngine 运行验证。

本轮（2026-12-26）实际按上述路线在证据目录 `_research\release-five\deps\isolated-build\src`（`git archive HEAD`＝c3057e8 的干净源码，无个人数据/无 .git）从全新 `venv-clean` 构建成功：PyInstaller 6.22.3/hooks 2026.11，约 106 s 完成带管理员清单的构建；为在当前非管理员会话里实际启动，随后不设 `SP_EXE_ADMIN`（asInvoker 清单）重建约 95 s，两次均输出 `Build complete`。最终 one-folder **3277 个文件 / 650.5 MiB**，含完整的 WebEngine 关键文件、仅保留 en-GB/en-US/zh-CN 三个 locale、无 DevTools/debug pak；`_internal\cv2\version.py` 为 `opencv_version = "4.14.0.94"` 且只有 `opencv_videoio_ffmpeg4140_64.dll`（非 headless、非 contrib），没有全局环境的其他 OpenCV/onnxruntime 混入；不含 `config.json`、`gacha_history.json`、`elev_job.txt`。此前 `_research\integration-final\isolated-build` 的 689.9 MiB 产物则混入了全局包（cv2 4.10.0.84 headless，并同时带 ffmpeg4100/4110 两套 DLL），只能当历史参考，不应作为干净构建基线。

冻结产物实跑：`ConvenientSilverPalace.exe --selftest`（非管理员清单构建）退出码 0、耗时约 4.2 s，输出 `frozen=True`，`sc.gp`/全部 47 个业务模块导入 OK，`cv2 4.14.0`，`ocr engine ok -> 0`。WebEngine 的冻结渲染另用同一干净 venv 以 PyInstaller onedir 冻结的只读合成探针验证（合成 HTML + `QWebEngineView`，不读 CSP 配置/不联网/不玩游戏）：探针 exe 退出码 0、约 3.2 s，输出 `frozen:true`、`meipass` 指向探针自己的 `_internal`、`PySide6.__file__` 在包内、`qt=6.12.1`、`load_ok:true`、640×400 截图 19 种抽样颜色且非单色；探针包内同样含 `QtWebEngineProcess.exe`、`Qt6WebEngineCore.dll` 与 `icudtl.dat`。这证明该 venv/PySide6 6.12.1 套件可被 PyInstaller 正确冻结并离屏渲染本地 HTML，但探针是独立小应用而非 CSP 主 exe；CSP 主 exe 的完整六页/真实桌面交互仍以集成验收为准，本项未把完整发布 exe 以 `SP_WEB_UI` 实际交互启动。两者都不代表真实游戏或完整六页交互验收。

## 8. 许可元数据（非法律意见）

安装后 `importlib.metadata` 读取到的 PySide6 套件与 `shiboken6` 均为 `License-Expression: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`；wheel 内 `*.dist-info\licenses\` 仅放 `LicenseRef-Qt-Commercial.txt`，同时提供 `sboms\*.spdx` / `*.cdx.json` 记录 Qt 及第三方组件许可证。其余关键包：`numpy` BSD-3-Clause（另有 bundled third-party notices）、`psutil` BSD-3-Clause、`Pillow` MIT-CMU、`pywinauto` BSD-3-clause、`rapidocr_onnxruntime` Apache-2.0、`onnxruntime` MIT、`vgamepad` MIT（仓库 `vendor/vgamepad-0.2.0/LICENSE`）、`opencv-python` Apache-2.0（其 wheel 可能包含 FFmpeg 等第三方许可）。以安装到最终 venv 的 `METADATA`/`licenses/` 为准。

注意：PyInstaller one-folder 默认只收集运行时二进制，并不自动把各 wheel 的 `dist-info/licenses`、SBOM 或完整 LGPL/GPL 文本打进发布包。LGPL 动态链接合规通常要求在分发物中附带对应许可证文本、版权声明及可获取源码/替换库的说明。发布交付物应包含第三方许可汇总（由发布/合规工作项确定形式）；本文件只记录元数据事实，不构成法律意见。

## 9. 排障速查

| 现象 | 原因 | 处理 |
|---|---|---|
| `pip install` 卡在 `Preparing metadata (pyproject.toml)` 且出现 `msiexec` | vgamepad 安装钩子 | 结束安装，在运行 pip 的同一终端先 `$env:VGAMEPAD_SKIP_VIGEMBUS_INSTALL="true"`，或直接用 `tools\setup_source_venv.ps1` |
| 自检 `MISMATCH opencv-python ... installed 5.x` | 全局/研究环境有 OpenCV 5，或 `base_backend_deps.pth` 注入全局包 | 新建专用 venv 重装；不要修全局环境 |
| 自检 `UNAVAILABLE PySide6-WebEngine ... not installed` | 仅装了 Essentials/无 WebEngine | 原生照常；要 HTML 就在专用 venv 按 requirements 安装，或使用发布包 |
| `MISMATCH shiboken6` / `Qt runtime qVersion` | PySide6 组件被单独升级、混装 | 在一个新 venv 里按 requirements 整套安装；不要手动升级/降级单个 Qt 包 |
| HTML 页面报模块不可用并回退原生 | 该解释器缺/坏 WebEngine 或 Addons | 看起始 warning；用 `--require-web` 自检定位；正式用户改用发布包 |
| HTML 正常但虚拟手柄任务失败 | 驱动是独立系统组件 | 需虚拟手柄时另行确认 ViGEmBus；与 HTML 前端启停无关 |
