# 第三方软件许可与声明

本通知随 Convenient Silver Palace（CSP）v1.0 Windows 发布包提供，说明随包第三方软件、版本、许可原文位置与仍需权利确认的事项。逐文件归属、元数据 SHA-256、许可原文 SHA-256 与全部证据缺口见 [`licenses/manifest.json`](licenses/manifest.json) 和 [`licenses/SOURCES.md`](licenses/SOURCES.md)。

> **性质与权利边界**：本文件是工程整理与披露材料，**不是法律意见，也不构成“已完全合规”或“已清权”的结论**。开源许可是否适用于本分发方式、Qt 许可路径与商业条款的冲突、对应源代码和可重新链接义务、AI 模型/权重条款、游戏素材与生成内容的权利状态，均应由有资质的法律及权利专业人员复核。

CSP 自有代码**没有项目级 `LICENSE` 文件，也未声明开源许可证**。本通知不为 CSP 选择或授予任何许可证，不把第三方许可扩张到 CSP 自有代码、游戏素材或生成图标上。仓库中的第三方许可原文和参考实现副本不改变这一事实。

## 1. 盘点依据与三种状态

版本与随包文件依据正式 **v1.0.0 管理员构建** `ConvenientSilverPalace`（启动 exe 加 `_internal`）的实际字节，以及干净构建环境 `venv-clean` 的 30 个 `dist-info`（`METADATA`、`RECORD`、随 wheel 的许可文件）。只读检查未导入或执行发布程序、未安装任何包。启动 exe 存在且其内可见 PyInstaller 归档标记，但未解包内嵌 PYZ。本通知、manifest 等材料本身会随包嵌入 exe；重建会改变 exe 字节、整包文件数/哈希，以及 PyInstaller 每次生成的 `base_library.zip` 字节。因此随包材料**不写死整包摘要、整包计数、exe 哈希或 `base_library.zip` 的固定哈希/大小**，只记录重建不会改变的组件版本、196 个已逐字节匹配的运行时文件、21 个固定哈希的 CPython 文件和精确 vendor 集合；生成的 `base_library.zip` 仅按 ZIP 结构验证。

| 状态 | 数量 | 含义 |
|---|---:|---|
| **A. 实际随包且逐文件证明** | 14 个 pip 发行版 | `_internal` 中共 **196 个文件、526,953,365 字节**，与 `venv-clean` 安装文件按 `RECORD` 归属和 SHA-256 逐字节一致。其中含 wheel 自带的 11 份 MSVC 运行库 DLL。 |
| **B. 仅环境确认的运行时依赖观察项** | 9 个 pip 发行版 | 安装在干净运行时环境，但在 `_internal` 没有独立的对应文件；代码可能嵌在 exe 的 PYZ 中，也可能未被收集。**不能由磁盘文件单独证明已随包，也不计入 A 的 196 个文件。** |
| **C. 仅环境确认的构建/安装工具** | 7 个 pip 发行版 | 用于构建、冻结或安装环境依赖；未作为普通运行时库随 `_internal` 分发。PyInstaller 的 bootloader/运行时钩子机制已进入 exe，但其具体版本与钩子清单不由 `_internal` 单独证明。 |

除 pip 发行版外，正式 v1.0.0 发布包还实际包含 CPython 3.12.10 运行时文件、根目录 3 份额外的 Microsoft VC 运行库副本、Qt WebChannel JavaScript、vgamepad vendored 运行时包与 ViGEmClient DLL、`opengl32sw.dll`；`vendor/oksp_ref` 实际仅随 5 个运行时 HUD 数据/权重文件（详见 §4、§5）。**本包不使用 `opencv-python-headless 4.10.0.84` 或 `opencv-contrib-python 4.11.0.86`，它们也不在本归档的当前清单中。**

## 2. 实际随包的 pip 发行版（A 类：14 个）

