# 第三方软件许可与声明

> **性质说明**：本文件是随发布包交付的工程整理材料，记录第三方组件、版本、许可声明与原文位置，**不是法律意见，也不构成“已完全合规”的结论**。开源许可是否适用于特定分发方式、是否需要商业许可、游戏素材与 AI 生成内容的权利状态，均应由有资质的法律/权利专业人员复核。

CSP（Convenient Silver Palace）自身在本次基线中**没有声明项目开源许可证**；本文件不为作者选择许可证，也不把任何第三方许可扩张到 CSP 自有代码、游戏素材或生成图标上。

> **Windows 打包路径修订（2026-12-26T16:12:34Z）**：已为 Windows 打包缩短归档路径；原始文本字节未改。为避开 PyInstaller one-folder 在 Windows `MAX_PATH` 下复制超长 Qt 文档名失败，126 个 Qt WebEngine 第三方 HTML 快照已整体移入 `licenses/qt/qte3p/`（文件名 `qte3p-<short>.html`，过长的原 Qt slug 仅在词边界截短），另有 5 个仍偏长的纯文本许可移入各自发行版归档目录的 `short/` 子目录。这里只改归档文件名/位置及本地链接；185 个登记文本的字节数、SHA-256 与官方内容均未变。旧名→新路径、Qt 官方标题、原始来源 URL 见 [`licenses/manifest.json`](licenses/manifest.json) 的 `archive_path_shortening` 与 `license_texts[*].original_path` / `original_filename` / `official_title`，本地导航见 [`licenses/qt/qte3p/INDEX.md`](licenses/qt/qte3p/INDEX.md)。
>
> **口径不变（2026-12-26T16:12:34Z）**：本通知与归档仍是上一轮参考样本的第三方许可盘点，**不是最终优化包（第 2 项裁剪后的最终 one-folder）的完整审计，也不是法务清权或合规证明**。主分支虽已采用第 2 项裁剪 spec，并由 lead 把本通知、CREDITS 与 `licenses/` 加入打包 `datas` 准备重建最终包，但本次返工没有重建或盘点最终 one-folder，也没有为干净环境较新版本的依赖重新采集许可文本；旧版本原文不标为新版已覆盖，GPL-only/商业 Qt 冲突、源码与可替换义务、Chromium notices、OCR 模型权重、OK-SP、游戏素材与 AI 输出等风险继续保留（见 §2、§5）。

本通知中 §1–§5 的逐项盘点以 **2026-12-26 上一轮 `integration-final/isolated-build` one-folder 样本**（PyInstaller 6.22.3、Python 3.12.10）为准：该样本的 `_internal` 有 3,284 个文件，另有启动 exe。它是用于许可审查的**历史参考样本，不是集成后的最终包，也不是干净环境重建验证包**。逐文件来源、元数据 SHA-256、许可文本 SHA-256 与缺口见 [`licenses/SOURCES.md`](licenses/SOURCES.md) 和机器可读的 [`licenses/manifest.json`](licenses/manifest.json)。

### 0. 续跑口径：参考样本、干净环境与最终包必须分开

| 对象 | 它是什么 | 本通知如何使用 |
|---|---|---|
| `F:\bsp\_research\integration-final\isolated-build` one-folder | 上一轮参考样本；构建环境混有全局安装的多套 OpenCV 等覆盖，**不是最终发布包** | §1–§5 的随包文件、版本、归属、计数和原文哈希只描述它 |
| 第 1 项 `deps\venv-clean` 干净构建环境 | 最终干净环境的安装元数据观察；本次续跑只读解析其 `dist-info`，它是**环境**，不等于最终随包清单 | §0.1 的版本差异：旧样本版本不能直接当成最终版本，旧版原文也不能当成新版已覆盖 |
| 第 1 项干净重建验证包 `deps\isolated-build\src\dist\ConvenientSilverPalace` | 用干净环境从基线 spec 构建的验证产物；spec 早于第 2 项裁剪，**不是最终包** | §0.2 的只读抽查：旧样本的 OpenCV 混版已不见，但 21 个 Qt 高风险候选 DLL 仍在 |
| 第 2 项裁剪后的最终 spec 与正在准备的最终 one-folder | 主分支已采用第 2 项裁剪 spec，lead 已在 `ConvenientSilverPalace.spec` 的 `datas` 中加入 `THIRD_PARTY_NOTICES.md`、`docs/CREDITS.md`、`licenses/`，准备重建最终包 | 本通知不把“已加入 datas”写成“最终包已盘点/已合规”：最终候选尚未由本次返工重建审计，须按最终实际 `_internal` 清单复核版本、文件集合与原文后再更新本通知 |

本通知是**历史样本的第三方许可覆盖盘点 + 已确认的版本漂移与高风险提示**，不是最终包合规证明。

- **参考样本随包**的业务代码、原生库及传递依赖共有 **24 个主归属 pip 发行版**；不是只抄 `requirements.txt` 顶层名称。
- 在该参考样本中，`opencv-python-headless 4.10.0.84` 是实际生效的 `cv2` 二进制，但同一目录残留了来自 `opencv-contrib-python 4.11.0.86` 的一个 FFmpeg DLL，因此二者都列；还存在 `opencv-python 5.0.0.93.dist-info`，但没有独有文件进入该样本，不计为随包版本。**这只是旧样本**：干净环境实际安装的是 `opencv-python 4.14.0.94`（非 headless、contrib 未安装），旧 CV2 条目及原文不能当作新版本已覆盖。
- 参考样本还随包分发 CPython、Microsoft VC 运行库、Qt WebChannel JS、vgamepad vendor 中的 ViGEm 二进制、`opengl32sw.dll` 及 OK-SP 参考文件。详见下文及 [`licenses/SOURCES.md`](licenses/SOURCES.md)。

#### 0.1 干净环境已确认的版本差异（不是最终随包清单）

续跑只读检查了 `F:\bsp\_research\release-five\deps\venv-clean\Lib\site-packages` 的 30 个 `*.dist-info\METADATA`（23 个运行时发行版，另有 `pip` 及 6 个构建/辅助发行版；含后装的 PyInstaller 等构建工具）。没有导入该 venv 的任何代码，没有安装 pip 包，没有联网。安装集合与最终 one-folder 中 PyInstaller 实际收集的文件是两件事，最终随包集合须以最终 `_internal`/归档清单为准。