| 发行版 | 实际版本 | `_internal` 字节一致文件数 | 角色与许可索引（来自干净环境元数据及原文） | 归档原文 |
|---|---:|---:|---|---|
| numpy | 2.5.5 | 39 | 数组计算与 RapidOCR/OpenCV 依赖；含 `numpy.libs` 的 OpenBLAS 与 MSVC DLL。元数据 `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`，另有捆绑组件声明。 | [17 份原文](licenses/python-packages/numpy-2.5.5/) |
| onnxruntime | 1.32.0 | 3 | RapidOCR 推理运行时（`onnxruntime.dll`、providers DLL、pybind 扩展）。元数据 `MIT`；Microsoft 另附第三方声明。 | [MIT LICENSE](licenses/python-packages/onnxruntime-1.32.0/LICENSE)、[ThirdPartyNotices.txt](licenses/python-packages/onnxruntime-1.32.0/ThirdPartyNotices.txt) |
| opencv-python | 4.14.0.94 | 14 | 图像处理/OCR；实际为 `cv2.pyd`、`opencv_videoio_ffmpeg4140_64.dll` 与 wheel 的 Python 配置/数据文件。**非 headless、非 contrib，无旧版 4100/4110 混装。**元数据写 Apache 2.0；wheel 原文区分 wrapper MIT、OpenCV 二进制 Apache-2.0 与 FFmpeg 等嵌入组件。 | [LICENSE.txt](licenses/python-packages/opencv_python-4.14.0.94/LICENSE.txt)、[LICENSE-3RD-PARTY.txt](licenses/python-packages/opencv_python-4.14.0.94/LICENSE-3RD-PARTY.txt) |
| Pillow | 13.0.0 | 6 | 图像处理原生扩展。元数据 `MIT-CMU`。 | [LICENSE](licenses/python-packages/pillow-13.0.0/LICENSE) |
| psutil | 7.2.2 | 1 | 系统辅助 `_psutil_windows.pyd`。元数据 `BSD-3-Clause`。 | [LICENSE](licenses/python-packages/psutil-7.2.2/LICENSE) |
| pyclipper | 1.4.0 | 1 | RapidOCR 多边形裁剪。元数据 `MIT`。 | [LICENSE](licenses/python-packages/pyclipper-1.4.0/LICENSE) |
| PySide6_Essentials | 6.12.1 | 54 | Qt Essentials、PySide 运行库、插件、ICU、中英翻译、`opengl32sw.dll` 及 5 份 wheel 自带 MSVC DLL。wheel `License-Expression: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`；详见 §5。 | [LGPLv3](licenses/qt/LGPL-3.0-only.txt)、[GPLv3](licenses/qt/GPL-3.0-only.txt)、[GPLv2](licenses/qt/GPL-2.0-only.txt)、[商业参考通知](licenses/qt/LicenseRef-Qt-Commercial.txt) |
| PySide6_Addons | 6.12.1 | 9 | 实际仅保留 Qt6Positioning、Qt6SerialPort、Qt6WebChannel、3 个 position 插件、QtWebChannel 绑定及 2 个 location 翻译。与 Essentials/WebEngine/shiboken6 共享上述四份 Qt 文本。 | 同 Qt 四份 |
| PySide6_WebEngine | 6.12.1.140 | 14 | QtWebEngine 核心/控件 DLL、进程 exe、绑定、资源、英文/简中 locale 包与翻译。Qt 许可之外还须遵守 Chromium/QtWebEngine 第三方声明，见 §5。 | 同 Qt 四份；另见 [QtWebEngine 第三方原文本地导航](licenses/qt/qte3p/INDEX.md) |
| shiboken6 | 6.12.1 | 6 | PySide C++ 绑定运行库与 4 份 MSVC DLL。wheel `License-Expression` 同上，另有商业选项；详见 §5。 | 同 Qt 四份 |
| pywin32 | 312 | 11 | Windows API/COM：`win32` 8 个 `.pyd`、`pythonwin/win32ui.pyd`、`pythoncom312.dll`、`pywintypes312.dll`。元数据 `PSF`，子组件另有声明。 | [8 份原文](licenses/python-packages/pywin32-312/) |
| rapidocr-onnxruntime | 1.4.4 | 31 | OCR 引擎 Python 源码、配置、dist-info 与 3 个 ONNX 模型。元数据 `Apache-2.0`；**模型权重版权/许可另见 §5，不包含在该代码许可结论内**。 | [上游 v1.4.4 LICENSE](licenses/python-packages/rapidocr_onnxruntime-1.4.4/LICENSE) |
| shapely | 2.2.0 | 6 | RapidOCR 几何依赖；3 个 `.pyd` 与 `Shapely.libs` 的 GEOS/GEOS-C/MSVC DLL。元数据 `BSD-3-Clause`；GEOS 为 LGPLv2.1。 | [LICENSE.txt](licenses/python-packages/shapely-2.2.0/LICENSE.txt)、[LICENSE_GEOS](licenses/python-packages/shapely-2.2.0/LICENSE_GEOS)、[LICENSE_win32](licenses/python-packages/shapely-2.2.0/LICENSE_win32) |
| PyYAML | 6.0.5 | 1 | RapidOCR 配置读取 `_yaml` 扩展。元数据 `MIT`。 | [LICENSE](licenses/python-packages/pyyaml-6.0.5/LICENSE) |

`numpy`、`rapidocr-onnxruntime` 的 `dist-info` 目录本身（含 `RECORD`）也实际随包；其文件计入上表。`onnxruntime 1.32.0`、`Pillow 13.0.0`、`opencv-python 4.14.0.94`、`PyYAML 6.0.5` 的归档原文均从干净环境的对应安装版本逐字节复制，不再使用旧版本文件代替。

## 3. 仅环境确认的依赖与构建工具（B、C 类）

### 3.1 运行时依赖观察项（B 类：9 个，PYZ 状态未证明）

以下发行版存在于 `venv-clean` 运行时安装集，但正式 v1.0.0 包的 `_internal` 没有可单独归属的文件。它们可能是纯 Python 模块并被冻结进 exe 内嵌 PYZ，也可能未进入最终包；盘点未解包 exe，故保持“未证明”而不把它们算作已随包。对应版本的许可证原文已归档，若其代码实际嵌入发布物，则该等许可适用于相应代码。

| 发行版 | 环境版本 | 关系/用途线索 | 归档原文（venv-clean 当前版本） |
|---|---:|---|---|
| colorama | 0.4.6 | tqdm 在 Windows 的彩色输出依赖 | [LICENSE.txt](licenses/python-packages/colorama-0.4.6/LICENSE.txt) |
| comtypes | 1.5.1 | pywinauto 的 COM 依赖 | [LICENSE.txt](licenses/python-packages/comtypes-1.5.1/LICENSE.txt) |
| flatbuffers | 26.12.11 | onnxruntime 声明依赖 | [LICENSE](licenses/python-packages/flatbuffers-26.12.11/LICENSE) |
| packaging | 26.4 | onnxruntime 声明依赖；也被 PyInstaller/hooks 使用 | [LICENSE](licenses/python-packages/packaging-26.4/LICENSE)、[Apache 部分](licenses/python-packages/packaging-26.4/LICENSE.APACHE)、[BSD 部分](licenses/python-packages/packaging-26.4/LICENSE.BSD) |
| protobuf | 7.37.1 | onnxruntime 声明依赖 | [LICENSE](licenses/python-packages/protobuf-7.37.1/LICENSE) |
| pywinauto | 0.6.9 | Windows UI 自动化 | [LICENSE](licenses/python-packages/pywinauto-0.6.9/LICENSE) |
| six | 1.17.0 | pywinauto、rapidocr 等声明依赖 | [LICENSE](licenses/python-packages/six-1.17.0/LICENSE) |
| tqdm | 4.70.2 | rapidocr 声明依赖 | [LICENCE](licenses/python-packages/tqdm-4.70.2/LICENCE) |
| vgamepad | 0.2.0 | 环境安装副本未在 `_internal` 单独命中；运行时实际导入的是下方 vendored 源码副本 | [LICENSE](licenses/python-packages/vgamepad-0.2.0/LICENSE) |

### 3.2 构建/安装工具（C 类：7 个）

| 工具 | 环境版本 | 定位 | 归档原文 |
|---|---:|---|---|
| PyInstaller | 6.22.3 | 构建/冻结工具；COPYING 含 GPLv2、Bootloader Exception 及 runtime hooks 说明 | [COPYING.txt](licenses/python-packages/pyinstaller-6.22.3/COPYING.txt) |
| pyinstaller-hooks-contrib | 2026.11 | PyInstaller 钩子集；runtime hooks 为 Apache-2.0，标准 hooks 为 GPLv2-or-later | [LICENSE](licenses/python-packages/pyinstaller_hooks_contrib-2026.11/LICENSE) |
| altgraph | 0.17.5 | PyInstaller 构建依赖 | [LICENSE](licenses/python-packages/altgraph-0.17.5/LICENSE) |
| pefile | 2024.8.26 | PyInstaller 的 Windows 构建依赖 | [LICENSE](licenses/python-packages/pefile-2024.8.26/LICENSE) |
| pywin32-ctypes | 0.2.3 | PyInstaller 的 Windows 构建依赖 | [LICENSE.txt](licenses/python-packages/pywin32_ctypes-0.2.3/LICENSE.txt) |
| setuptools | 84.2.1 | 构建后端/打包工具依赖 | [LICENSE](licenses/python-packages/setuptools-84.2.1/LICENSE) |
| pip | 25.0.1 | 环境安装工具，非应用依赖 | [LICENSE.txt](licenses/python-packages/pip-25.0.1/LICENSE.txt) |