| 发行版 | 参考样本版本（仅历史） | 干净环境 `venv-clean` 实测 | 对声明的含义 |
|---|---|---|---|
| opencv-python 系列 | `opencv-python-headless 4.10.0.84` 为 cv2 主版本，另混入一个 `opencv-contrib-python 4.11.0.86` 的旧 FFmpeg DLL | `opencv-python 4.14.0.94`；未安装 headless/contrib；干净验证包报告 `headless=False, contrib=False` | 项目和版本都已改变；旧 headless/contrib 文本仅作历史样本文本，不能写成最终包版本或覆盖 4.14.0.94 |
| Pillow | 12.3.0 | 13.0.0 | 版本不同；旧 12.3.0 的约 78 KB LICENSE 不能自动视为 13.0.0 的完整原文 |
| onnxruntime | 1.31.0 | 1.32.0 | 版本不同；旧 1.31.0 上游文本不能自动视为 1.32.0 的完整原文 |
| PyYAML | 6.0.3 | 6.0.5 | 版本不同；旧原文不能自动覆盖 |
| comtypes | 1.5.0 | 1.5.1 | 版本不同；旧原文不能自动覆盖 |
| numpy | 2.5.5 | 2.5.5 | 仅同名同版本，仍应按最终 wheel 复核元数据/原文哈希 |

- **同名同版本（仅表示安装版本号一致，不等于已按最终文件复核文本）**：PySide6_Essentials/Addons 6.12.1、PySide6_WebEngine 6.12.1.140、shiboken6 6.12.1、psutil 7.2.2、pyclipper 1.4.0、pywin32 312、pywinauto 0.6.9、rapidocr-onnxruntime 1.4.4、shapely 2.2.0、six 1.17.0、vgamepad 0.2.0；构建工具 PyInstaller 6.22.3、pyinstaller-hooks-contrib 2026.11 也同版本。
- 干净环境运行时冻结清单还列出旧样本未列为主归属的 colorama 0.4.6、flatbuffers 26.12.11、packaging 26.4、protobuf 7.37.1、tqdm 4.70.2（它们是否实际被收进最终包未知）；旧样本主归属中的 charset-normalizer 3.5.2、opencv-contrib-python 4.11.0.86、opencv-python-headless 4.10.0.84、threadpoolctl 3.7.0、typing_extensions 4.16.0 不在干净环境运行时安装集。**不能据此断言最终包包含或不包含其代码；需要最终清单。**
- **原文覆盖警告**：仓库归档的 185 个许可文本条目均是为参考样本版本采集的。本次续跑**没有**为 `opencv-python 4.14.0.94`、Pillow 13.0.0、onnxruntime 1.32.0、PyYAML 6.0.5、comtypes 1.5.1 等干净环境版本重新采集、逐字节比对或法务审核其许可文件，也不把旧版本文本冒充新版已覆盖；最终重建时须按最终版本重新采集并更新 manifest/SOURCES。

#### 0.2 干净验证构建的只读抽查：OpenCV 残留已消失，但 Qt 风险仍在

对第 1 项干净重建验证包（基线 `c3057e8`、`venv-clean`，**不是最终包**）只读检查：

- `_internal/PySide6` 仍实际存在 **21 个**与 Qt 官方仅 GPLv3/商业模块清单同名的 DLL（完整名单见 §2.2）。这说明旧样本发现的风险不是仅属旧构建环境的历史残留；第 2 项最终候选必须用实际 `_internal/PySide6` 文件清单证明已排除，不能只凭“打算裁剪”或 wheel 上的 LGPL 字样。
- `_internal/cv2/version.py` 报告 `opencv_version = "4.14.0.94"`、`contrib = False`、`headless = False`；`cv2` 目录二进制只有 `cv2.pyd` 与唯一的 `opencv_videoio_ffmpeg4140_64.dll`（其余为该 wheel 的 Python 配置文件），不再见旧样本的 4100/4110 混版。该验证包早于第 2 项裁剪；最终包若继续使用 4.14.0.94，须补齐该版本的许可原文/第三方声明，不能沿用旧 headless 4.10 文本。

## 1. pip 组件覆盖表（历史参考样本口径，非最终包）

“许可索引”概括自参考样本当时已安装组件的 `METADATA` 及随 wheel 的声明，便于查找，不替代原文。完整文本保存在本仓库 `licenses/`；**若发布集成采用，建议保持相同相对布局**（如 `_internal/licenses/`，通知同在 `_internal/`；或发布根同时放通知与 `licenses/`）。lead 已在第 2 项裁剪后的 `ConvenientSilverPalace.spec` `datas` 中加入通知、CREDITS 与 `licenses/` 以准备最终 one-folder；但本材料未验证最终构建产物是否完整/可见，且以下版本与文本只属历史参考样本，不能原样当作最终包已覆盖或已清权的通知。归档路径已按上方向短化，原始字节未改。