PyInstaller 的 [COPYING.txt](licenses/python-packages/pyinstaller-6.22.3/COPYING.txt) 明确给予将编译后的 bootloader 及相关文件嵌入组合程序分发的例外，并把嵌入的运行时钩子等按 Apache-2.0 授权；这是分发组合程序的许可依据之一，不表示 CSP 整体变成 GPL，也不是律师对具体构建产物已满足全部条件的意见。C 类许可证归档不表示这些工具的全部文件都随应用运行时库分发。

## 4. 非 pip 随包组件

### 4.1 CPython 3.12.10 运行时

正式 v1.0.0 包的 `_internal` 有 **22 个**顶层运行时文件：`python312.dll`、`python3.dll`、16 个 `.pyd`（`_asyncio`、`_bz2`、`_ctypes`、`_decimal`、`_elementtree`、`_hashlib`、`_lzma`、`_multiprocessing`、`_overlapped`、`_queue`、`_socket`、`_ssl`、`_wmi`、`pyexpat`、`select`、`unicodedata`）、`libcrypto-3.dll`、`libssl-3.dll`、`libffi-8.dll`，以及 PyInstaller 生成的 `base_library.zip`。包内 `python312.dll` 与构建基础安装的 `python312.dll` 字节一致；PE ProductVersion 显示 Python 3.12.10，OpenSSL DLL 为 3.0.16。

其中 **`base_library.zip` 是生成型构建产物**：PyInstaller 每次构建重新生成，同源码重建/说明文档变化会改变其字节与哈希，故它不属于上文的固定运行时文件集合，也不在 manifest 中钉死 SHA-256。凭据只将其列为 `generated_runtime_artifacts`，校验时检查存在、非空、以 ZIP 本地文件头 `PK\x03\x04` 开头、可作为非空 ZIP 读取并通过 CRC 测试。其余 **21 个** CPython 运行时文件（DLL/`.pyd`/静态库副本）仍按固定 SHA-256 核对。

- [Python LICENSE.txt](licenses/python/LICENSE.txt)：PSF License Version 2 及该安装文件所载历史许可、bzip2 1.0.8、libffi 等声明。
- [OpenSSL 3.0.16 LICENSE](licenses/python/OpenSSL-3.0.16-LICENSE.txt)：Apache-2.0，补充原文。
- [zlib 1.3.1 LICENSE](licenses/python/zlib-1.3.1-LICENSE.txt)、[Expat 2.7.1 COPYING](licenses/python/expat-2.7.1-COPYING.txt)：保留自先前运行时版本证据；包内 DLL 的版本/来源与盘点未执行的静态依赖复核限制见 §6。

**限制**：没有逐符号枚举 `python312.dll` 和每个 `.pyd` 的全部静态第三方库（如 XZ Utils 等），不能把上述文本当作 CPython 全部内嵌代码的穷尽 notices。

### 4.2 Microsoft Visual C++ 运行库（14 份副本）

正式 v1.0.0 包实际包含 **14 份** Microsoft VC 运行库副本：`_internal/` 根的 `msvcp140.dll`、`vcruntime140.dll`、`vcruntime140_1.dll` 3 份；`PySide6/` 的 MSVCP140、MSVCP140_1、MSVCP140_2、VCRUNTIME140、VCRUNTIME140_1 5 份；`shiboken6/` 的 MSVCP140、MSVCP140_1、VCRUNTIME140、VCRUNTIME140_1 4 份；`numpy.libs/` 与 `Shapely.libs/` 各 1 份带哈希名的 MSVC DLL。其中 11 份与安装 wheel 中文件完全一致，根目录 3 份不在已核对的 wheel 归属中。

这些是 Microsoft 的再分发运行库，不因周围 NumPy/Shapely/PySide 的 BSD、MIT 或 LGPL 文本而自动获得授权。本归档**没有 Microsoft 许可条款全文，也未核实每份副本的再分发资格**；需要按 Microsoft 适用条款核对、附必要声明或减少副本。

### 4.3 Qt WebChannel JavaScript