| 参考样本随包发行版（METADATA 名称；非最终包） | 样本版本 | 在参考样本中的角色/证据要点 | 许可声明索引（样本元数据） | 归档文本/官方页面（对应样本版本） |
|---|---:|---|---|---|
| charset-normalizer | 3.5.2 | pywinauto/错误处理生态的传递依赖；进入 PYZ 与 `.pyd` | METADATA 旧式 `MIT` | [LICENSE](licenses/python-packages/charset_normalizer-3.5.2/LICENSE) |
| comtypes | 1.5.0 | pywinauto 的 COM 传递依赖 | `MIT` | [LICENSE.txt](licenses/python-packages/comtypes-1.5.0/LICENSE.txt) |
| numpy | 2.5.5 | RapidOCR/OpenCV 等；含 OpenBLAS 与 MSVC 库 | `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`（另有捆绑声明） | [licenses/ 共 17 个原文](licenses/python-packages/numpy-2.5.5/) |
| onnxruntime | 1.31.0 | RapidOCR 的推理运行时 | `MIT`；另附 Microsoft 第三方声明 | [官方 MIT LICENSE](licenses/python-packages/onnxruntime-1.31.0/LICENSE)、[ThirdPartyNotices.txt](licenses/python-packages/onnxruntime-1.31.0/ThirdPartyNotices.txt) |
| opencv-python-headless | 4.10.0.84 | **仅该参考样本中实际生效的 cv2 主版本**；`cv2.pyd`、`ffmpeg4100` DLL 及 Python 数据文件；干净环境已是 opencv-python 4.14.0.94，见 §0 | METADATA 写 `Apache 2.0`，但轮内原文区分 wrapper `MIT`、OpenCV 二进制 `Apache-2.0` 及嵌入组件 | [LICENSE.txt（wrapper MIT）](licenses/python-packages/opencv_python_headless-4.10.0.84/LICENSE.txt)、[LICENSE-3RD-PARTY.txt](licenses/python-packages/opencv_python_headless-4.10.0.84/LICENSE-3RD-PARTY.txt) |
| opencv-contrib-python | 4.11.0.86 | 仅旧样本残留的 `opencv_videoio_ffmpeg4110_64.dll` 哈希命中；不是该样本 cv2 主版本；干净环境未安装 | 同上；旧样本的多版本覆盖问题，不能据此声称最终包仍混版 | [LICENSE.txt](licenses/python-packages/opencv_contrib_python-4.11.0.86/LICENSE.txt)、[LICENSE-3RD-PARTY.txt](licenses/python-packages/opencv_contrib_python-4.11.0.86/LICENSE-3RD-PARTY.txt) |
| pillow | 12.3.0 | 旧样本的图像处理版本；含历史/第三方声明；干净环境已是 13.0.0，旧原文不能自动覆盖 | `MIT-CMU` | [LICENSE（约 78 KB）](licenses/python-packages/pillow-12.3.0/LICENSE) |
| psutil | 7.2.2 | 进程/系统监测 | `BSD-3-Clause` | [LICENSE](licenses/python-packages/psutil-7.2.2/LICENSE) |
| pyclipper | 1.4.0 | RapidOCR 多边形裁剪 | `MIT` | [LICENSE](licenses/python-packages/pyclipper-1.4.0/LICENSE) |
| pyinstaller | 6.22.3 | 编译后 bootloader 嵌入 exe；运行时钩子/工具模块嵌入程序 | `GPL-2.0-or-later WITH Bootloader-exception`；特定运行时文件 `Apache-2.0` | [COPYING.txt（完整 GPLv2、例外及说明）](licenses/python-packages/pyinstaller-6.22.3/COPYING.txt) |
| pyinstaller-hooks-contrib | 2026.11 | 参考样本只嵌入 `rthooks` 的两个 Python 启动钩子（干净环境构建工具同版本，最终包待复核） | 实际嵌入的 runtime hooks：`Apache-2.0`；同一 LICENSE 也含标准 hooks 的 GPLv2+ 全文 | [LICENSE](licenses/python-packages/pyinstaller_hooks_contrib-2026.11/LICENSE) |
| PySide6_Essentials | 6.12.1 | Qt Essentials/PySide 二进制、插件、QML、翻译、ICU 数据等 | wheel 表达式 `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`；官方另列商业选项 | [LGPLv3](licenses/qt/LGPL-3.0-only.txt) / [GPLv3](licenses/qt/GPL-3.0-only.txt) / [GPLv2](licenses/qt/GPL-2.0-only.txt) / [wheel 商业参考通知](licenses/qt/LicenseRef-Qt-Commercial.txt) |
| PySide6_Addons | 6.12.1 | 大量 Qt Addons：Qt3D、Charts、Graphs、Quick3D、VirtualKeyboard、WebChannel 等 | 同上；**与官方 GPL-only 模块清单存在冲突，见 §2** | 同上四份（共享 `licenses/qt/`） |
| PySide6_WebEngine | 6.12.1.140 | WebEngine 绑定、`QtWebEngineProcess.exe`、`Qt6WebEngineCore.dll`、资源等 | wheel：`LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`；Qt 官方：商业/LGPLv3/GPLv3/GPLv2，并须遵守 Chromium 各许可 | 上述 Qt 文本 + [Chromium/QtWebEngine 第三方原文（本地导航索引），见 §2.4](licenses/qt/qte3p/INDEX.md) |
| shiboken6 | 6.12.1 | PySide C++ 绑定运行库；含 MSVC DLL | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`；官方另列商业 | 同 PySide6 四份文本 |
| pywin32 | 312 | Windows API/COM；含 `win32`、`Pythonwin`、`pythoncom`/`pywintypes` DLL | METADATA `PSF`；子组件另有 Scintilla/IDLE/COM 等声明 | [licenses/ 共 8 个原文](licenses/python-packages/pywin32-312/) |
| pywinauto | 0.6.9 | Windows GUI 自动化 | 旧式 `BSD 3-clause` | [LICENSE](licenses/python-packages/pywinauto-0.6.9/LICENSE) |
| PyYAML | 6.0.3 | RapidOCR 配置读取 | `MIT` | [LICENSE](licenses/python-packages/pyyaml-6.0.3/LICENSE) |
| rapidocr-onnxruntime | 1.4.4 | OCR 引擎、三个 `.onnx` 模型权重、脚本/配置；`collect_all` 收入 | 工程代码 `Apache-2.0`；**模型权重版权/许可另见 §5** | [官方 v1.4.4 LICENSE](licenses/python-packages/rapidocr_onnxruntime-1.4.4/LICENSE) |
| shapely | 2.2.0 | RapidOCR 几何依赖；含 `GEOS` DLL | `BSD-3-Clause`；捆绑 GEOS 为 `LGPLv2.1`（原文另列） | [LICENSE.txt](licenses/python-packages/shapely-2.2.0/LICENSE.txt)、[LICENSE_GEOS](licenses/python-packages/shapely-2.2.0/LICENSE_GEOS)、[LICENSE_win32](licenses/python-packages/shapely-2.2.0/LICENSE_win32) |
| six | 1.17.0 | 兼容层，单文件模块进入 PYZ | `MIT` | [LICENSE](licenses/python-packages/six-1.17.0/LICENSE) |
| threadpoolctl | 3.7.0 | 被追踪进入 PYZ 的单文件传递依赖 | `BSD-3-Clause` | [LICENSE](licenses/python-packages/threadpoolctl-3.7.0/LICENSE) |
| typing_extensions | 4.16.0 | 类型注解兼容层，单文件模块进入 PYZ | `PSF-2.0` | [LICENSE](licenses/python-packages/typing_extensions-4.16.0/LICENSE) |
| vgamepad | 0.2.0 | 全局 wheel 的部分 Python 模块进入 PYZ；另整份 vendor 源码副本随包 | vgamepad 自身 `MIT`；捆绑 ViGEm 见 §4 | [LICENSE](licenses/python-packages/vgamepad-0.2.0/LICENSE)（与 [vendor 副本](vendor/vgamepad-0.2.0/LICENSE) 哈希一致） |

**来源性质**：除 onnxruntime 与 rapidocr-onnxruntime 外，上表文本来自已安装 wheel 的 `dist-info/licenses/` 或根 `LICENSE*`，逐字节复制。onnxruntime wheel 自身**没有**附许可文本，rapidocr wheel 也**没有**；对应全文取自各自官方上游 tag 的原文（见 [`SOURCES.md`](licenses/SOURCES.md)），不是安装器生成，也不是本项目改写。OpenCV 的 `LICENSE-3RD-PARTY.txt` 含 Apache-2.0、FFmpeg 的 LGPLv2.1、libvpx 等嵌入组件声明；Shapely 的 `LICENSE_GEOS` 含 LGPLv2.1。完整原文以文件为准，本表不逐项重述。

## 2. Qt/PySide6：版本、许可选项与冲突信号

### 2.1 参考样本的随包内容和随 wheel 的许可材料（旧样本计数）

- `PySide6_Essentials 6.12.1`：构建 TOC 归属 2,017 条（含共享 `PySide6/__init__.py`）。物理上包括 82 个顶层 DLL/PYD（其中含 Qt6Core/Gui/Widgets/Network/Qml/Quick/QuickControls2/QuickTimeline 等、MSVC 与 `opengl32sw.dll`），以及 `plugins/`（platforms、imageformats、styles、tls、qmltooling 等）、`qml/`、`translations/`、`resources/icudtl.dat`。
- `PySide6_Addons 6.12.1`：归属 912 条。物理上包括 61 个顶层 DLL/PYD（Qt3D、Charts、DataVisualization、Graphs、Multimedia、Quick3D 系列、VirtualKeyboard、WebChannel、WebSockets、WebView 等）及对应 QML/插件。
- `PySide6_WebEngine 6.12.1.140`：归属 50 条。含 `Qt6WebEngineCore.dll`（约 204 MB）、`Qt6WebEngineQuick.dll`、`Qt6WebEngineWidgets.dll`、`QtWebEngineProcess.exe`、绑定 `.pyd`、QML 及 release 资源（构建 spec 已剔除了 debug/DevTools/多数 locales；样本实际只命中所列 release 文件）。
- `shiboken6 6.12.1`：7 条，含 `shiboken6/shiboken6.abi3.dll`、`Shiboken.pyd` 及 MSVC DLL。

四份发行版的 `METADATA` 均声明 `License-Expression: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`，随 wheel SBOM（SPDX）也给出相应模块声明。但已安装 `dist-info/licenses/` **只有 `LicenseRef-Qt-Commercial.txt`**，它仅说明有效商业许可持有人可按协议使用，并不是开源许可全文，也不证明本项目取得了商业许可。`OR` 是可选的替代许可路径，不是同时叠加义务；本项目未声明选择哪一条。

为补齐开源全文，本材料从 Qt 官方的 PySide `v6.12.1` tag 的 `LICENSES/` 取回 [`LGPL-3.0-only.txt`](licenses/qt/LGPL-3.0-only.txt)、[`GPL-3.0-only.txt`](licenses/qt/GPL-3.0-only.txt)、[`GPL-2.0-only.txt`](licenses/qt/GPL-2.0-only.txt)。注意 **LGPLv3 与 GPLv3 不是同一个许可**：LGPLv3 在满足其条件时允许专有应用与库结合；GPLv3（及仅按 GPL 提供的模块）会带来更强的源代码提供要求。LGPLv3 以 GPLv3 条款为基础并补充额外许可，故两者都要保留。**GPL-2.0-only 与 GPLv3 也不能混同。**上述是许可文本/官方政策的结构说明，不判断 CSP 是否满足。

### 2.2 官方政策与高优先级冲突（须法务/商业确认）

Qt 官方 [Qt Licensing（Qt 6.12）](https://doc.qt.io/qt-6.12/licensing.html) 将商业许可描述为适合不希望分享源代码或无法遵守 LGPLv3 的专有软件；同时说明部分模块的开源版本**不在 LGPLv3 下提供，而仅在 GPL 下提供**。该页列出（原文标题）：Qt Canvas Painter、Qt CoAP、Qt Graphs、Qt GRPC、Qt HTTP Server、Qt Lottie Animation、Qt MQTT、Qt Network Authorization、Qt Qml Compiler、Qt Quick 3D、Qt Quick 3D Physics、Qt Quick Timeline、Qt Virtual Keyboard、Qt Wayland Compositor。

**证据冲突**：本样本的 PySide wheel `METADATA`/SBOM 对这些 Qt 模块统一声明 `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`，而官方 Qt 6.12 平台政策页又列部分为仅 GPLv3 或商业。本材料不擅自判定哪个列表对具体文件有终局效力；需要 Qt 公司/法务确认。

在参考样本 one-folder（以及 §0.2 所述第 1 项干净重建验证包）中确实实际存在 **21 个**匹配上述仅 GPLv3 模块命名的 DLL（是否每个子库/impl 都属于该模块须官方确认）：

- `Qt6Graphs.dll`、`Qt6Graphs2DImpl.dll`；
- `Qt6QuickTimeline.dll`、`Qt6QuickTimelineBlendTrees.dll`；
- `Qt6VirtualKeyboard.dll`、`Qt6VirtualKeyboardQml.dll`、`Qt6VirtualKeyboardSettings.dll`；
- 14 个 `Qt6Quick3D*.dll`：`Quick3D` 主库及 AssetImport、AssetUtils、Effects、Helpers、HelpersImpl、ParticleEffects、Particles、Physics、PhysicsHelpers、RuntimeRender、SpatialAudio、Utils、Xr。

这些库不是本项目实际业务代码所需（PyInstaller 收集了整个已装 PySide6 集合的一部分）。**将仅 GPLv3/商业的库与闭源未授权项目一起分发是发布前必须解决的高优先级许可风险**；不可用“wheel 上有 LGPL 字样”或“随包有一页商业通知”直接当作清权。工程上的降风险方向：由第 2 项打包线在最终 spec 中精确排除未使用的 Addons/Quick3D/VirtualKeyboard/Graphs/Timeline 等，仅保留实际使用的 Qt 模块，并对最终 `_internal/PySide6` 实际清单复验；若仍分发 GPL-only 代码，须法务决定相应义务或商业路径。

**续跑更新**：第 1 项用干净环境从基线 spec 重建的验证包仍包含上述全部 21 个 DLL（§0.2），因此该风险在最终候选定稿前仍然实际存在，不是只靠升级/清理全局环境就自动消失。裁剪后还必须检查 PySide6 插件/QML/翻译/资源及相邻模块的依赖闭包，避免只删顶层 DLL 却残留同名 QML 插件或反向依赖；最终保留集合以实际文件清单为准。

### 2.3 LGPLv3 条款：官方原文摘录与工程含义（非法律意见）

Qt 官方 [Obligations of the GPL and LGPL](https://www.qt.io/licensing/open-source-lgpl-obligations) 明确说其网页不是完整义务清单，应阅读 LGPL 原文并咨询律师。LGPLv3 原文见 [`licenses/qt/LGPL-3.0-only.txt`](licenses/qt/LGPL-3.0-only.txt)。官方页面列出的要点包括：

- **告知与附文本**：须向用户提供 LGPL 文本的副本，并以显著通知告知使用了 LGPL 库，不得隐藏。本通知与 `licenses/qt/` 是为此准备的告知材料；lead 已在最终 spec 的 `datas` 中加入通知、CREDITS 与 `licenses/`，但**本次返工未重建最终包，也未验证这些材料在实际 one-folder 中是否齐全、可读、显著**，分发时须由发布集成核验实际 `_internal` 文件清单与可见性，是否“显著、充分”也需法务确认。
- **对应源代码**：应附所用库的完整对应源代码（包括对库的任何修改；官方页面强调即使未修改也需提供），或按官方规则提供有效的书面获取要约。本仓库目前**只有官方许可证文本与上游项目 URL，没有 CSP 的书面要约、Qt/PySide/shiboken6（及适用 LGPL 的 Shapely-GEOS 等）对应源码快照或对实际构建二进制的源码对应证明**；发布负责人需补齐或按律师确认的路径提供。
- **允许替换/重新链接**：用户必须可以为自己的使用修改库并重新链接，LGPLv3 还要求能运行修改后的版本；不得以技术或合同手段禁止为调试此类修改而进行的逆向工程。本项目发布形态为 one-folder、参考样本中 Qt 为独立 DLL 是工程上的有利事实（最终包应保持核验），但本调查没有验证 exe/DLL 签名、完整性校验或启动逻辑是否妨碍替换，也没有验证替换后运行。**不能仅凭“DLL 是分开的”就声称已满足全部 LGPL 义务。**
- 其他 LGPLv3 条件（通知、专利、不得额外限制接收者权利等）以全文和法务意见为准。

Qt 官方还指出：Qt 内部第三方代码按其各自许可处理；Qt 工具/文档/示例有不同许可。PySide wheel 中未随包的构建工具等（如 Qt 工具、示例）不在本样本的随包清单；不应把未分发工具的许可当作应分发组件。

### 2.4 QtWebEngine / Chromium 的额外第三方声明

Qt 官方 [Qt WebEngine Licensing](https://doc.qt.io/qtwebengine/qtwebengine-licensing.html) 说明：Qt WebEngine 在构建时把 Chromium 合并进 Qt WebEngine Core，分发时须同时遵守 Qt WebEngine 自身部分和 Chromium 所含第三方许可。其原文要点：Qt 特定部分可采用商业许可，或 LGPLv3/GPLv3/GPLv2；Chromium 部分含多种许可，网页将最严格者描述为 LGPLv2.1；完整列表是该页的 Third-Party Licenses。该页还注明：列表中的 GPL 条目只用于访问 Linux 系统资源，相关库/插件不链接也不分发 GPL 二进制代码，不影响 WebEngine 用户（适用于 Windows 包的判断仍需结合构建事实）。

本材料保存了官方在线文档的原始 HTML 快照：官方索引页原件 [`licenses/qt/qtwebengine-3rdparty-index.html`](licenses/qt/qtwebengine-3rdparty-index.html) 以及 **126 个**索引链接到的第三方条目页面（含 Chromium License、Abseil、BoringSSL、FFmpeg、ICU、WebKit、V8 fdlibm、zlib、zstandard、字体/图像编解码等；每个页面由 Qt 文档给出该项目许可原文）。这些是 Qt 官方文档页面，不是从 DLL 中提取的文本。为避开 Windows `MAX_PATH`，126 个条目页面的归档路径已缩短为 [`licenses/qt/qte3p/`](licenses/qt/qte3p/) 下的 `qte3p-<short>.html`，**页面正文字节与 SHA-256 均未改动**。因此官方索引快照内部的相对 `href` 仍保留 Qt 原始上游文件名，不在官方原文里改写链接；要在本地从通知点到原文，请用项目自编的本地导航索引 [`licenses/qt/qte3p/INDEX.md`](licenses/qt/qte3p/INDEX.md)（不是 Qt 官方文本）。每个旧名→新路径、官方标题、原始 URL 的对应关系在 [`licenses/manifest.json`](licenses/manifest.json) 中，validator 会核对官方索引列出的原始文件名是否全部能映射到本地存在且哈希一致的页面。

**版本保留意见**：快照页面标题为 `Qt WebEngine 6.140.1`，对应官方独立的 WebEngine 6.140.1 系列；本样本 wheel 版本为 `6.12.1.140`，而 `Qt6WebEngineCore.dll`/`QtWebEngineProcess.exe` 的 PE 文件版本资源报告 `6.140.0.0`。Qt 同时提供 `v6.140.1` tag，但本次未证明该轮二进制与这些文档在补丁级逐字对应；可能有个别增删或补丁差异。故这是**官方权威清单的在线快照与强证据，不是“已对实际二进制逐组件验证完整”的证明**。

Chromium/QtWebEngine 仍是最高技术复杂度区域：即使有上述 126 页，仍须法务/发布维护者确认版本映射、Chromium 生成式 notices 的呈现方式、静态链接进 Qt6WebEngineCore/Qt6Gui 等的其他代码以及 PySide 打包是否删除/保留应有声明。干净环境的 PySide6_WebEngine 仍是 6.12.1.140；上述网页快照是官方文档索引，不等同于完整 Chromium 源码包 notices、生成头文件/构建产物中的声明，也不证明最终裁剪后的二进制只含已列组件。另，非 WebEngine 的 Qt 模块也含第三方代码（官方 [Third-Party Code Used in Qt](https://doc.qt.io/qt-6.12/licenses-used-in-qt.html) 是总索引，本次只作定位未逐模块归档）；`PySide6/opengl32sw.dll` 是独立软件 OpenGL 后备库，wheel SBOM 未单独识别它，本次未取得其明确许可全文，列为缺口。

## 3. CPython 3.12.10 运行时

历史参考样本由 `D:\Python312` 取用 Python 3.12.10（第 1 项干净环境同样基于该 3.12.10 安装；最终包实际随包文件未在本次续跑重盘）：`python312.dll`、`python3.dll`、标准库模块（冻结进 PYZ/由 PyInstaller 生成的 `base_library.zip`）、若干 `.pyd`（`_ssl`、`pyexpat`、`_lzma`、`_bz2`、`_decimal`、`_ctypes` 等）及 `libcrypto-3.dll`、`libssl-3.dll`、`libffi-8.dll`。共 266 条非 pip 归属源条目（含嵌入模块），物理另有 PyInstaller 生成的归档。

- 原样保存安装的 [`D:\Python312\LICENSE.txt` 副本](licenses/python/LICENSE.txt)：包含 **Python Software Foundation License Version 2**、历史许可（BeOpen/CNRI/CWI 等）及文件内注明的 bzip2 1.0.8、libffi 等声明。
- 运行时 `ssl.OPENSSL_VERSION` 报告 OpenSSL 3.0.16；因该安装 LICENSE 未含 OpenSSL 全文，补充官方 tag [`OpenSSL-3.0.16-LICENSE.txt`](licenses/python/OpenSSL-3.0.16-LICENSE.txt)（Apache-2.0）。
- 运行时报告 zlib 1.3.1、Expat 2.7.1；分别补充官方原文 [`zlib-1.3.1-LICENSE.txt`](licenses/python/zlib-1.3.1-LICENSE.txt)、[`expat-2.7.1-COPYING.txt`](licenses/python/expat-2.7.1-COPYING.txt)。这些补充文本不表示原安装目录中存在同名独立文件。
- **未闭合**：未逐符号/版本核对 `python312.dll` 与每个 `.pyd` 的全部静态第三方库（如 `_lzma` 的 XZ Utils、各扩展内部依赖）；需要 CPython/发布法务针对实际二进制确认，不建议把本材料当作 CPython 全量 notices。

## 4. 打包器、vendor 与其他非 pip 二进制

### 4.1 PyInstaller bootloader 例外与运行时钩子

`pyinstaller 6.22.3` 的 [`COPYING.txt`](licenses/python-packages/pyinstaller-6.22.3/COPYING.txt) 是完整原文（含 GPLv2 全文）。其开头明确 PyInstaller 按 GPLv2 或更高版本授权，并紧接 **Bootloader Exception**：作者额外给予无限许可，将编译后的 bootloader 及相关文件与其他程序链接/嵌入并分发组合，不因这些文件本身的使用而受限制；但 GPL 限制在其余方面仍有效（例如修改这些文件，或独立分发而非作为组合可执行文件的一部分）。例外还说明：嵌入 exe 的 bootloader 及相关目录、运行时钩子（rthooks）与 `_pyi_rth_utils` 等附加运行时模块按 **Apache License 2.0** 授权。

样本中：启动 exe 内嵌 PyInstaller `runw.exe` bootloader；`Analysis-00.toc` 记录 `_pyi_rth_inspect`、`_pyi_rth_pyside6`、`_pyi_rth_multiprocessing`、`_pyi_rth_pkgutil` 与 `_pyi_rth_utils` 进入可执行文件归档。这是“打包产物可分发”的例外依据原文，**不是律师对 CSP 具体二进制已满足条件的意见**。不应把整个 CSP 称为 GPL，也不应把 PyInstaller 简称为“MIT/无义务”；COPYING 原件必须保留。

`pyinstaller-hooks-contrib 2026.11` 实际只有 `rthooks/pyi_rth_pywintypes.py`、`pyi_rth_pythoncom.py` 两个启动钩子进入。其 [`LICENSE`](licenses/python-packages/pyinstaller_hooks_contrib-2026.11/LICENSE) 明确：标准 hooks 是 GPL-2.0-or-later；`_pyinstaller_hooks_contrib/rthooks` 下的 runtime hooks 特为 **Apache-2.0**，两份全文均在同一原文件内。不要把未随包的标准 hooks 当成已分发，也不要把两个 runtime hooks 误称为 GPL-only。

### 4.2 Qt WebChannel JavaScript

[`web/qwebchannel.js`](web/qwebchannel.js) 直接被本地 HTML 前端加载并随包。文件头保留：

```
Copyright (C) 2016 The Qt Company Ltd.
Copyright (C) 2016 Klarälvdalens Datakonsult AB, a KDAB Group company ...
SPDX-License-Identifier: LicenseRef-Qt-Commercial OR LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only
```

它不是 pip 组件，也不在 PySide wheel 归属表里；适用同 §2 的 Qt 文本，不能仅因项目未安装 Qt WebChannel 的 Python 扩展而遗漏。

### 4.3 vgamepad vendor 中的 ViGEm 二进制

在参考样本中 `vendor/vgamepad-0.2.0/` 整目录随包（包含完整源码、测试、README/LICENSE 以及 x64/x86 二进制；当前 spec 的 `datas` 仍整目录收集 `vendor`，最终应确认是否保留其中安装器）。vgamepad 自身 MIT 原文见本通知表格，vendor 内 [`LICENSE`](vendor/vgamepad-0.2.0/LICENSE) 已保留。其 README 写明 Windows 使用 [ViGEmBus](https://github.com/nefarius/ViGEmBus)，并捆绑 v1.17.333 驱动安装包；MIT 不自动覆盖 Nefarius 的独立二进制：

- `vgamepad/win/vigem/client/x64|x86/ViGEmClient.dll`：PE 元数据 `FileVersion/ProductVersion 1.0.0.1`、Company `Nefarius Software Solutions e.U.`、`Copyright (C) 2017-2020 Nefarius Software Solutions e.U.`。官方 ViGEmClient 仓库 `master` 的 [`LICENSE`](licenses/vendor/ViGEmClient-master-LICENSE.txt) 为 MIT（版权行为 2018 Benjamin Höglinger-Stelzer）；未证明该 master 与较旧 DLL 的精确提交对应。
- `vgamepad/win/vigem/install/x64|x86/ViGEmBusSetup_*.msi`：vgamepad README 标注 v1.17.333；官方 ViGEmBus tag `v1.17.333.0` 的 [`LICENSE`](licenses/vendor/ViGEmBus-v1.17.333.0-LICENSE.txt) 为 BSD-3-Clause。**未审计 MSI 自带 EULA 与其内嵌组件**；安装器存在不等于本项目已获分发其全部内容的授权。建议除非功能确需，不要整目录随包，只保留实际需要的组件及对应通知。

### 4.4 OK-SP 参考文件（高优先级缺口）

`vendor/oksp_ref/` 下有 11 个第三方文件（`combat.py`、`simple_combat.py`、`test_defense.py`、3 个 `.npz` 模板/权重、2 个 JSON、README、使用说明、CHANGELOG）在该参考样本的 one-folder 中随包（仓库此路径与清单已核对）。它们没有随副本附许可文本，也没有原始版权头。上游 [Els00Qan/ok-sp](https://github.com/Els00Qan/ok-sp) 的 README 在调查时未发现明确许可声明；常见 raw `LICENSE` 路径探测未找到文件（这不等同于证明上游任何位置都不存在授权）。**本项目没有证据说明已获 OK-SP 作者再分发许可，不能把这些文件标成 MIT/Apache 或“开源可用”。** 公开可读、非商业爱好者性质、或原仓库未列许可证，都不当然等于允许复制进另一个发布包。发布前必须取得作者明确许可/移除 `vendor/oksp_ref` 并重打包，或由法务给出其他依据；这是本项最高风险的阻断项之一。

### 4.5 Microsoft Visual C++ 运行库

参考样本含 **16 处** Microsoft VC 运行库 DLL 副本（这是旧样本计数；最终干净包须重新盘点，不能直接沿用 16 这一数字）（可能同名/带哈希重命名，分布于 `_internal` 根、`PySide6/`、`shiboken6/`、`numpy.libs/`、`Shapely.libs/` 等；完整路径见 manifest）。其中根目录三份来自构建机的 `C:\Windows\System32`，其余由 NumPy/Shapely/PySide 等 wheel 带入。这些是 Microsoft 的再分发运行时，不是其周围开源包的 MIT/BSD/LGPL 文本能覆盖的。本材料**未附 Microsoft 许可条款，也未核实每份 DLL 的再分发资格**；发布负责人应按 Microsoft 适用条款核对并附所需声明，或通过干净打包减少不需要的副本。Qt `LicenseRef-Qt-Commercial.txt` 同样不授权 Microsoft 二进制。

## 5. 仍存在的覆盖缺口与人工复核清单

以下不是“待办小瑕疵”，而是不能写“已完全合规”的原因。机器可读版本见 [`manifest.json`](licenses/manifest.json) 的 `known_gaps_and_manual_review` 与 `continuation_review`；除明确写“干净环境/干净验证包”的内容外，表中事实均为历史参考样本口径。

| 优先级 | 缺口/风险 | 发布前处理方向（工程建议，非法律意见） |
|---|---|---|
| 高 | **版本口径风险：本通知与清单不是最终包证据**。主分支已采用第 2 项裁剪 spec，lead 已把通知/CREDITS/licenses 加入 `datas` 准备重建最终 one-folder；但本文的版本、计数与原文仍只属历史参考样本。第 1 项确认 `venv-clean` 为 opencv-python 4.14.0.94、Pillow 13.0.0、onnxruntime 1.32.0、PyYAML 6.0.5、comtypes 1.5.1、numpy 2.5.5 等；归档原文只对应旧样本版本，未为新版重采集；本次路径返工只看归档文件名/链接/路径长度，未审计最终包 | lead 从最终 spec 重建后，对实际 `_internal`/归档做完整清单；按最终版本重新采集原文和哈希、重生成 manifest/SOURCES/通知；在此之前不得把本材料表述为最终包已覆盖/合规或已法务清权 |
| 高 | **Qt 许可冲突 + 闭源包带入 GPL-only 候选模块**：官方政策 vs wheel SBOM；旧样本与第 1 项干净验证构建均实际存在 21 个候选 DLL（§2.2） | 法务/Qt 代表确认；第 2 项打包线从最终 spec 精确排除未用 Addons/Quick3D/Graphs/VirtualKeyboard/QuickTimeline 等，重验最终文件清单与依赖闭包；若仍分发 GPL-only 代码，须法务决定义务或商业路径 |
| 高 | **LGPLv3/GPL 的源代码与替换义务未闭合**：本仓库只有许可证原文与上游 URL，没有书面源码要约、对应源码快照、修改记录/构建对应证明，也未验证最终 exe 能否替换 Qt DLL 后运行；one-folder/独立 DLL 只是有利事实 | 法务按实际选择的许可路径明确应提供源码/要约/通知/可替换重新链接的范围并保存证明；发布负责人补齐；不得宣称已满足全部 LGPL/GPL 义务 |
| 高 | **QtWebEngine/Chromium 未完成逐组件/补丁级验证**：126 个官方网页快照是强证据，但文档标题 6.140.1 vs DLL 资源 6.140.0.0；官方索引不等同完整源码包生成式 notices；其他非 WebEngine Qt 第三方及 `opengl32sw.dll` 未逐模块覆盖 | 法务确认最终包所需 notices、版本对应与呈现；补齐非 WebEngine Qt 第三方及 `opengl32sw.dll` 许可；保留最终包生成式/构建产物声明 |
| 高 | **RapidOCR 三个 ONNX 模型权重**：旧样本与干净环境均为 rapidocr-onnxruntime 1.4.4；官方 README 明言模型版权归 Baidu；Apache-2.0 是工程代码许可，未找到独立模型许可，试点工程未审计权重内置组件 | 向 RapidOCR/PaddleOCR 权利方确认模型权重许可与再分发条件，或替换/移除权重；最终包按实际随包 `.onnx` 复核，不能以代码许可代替模型许可 |
| 高 | **OK-SP vendor 无许可证据**：参考样本随包 11 个文件；本地 README/CHANGELOG 无许可，上游 README 未发现明确授权 | 取得作者书面许可/澄清或从发布包移除 `vendor/oksp_ref` 后重打包并重跑清单；法务评估参考实现/算法来源 |
| 高 | **游戏素材与 AI 生成图标权利未清**：游戏底图/抽卡图标/识别模板来源含第三方玩家 wiki、视频与游戏画面；AI 图标涉及 Anima Turbo、社区角色 LoRA 及生成内容权属，模型/LoRA 条款未审 | 见 [`docs/CREDITS.md`](docs/CREDITS.md)；权利复核、取得必要许可或移除/替换；不得自称官方或获授权；AI 输出不当然由项目主张完整版权 |
| 中高 | **参考样本 16 份 Microsoft VC 运行库无 Microsoft 条款/再分发资格核对**；最终包真实份数未重盘，wheel 带入的副本可能随裁剪变化 | 对最终包重新逐路径盘点；法务核对 Microsoft 再分发条款/名单，附必需通知或减少不必要副本；Qt 商业通知文本不授权 Microsoft 二进制 |
| 中 | **OpenCV 多版本覆盖是旧样本历史发现**：旧样本实际 headless 4.10.0.84 与 contrib 4.11.0.86 的残留 FFmpeg DLL 同发；干净环境已解析 opencv-python 4.14.0.94，验证包 cv2 仅 4.14 与 ffmpeg4140 | 不把这当作最终包仍混版的证据，也不把旧文本当作 4.14 已覆盖；最终包确认仅有一个有意版本，重新采集 4.14.0.94 wrapper MIT/OpenCV 及嵌入组件声明 |
| 中 | **ViGEm 二进制版本/安装器 EULA 未闭合**：Client DLL 与 master 许可、Bus MSI 与 README/tag 对应需确认；MSI 可能另有条款及内置组件，且该项历史事故显示 vgamepad sdist 安装钩子会调用安装器 | 发布包仅保留必要组件，固定版本并附对应许可证/EULA；否则移除 vendor 中二进制安装器；任何重装/构建须避免触发系统驱动安装，本项未联网安装包 |
| 中 | **Python 运行时只补齐 OpenSSL/zlib/Expat 等已核对项**；`_lzma`/XZ Utils 及其他静态编译代码未完整枚举；未按最终二进制重核 CPython/扩展符号来源 | 以针对实际 Python 3.12.10 Windows 二进制的官方 SBOM/notices 或法务清单补齐；勿把 PSF LICENSE.txt 当万能全量覆盖 |
| 中 | **非 WebEngine Qt 内置第三方未逐模块归档**，例如 QtGui/Core/Network/Quick 等嵌入的 FreeType/HarfBuzz/PCRE2/zlib 等；`opengl32sw.dll` 未识别单独许可文本 | 若保留这些 Qt 模块且不走商业许可，按最终版本取得官方第三方声明/源码包 notices 并附必要文本；法务复核 |

此外，**LGPL/GPL 合规不只是“附一份许可证”**：还需据实际选择的许可路径履行源代码提供、书面要约（如适用）、通知、可替换/重链接等义务。本交付没有创造或声称已有商业许可、书面源代码要约、作者对 OK-SP 的许可、游戏官方授权或律师意见，也没有将任何未经证实的模型权重、游戏素材或 AI 输出声称为已获许可。

## 6. 验证与导航

- [`licenses/SOURCES.md`](licenses/SOURCES.md)：每个主归属组件的安装来源、元数据 SHA-256、角色、文本文件、原始获取 URL、字节数与 SHA-256；§1.1 记录本次续跑对干净环境与验证包的只读观察；其他随样本软件与缺口全表。
- [`licenses/manifest.json`](licenses/manifest.json)：机器可读证据清单、缺口与 `continuation_review`（版本漂移、干净验证包观察、原文覆盖警告）。
- 校验工具：[`licenses/verify_third_party_licenses.py`](licenses/verify_third_party_licenses.py)，仅用 Python 标准库、默认只读、无网络、无缓存依赖、不安装包。除原有校验外，本次返工还让 validator 检查归档路径长度、旧名→新名映射、项目自编本地索引的完整性、本地 Markdown 链接及官方索引的映射。在仓库根目录运行 `python licenses/verify_third_party_licenses.py --root .`；省略 `--root` 时默认取脚本所在 `licenses/` 的上级目录。可选 `--check-installed --site-packages <site-packages>` 只读对照已安装元数据，需同时给旧样本的 `webengine-spike\venv` 与 `D:\Python312\Lib\site-packages` 才能匹配本历史清单。
- 验证实测：续跑时对仓库内归档运行 `--root .` 通过——185 个登记文本（58 个纯文本+127 个官方 HTML，其中 126 个为 QtWebEngine 第三方条目）逐文件非空/UTF-8/无 NUL/无替换字符/内容特征、字节数与 SHA-256 全部一致，24 个旧样本主归属发行版均至少有一个原文，目录内无未登记文件；另加 `--check-installed` 对旧样本两个安装根通过（24 个发行版 METADATA 哈希及随 wheel 原文一致）。**本次 Windows 路径缩短返工（2026-12-26T16:12:34Z）后重新对仓库归档运行 `--root .` 通过（exit 0）**：185 个登记文本仍全部字节数/SHA-256/UTF-8/非空一致（126 个 Qt 页面与官方索引内容未改，只是归档名变短）；全部 `_internal/licenses/...` 相对路径最长 89 字符（改名前 208），basename 最长 61 字符（改名前 165）；通知、SOURCES、CREDITS 与本地索引的本地 Markdown 链接无断链，官方索引的 126 个原始文件名全部映射到存在的新路径；本次未重跑 `--check-installed`，也未接触任何旧 venv。**这些结果只证明归档内部一致性、路径/链接映射与旧样本来源，不是最终包版本覆盖、法律充分性或“已合规”的证明。**
- 打包后自检位置约定：若采用 `_internal/` 相对布局，脚本应位于 `<root>/licenses/verify_third_party_licenses.py`、通知位于 `<root>/THIRD_PARTY_NOTICES.md`、清单位于 `<root>/licenses/manifest.json`，然后从解压目录运行 `--root <root>`。当前 manifest 仍只描述旧样本（本次只同步了归档路径缩短、旧名映射、链接与口径，未重新采集文本）；最终发布前必须按最终清单重新生成，不能直接用这份旧清单通过校验来代表最终包。也可在 exe 同级另放一份对用户可见的通知副本，但内容须同步更新。
- [`licenses/qt/qte3p/INDEX.md`](licenses/qt/qte3p/INDEX.md)（项目自编的本地导航，不是官方原文）与 [`licenses/qt/qte3p/`](licenses/qt/qte3p/)：126 个 Qt 官方 HTML 原文页面（归档路径缩短、字节与 SHA-256 未改）；[`licenses/qt/qtwebengine-3rdparty-index.html`](licenses/qt/qtwebengine-3rdparty-index.html) 是 Qt 官方索引页原件（字节未改，内部相对 href 仍为原始上游文件名，本地定位靠 manifest 映射与本索引）；另含 LGPLv3/GPLv3/GPLv2、wheel 商业参考通知及 Qt 文本。仅原始文档快照（索引为本项目自编导航），不是本项目对官方原文的翻译或摘要，也不等同于完整 Chromium 源码包 notices。
- [`docs/CREDITS.md`](docs/CREDITS.md)：非代码资产（游戏数据、抽卡图标、地图、模板、AI 生成应用图标等）的权利说明、边界、移除渠道与发布前清单。第三方开源许可不覆盖这些素材，开源软件清单也不构成对其授权；仓库整理不为 CSP 选择任何项目许可证。

调查与整理日期：2026-12-26（UTC；原清单生成时间见 manifest）。续跑修订：2026-12-26 UTC，只读复核并更新版本口径与实验观察，未联网安装或运行任何第三方二进制。Windows 打包路径返工：2026-12-26T16:12:34Z，仅缩短归档路径/文件名、更新本地链接、导航索引、旧名映射与口径，并增强只读校验；未重新采集许可文本、未改任何官方原文或许可内容、未安装任何包、未联网、未运行第三方二进制或游戏（见 manifest `archive_path_shortening`）。如权利人对材料有疑问或希望移除，请通过仓库维护者渠道联系；本材料不替代律师意见。