[`web/qwebchannel.js`](web/qwebchannel.js) 实际随包并保留原文件头：The Qt Company 与 Klarälvdalens Datakonsult AB（KDAB）版权，`SPDX-License-Identifier: LicenseRef-Qt-Commercial OR LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`。它不是 pip 组件，适用 §5 的 Qt 文本与风险说明。

### 4.4 vgamepad、ViGEm 与最终包实际范围

- **最终 v1.0.0 包实测仅随 Vendored 运行时子集（11 个文件）**：`vendor/vgamepad-0.2.0/LICENSE`、`vgamepad/__init__.py`、`api.py`、`lin/{__init__,force_feedback,virtual_gamepad}.py`、`win/{__init__,vigem_client,virtual_gamepad}.py`、`win/vigem/client/{x64,x86}/ViGEmClient.dll`。仓库的 `vendor/` 保留完整参考副本供来源核对，**不表示参考副本中的全部文件随包**。最终包**已实测不含** `setup.py`、`setup.cfg`、`pyproject.toml`、`PKG-INFO`、`README.md`、`test/`、`vgamepad.egg-info/`、`vgamepad/win/vigem/install/` 的 ViGEmBus MSI 安装器及 `__pycache__`。
- vgamepad 0.2.0 自身为 MIT（[vendor LICENSE](vendor/vgamepad-0.2.0/LICENSE) 与安装 wheel 原文逐字节一致）。应用在 `sc/gp.py` 把 vendored 目录加入 `sys.path`，实际导入链为 `vgamepad.__init__` → `vgamepad.win.virtual_gamepad` → `vgamepad.win.vigem_client` → 按进程架构加载 `ViGEmClient.dll`；它不导入 `test/`、`setup.py` 或 MSI。安装器只有运行 vgamepad 的 `setup.py` 安装钩子时才可能调用 `msiexec`，应用导入/启动不会执行该钩子。因此测试和 MSI 对运行不是必需；许可材料整改不修改打包 spec。
- ViGEmClient x64/x86 的 PE `FileVersion/ProductVersion` 为 `1.0.0.1`，Company 为 Nefarius Software Solutions e.U.，版权 `(C) 2017-2020`。归档的 [ViGEmClient master MIT 原文](licenses/vendor/ViGEmClient-master-LICENSE.txt) 是该上游仓库 master 的文本，**未证明它与较旧 1.0.0.1 二进制精确对应**；vgamepad 的 MIT 不自动覆盖该独立 DLL。
- 归档仍保留 [ViGEmBus v1.17.333.0 上游 BSD-3-Clause 原文](licenses/vendor/ViGEmBus-v1.17.333.0-LICENSE.txt) 作为仓库/上游参考文字，**不是最终包随带 MSI 的声明**。最终 v1.0.0 包没有安装器；如未来版本重新带入 MSI，须另审其自带 EULA、内嵌组件与授权链，不能以 vgamepad 或 BSD-3 上游文本替代。

### 4.5 OK-SP 运行时数据/权重（高优先级缺口）

最终 v1.0.0 发布包实测 `vendor/oksp_ref/` 只含运行所需 **5 个文件**：`combat_hud.npz`、`simple_hud.npz`、`tutorial_hud.npz`、`combat_model.json`、`red_model.json`。仓库 `vendor/oksp_ref/` 保留全部 **11 个文件**的参考副本（另含 `combat.py`、`simple_combat.py`、`test_defense.py`、`README.md`、`CHANGELOG.md`、`使用说明.md`），这些源码/说明**已确认不随最终包**。上游为 [Els00Qan/ok-sp](https://github.com/Els00Qan/ok-sp)。

本地副本与上游 README/常见 LICENSE 路径未发现明确许可授予或书面授权证据。**即使只随 5 个数据/权重文件，它们也不是已清权资产，不能标为 MIT/Apache 或“开源可用”。**必须取得作者对该运行时子集的书面许可/澄清，或移除相应数据与功能后重新打包；这是公开发布前的高优先级阻断项之一。

### 4.6 其他未决第三方二进制

`PySide6/opengl32sw.dll`（实际 20,639,544 字节）是 PySide6_Essentials 带来的软件 OpenGL 后备库。其来源可能与 Mesa 3D 有关，但 PySide6 wheel 的元数据/SBOM 未给出可直接归档的独立许可原文。本材料不把它认定为由 Qt LGPL 文本覆盖，列为未决第三方二进制（缺口见 §6）。

## 5. Qt / PySide6：许可选项、实际保留文件与义务风险

### 5.1 实际保留内容与已降低的工程风险

最终 v1.0.0 包的 `_internal/PySide6/` 共 **78 个文件**（77 个与 PySide6_Essentials 54 + PySide6_Addons 9 + PySide6_WebEngine 14 的 wheel 文件逐字节一致，另有打包生成的 `qt.conf`）；`shiboken6/` 另有 6 个文件。实际顶层 Qt 运行库为：Qt6Core、Qt6Gui、Qt6Network、Qt6OpenGL、Qt6Positioning、Qt6PrintSupport、Qt6Qml、Qt6QmlMeta、Qt6QmlModels、Qt6QmlWorkerScript、Qt6Quick、Qt6QuickWidgets、Qt6SerialPort、Qt6Svg、Qt6WebChannel、Qt6WebEngineCore、Qt6WebEngineWidgets、Qt6Widgets，以及 `opengl32sw.dll` 和平台/图像/样式/网络/定位/TLS 等插件、3 种 WebEngine locale 包、ICU 数据与中英翻译。包内 PE 版本：`Qt6Core.dll` 为 6.12.1.0，`Qt6WebEngineCore.dll` 与 `QtWebEngineProcess.exe` 为 6.140.0.0。

相对历史样本，最终 v1.0.0 包**不再包含** Qt Graphs、QuickTimeline、VirtualKeyboard、Quick3D 等与 Qt 官方 GPL-only/商业模块清单同名的 21 个 DLL；实际 Addons 只有 §2 所列 9 个文件。这是工程上的降风险结果，**不是法律清权**：保留的 Addons/WebEngine/插件及其传递依赖是否全部可按 LGPL 等路径分发，仍依赖 Qt 官方/法务确认。

### 5.2 许可文本与冲突风险

四个 Qt 发行版（三份 PySide6 与 shiboken6）的 `METADATA` 均声明 `License-Expression: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`，而 wheel 的 `dist-info/licenses/` 只附 [`LicenseRef-Qt-Commercial.txt`](licenses/qt/LicenseRef-Qt-Commercial.txt)。该商业参考通知仅说明有有效商业协议的持有人可按协议使用，**不是开源许可全文，也不证明本项目取得了商业许可**。归档的 [LGPLv3](licenses/qt/LGPL-3.0-only.txt)、[GPLv3](licenses/qt/GPL-3.0-only.txt)、[GPL-2.0](licenses/qt/GPL-2.0-only.txt) 取自 Qt 官方 PySide `v6.12.1` 源 tag 的 `LICENSES/`。

`OR` 是可选许可路径，不是叠加义务，也不表示本项目已经选定某一条。LGPLv3、GPLv3 和 GPLv2 是不同许可：LGPLv3 以 GPLv3 条款为基础并附加允许与专有软件结合的额外许可；GPL-only 模块通常带来更强的源代码提供义务。Qt 官方 [Qt Licensing（6.12）](https://doc.qt.io/qt-6.12/licensing.html) 将部分模块（如 Qt Graphs、Quick3D、VirtualKeyboard、QuickTimeline 等）列为不在 LGPLv3 下提供，而 wheel 的 `METADATA`/SBOM 对相应模块使用较宽的表达式；**这些许可证声明与 Qt 官方模块政策之间的解释冲突及商业许可路径风险未经工程解决，应由 Qt 公司/法务确认。**

### 5.3 LGPL/GPL 的源代码、告知与可替换性尚未闭合

- 本仓库有许可原文与上游 URL，**没有 CSP 的书面源代码要约、Qt/PySide/shiboken6（及适用 LGPL 的 GEOS 等）对应源码快照、修改记录或实际构建二进制对应证明**。LGPLv3 对对应源代码和可替换重新链接有要求，不能仅凭附了许可文本就声称已满足。
- one-folder 中多数 Qt 库为独立 DLL，形式上有利于替换；但本调查**未验证** exe/DLL 签名、完整性校验或启动流程是否妨碍用户替换库后运行，也未验证实际替换。不得把“DLL 是分开的”当作全部 LGPL 义务已满足的证明。
- 告知是否显著、充分，以及是否需要商业许可、书面要约或额外源码分发，仍需法务判断；本通知不是律师意见。

### 5.4 QtWebEngine/Chromium 与 Qt 内其他第三方

Qt WebEngine 在构建时合并 Chromium；分发时除 Qt 条款外还须遵守 Chromium 所带各项第三方许可。归档保存了 Qt 官方在线文档的原始索引 [`qtwebengine-3rdparty-index.html`](licenses/qt/qtwebengine-3rdparty-index.html) 及 **126 个**官方第三方条目页面，放在 [`licenses/qt/qte3p/`](licenses/qt/qte3p/)，并提供[本地导航索引](licenses/qt/qte3p/INDEX.md)（项目自编，不是 Qt 官方原文）。官方索引内部相对链接保持原样，manifest 保存原文件名→短路径、官方标题与原始 URL 的映射。

**版本保留**：这些官方网页快照标题为 `Qt WebEngine 6.140.1` 系列，而包内二进制 PE 版本为 `6.140.0.0`、wheel 为 `6.12.1.140`；未证明补丁级逐字对应。126 页是官方权威清单快照，不等同于完整 Chromium 生成式 notices、源码包，也不证明实际二进制仅含这些组件。除 WebEngine 外，Qt Core/Gui/Network/Quick 等内嵌的 FreeType、HarfBuzz、PCRE2、zlib 等第三方代码未逐模块归档；`opengl32sw.dll` 许可亦未单独确认。

## 6. 仍存在的风险与人工复核清单

下表是公开发布前仍须处理或披露的事项；完整机器可读条目见 [`licenses/manifest.json`](licenses/manifest.json) 的 `known_gaps_and_manual_review`。

| 优先级 | 风险/缺口 | 需要的处理方向（工程建议，非法律意见） |
|---|---|---|
| 高 | **Qt 许可路径与商业冲突风险**：多许可表达式 vs 官方模块政策；未取得商业许可证明，未选定法律路径。 | Qt 公司/法务确认保留模块的许可可行性；不可用 wheel 的 LGPL 字样或商业通知文本替代清权结论。 |
| 高 | **LGPLv3/GPL 源代码与可重新链接义务未闭合**：无对应源码快照/要约/修改记录/替换验证。 | 按确定路径准备源码、要约、通知及构建对应证明，验证可替换性；保留法务意见。 |
| 高 | **QtWebEngine/Chromium notices 与版本对应**：126 页为官方在线快照，非完整生成式 notices；`opengl32sw.dll` 与非 WebEngine 第三方未逐模块覆盖。 | 确认最终 notices、补丁级版本映射、源码/要约义务；补取 Qt 其他第三方及 `opengl32sw.dll` 的许可或按许可路径替换。 |
| 高 | **RapidOCR 三个 ONNX 模型权重**：`ch_PP-OCRv4_det_infer.onnx`、`ch_PP-OCRv4_rec_infer.onnx`、`ch_ppocr_mobile_v2.0_cls_infer.onnx` 实际随包；工程代码 Apache-2.0 不证明权重许可。 | 向 RapidOCR/PaddleOCR 权利方确认模型权重版权与再分发条件，或移除/替换权重；保留实际权重哈希与通知。 |
| 高 | **OK-SP 运行时子集无授权证据**：最终包实际随包的 5 个数据/权重文件未取得作者许可；仓库仍保留 11 文件参考副本，但源码/说明已确认不在最终包。 | 取得作者书面许可/澄清或移除对应功能；不得把这 5 个文件误称为开源可用。 |
| 高 | **游戏素材与 AI 生成图标权利未清**：地图底图、92 个抽卡缩略图、界面识别模板、游戏名称/文本，以及 Anima Turbo/社区角色 LoRA 生成的应用图标；开源软件许可不覆盖。 | 见 [`docs/CREDITS.md`](docs/CREDITS.md)；逐项确认/替换/移除，保留来源线索，不宣称官方授权或完整版权。 |
| 中高 | **14 份 MSVC 运行库无 Microsoft 条款/再分发资格核对**。 | 按 Microsoft 适用再分发条款确认来源、附所需通知或减少副本；不得以 Qt/MIT/BSD 文本推定覆盖。 |
| 中 | **9 个运行时依赖观察项的 PYZ 状态未证明**：`_internal` 无独立文件，可能冻结进 exe。另有 7 个构建/安装工具不计为运行时库。 | 若需逐模块证明，只读解包 exe 的 CArchive/PYZ 或审阅构建 TOC；实际纳入者适用其许可证。保留 PyInstaller Bootloader Exception 与 hooks 许可原文。 |
| 中 | **ViGEmClient 版本对应**：Client PE 1.0.0.1 与上游 master MIT 精确对应未证。最终包已确认无 MSI、setup、tests 等非运行文件；仓库参考副本仍可能含安装器。 | 确认实际随包两个 Client DLL 的许可与上游版本对应；如未来版本重新带入安装器，另审其 EULA/内嵌组件。 |
| 中低 | **CPython 静态依赖未穷尽**：已核对 Python 3.12.10/OpenSSL 3.0.16；zlib/Expat 补充文本沿用先前运行时证据，盘点未执行发布包；`_lzma`/XZ 等未逐符号枚举。 | 如需穷尽，依据实际 Windows Python 构建的官方 SBOM/notices 补齐。 |
| 证据说明 | RapidOCR 的归档许可原文来自先前官方 tag v1.4.4 抓取，盘点环境外网不可达未重新下载；版本未变且 31 个文件哈希确认 1.4.4。 | 可在可联网环境按 manifest URL 复核原文 SHA-256；不把旧版本原文用于新版本。 |

**没有任何一项材料可被解释为**：已获得商业许可、已提供对应源码或书面要约、已获得 OK-SP 或游戏权利人的授权、已有律师合规意见、或已把所有 AI 模型/生成内容/游戏素材变为开源资产。权利人如希望某内容不再分发，请通过仓库维护者渠道联系。

## 7. 校验与归档导航

- [`licenses/SOURCES.md`](licenses/SOURCES.md)：盘点方法、版本与文件归属、每份许可原文的来源（dist-info/安装包根目录/官方上游 URL）、字节数与 SHA-256、最终 vendor 16 文件实测、证据限制与外部发布证据边界。
- [`licenses/manifest.json`](licenses/manifest.json)：机器可读的稳定运行时文件归属（196 个 wheel 匹配文件、21 个固定哈希的 CPython 文件 + 1 个仅结构校验的生成型 `base_library.zip`、14 份 MSVC 副本、16 个 vendor 文件）、30 个环境发行版分类、192 条许可文本/官方页面、路径缩短映射与 15 项风险/缺口；不记录会随重建变化的整包摘要/计数、exe 固定哈希或 `base_library.zip` 固定哈希。
- [`licenses/verify_third_party_licenses.py`](licenses/verify_third_party_licenses.py)：仅用 Python 标准库、只读、离线。仓库根运行 `python licenses/verify_third_party_licenses.py --root .`；解包后的发布物从 `_internal` 根运行 `python licenses/verify_third_party_licenses.py --root .`。可选 `--package-root <发布包根>` **复核稳定的运行时事实与生成物结构**：重新哈希 196 个归属 wheel 文件和其他固定哈希的非 pip 运行时文件；仅检查 `base_library.zip` 存在、非空、为可读且 CRC 完整的非空 ZIP；并核对 vendor 恰为 16 个文件（11 vgamepad + 5 OK-SP）。对 exe 只检查存在，不要求整树摘要、固定 exe 哈希或固定 `base_library.zip` 哈希，因此下一次重建即使改变该归档字节仍可通过。`--check-installed --site-packages <site-packages>` 只读比对 30 个发行版元数据与安装原件。
- **校验通过只证明归档字节/哈希、路径与链接、版本归属、稳定运行时集合、生成型归档的 ZIP 结构和记录之间一致**，不证明实际分发已履行全部法律义务，也不解决 §6 的权利缺口。整包文件数/字节、整树摘要、某一构建的 exe SHA-256 以及 `base_library.zip` 的某次字节/哈希只作为外部 release 证据，不写进随包 manifest。
- 归档布局：`licenses/qt/` 为 Qt 许可原文与 WebEngine 官方页面；`licenses/python/` 为 CPython 及补充原文；`licenses/python-packages/` 为 30 个环境发行版中可取得的原文（当前版本优先，部分 B/C 类仅备查）；`licenses/vendor/` 为 ViGEm 上游参考原文。每个文件的当前身份以 manifest 的 `license_texts` 注册项为准。
- [`docs/CREDITS.md`](docs/CREDITS.md)：游戏数据、抽卡图标、地图、识别模板、AI 生成应用图标等非代码资产的来源/权利说明与 v1 发布范围；第三方软件许可不覆盖这些素材，自有代码无许可证。

整理日期：2026-12-26（UTC）。版本、原文与固定哈希见 manifest；随包说明重建时 exe、`base_library.zip` 与整包字节会变化，而上述稳定运行时事实不变。文档可随 v1 构建产物和权利人反馈更新。
