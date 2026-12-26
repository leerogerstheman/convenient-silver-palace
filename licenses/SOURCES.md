# 第三方许可来源与校验台账（SOURCES）

> 本文件由证据清单生成，是工程整理，不是法律意见，也不声明完全合规。主通知见根目录 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)，机器可读原文哈希见 [manifest.json](manifest.json)。

## 1. 调查快照与口径

- 分支基线：`c3057e8415984ad69563586e3f819cf1b768c076`；生成时间（UTC）：`2026-12-26T14:34:27Z`。
- 依据样本：上一轮 `F:\bsp\_research\integration-final\isolated-build` 的 `dist/ConvenientSilverPalace` one-folder，是**历史参考样本**，不是加入本通知后的最终集成包，也不是第 1 项从干净环境重建的验证包。
- 通知续跑修订时间（UTC）：`2026-12-26T15:09:18Z`；本次只读核对并修订口径，未重新采集旧样本，未运行下载的二进制，未安装任何包。
- 口径：下文第 2–5 节的版本、条目数、哈希和许可原文均只属于该历史样本；最终包须按最终清单重新采集，不能把本台账当作最终包已经合规的证明。
- 构建环境：PyInstaller 6.22.3; Python 3.12.10; F:\bsp\_research\webengine-spike\venv；日志显示 PyInstaller 6.22.3 / contrib hooks 2026.11 / Python 3.12.10。
- `_internal`：3284 个文件，共 715598237 字节；另有 `ConvenientSilverPalace.exe`（SHA-256 `4611b386de284e6d655780c58fd55dfe2aaebfe6106b294d73f9bc7cc0e406fb`）。
- 核对 `_internal` 递归清单与 COLLECT 目的路径：0 缺失、0 额外；对 `COLLECT-00.toc`、`Analysis-00.toc`、`PYZ-00.toc` 中每个源文件计算内容哈希并与安装 RECORD 对照（非只按顶层包名）。
- 安装枚举：`F:\bsp\_research\webengine-spike\venv\Lib\site-packages` 与构建日志搜索路径涉及的 `D:\Python312\Lib\site-packages`（只读）。未改全局环境或 venv；未运行任何下载的二进制。
- pip 主归属 24 个发行版；COLLECT 有 3,285 个载荷项（含 exe）；物理 `_internal` 3,284 文件。随包 PYZ 还含 760 个纯 Python 模块；它们可能来自标准库、pip 包或 PyInstaller 运行时。

- `COLLECT-00.toc`：727094 字节，SHA-256 `d8e1afb2c87d88ce0d67aa7032c75d0338fa7fdeccdb28199bae3e87e17e626e`。
- `Analysis-00.toc`：864409 字节，SHA-256 `900b0e78390700a6f79f9cb9b9914449dab5cce9d8915f74dce2f427571af769`。
- `PYZ-00.toc`：79597 字节，SHA-256 `91d85ab21b8e1a1e2572f1ab09c457ab011ed33df748931806b9c49ee044fe8e`。

### 1.1 续跑只读更新：干净环境与后续验证构建（不等于最终包）

- 干净环境观测（2026-12-26T15:05:00Z，只读）：`deps/venv-clean/Lib/site-packages (under F:/_research/release-five)`，共 30 个 dist-info 目录；其中运行时发行版 23 个（不含 pip），另有构建/辅助发行版与 pip。仅解析 `METADATA` 并列出随轮许可目录，不导入该 venv 的代码、不安装任何包。
- 方法限制：Read *.dist-info/METADATA and list dist-info/licenses files with system Python; no venv code imported or executed, no packages installed, no network。安装于干净环境不等于该发行版或其文件已进入最终 one-folder；是否随包取决于最终 spec 的收集结果。

| 项目（干净环境实际安装的发行版） | 历史参考样本 | 干净环境 venv-clean | 对通知的影响 |
|---|---|---|---|
| comtypes | 1.5.0 | 1.5.1 | 版本不同；旧版本原文不能直接当作新版本已覆盖 |
| onnxruntime | 1.31.0 | 1.32.0 | 版本不同；旧版本原文不能直接当作新版本已覆盖 |
| pillow | 12.3.0 | 13.0.0 | 版本不同；旧版本原文不能直接当作新版本已覆盖 |
| PyYAML | 6.0.3 | 6.0.5 | 版本不同；旧版本原文不能直接当作新版本已覆盖 |
| opencv-python | opencv-python-headless 4.10.0.84（另混入一个 contrib 4.11.0.86 的旧 FFmpeg DLL） | opencv-python 4.14.0.94 | 项目与版本均改变；旧 headless/contrib 原文仅作历史样本文本 |

- 同名同版本（干净环境运行时）：PySide6_Addons 6.12.1；PySide6_Essentials 6.12.1；PySide6_WebEngine 6.12.1.140；numpy 2.5.5；psutil 7.2.2；pyclipper 1.4.0；pywin32 312；pywinauto 0.6.9；rapidocr-onnxruntime 1.4.4；shapely 2.2.0；shiboken6 6.12.1；six 1.17.0；vgamepad 0.2.0。
- 构建工具版本：pyinstaller 6.22.3 (reviewed sample) == pyinstaller 6.22.3 (venv-clean build helper)；pyinstaller-hooks-contrib 2026.11 (reviewed sample) == pyinstaller-hooks-contrib 2026.11 (venv-clean build helper)。
- 旧样本主归属运行时中未在干净环境运行时安装集出现：charset-normalizer 3.5.2；opencv-contrib-python 4.11.0.86；opencv-python-headless 4.10.0.84；threadpoolctl 3.7.0；typing_extensions 4.16.0。这不证明最终包不会包含其代码。
- 干净环境运行时安装集中有、但非旧样本主归属的发行版：colorama 0.4.6；flatbuffers 26.12.11；opencv-python 4.14.0.94；packaging 26.4；protobuf 7.37.1；tqdm 4.70.2。是否进入最终包未知，需最终清单。
- **原文覆盖警告**：The archived license texts were obtained for the reviewed-sample versions. License texts for the later clean-env versions (including opencv-python 4.14.0.94, pillow 13.0.0, onnxruntime 1.32.0, PyYAML 6.0.5, comtypes 1.5.1 and other clean-env distributions) were NOT collected, byte-verified or approved in this continuation. Do not assume older-version texts cover newer binaries; re-collect them from the final manifest.
- **干净验证构建实测**（2026-12-26T15:06:00Z，只读）：`deps/isolated-build/src/dist/ConvenientSilverPalace (item 1 clean rebuild from baseline c3057e8)`，pre-item-2 trimming validation build; NOT the final package and NOT built from a settled item-2 spec。在 `_internal/PySide6` 仍找到 **21 个**高风险候选 DLL；`_internal/cv2/version.py` 报告 `opencv_version="4.14.0.94", contrib=False, headless=False`，`cv2/` 仅含 `__init__.py`, `config-3.py`, `config.py`, `cv2.pyd`, `load_config_py3.py`, `opencv_videoio_ffmpeg4140_64.dll`, `version.py`。该构建来自基线 spec，早于第 2 项裁剪，不是最终包。
- 第 2 项状态：Item 2 was still optimizing the spec to trim unused PySide6/QML/translations and GPL-only/commercial Qt addons; its final candidate was not settled at this review. This continuation did not modify ConvenientSilverPalace.spec.

**归属特别说明**

- 24 个 pip 主归属包含 PySide6 的四个发行版，均从 venv 读取实际元数据。
- OpenCV：`cv2/version.py` 内容为 `opencv_version = "4.10.0.84"`, `contrib = False`, `headless = True`；`cv2/cv2.pyd`、`version.py`、`opencv_videoio_ffmpeg4100_64.dll` 等内容哈希匹配 `opencv-python-headless 4.10.0.84`。孤立的 `opencv_videoio_ffmpeg4110_64.dll` 匹配 `opencv-contrib-python 4.11.0.86`。全局还有 `opencv-python 5.0.0.93.dist-info`，但相关文件与其它版本字节相同，无独有贡献，主归属不计。
- RapidOCR 的 dist-info 不是被归属为运行库来源，而是因为 spec 的 `collect_all("rapidocr_onnxruntime")` 明确将 wheel 中 30 个文件（脚本、配置、模型、元数据）拷贝入包；其 import 模块另进入 PYZ。
- `PySide6/__init__.py` 同时属于 Essentials/Addons/WebEngine 三份 RECORD，是共享文件；表格的“归属条目”按归属命中计（可含共享文件/嵌入模块），不与物理文件数相加简单视为总数。
- 两个 wheel 的 `RECORD` 文件自身无哈希是正常规范，不计数据异常。

## 2. 参考样本随包的 pip 发行版（24；版本与原文仅属历史样本）

### charset-normalizer 3.5.2
- 主归属 ID：`charset_normalizer-3.5.2`；安装位置：global D:\Python312 site-packages；`charset_normalizer-3.5.2.dist-info`。
- 归属条目数（含嵌入/共享）：9。角色：pywinauto/requests 生态的传递依赖；实际进入 PYZ 与原生模块。
- METADATA SHA-256：`49e955a09e1a159e0846872798006e8db7d518d8d70c637066fefdb08d3d9f7b`。
- 旧式 `License`：MIT。
- 索引摘要：MIT。
- 主页/源码：https://github.com/jawah/charset_normalizer；https://github.com/jawah/charset_normalizer。
- 证据说明：METADATA 使用旧式 License: MIT；wheel 附 MIT 全文。
- 对应文本：`licenses/python-packages/charset_normalizer-3.5.2/LICENSE`。

### comtypes 1.5.0
- 主归属 ID：`comtypes-1.5.0`；安装位置：global D:\Python312 site-packages；`comtypes-1.5.0.dist-info`。
- 归属条目数（含嵌入/共享）：49。角色：pywinauto 的 Windows COM 传递依赖。
- METADATA SHA-256：`9c2d03801b9fa3d1c87847a67e4ab4ccc697171dfcc376f91a0ba6c892501548`。
- `License-Expression`：`MIT`。
- 索引摘要：MIT。
- 主页/源码：https://github.com/enthought/comtypes；https://github.com/enthought/comtypes。
- 证据说明：METADATA: License-Expression: MIT；全文随 wheel。
- 对应文本：`licenses/python-packages/comtypes-1.5.0/LICENSE.txt`。

### numpy 2.5.5
- 主归属 ID：`numpy-2.5.5`；安装位置：global D:\Python312 site-packages；`numpy-2.5.5.dist-info`。
- 归属条目数（含嵌入/共享）：177。角色：RapidOCR/OpenCV 等的传递依赖；也随 wheel 带入 OpenBLAS/MSVC 运行库文件。
- METADATA SHA-256：`b184c8d5951f32a8b8b080ff80744e0b80523783061402446a5dcaf52dc40bff`。
- `License-Expression`：`BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`。
- 索引摘要：BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0（METADATA 原样）。
- 主页/源码：https://numpy.org；https://github.com/numpy/numpy。
- 证据说明：METADATA 表达式覆盖 NumPy 自身及若干捆绑组件；wheel 的 licenses/ 树另附 17 个全文/声明文件。
- 对应文本：`licenses/python-packages/numpy-2.5.5/LICENSE.txt`, `licenses/python-packages/numpy-2.5.5/numpy/_core/include/numpy/libdivide/LICENSE.txt`, `licenses/python-packages/numpy-2.5.5/numpy/_core/src/common/pythoncapi-compat/COPYING`, `licenses/python-packages/numpy-2.5.5/numpy/_core/src/highway/LICENSE`, `licenses/python-packages/numpy-2.5.5/numpy/_core/src/multiarray/dragon4_LICENSE.txt`, `licenses/python-packages/numpy-2.5.5/numpy/_core/src/npysort/x86-simd-sort/LICENSE.md`, `licenses/python-packages/numpy-2.5.5/numpy/_core/src/umath/svml/LICENSE`, `licenses/python-packages/numpy-2.5.5/numpy/fft/pocketfft/LICENSE.md`, `licenses/python-packages/numpy-2.5.5/numpy/linalg/lapack_lite/LICENSE.txt`, `licenses/python-packages/numpy-2.5.5/numpy/ma/LICENSE`, `licenses/python-packages/numpy-2.5.5/numpy/random/LICENSE.md`, `licenses/python-packages/numpy-2.5.5/numpy/random/src/distributions/LICENSE.md`, `licenses/python-packages/numpy-2.5.5/numpy/random/src/mt19937/LICENSE.md`, `licenses/python-packages/numpy-2.5.5/numpy/random/src/pcg64/LICENSE.md`, `licenses/python-packages/numpy-2.5.5/numpy/random/src/philox/LICENSE.md`, `licenses/python-packages/numpy-2.5.5/numpy/random/src/sfc64/LICENSE.md`, `licenses/python-packages/numpy-2.5.5/numpy/random/src/splitmix64/LICENSE.md`。

### onnxruntime 1.31.0
- 主归属 ID：`onnxruntime-1.31.0`；安装位置：global D:\Python312 site-packages；`onnxruntime-1.31.0.dist-info`。
- 归属条目数（含嵌入/共享）：14。角色：RapidOCR 的 ONNX 推理运行时。
- METADATA SHA-256：`491a1e0ab0a2c1b6030daf4a00826b417b57410a6f67e1a8172568863481491b`。
- 旧式 `License`：MIT License。
- 索引摘要：MIT（METADATA 旧式 License；官方 LICENSE + ThirdPartyNotices）。
- 主页/源码：https://onnxruntime.ai；https://github.com/microsoft/onnxruntime。
- 证据说明：METADATA: License: MIT License；已装 wheel 的 dist-info 中没有许可文件，故取官方 v1.31.0 的 LICENSE 与 ThirdPartyNotices.txt。
- 对应文本：`licenses/python-packages/onnxruntime-1.31.0/LICENSE`, `licenses/python-packages/onnxruntime-1.31.0/ThirdPartyNotices.txt`。

### opencv-contrib-python 4.11.0.86
- 主归属 ID：`opencv_contrib_python-4.11.0.86`；安装位置：global D:\Python312 site-packages；`opencv_contrib_python-4.11.0.86.dist-info`。
- 归属条目数（含嵌入/共享）：1。角色：参考样本 cv2 目录中残留并被一起收走的 opencv_videoio_ffmpeg4110_64.dll；不是该样本的 cv2 主版本；该样本之外不适用。
- METADATA SHA-256：`f511e045ddb2a5538406e315bfa35a3cba31110805e1713bf6798a336d118d51`。
- 旧式 `License`：Apache 2.0。
- 索引摘要：METADATA: Apache 2.0；实际附文同上（wrapper MIT + OpenCV 二进制 Apache-2.0 及第三方）。
- 主页/源码：https://github.com/opencv/opencv-python；https://github.com/opencv/opencv-python。
- 证据说明：仅一个孤立的 FFmpeg 视频 I/O DLL 的内容哈希匹配该 dist 的 RECORD；cv2.pyd/version.py 不匹配。属于同目录多版本覆盖残留，需清理构建环境。
- 对应文本：`licenses/python-packages/opencv_contrib_python-4.11.0.86/LICENSE-3RD-PARTY.txt`, `licenses/python-packages/opencv_contrib_python-4.11.0.86/LICENSE.txt`。

### opencv-python-headless 4.10.0.84
- 主归属 ID：`opencv_python_headless-4.10.0.84`；安装位置：global D:\Python312 site-packages；`opencv_python_headless-4.10.0.84.dist-info`。
- 归属条目数（含嵌入/共享）：14。角色：参考样本中实际生效的 cv2 运行时（样本 cv2/version.py 报告 4.10.0.84 headless=True；主二进制哈希匹配本 dist）；不是最终包或干净环境版本。
- METADATA SHA-256：`10ebcbe1ad6aacd76b1e28e707be683e4423afbf45b875db51cf86e33969d9c8`。
- 旧式 `License`：Apache 2.0。
- 索引摘要：METADATA: Apache 2.0；实际附文区分 wrapper MIT 与 OpenCV 二进制 Apache-2.0 及第三方组件。
- 主页/源码：https://github.com/opencv/opencv-python；https://github.com/opencv/opencv-python。
- 证据说明：METADATA 旧式 License: Apache 2.0 较粗略；wheel 根 LICENSE.txt 是 opencv-python wrapper 的 MIT 文本，LICENSE-3RD-PARTY.txt 以 Apache-2.0 开头并含嵌入组件声明。随包的是 cv2.pyd、ffmpeg4100 DLL 与 Python 数据文件。
- 对应文本：`licenses/python-packages/opencv_python_headless-4.10.0.84/LICENSE-3RD-PARTY.txt`, `licenses/python-packages/opencv_python_headless-4.10.0.84/LICENSE.txt`。

### pillow 12.3.0
- 主归属 ID：`pillow-12.3.0`；安装位置：global D:\Python312 site-packages；`pillow-12.3.0.dist-info`。
- 归属条目数（含嵌入/共享）：89。角色：图像处理（RapidOCR、GUI 缩略图等）。
- METADATA SHA-256：`2c4378001803cfac65809a50722d46e0da4ce8061e717f103e5d52734bab30f5`。
- `License-Expression`：`MIT-CMU`。
- 索引摘要：MIT-CMU（METADATA 表达式；LICENSE 另含捆绑组件声明）。
- 主页/源码：https://python-pillow.github.io；https://github.com/python-pillow/Pillow。
- 证据说明：METADATA: License-Expression: MIT-CMU；随 wheel 的 LICENSE 约 78 KB，含历史与第三方声明。
- 对应文本：`licenses/python-packages/pillow-12.3.0/LICENSE`。

### psutil 7.2.2
- 主归属 ID：`psutil-7.2.2`；安装位置：webengine-spike venv；`psutil-7.2.2.dist-info`。
- 归属条目数（含嵌入/共享）：5。角色：进程/系统监测。
- METADATA SHA-256：`a263a40220d921d9cb963fc636d34f817aa2eb72c2696e3e3465d088cdb1976b`。
- 旧式 `License`：BSD-3-Clause。
- 索引摘要：BSD-3-Clause。
- 主页/源码：https://github.com/giampaolo/psutil；https://github.com/giampaolo/psutil。
- 证据说明：METADATA 旧式 License: BSD-3-Clause；根 LICENSE 原文随附。
- 对应文本：`licenses/python-packages/psutil-7.2.2/LICENSE`。

### pyclipper 1.4.0
- 主归属 ID：`pyclipper-1.4.0`；安装位置：global D:\Python312 site-packages；`pyclipper-1.4.0.dist-info`。
- 归属条目数（含嵌入/共享）：3。角色：RapidOCR 的多边形裁剪传递依赖。
- METADATA SHA-256：`98fe70a18b29110448b184deeaa5bcd9d018ce9e9db6ef232dd03146b68f1f78`。
- 旧式 `License`：MIT。
- 索引摘要：MIT。
- 主页/源码：https://github.com/fonttools/pyclipper；https://github.com/fonttools/pyclipper。
- 证据说明：METADATA 旧式 License: MIT；wheel licenses/LICENSE 随附。
- 对应文本：`licenses/python-packages/pyclipper-1.4.0/LICENSE`。

### pyinstaller 6.22.3
- 主归属 ID：`pyinstaller-6.22.3`；安装位置：webengine-spike venv；`pyinstaller-6.22.3.dist-info`。
- 归属条目数（含嵌入/共享）：6。角色：冻结/打包工具；编译后的 bootloader 嵌入 exe，运行时钩子与 _pyi_rth_utils 嵌入参考样本程序。
- METADATA SHA-256：`2991d3dcd53fe9966b8c16586322a7f9bbc564dd4752c190bd4fe8d6747f7046`。
- 旧式 `License`：GPLv2-or-later with a special exception which allows to use PyInstaller to build and distribute non-free programs (including commercial ones)。
- 索引摘要：GPL-2.0-or-later WITH Bootloader-exception（METADATA 说明为 GPLv2+ 加特殊例外）；运行时钩子及 _pyi_rth_utils 为 Apache-2.0。
- 主页/源码：https://pyinstaller.org；https://github.com/pyinstaller/pyinstaller。
- 证据说明：COPYING.txt 给出完整 GPLv2、Bootloader Exception 及运行时文件/Apache-2.0 说明。例外按原文适用于编译后的 bootloader 及相关文件，不应把整个项目误称 MIT/BSD，也不应把整个 CSP 误称 GPL。
- 对应文本：`licenses/python-packages/pyinstaller-6.22.3/COPYING.txt`。

### pyinstaller-hooks-contrib 2026.11
- 主归属 ID：`pyinstaller_hooks_contrib-2026.11`；安装位置：webengine-spike venv；`pyinstaller_hooks_contrib-2026.11.dist-info`。
- 归属条目数（含嵌入/共享）：2。角色：打包钩子贡献集；仅 rthooks/pyi_rth_pywintypes.py、pyi_rth_pythoncom.py 被嵌入 exe。
- METADATA SHA-256：`043a75d7b701a2a22b7d4ff460d7e0a58a51be690c8f1ca97e6bbb8b28564b44`。
- 索引摘要：随包嵌入的 runtime hooks: Apache-2.0；同一 LICENSE 还载有标准 hooks 的 GPL-2.0-or-later 全文。
- 主页/源码：https://github.com/pyinstaller/pyinstaller-hooks-contrib；https://github.com/pyinstaller/pyinstaller-hooks-contrib。
- 证据说明：METADATA License classifiers 同时列 GPLv2 与 Apache；LICENSE 明确标准 hooks 为 GPL-2.0-or-later，而 _pyinstaller_hooks_contrib/rthooks 下的 Runtime hooks 为 Apache-2.0。参考样本只命中两个 runtime hook 源文件。
- 对应文本：`licenses/python-packages/pyinstaller_hooks_contrib-2026.11/LICENSE`。

### PySide6_Addons 6.12.1
- 主归属 ID：`pyside6_addons-6.12.1`；安装位置：webengine-spike venv；`pyside6_addons-6.12.1.dist-info`。
- 归属条目数（含嵌入/共享）：912。角色：Qt Addons 原生模块/QML/翻译；实际收进 Qt3D、Charts、DataVisualization、Graphs、Multimedia、Quick3D 系列、VirtualKeyboard、WebChannel/WebSockets/WebView 等大量非本应用必需的库。
- METADATA SHA-256：`1c69ebf25435c61683bab73eb3471906b21ead82422a928b2ed28a600329352a`。
- `License-Expression`：`LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`。
- 索引摘要：LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only（METADATA/SBOM）；Qt 官方另列商业许可及部分模块仅 GPLv3。
- 主页/源码：https://pyside.org；https://code.qt.io/cgit/pyside/pyside-setup.git/。
- 证据说明：同 Essentials 的许可文本来源。参考样本树实际包含官方 GPL-only 清单中的 Qt Graphs、Qt Quick 3D（含 Physics 等）、Qt Virtual Keyboard、Quick Timeline 等库的风险项；第 1 项干净验证构建仍存在这些 DLL；详见 THIRD_PARTY_NOTICES 的 Qt 小节与 manifest.continuation_review。
- 对应文本：`licenses/qt/LGPL-3.0-only.txt`, `licenses/qt/GPL-3.0-only.txt`, `licenses/qt/GPL-2.0-only.txt`, `licenses/qt/LicenseRef-Qt-Commercial.txt`。

### PySide6_Essentials 6.12.1
- 主归属 ID：`pyside6_essentials-6.12.1`；安装位置：webengine-spike venv；`pyside6_essentials-6.12.1.dist-info`。
- 归属条目数（含嵌入/共享）：2017。角色：Qt for Python 绑定与 Qt Essentials 原生模块/插件/QML/翻译；参考样本树含 QtCore/Gui/Widgets/Network/Qml/Quick 等及 ICU 数据、软件 OpenGL 后备库 opengl32sw.dll（其单独许可未识别，见其他组件）。
- METADATA SHA-256：`c93da3e92b9604da59294b2eab6327a3acfdbd0ae40043d257b4f8cfb6bed539`。
- `License-Expression`：`LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`。
- 索引摘要：LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only（METADATA/SBOM）；Qt 官方另列商业许可。
- 主页/源码：https://pyside.org；https://code.qt.io/cgit/pyside/pyside-setup.git/。
- 证据说明：wheel 元数据只有 LicenseRef-Qt-Commercial.txt，没有随 wheel 附 LGPL/GPL 全文；三种开源许可全文取自 Qt 官方 PySide v6.12.1 源码 tag 的 LICENSES/。商业许可须另行有效合同，本材料不主张已取得。
- 对应文本：`licenses/qt/LGPL-3.0-only.txt`, `licenses/qt/GPL-3.0-only.txt`, `licenses/qt/GPL-2.0-only.txt`, `licenses/qt/LicenseRef-Qt-Commercial.txt`。

### PySide6_WebEngine 6.12.1.140
- 主归属 ID：`pyside6_webengine-6.12.1.140`；安装位置：webengine-spike venv；`pyside6_webengine-6.12.1.140.dist-info`。
- 归属条目数（含嵌入/共享）：50。角色：Qt WebEngine 绑定/进程/Qt6WebEngineCore 等；内含 Chromium、V8、ICU 等大量第三方代码。
- METADATA SHA-256：`10d5ea9ecc81eaa1741c91945c646e1d1589b09789e5b420c787e79e0f0a026d`。
- `License-Expression`：`LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`。
- 索引摘要：PySide wheel METADATA: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only；Qt 官方 WebEngine 文档: Qt 部分商业/LGPLv3/GPLv3/GPLv2，Chromium 部分另有多种许可（最严格标为 LGPL-2.1）。
- 主页/源码：https://pyside.org；https://code.qt.io/cgit/pyside/pyside-setup.git/。
- 证据说明：wheel SBOM 对 QtWebEngineCore/Widgets/Quick 声明 LicenseRef-Qt-Commercial OR LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only；官方 WebEngine 文档表述略有差异并强调同时遵守 Chromium 各许可。在线文档快照标题为 Qt WebEngine 6.140.1，随轮二进制 Qt6WebEngineCore.dll 文件版本资源报告 6.140.0.0；补丁级映射未完全核实。
- 对应文本：`licenses/qt/LGPL-3.0-only.txt`, `licenses/qt/GPL-3.0-only.txt`, `licenses/qt/GPL-2.0-only.txt`, `licenses/qt/LicenseRef-Qt-Commercial.txt`。

### pywin32 312
- 主归属 ID：`pywin32-312`；安装位置：global D:\Python312 site-packages；`pywin32-312.dist-info`。
- 归属条目数（含嵌入/共享）：44。角色：Windows API/COM 绑定（pywinauto 依赖，也直接使用）。
- METADATA SHA-256：`77f53e90408dd3bdcf5f73a20d6548504313dee2ad34f8b3794b2202583a84b1`。
- 旧式 `License`：PSF。
- 索引摘要：PSF（METADATA 旧式 License；随 wheel 的 8 个文件包含不同子组件许可）。
- 主页/源码：https://github.com/mhammond/pywin32；https://github.com/mhammond/pywin32。
- 证据说明：METADATA License: PSF，classifier PSF License。dist-info/licenses 还分列 win32、com、Pythonwin、Scintilla、IDLE、adodbapi、MAPIStubLibrary 等；已全部原样保存，避免简化为单一 PSF 文本。
- 对应文本：`licenses/python-packages/pywin32-312/adodbapi/license.txt`, `licenses/python-packages/pywin32-312/com/License.txt`, `licenses/python-packages/pywin32-312/com/win32comext/mapi/src/MAPIStubLibrary/LICENSE`, `licenses/python-packages/pywin32-312/isapi/README.txt`, `licenses/python-packages/pywin32-312/pythonwin/License.txt`, `licenses/python-packages/pywin32-312/pythonwin/pywin/idle/LICENSE.txt`, `licenses/python-packages/pywin32-312/pythonwin/Scintilla/License.txt`, `licenses/python-packages/pywin32-312/win32/License.txt`。

### pywinauto 0.6.9
- 主归属 ID：`pywinauto-0.6.9`；安装位置：global D:\Python312 site-packages；`pywinauto-0.6.9.dist-info`。
- 归属条目数（含嵌入/共享）：32。角色：Windows GUI 自动化。
- METADATA SHA-256：`0fb01036f7a99fb2ec0a341d10a424b753a16b23760a5356160685943122d2fb`。
- 旧式 `License`：BSD 3-clause。
- 索引摘要：BSD-3-Clause（METADATA 旧式 License: BSD 3-clause）。
- 主页/源码：https://github.com/pywinauto/pywinauto；https://github.com/pywinauto/pywinauto。
- 证据说明：根 LICENSE 原文随附；传入依赖 comtypes、pywin32、six 均实际进入包。
- 对应文本：`licenses/python-packages/pywinauto-0.6.9/LICENSE`。

### PyYAML 6.0.3
- 主归属 ID：`pyyaml-6.0.3`；安装位置：global D:\Python312 site-packages；`pyyaml-6.0.3.dist-info`。
- 归属条目数（含嵌入/共享）：18。角色：RapidOCR 配置读取的传递依赖。
- METADATA SHA-256：`847a701020334386852b6e07bad1053cb0ce3da9ee1846e7e9d02b24e8bb3f8d`。
- 旧式 `License`：MIT。
- 索引摘要：MIT。
- 主页/源码：https://pyyaml.org/；https://github.com/yaml/pyyaml。
- 证据说明：METADATA License: MIT；wheel licenses/LICENSE 随附。
- 对应文本：`licenses/python-packages/pyyaml-6.0.3/LICENSE`。

### rapidocr-onnxruntime 1.4.4
- 主归属 ID：`rapidocr_onnxruntime-1.4.4`；安装位置：global D:\Python312 site-packages；`rapidocr_onnxruntime-1.4.4.dist-info`。
- 归属条目数（含嵌入/共享）：30。角色：本地 OCR 引擎；collect_all 收入三个 .onnx 模型权重、配置、脚本及 dist-info 元数据。
- METADATA SHA-256：`1ac15bed7c7fb77d3fac58c2aba0a4d3e2da48de5c65badd3503900acebcf1df`。
- 旧式 `License`：Apache-2.0。
- 索引摘要：工程代码：Apache-2.0（METADATA；官方 v1.4.4 LICENSE）；捆绑 OCR 模型：官方 README 称版权归 Baidu，许可范围未明确。
- 主页/源码：https://github.com/RapidAI/RapidOCR；https://github.com/RapidAI/RapidOCR。
- 证据说明：已装 wheel 没有许可文件；官方 tag v1.4.4 LICENSE 为 Apache-2.0 全文（带 RapidOCR Authors 版权行）。官方 README 的 License 节称 OCR model 版权归 Baidu，工程脚本由仓库所有者保留。没有找到针对模型权重的独立书面许可，列为法务复核缺口。
- 对应文本：`licenses/python-packages/rapidocr_onnxruntime-1.4.4/LICENSE`。

### shapely 2.2.0
- 主归属 ID：`shapely-2.2.0`；安装位置：global D:\Python312 site-packages；`shapely-2.2.0.dist-info`。
- 归属条目数（含嵌入/共享）：44。角色：RapidOCR 的几何处理传递依赖；Shapely.libs 内含 GEOS 与 MSVC 运行库。
- METADATA SHA-256：`f4fef957712e3a9e731434b4213dc72fd80b116cbd49f50f0d956c2237efb203`。
- `License-Expression`：`BSD-3-Clause`。
- 索引摘要：BSD-3-Clause（METADATA 表达式）；随 wheel 另附 GEOS 及其他组件全文。
- 主页/源码：https://github.com/shapely/shapely；https://github.com/shapely/shapely。
- 证据说明：METADATA: License-Expression: BSD-3-Clause。licenses/LICENSE.txt、LICENSE_GEOS、LICENSE_win32 全部随附。
- 对应文本：`licenses/python-packages/shapely-2.2.0/LICENSE.txt`, `licenses/python-packages/shapely-2.2.0/LICENSE_GEOS`, `licenses/python-packages/shapely-2.2.0/LICENSE_win32`。

### shiboken6 6.12.1
- 主归属 ID：`shiboken6-6.12.1`；安装位置：webengine-spike venv；`shiboken6-6.12.1.dist-info`。
- 归属条目数（含嵌入/共享）：7。角色：PySide6 的 C++/Python 绑定生成器运行库；shiboken6 目录含绑定 DLL 及 MSVC 运行库。
- METADATA SHA-256：`f4e2b8e6fb9570c4a382d32ccb659fb3bc8a6b85714e97e70acd1afa8a10955d`。
- `License-Expression`：`LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`。
- 索引摘要：LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only（METADATA/SBOM）；Qt 官方另列商业。
- 主页/源码：https://pyside.org；https://code.qt.io/cgit/pyside/pyside-setup.git/。
- 证据说明：同 Qt：wheel 仅 LicenseRef-Qt-Commercial.txt，全文由官方 PySide v6.12.1 LICENSES 补齐。
- 对应文本：`licenses/qt/LGPL-3.0-only.txt`, `licenses/qt/GPL-3.0-only.txt`, `licenses/qt/GPL-2.0-only.txt`, `licenses/qt/LicenseRef-Qt-Commercial.txt`。

### six 1.17.0
- 主归属 ID：`six-1.17.0`；安装位置：global D:\Python312 site-packages；`six-1.17.0.dist-info`。
- 归属条目数（含嵌入/共享）：1。角色：pywinauto/comtypes/rapidocr 生态的兼容层（单文件模块进入 PYZ）。
- METADATA SHA-256：`562042078c2752549f6d8a7c86dbc5dd708088a7be6d80672ec7b07100b72468`。
- 旧式 `License`：MIT。
- 索引摘要：MIT。
- 主页/源码：https://github.com/benjaminp/six；https://github.com/benjaminp/six。
- 证据说明：METADATA License: MIT；根 LICENSE 随附。
- 对应文本：`licenses/python-packages/six-1.17.0/LICENSE`。

### threadpoolctl 3.7.0
- 主归属 ID：`threadpoolctl-3.7.0`；安装位置：global D:\Python312 site-packages；`threadpoolctl-3.7.0.dist-info`。
- 归属条目数（含嵌入/共享）：1。角色：被静态追踪进 PYZ 的传递依赖（仅单文件模块）。
- METADATA SHA-256：`09b19e721560cd12246402d44e53c1ede5194b8398ef60822f02cab86ccf8d1f`。
- `License-Expression`：`BSD-3-Clause`。
- 索引摘要：BSD-3-Clause。
- 主页/源码：https://github.com/joblib/threadpoolctl；https://github.com/joblib/threadpoolctl。
- 证据说明：METADATA: License-Expression: BSD-3-Clause；licenses/LICENSE 随附。
- 对应文本：`licenses/python-packages/threadpoolctl-3.7.0/LICENSE`。

### typing_extensions 4.16.0
- 主归属 ID：`typing_extensions-4.16.0`；安装位置：global D:\Python312 site-packages；`typing_extensions-4.16.0.dist-info`。
- 归属条目数（含嵌入/共享）：1。角色：类型注解向后移植的传递依赖（单文件模块进入 PYZ）。
- METADATA SHA-256：`b05084ca1d50879865178d9fff9fabeab61bdfb1f361bfbde95421ffc8f9be46`。
- `License-Expression`：`PSF-2.0`。
- 索引摘要：PSF-2.0。
- 主页/源码：https://github.com/python/typing_extensions；https://github.com/python/typing_extensions。
- 证据说明：METADATA: License-Expression: PSF-2.0；wheel licenses/LICENSE 随附。
- 对应文本：`licenses/python-packages/typing_extensions-4.16.0/LICENSE`。

### vgamepad 0.2.0
- 主归属 ID：`vgamepad-0.2.0`；安装位置：global D:\Python312 site-packages；`vgamepad-0.2.0.dist-info`。
- 归属条目数（含嵌入/共享）：8。角色：虚拟手柄；部分 Python 模块从全局已装 wheel 嵌入 PYZ；vendor/vgamepad-0.2.0 源码副本及 ViGEm DLL/MSI 另随包。
- METADATA SHA-256：`5f0d5e3fedfb55898a3cc3f30c612b1b55a8e909741a6c0d87c7019a1515ef86`。
- 旧式 `License`：MIT。
- 索引摘要：MIT（vgamepad 自身；METADATA 与根 LICENSE）；其捆绑的 ViGEm 组件另有许可。
- 主页/源码：https://github.com/yannbouteiller/vgamepad；https://github.com/yannbouteiller/vgamepad。
- 证据说明：vgamepad wheel/官方 v0.2.0 的 MIT 全文；vendor 副本中的 ViGEmClient.dll 与 ViGEmBus MSI 不受该 MIT 文本自动覆盖，另列于其他组件。
- 对应文本：`licenses/python-packages/vgamepad-0.2.0/LICENSE`。

## 3. 其他随样本软件、运行时与第三方文件（历史样本口径）

### CPython runtime and bundled native dependencies（`python-runtime`）
- 版本：3.12.10 (D:\Python312 install used by isolated build)。
- 角色：python312.dll/python3.dll, generated base_library.zip, standard-library modules, extension .pyd files, OpenSSL DLLs。
- 枚举：266 non-dist source entries (embedded stdlib modules plus runtime files); base_library.zip is generated by PyInstaller from stdlib。
- 许可/来源摘要：PSF-2.0 plus historical PSF licenses in installed LICENSE.txt; OpenSSL 3.0.16, zlib 1.3.1, Expat 2.7.1 supplemental upstream texts。
- 对应文本：`licenses/python/LICENSE.txt`, `licenses/python/OpenSSL-3.0.16-LICENSE.txt`, `licenses/python/zlib-1.3.1-LICENSE.txt`, `licenses/python/expat-2.7.1-COPYING.txt`。
- 说明：Installed LICENSE.txt is the original runtime file and mentions bzip2 1.0.8 and libffi inline. OpenSSL version queried via ssl.OPENSSL_VERSION; zlib via zlib.ZLIB_RUNTIME_VERSION; expat via pyexpat.EXPAT_VERSION. Supplemental texts are official upstream and not present in D:\Python312 as separate files.

### Microsoft Visual C++ runtime DLL copies（`microsoft-vc-runtime`）
- 版本：not a single version; PE file versions vary by originating wheel/runtime。
- 角色：MSVC runtime redistributable DLLs bundled by Python, NumPy, Shapely and PySide6/shiboken6 wheels, plus copies from C:\Windows\System32。
- 随包文件（16）：
  - `msvcp140-0fa7eb792d3fbcf2233e4ea47e9144b9.dll`
  - `msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll`
  - `msvcp140.dll`
  - `numpy.libs/msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll`
  - `PySide6/MSVCP140.dll`
  - `PySide6/MSVCP140_1.dll`
  - `PySide6/MSVCP140_2.dll`
  - `PySide6/VCRUNTIME140.dll`
  - `PySide6/VCRUNTIME140_1.dll`
  - `Shapely.libs/msvcp140-0fa7eb792d3fbcf2233e4ea47e9144b9.dll`
  - `shiboken6/MSVCP140.dll`
  - `shiboken6/MSVCP140_1.dll`
  - `shiboken6/VCRUNTIME140.dll`
  - `shiboken6/VCRUNTIME140_1.dll`
  - `vcruntime140.dll`
  - `vcruntime140_1.dll`
- 许可/来源摘要：Proprietary Microsoft redistributable terms; no Microsoft license text is included in this repository。
- 说明：Engineering inventory only. Redistribution rights and required notices must be verified from Microsoft Visual Studio redistributable terms applicable to each copy; not covered by MIT/BSD/LGPL texts of surrounding packages.

### qwebchannel.js (Qt WebChannel JavaScript client)（`qwebchannel-js`）
- 版本：source header: Copyright (C) 2016 The Qt Company Ltd. / Klaralvdalens Datakonsult AB; no version number in file。
- 角色：WebChannel JS transport embedded in local HTML front end。
- 随包文件（1）：
  - `web/qwebchannel.js`
- 仓库文件 SHA-256：`bb21d1663083c3fefed95b895282d095aaa1f57f7697c0170ea79ffd205421b2`。
- 许可/来源摘要：SPDX header: LicenseRef-Qt-Commercial OR LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only。
- 对应文本：`licenses/qt/LGPL-3.0-only.txt`, `licenses/qt/GPL-3.0-only.txt`, `licenses/qt/GPL-2.0-only.txt`, `licenses/qt/LicenseRef-Qt-Commercial.txt`。
- 说明：Source header retained. It is Qt third-party code outside the PySide wheel and is not listed by pip metadata.

### ViGEmClient native DLLs (x64 and x86) bundled inside vendor/vgamepad-0.2.0（`vigem-client-dlls`）
- 版本：PE FileVersion/ProductVersion 1.0.0.1; Copyright (C) 2017-2020 Nefarius Software Solutions e.U.。
- 角色：user-mode virtual gamepad client library shipped as source-vendor payload。
- 随包文件（2）：
  - `vendor/vgamepad-0.2.0/vgamepad/win/vigem/client/x64/ViGEmClient.dll`
  - `vendor/vgamepad-0.2.0/vgamepad/win/vigem/client/x86/ViGEmClient.dll`
- 许可/来源摘要：MIT per official ViGEmClient project LICENSE retrieved from master at investigation time。
- 对应文本：`licenses/vendor/ViGEmClient-master-LICENSE.txt`。
- 说明：vgamepad own MIT license is separate. Exact upstream commit/tag for these older binary DLLs not established; master license copyright line is 2018 Benjamin Hoglinger-Stelzer while DLL metadata copyright differs in years/entity wording.

### ViGEmBus driver installers x64/x86 (MSI) bundled inside vendor/vgamepad-0.2.0（`vigem-bus-installers`）
- 版本：v1.17.333 (vgamepad README; official upstream tag v1.17.333.0)。
- 角色：driver installer binaries shipped verbatim inside one-folder payload; not evidence they were executed during investigation。
- 随包文件（2）：
  - `vendor/vgamepad-0.2.0/vgamepad/win/vigem/install/x64/ViGEmBusSetup_x64.msi`
  - `vendor/vgamepad-0.2.0/vgamepad/win/vigem/install/x86/ViGEmBusSetup_x86.msi`
- 许可/来源摘要：BSD-3-Clause per official ViGEmBus tag v1.17.333.0 LICENSE。
- 对应文本：`licenses/vendor/ViGEmBus-v1.17.333.0-LICENSE.txt`。
- 说明：Installer may present its own EULA and include additional components; EULA and every bundled driver component were not audited. Exact MSI version was not independently extracted from binary.

### opengl32sw.dll (Qt software OpenGL fallback)（`opengl32sw`）
- 版本：not identified in wheel metadata/SBOM inspected。
- 角色：software OpenGL implementation shipped by PySide6_Essentials under _internal/PySide6。
- 随包文件（1）：
  - `PySide6/opengl32sw.dll`
- 许可/来源摘要：Not separately established by this investigation。
- 说明：Community knowledge associates this DLL with Mesa 3D llvmpipe, but the inspected wheel SBOM package list did not identify it and no separate upstream license was fetched. Treat as unresolved third-party binary rather than asserting it is covered by Qt LGPL text.

### OK-SP reference code and HUD template/weight data copied under vendor/oksp_ref（`oksp-ref`）
- 版本：unknown; local snapshot with README/CHANGELOG but no release/version or license file。
- 角色：third-party reference implementation fragments, tests, JSON and NPZ template weights included in one-folder payload because whole vendor/ is collected。
- 随包文件（11）：
  - `vendor/oksp_ref/CHANGELOG.md`
  - `vendor/oksp_ref/combat.py`
  - `vendor/oksp_ref/combat_hud.npz`
  - `vendor/oksp_ref/combat_model.json`
  - `vendor/oksp_ref/README.md`
  - `vendor/oksp_ref/red_model.json`
  - `vendor/oksp_ref/simple_combat.py`
  - `vendor/oksp_ref/simple_hud.npz`
  - `vendor/oksp_ref/test_defense.py`
  - `vendor/oksp_ref/tutorial_hud.npz`
  - `vendor/oksp_ref/使用说明.md`
- 许可/来源摘要：No license grant found in local files; upstream main README at commit inspected also contains no license statement; common raw LICENSE paths returned 404 at investigation time。
- 说明：Author: Els00Qan, upstream https://github.com/Els00Qan/ok-sp . No permission evidence. Not safe to label open source or freely redistributable; obtain written clarification/permission or remove these payload files before public release. This is a high-priority legal/distribution risk.

## 4. 缺口与人工法务复核

### qt-license-policy-conflict（high）
- 事实/风险：In the reviewed reference sample, the official Qt 6.12 licensing page lists modules GPLv3-only or commercial, while PySide6 wheel METADATA/SBOM declare LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only for the wheel/modules. The sample one-folder payload includes 21 DLLs matching such modules even though CSP is closed/unlicensed. A later item-1 clean validation build (baseline spec c3057e8, before item-2 trimming) STILL contained all 21 candidate DLLs. The final item-2 spec candidate was not settled at this review.
- 实际随包命中示例（21）：`PySide6/Qt6Graphs.dll`, `PySide6/Qt6Graphs2DImpl.dll`, `PySide6/Qt6Quick3D.dll`, `PySide6/Qt6Quick3DAssetImport.dll`, `PySide6/Qt6Quick3DAssetUtils.dll`, `PySide6/Qt6Quick3DEffects.dll`, `PySide6/Qt6Quick3DHelpers.dll`, `PySide6/Qt6Quick3DHelpersImpl.dll`, `PySide6/Qt6Quick3DParticleEffects.dll`, `PySide6/Qt6Quick3DParticles.dll`, `PySide6/Qt6Quick3DPhysics.dll`, `PySide6/Qt6Quick3DPhysicsHelpers.dll`, `PySide6/Qt6Quick3DRuntimeRender.dll`, `PySide6/Qt6Quick3DSpatialAudio.dll`, `PySide6/Qt6Quick3DUtils.dll`, `PySide6/Qt6Quick3DXr.dll`, `PySide6/Qt6QuickTimeline.dll`, `PySide6/Qt6QuickTimelineBlendTrees.dll`, `PySide6/Qt6VirtualKeyboard.dll`, `PySide6/Qt6VirtualKeyboardQml.dll`, `PySide6/Qt6VirtualKeyboardSettings.dll`。
- 已查证据/入口：https://doc.qt.io/qt-6.12/licensing.html (Qt 6.12; section listing modules available only under GPLv3)；https://www.qt.io/licensing/open-source-lgpl-obligations；PySide6 wheel METADATA and SPDX SBOMs；later read-only check: deps/isolated-build/src/dist/ConvenientSilverPalace/_internal/PySide6 (2026-12-26); see continuation_review.clean_validation_build_check；Later read-only evidence: F:/bsp/_research/release-five/deps/REPORT.md (item 1) and continuation-observations.json in the licenses evidence dir。
- 建议处理（工程/法务复核方向，不是法律意见）：Resolve licensing interpretation with qualified counsel/Qt commercial representative. Engineering minimization for item 2: exclude unused Qt Addons/Quick3D/VirtualKeyboard/Graphs/Timeline etc. from the final spec and verify the actual final _internal file list; do not assume trimming happened until that list is audited. If any GPL-only code remains distributed, closed-source terms may be incompatible. Do not rely on the commercial-license notice file as proof of a contract.

### qt-webengine-thirdparty-coverage（high）
- 事实/风险：Chromium/V8/ICU and many other components inside QtWebEngine are not exhaustively verified. Official Qt WebEngine online docs snapshot lists 126 linked third-party entries with license texts; docs title is 6.140.1 while installed Qt6WebEngineCore.dll PE FileVersion reports 6.140.0.0 and wheel is 6.12.1.140. Patch-level correspondence is not proven. The PySide6_WebEngine 6.12.1.140 version is unchanged in the clean env, but whether the final package keeps the same WebEngine files must be rechecked from the final manifest.
- 已查证据/入口：licenses/qt/qtwebengine-3rdparty-index.html；licenses/qt/qtwebengine-3rdparty/；later clean-env metadata: PySide6_WebEngine 6.12.1.140 present in deps/venv-clean。
- 建议处理（工程/法务复核方向，不是法律意见）：Counsel/Qt maintainers confirm version mapping and whether generated Chromium notices must be supplied in a particular form. Also collect notices for non-WebEngine Qt third-party code and plugins.

### rapidocr-model-weights（high）
- 事实/风险：rapidocr wheel bundles three ONNX OCR models but only project code license is clear. Upstream v1.4.4 README says model copyright held by Baidu and does not state a standalone model-weight license.
- 已查证据/入口：licenses/python-packages/rapidocr_onnxruntime-1.4.4/LICENSE；https://github.com/RapidAI/RapidOCR/blob/v1.4.4/README.md License section；installed rapidocr_onnxruntime/models/*.onnx。
- 建议处理（工程/法务复核方向，不是法律意见）：Obtain authoritative model license/redistribution permission from RapidOCR/PaddleOCR rightsholders or replace/remove model weights; do not represent Apache-2.0 code license as automatically covering weights.

### oksp-ref-unclear-license（high）
- 事实/风险：vendor/oksp_ref third-party code/weights have no license text in repository or upstream README/License probes.
- 已查证据/入口：vendor/oksp_ref/ (11 files)；https://github.com/Els00Qan/ok-sp。
- 建议处理（工程/法务复核方向，不是法律意见）：Obtain explicit written redistribution permission/license clarification from OK-SP author or remove vendor/oksp_ref from public binary/source release; do not assume permission from public GitHub exposure.

### microsoft-runtime-redistribution（medium-high）
- 事实/风险：In the reviewed reference sample, 16 MSVC runtime DLL copies are shipped from several wheels/runtime, without Microsoft license text or redistribution proof. Counts/files in a final package built from the clean env or a trimmed spec were not re-inventoried here.
- 已查证据/入口：manifest.other_bundled_software[microsoft-vc-runtime].evidence_files。
- 建议处理（工程/法务复核方向，不是法律意见）：For the final package, recount actual bundled runtime copies and verify Microsoft redistributable rights/list for each bundled runtime; include required Microsoft notices if applicable; or avoid redundant copies through clean packaging.

### opencv-multi-version-residue（medium）
- 事实/风险：HISTORICAL FINDING FOR THE REVIEWED SAMPLE ONLY: global cv2 was an overlay of three installed OpenCV distributions. Active cv2.pyd/version.py matched opencv-python-headless 4.10.0.84, yet a stale ffmpeg4110 DLL from opencv-contrib-python 4.11.0.86 was also copied. Follow-up (item 1): the clean venv resolved opencv-python 4.14.0.94 (not headless), and its clean validation build reports cv2 version 4.14.0.94, contrib=False, headless=False with only cv2.pyd and opencv_videoio_ffmpeg4140_64.dll in cv2/. Do not claim the final package still carries 4.10/4.11, and do not claim the old notices cover 4.14.
- 已查证据/入口：cv2/version.py: opencv_version = 4.10.0.84; contrib=False; headless=True；installed RECORD hash comparisons；manifest pip_components opencv_*；later clean-env metadata: opencv-python 4.14.0.94; no opencv-python-headless or opencv-contrib-python distribution in deps/venv-clean runtime freeze；later read-only clean validation build: _internal/cv2/version.py = 4.14.0.94, contrib=False, headless=False; only opencv_videoio_ffmpeg4140_64.dll。
- 建议处理（工程/法务复核方向，不是法律意见）：Treat the sample overlay as a reason to inventory the final output. Confirm only one intentional OpenCV version enters the final build, re-collect the corresponding 4.14.0.94 wrapper/embedded notices and hashes from that environment, and re-run validation on the actual final _internal. Earlier requirements text described a headless binary while resolving another project; item 1 kept requirements opencv-python>=4.10,<5 and the clean env resolved opencv-python 4.14.0.94.

### vigem-binary-license-details（medium）
- 事实/风险：vgamepad MIT text does not itself license bundled ViGEmClient DLLs or ViGEmBus MSI installers. Upstream project licenses fetched, but exact ViGEmClient binary tag and installer EULA/embedded components not audited.
- 已查证据/入口：vendor/vgamepad-0.2.0/README.md；licenses/vendor/*。
- 建议处理（工程/法务复核方向，不是法律意见）：Decide whether installers/DLLs are really needed in release; if yes, archive corresponding upstream notices/EULA and verify versions.

### python-runtime-native-dependencies（medium）
- 事实/风险：Installed Python LICENSE.txt covers PSF/history and inline bzip2/libffi but not a complete mapping of every statically linked native dependency of python312.dll and every .pyd. OpenSSL/zlib/Expat were supplemented after runtime version queries; _lzma XZ Utils and other compiled-in code not fully enumerated.
- 已查证据/入口：licenses/python/。
- 建议处理（工程/法务复核方向，不是法律意见）：Have release engineering generate a complete CPython Windows binary notices set for Python 3.12.10 or verify official python.org distribution notices before claiming completeness.

### qt-non-webengine-thirdparty（medium）
- 事实/风险：Non-WebEngine Qt modules carry third-party code (e.g. zlib/PCRE2/HarfBuzz/FreeType etc.) and opengl32sw.dll is an unidentified separate binary. This compilation does not contain a module-by-module, binary-level verified notice set for all such code.
- 已查证据/入口：https://doc.qt.io/qt-6.12/licenses-used-in-qt.html (official index; not archived here)；manifest.other_bundled_software[opengl32sw]。
- 建议处理（工程/法务复核方向，不是法律意见）：If relying on LGPL/GPL rather than commercial license, obtain/generate official Qt third-party notices for the exact shipped Qt binaries/modules and include them; legal review.

### sample-predates-integration（high）
- 事实/风险：SCOPE / VERSION RISK: this manifest and notice describe the prior-round integration-final/isolated-build sample only, not a final package. Item 1 confirmed the clean build env deps/venv-clean installs different runtime versions, including opencv-python 4.14.0.94, pillow 13.0.0, onnxruntime 1.32.0, PyYAML 6.0.5, comtypes 1.5.1, while numpy 2.5.5 and the four PySide6/shiboken6 distributions keep the same versions. The item-1 clean validation build still had 21 Qt risk-candidate DLLs. Item 2 is still optimizing the spec; its final candidate and final file set are not settled.
- 已查证据/入口：manifest.reviewed_snapshot；manifest.continuation_review；deps/venv-clean metadata read-only observation; see continuation-observations.json in the licenses evidence dir；Later read-only evidence: F:/bsp/_research/release-five/deps/REPORT.md (item 1) and continuation-observations.json in the licenses evidence dir。
- 建议处理（工程/法务复核方向，不是法律意见）：Lead must finalize the item-2 spec, rebuild from the clean env, inventory the actual final _internal/archive, re-collect licenses for the versions actually shipped, regenerate manifest/SOURCES/notices for that final set, and re-run the validator on the real output. Until then present this material as reference-sample evidence and unresolved risks, not as final-package compliance.

### non-code-game-assets-and-ai-output（high）
- 事实/风险：Game icons/map/templates derive from the game or public third-party channels with rights held by others; no official authorization obtained. App icons are AI-generated with third-party model/LoRA; output copyright and model/license terms not audited.
- 已查证据/入口：docs/CREDITS.md；data/gacha_icons.json。
- 建议处理（工程/法务复核方向，不是法律意见）：Do not describe these as licensed open-source assets or as officially authorized. Rights holder permission/licensing review and removal process needed separately; see docs/CREDITS.md.

## 5. 全部许可文本文件及 SHA-256

共 185 个文件。`installed` 类为安装包原文逐字节复制（相对安装 `site-packages` 路径列出）；`official upstream` 为联网只读从表格所示官方 URL 获取；Qt WebEngine 页面是 Qt 官方在线文档原始 HTML 保存（未改正文）；HTML 页面含站点模板，属原始文档快照而非本项目摘要。

| 相对路径 | 字节 | SHA-256 | 来源 / URL |
|---|---:|---|---|
| `licenses/python-packages/charset_normalizer-3.5.2/LICENSE` | 1092 | `18577485d3704f1a479ded8e573c0976cfed315fd2fd17983fa988da4c2f70d1` | installed distribution file copied byte-for-byte (`charset_normalizer-3.5.2.dist-info/licenses/LICENSE`) |
| `licenses/python-packages/comtypes-1.5.0/LICENSE.txt` | 1273 | `3b1767f010980b46926b23bf0afce5d72f3359ee5e2b27baca71b9b4209ab383` | installed distribution file copied byte-for-byte (`comtypes-1.5.0.dist-info/licenses/LICENSE.txt`) |
| `licenses/python-packages/numpy-2.5.5/LICENSE.txt` | 45831 | `a804dff0ead9fadc5293456410bcbfc32bf024be9c4513459663fb7b442d2341` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/LICENSE.txt`) |
| `licenses/python-packages/numpy-2.5.5/numpy/_core/include/numpy/libdivide/LICENSE.txt` | 1039 | `d544761558b510866c21f7e8a2d5716fca76e0b98117e3b6b86314db7244d150` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/_core/include/numpy/libdivide/LICENSE.txt`) |
| `licenses/python-packages/numpy-2.5.5/numpy/_core/src/common/pythoncapi-compat/COPYING` | 704 | `aea41976c720f91bd19725c16916a1ace40eb1ea42620d340e587a5de4bbcea0` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/_core/src/common/pythoncapi-compat/COPYING`) |
| `licenses/python-packages/numpy-2.5.5/numpy/_core/src/highway/LICENSE` | 21155 | `d208152e2777ffd0126eacc1bd21c0320d69e4e6b622d21a2a12a47e8ef73763` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/_core/src/highway/LICENSE`) |
| `licenses/python-packages/numpy-2.5.5/numpy/_core/src/multiarray/dragon4_LICENSE.txt` | 1441 | `b0fd592d4ead563148e3977e7b589169d46a5ef2ff133c755a81af880a3fc919` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/_core/src/multiarray/dragon4_LICENSE.txt`) |
| `licenses/python-packages/numpy-2.5.5/numpy/_core/src/npysort/x86-simd-sort/LICENSE.md` | 1542 | `a732977853530066790c42817087f4829b518dd98d340c916acbfd227e39d3cb` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/_core/src/npysort/x86-simd-sort/LICENSE.md`) |
| `licenses/python-packages/numpy-2.5.5/numpy/_core/src/umath/svml/LICENSE` | 1573 | `585483905b13d4b42f800c55ba99e89d6e2e33ccd5f503e201c07531d148ff41` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/_core/src/umath/svml/LICENSE`) |
| `licenses/python-packages/numpy-2.5.5/numpy/fft/pocketfft/LICENSE.md` | 1523 | `8db000e158c162e7249787852d8c69764706502ccee725c06641b31c1e95c8af` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/fft/pocketfft/LICENSE.md`) |
| `licenses/python-packages/numpy-2.5.5/numpy/linalg/lapack_lite/LICENSE.txt` | 2314 | `19060ef465e1797d682ee0fc3081bd25ab1395e995e43d25c9d13c95d9a3cd6b` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/linalg/lapack_lite/LICENSE.txt`) |
| `licenses/python-packages/numpy-2.5.5/numpy/ma/LICENSE` | 1616 | `d78dbb208b80d92b4d333e41a4baae50d12444f46e53199fa7726a91de6e2da7` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/ma/LICENSE`) |
| `licenses/python-packages/numpy-2.5.5/numpy/random/LICENSE.md` | 3582 | `b4bc2f4fa1c95778f1ed3dd8f14706bece399475b978f9f34b5d3cd72521b48a` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/random/LICENSE.md`) |
| `licenses/python-packages/numpy-2.5.5/numpy/random/src/distributions/LICENSE.md` | 2805 | `cf5619f25b112d5ce7c896efffc8e610bcb345dfadcc19f2c1460aa48fff2c9e` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/random/src/distributions/LICENSE.md`) |
| `licenses/python-packages/numpy-2.5.5/numpy/random/src/mt19937/LICENSE.md` | 2986 | `92c10699884321f1c2947fe2a70ab23b0fbf1507f756d89dd08f38c61fc3d4fa` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/random/src/mt19937/LICENSE.md`) |
| `licenses/python-packages/numpy-2.5.5/numpy/random/src/pcg64/LICENSE.md` | 1176 | `41190663b77bee5302386495a07b7eabfbfa571aa0ae2f11da6764162062fc4f` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/random/src/pcg64/LICENSE.md`) |
| `licenses/python-packages/numpy-2.5.5/numpy/random/src/philox/LICENSE.md` | 1540 | `322ac46d870c8aeead6c53adcccc839296fb3c8e456eae155081297daf7f8013` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/random/src/philox/LICENSE.md`) |
| `licenses/python-packages/numpy-2.5.5/numpy/random/src/sfc64/LICENSE.md` | 1253 | `28cad82ce1379dc529df30da78ec012d7d0d1d576b03ddcb93388aee53659f59` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/random/src/sfc64/LICENSE.md`) |
| `licenses/python-packages/numpy-2.5.5/numpy/random/src/splitmix64/LICENSE.md` | 340 | `454ec7350e478e037061850b67395753b425b1cb0a34bbc26290b020bf89d763` | installed distribution file copied byte-for-byte (`numpy-2.5.5.dist-info/licenses/numpy/random/src/splitmix64/LICENSE.md`) |
| `licenses/python-packages/onnxruntime-1.31.0/LICENSE` | 1073 | `2f07c72751aed99790b8a4869cf2311df85a860b22ded05fa22803587a48922c` | official upstream v1.31.0 (installed wheel omitted license text) <https://raw.githubusercontent.com/microsoft/onnxruntime/v1.31.0/LICENSE> |
| `licenses/python-packages/onnxruntime-1.31.0/ThirdPartyNotices.txt` | 338088 | `143764b952fdb1a7c69ce653bfba74a7744d6a8a573bfb73e235fba356c83de3` | official upstream v1.31.0 (installed wheel omitted license text) <https://raw.githubusercontent.com/microsoft/onnxruntime/v1.31.0/ThirdPartyNotices.txt> |
| `licenses/python-packages/opencv_contrib_python-4.11.0.86/LICENSE-3RD-PARTY.txt` | 155450 | `0b33c5be17819d10ecad11360c6f2bd5a7df7c0f80a3314a81e28070d93818e2` | installed distribution file copied byte-for-byte (`opencv_contrib_python-4.11.0.86.dist-info/LICENSE-3RD-PARTY.txt`) |
| `licenses/python-packages/opencv_contrib_python-4.11.0.86/LICENSE.txt` | 1090 | `edef0fac1eb08d29d34563f724742e078da2513e196133a12c6ad9ff01e26107` | installed distribution file copied byte-for-byte (`opencv_contrib_python-4.11.0.86.dist-info/LICENSE.txt`) |
| `licenses/python-packages/opencv_python_headless-4.10.0.84/LICENSE-3RD-PARTY.txt` | 155450 | `0b33c5be17819d10ecad11360c6f2bd5a7df7c0f80a3314a81e28070d93818e2` | installed distribution file copied byte-for-byte (`opencv_python_headless-4.10.0.84.dist-info/LICENSE-3RD-PARTY.txt`) |
| `licenses/python-packages/opencv_python_headless-4.10.0.84/LICENSE.txt` | 1090 | `edef0fac1eb08d29d34563f724742e078da2513e196133a12c6ad9ff01e26107` | installed distribution file copied byte-for-byte (`opencv_python_headless-4.10.0.84.dist-info/LICENSE.txt`) |
| `licenses/python-packages/pillow-12.3.0/LICENSE` | 78016 | `4f7866a74802c6326f81faff59a56546b6aec2b10b91973e0e9308de95e79857` | installed distribution file copied byte-for-byte (`pillow-12.3.0.dist-info/licenses/LICENSE`) |
| `licenses/python-packages/psutil-7.2.2/LICENSE` | 1577 | `c7adc4d5d1337a548b967421f1fbe258b93033a0417708fd6f4e38f8ecbceb80` | installed distribution file copied byte-for-byte (`psutil-7.2.2.dist-info/LICENSE`) |
| `licenses/python-packages/pyclipper-1.4.0/LICENSE` | 1131 | `73c25539e7fb486b834c33747d579e0bc56c0f984294c88f3cb2329420ba300f` | installed distribution file copied byte-for-byte (`pyclipper-1.4.0.dist-info/licenses/LICENSE`) |
| `licenses/python-packages/pyinstaller-6.22.3/COPYING.txt` | 32604 | `0598064c7d2718e38d7914a7d08343b2fa008e3bea9ebba2aa7a6ffa5900dd64` | installed distribution file copied byte-for-byte (`pyinstaller-6.22.3.dist-info/licenses/COPYING.txt`) |
| `licenses/python-packages/pyinstaller_hooks_contrib-2026.11/LICENSE` | 27666 | `91d0baaff00773038e72c0a1fc9d5d2d38706b7a2b9c04f34296608f931b9cd0` | installed distribution file copied byte-for-byte (`pyinstaller_hooks_contrib-2026.11.dist-info/licenses/LICENSE`) |
| `licenses/python-packages/pywin32-312/adodbapi/license.txt` | 26925 | `5ea2f23c7f00c3006bacf267183e816d8d4b6dc95ea57a4ddb0ff81de6d8719e` | installed distribution file copied byte-for-byte (`pywin32-312.dist-info/licenses/adodbapi/license.txt`) |
| `licenses/python-packages/pywin32-312/com/License.txt` | 1570 | `fad39c18fc3825fa278db1c86fd52cf88d7c525b3c2fbf7817fa383cbae4d423` | installed distribution file copied byte-for-byte (`pywin32-312.dist-info/licenses/com/License.txt`) |
| `licenses/python-packages/pywin32-312/com/win32comext/mapi/src/MAPIStubLibrary/LICENSE` | 1087 | `1c4cf44d2fb8bf2d10214d6da80cc9e05502824cc4460f35be4c7bcb4cde53da` | installed distribution file copied byte-for-byte (`pywin32-312.dist-info/licenses/com/win32comext/mapi/src/MAPIStubLibrary/LICENSE`) |
| `licenses/python-packages/pywin32-312/isapi/README.txt` | 330 | `41383bcc95edb8138d37077ae54bfdcbd2a3b77bf745a8529a9c161146e22303` | installed distribution file copied byte-for-byte (`pywin32-312.dist-info/licenses/isapi/README.txt`) |
| `licenses/python-packages/pywin32-312/pythonwin/License.txt` | 1541 | `a74d826efb242db087b850348e20abbfd591b51e2081f2048735290913872924` | installed distribution file copied byte-for-byte (`pywin32-312.dist-info/licenses/pythonwin/License.txt`) |
| `licenses/python-packages/pywin32-312/pythonwin/Scintilla/License.txt` | 873 | `57ec79bbeab4fd1cf7460a7ad450d2ab01471810459aeae9e75e4c66b472095f` | installed distribution file copied byte-for-byte (`pywin32-312.dist-info/licenses/pythonwin/Scintilla/License.txt`) |
| `licenses/python-packages/pywin32-312/pythonwin/pywin/idle/LICENSE.txt` | 12540 | `a0fa1e7b8a4230055685e796548ac084a6c0eea395294574093bba72efd9191b` | installed distribution file copied byte-for-byte (`pywin32-312.dist-info/licenses/pythonwin/pywin/idle/LICENSE.txt`) |
| `licenses/python-packages/pywin32-312/win32/License.txt` | 1541 | `a74d826efb242db087b850348e20abbfd591b51e2081f2048735290913872924` | installed distribution file copied byte-for-byte (`pywin32-312.dist-info/licenses/win32/License.txt`) |
| `licenses/python-packages/pywinauto-0.6.9/LICENSE` | 1504 | `18a999a95b7b23d86c410b4534e44d69f6d8ce13c3a53719b06ab895d8a2e73a` | installed distribution file copied byte-for-byte (`pywinauto-0.6.9.dist-info/LICENSE`) |
| `licenses/python-packages/pyyaml-6.0.3/LICENSE` | 1101 | `8d3928f9dc4490fd635707cb88eb26bd764102a7282954307d3e5167a577e8a4` | installed distribution file copied byte-for-byte (`pyyaml-6.0.3.dist-info/licenses/LICENSE`) |
| `licenses/python-packages/rapidocr_onnxruntime-1.4.4/LICENSE` | 11422 | `3e0af25fdd06aa9586ae97adb00ea927ebe5a3805ac77d2d3a81ce5f55693333` | official upstream tag v1.4.4 (installed wheel omitted license text) <https://raw.githubusercontent.com/RapidAI/RapidOCR/v1.4.4/LICENSE> |
| `licenses/python-packages/shapely-2.2.0/LICENSE.txt` | 1612 | `e8cd7d34604d2758ff589f0f34d6ed79c3f7fb14aaf5e12fb09221421391a3bf` | installed distribution file copied byte-for-byte (`shapely-2.2.0.dist-info/licenses/LICENSE.txt`) |
| `licenses/python-packages/shapely-2.2.0/LICENSE_GEOS` | 27296 | `7233baa9a7d4a17257b357706b7dbdc4b675e5ca45425b3418673b16990cf239` | installed distribution file copied byte-for-byte (`shapely-2.2.0.dist-info/licenses/LICENSE_GEOS`) |
| `licenses/python-packages/shapely-2.2.0/LICENSE_win32` | 1180 | `fdbb2abb8c598c8888755b52340bddcee38668a2def23e51e7d9e3f187bb8d51` | installed distribution file copied byte-for-byte (`shapely-2.2.0.dist-info/licenses/LICENSE_win32`) |
| `licenses/python-packages/six-1.17.0/LICENSE` | 1066 | `4375ba20e2b9c6c4e7cad2940a628fd90e95cc3d50ee92aae755715d8ba1fbd0` | installed distribution file copied byte-for-byte (`six-1.17.0.dist-info/LICENSE`) |
| `licenses/python-packages/threadpoolctl-3.7.0/LICENSE` | 1507 | `81ac619075248b06e53660b652d10e485f4675f5d0ae0f97ea22370da1f7e23b` | installed distribution file copied byte-for-byte (`threadpoolctl-3.7.0.dist-info/licenses/LICENSE`) |
| `licenses/python-packages/typing_extensions-4.16.0/LICENSE` | 13936 | `3b2f81fe21d181c499c59a256c8e1968455d6689d269aa85373bfb6af41da3bf` | installed distribution file copied byte-for-byte (`typing_extensions-4.16.0.dist-info/licenses/LICENSE`) |
| `licenses/python-packages/vgamepad-0.2.0/LICENSE` | 1093 | `4210df3ca4cd1b85e84b1210dcb8c46e93dce722e5f9f448d428b246478b8aef` | installed distribution file copied byte-for-byte (`vgamepad-0.2.0.dist-info/licenses/LICENSE`) |
| `licenses/python/LICENSE.txt` | 36874 | `e502c6b880ff58d614901495a9009c136539cd0b1e2a2abb8fc00b934c203419` | installed Python 3.12.10 runtime file D:\Python312\LICENSE.txt copied byte-for-byte <https://github.com/python/cpython/blob/v3.12.10/LICENSE> |
| `licenses/python/OpenSSL-3.0.16-LICENSE.txt` | 10175 | `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a` | official OpenSSL tag openssl-3.0.16; supplemental because installed Windows Python LICENSE.txt does not include the full OpenSSL text <https://raw.githubusercontent.com/openssl/openssl/openssl-3.0.16/LICENSE.txt> |
| `licenses/python/expat-2.7.1-COPYING.txt` | 1144 | `31b15de82aa19a845156169a17a5488bf597e561b2c318d159ed583139b25e87` | official libexpat tag R_2_7_1; supplemental for pyexpat (runtime reports expat_2.7.1) <https://raw.githubusercontent.com/libexpat/libexpat/R_2_7_1/expat/COPYING> |
| `licenses/python/zlib-1.3.1-LICENSE.txt` | 1002 | `845efc77857d485d91fb3e0b884aaa929368c717ae8186b66fe1ed2495753243` | official zlib tag v1.3.1; supplemental for statically included zlib (runtime reports 1.3.1) <https://raw.githubusercontent.com/madler/zlib/v1.3.1/LICENSE> |
| `licenses/qt/GPL-2.0-only.txt` | 18092 | `8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643` | official PySide v6.12.1 source tag LICENSES/ (not included in wheel) <https://code.qt.io/cgit/pyside/pyside-setup.git/plain/LICENSES/GPL-2.0-only.txt?h=v6.12.1> |
| `licenses/qt/GPL-3.0-only.txt` | 35147 | `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903` | official PySide v6.12.1 source tag LICENSES/ (not included in wheel) <https://code.qt.io/cgit/pyside/pyside-setup.git/plain/LICENSES/GPL-3.0-only.txt?h=v6.12.1> |
| `licenses/qt/LGPL-3.0-only.txt` | 7651 | `da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768` | official PySide v6.12.1 source tag LICENSES/ (not included in wheel) <https://code.qt.io/cgit/pyside/pyside-setup.git/plain/LICENSES/LGPL-3.0-only.txt?h=v6.12.1> |
| `licenses/qt/LicenseRef-Qt-Commercial.txt` | 470 | `4f54763ac0fe2abd8f7f8d8fe370a94a08ebf84786aa0b91045bd6628deb08a3` | installed PySide6 wheel dist-info/licenses notice copied byte-for-byte; commercial reference only, not an open-source grant |
| `licenses/qt/qtwebengine-3rdparty-index.html` | 46537 | `8f2f8cd6cb88bec41577fba15fcb9203d8c3477a2c30d0aee82e11026dc65801` | official Qt online documentation snapshot: index page for Qt WebEngine third-party licenses <https://doc.qt.io/qtwebengine/qtwebengine-licensing.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-abseil.html` | 27934 | `02eebeb58e56a960639078706041795e468564f39ee652f6159340b666705cef` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-abseil.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-acorn-a-tiny-fast-javascript-parser-written-in-javascript.html` | 18158 | `babee5167a8d05f12af7c28808af2a9b9652e0c31a8c03bfb85efc5edd701bf9` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-acorn-a-tiny-fast-javascript-parser-written-in-javascript.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-alliance-for-open-media-video-codec.html` | 24192 | `8e6e51f1296c8a238b5e4ee547a3e351f463111bd530f5a7ed6b6ddb3cd8116f` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-alliance-for-open-media-video-codec.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-almost-native-graphics-layer-engine.html` | 18551 | `c6ca26f790054bbe686ae0d862bb1c053a214ced79833c55635c32260cb43b6e` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-almost-native-graphics-layer-engine.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-android-explicit-synchronization.html` | 28077 | `da7e7345895c810aeb046db0863c2ef74e399dde951049be633409bd1c4beb73` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-android-explicit-synchronization.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-anti-grain-geometry.html` | 17242 | `7cc2edf65e513b3f8b268e5b34b5ea5987cc79b310b2e2d2a6361fc088702aa3` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-anti-grain-geometry.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-boringssl.html` | 30269 | `74c946ea4af928fc5ed7f62f9d83b8c27d06267ae13f256df3406f57aa8b8c2f` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-boringssl.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-brotli.html` | 17822 | `a75ff87af2c187be0528b46daaa6a8c7abc37452441667cbc5e017712d430934` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-brotli.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-c-big-interger-library.html` | 20322 | `11698c1fa972f8ebc56b2cc3a88e4c907db99052b007efcbcde358eafe3a2215` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-c-big-interger-library.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-c-signal-slot-library.html` | 17069 | `ceff91bded51b35cc4daf472d1903363e36182576b1667b908ec8ca3c638a212` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-c-signal-slot-library.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-chromium-global.html` | 19228 | `05109d0b9fc88b8478a360024340ed4a770a09d13090c8134009558342206dd6` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-chromium-global.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-cityhash.html` | 17862 | `a9e91d86887337c713bf05ee99ef691825df79a490b9e05b5affcf10823703fc` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-cityhash.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-codemirror-5.html` | 17904 | `87c30482a79fb1afce6431bceead0b5b69564034dafca019868116f9fe866cbe` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-codemirror-5.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-codemirror-6.html` | 17914 | `81e6e0cbdae9ed5b7b9ecd1486ce48a0c77c74b18cba3e0966e5738a13b24558` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-codemirror-6.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-compact-encoding-detection.html` | 28057 | `e0db039b21680da5254e36b23cf35111da9650d46e5fa063cf58817593d8698a` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-compact-encoding-detection.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-compact-language-detector-v3.html` | 28600 | `6ba0ba3e4777d997d1c3ef0418bfa2e771dad225c032a21750ac1f27747a410f` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-compact-language-detector-v3.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-cpuinfo.html` | 18161 | `01c12ab8cae47e532d3b00d3a2f7997296c8812ff0325a023559de3d0ea00dd6` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-cpuinfo.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-crashpad.html` | 27938 | `710892cdf8cdd5aa978c3eaed49781e37aee82c7d23cc136f63c728be586b98e` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-crashpad.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-crc32c.html` | 18189 | `b979c428bb0ec2c319c5ccec7ff06506086e1c83879ae023c3e2a072af96becf` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-crc32c.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-csp-evaluator-core-library-a-tool-that-allows-developers-to-check-if-a-content-security-policy-csp-serves-as-mitigation-against-xss-attacks.html` | 28752 | `f7a2c75e31503db814c2860f747e30b641d483f48566b666672cb4ff0ab0e0f9` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-csp-evaluator-core-library-a-tool-that-allows-developers-to-check-if-a-content-security-policy-csp-serves-as-mitigation-against-xss-attacks.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-d3.html` | 17419 | `2931d49feb909b5d225191c73a04adbdf1739462bc3dcd58eb6b2a1cdb570e5a` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-d3.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-dav1d-is-an-av1-decoder-.html` | 18167 | `ee581317afdc5e02aea0922df4f82e5142856ec42f568f2687335b93dcd074f0` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-dav1d-is-an-av1-decoder-.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-dawn.html` | 18288 | `27d37af92f98d6f77b9eb4e52a8e452c357fe3071ebe9b1cc08dff2afbe61e05` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-dawn.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-devtools-frontend.html` | 18382 | `e9668869d108dbaa75c5d3bed2e0538fe43a2f9e02f5176fd7aca0af1e07e807` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-devtools-frontend.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-dragonbox.html` | 18102 | `6667b10f1b48ebfc78fd37ae134113a3c1e886bc083741f8a66eab9d7c78bbd9` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-dragonbox.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-emoji-segmenter.html` | 27995 | `eb0c1c1fe64adedabcd043b30bf243a055254ba1ae1273194f6c42d6d48f03f1` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-emoji-segmenter.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-expat-xml-parser.html` | 17946 | `bbc1f22f9eefdfe1218caf0881483ccdcabf6d548461979d2a3b88325083f11d` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-expat-xml-parser.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fast-float.html` | 17848 | `26a944f1cf794d2ffa72414870e811510c209aa5a50716344e47cc00ba4c8089` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fast-float.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ffmpeg.html` | 65568 | `62172e627617a3f8affad4da29785f378b5758dcfe3f19f62574d8ed5a2af095` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ffmpeg.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fft.html` | 17833 | `06d75fb4d04bf9aa92a086bd2cbcd024cf3fc9d8d9ec6e07d55eb0e98ff25f08` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fft.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fiat-crypto-synthesizing-correct-by-construction-code-for-cryptographic-primitives.html` | 17850 | `db55f89deee96a88dd3d15cfd91dc76a75e4c64d9054ad7707baf1b5d97f7744` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fiat-crypto-synthesizing-correct-by-construction-code-for-cryptographic-primitives.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-flac.html` | 18241 | `16a5b38a908fce915192d0ee4d763e0572219982c412743770b4545d2d04b03f` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-flac.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-flatbuffers.html` | 27947 | `0204e4af2992cc49751c8b17aa7382f97ccaf622524635582dd68ba01e643cc5` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-flatbuffers.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fontconfig.html` | 25643 | `03dd2365763a12f5f0d6fe60903c784a8128db2393da06c60d594c46386c8e43` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fontconfig.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fp16.html` | 17886 | `e458a1cf6fa3064a1642a17dab4570447f2a079bda5a1b6f23c108134e1486b8` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fp16.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-general-purpose-fft-fast-fourier-cosine-sine-transform-package.html` | 17356 | `1be0d4b98ceaa301f319a792ff68458fb0335dc9ee6785baf9bd9fb1e0b796bf` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-general-purpose-fft-fast-fourier-cosine-sine-transform-package.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-google-double-conversion.html` | 18375 | `28ec857dc79ee78fd2bf14f478ed326ebef01c310e63d10473bf4dfc9fd956a6` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-google-double-conversion.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-google-glog-x27-s-symbolization-library.html` | 18498 | `e252cbd0be410e1f6b5f77838605e35aa301b09aac63b1da3eb31d2b3fd4d9d7` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-google-glog-x27-s-symbolization-library.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-harfbuzz.html` | 18723 | `391aaac27dabbe055165efa173e7a215e1783f718d70911e6b3d4fd808c2457d` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-harfbuzz.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-headers-for-the-windows-10-webauthn-api-webauthn-dll.html` | 18124 | `5c6cd240c49c39388271366634ace938b1f0947f92748ea390648ae88dbe94b5` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-headers-for-the-windows-10-webauthn-api-webauthn-dll.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-highway-c-library-for-simd.html` | 28064 | `dabcae86efbc6b45d0f9d071441e146af204b7f99193d702eaa237016e48cc8c` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-highway-c-library-for-simd.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-hunspell.html` | 43255 | `8ba111537fb924a1e1eed6cfe7973f55d1d94fc8faeed126538e3952a55cedb8` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-hunspell.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-icu.html` | 44905 | `7f3d86edcde06e37a6887a2bfac38e36195ecaf11677f9ce8904f1562abad00a` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-icu.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-implementation-of-webdriver-bidi-standard.html` | 28172 | `1dfcd5cfd74bc8cb72d66bb8d2f5f0c58a0f4fc99693ccb4cb83c5796ba80d92` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-implementation-of-webdriver-bidi-standard.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-in-line-a-law-and-u-law-conversion-routines.html` | 17393 | `8196a530d34dae82e67bf269faadd3b8b2d823e8619d13fd0b5ad75e8717804d` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-in-line-a-law-and-u-law-conversion-routines.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ink-stroke-modeler.html` | 28012 | `609966054683693abfe79ba41b72a1ca2b1f4bd04915ed53b705e08f551364b5` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ink-stroke-modeler.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ink.html` | 27911 | `f88f45c267a3c1cf66b82e35347b4b2293036014b69663906df7cb034c5398d4` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ink.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-inspector-protocol.html` | 18386 | `420dbeb43dc26a37debf41ee61fe2bdfcb9879a5b69edd4e8716a15eb30dabca` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-inspector-protocol.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-intl-messageformat.html` | 18365 | `8b0bcf10cd156f7e5f6db64a94e11c429f7277fa0add1061209303d2d1a29336` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-intl-messageformat.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ipcz.html` | 18275 | `6f0d7baf0eeccd083e8f8a1b69ef864975d91bb1b4af0996436dc4befc6529f7` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ipcz.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-json5.html` | 17875 | `fdf80ecec79af61bafcb7af3f489a5829c66cacf6277b888578c599911be61b7` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-json5.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-jsoncpp.html` | 19445 | `052a1a89f7a1fe0f511bbe1bd46bbec3be251b53aba1bb433e08db2fd6057179` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-jsoncpp.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-legacy-javascript.html` | 28037 | `34ec3bd624f304c7754d5d2649e81151858a28bc0ea7ebe74e0787cf2555152b` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-legacy-javascript.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-leveldb-a-fast-persistent-key-value-store.html` | 18433 | `59a52c9fd0d3f78d866622780e35b8c10cfaf9d7cce86361e6fa51b58090e269` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-leveldb-a-fast-persistent-key-value-store.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libaddressinput.html` | 27991 | `c179f6db4d315d8ed2ff91aaebf3f2132d6576b71574409cf20b0b3f0643f380` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libaddressinput.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libavif---library-for-encoding-and-decoding-avif-files.html` | 38025 | `2bbb29a203437a925e61cf68ea428b9080dc3d9cfc809021ff25eddbf4f2c075` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libavif---library-for-encoding-and-decoding-avif-files.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libgav1.html` | 27951 | `e49b76d2f3837016e08d5498f52fbed08868bc7b43ea0fe88ca62a50a219a6a5` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libgav1.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libsrtp.html` | 18344 | `47cb33bde7a558cd9426f59ec16586309335d56fc52a94c9c6e1238049b347eb` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libsrtp.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libtess2.html` | 18334 | `81435bfc595f01956096652e9038efd168939b19c1244e89e8da240ab61b5785` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libtess2.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libvpx.html` | 18278 | `640dfd49681db3f69d901fe36b589f0390edaeeae87e38e30f69d6948663ebd1` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libvpx.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libxml.html` | 18038 | `442e2f880d9b98070b987b65793bafa608640666b7c79b43d24472efd9a49334` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libxml.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libxslt.html` | 19739 | `e13f935cbb26b9d9af18f310c2f065abc38df0bf867be2786af6491e362d61b4` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libxslt.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libyuv.html` | 18251 | `4b38da12a26beea0a65de65038a216a4c78714220e646f75bedfd4302933966d` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libyuv.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-lighthouse-i18n-js.html` | 27994 | `4681aee4f3db1a0edc42ff06082da04b6068a8b4a155f2e58fb243c094f01a42` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lighthouse-i18n-js.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-lighthouse.html` | 27954 | `050cc4ede37ecece91194b2c78ca5cce37a1e0efd76c86d3987b3568e17f1a16` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lighthouse.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-lit.html` | 18212 | `0eaa253619eddf56d208d12beb7294dbd1bf641b869298c54917be37f50a05a5` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lit.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-lzma-sdk.html` | 16983 | `e6d491d1227c2696fe1936d0a87c8cc6f1b1aa2901c50b6fa868a8d39ede9a2d` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lzma-sdk.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-marked.html` | 19372 | `5befdd7a7ec425f405ffb6a3cf4adfa325884cdb32071013d812372fc90edea6` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-marked.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-material-color-utilities.html` | 28067 | `2e6b66cdba8e80893a9114d7adcdc9c71a03e0e85362b5d30676169561656196` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-material-color-utilities.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-metrics-protos.html` | 18283 | `9104597ad31b66b8df2800e1cf1032eb9d2b36afd419e560898d08b9e439fe70` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-metrics-protos.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-minigbm.html` | 18326 | `9058cf6572b92128fb91712630308ff38239ac5606cdeea3fd489581e9e6482a` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-minigbm.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-mitt.html` | 17796 | `544325f9f0ef7e222084470b9d46b4e2dab1bd73e9256cfee8a5bd9391c92558` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-mitt.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-modp-base64-decoder.html` | 18504 | `3da960947afb3209314ecca7b4aeddbf46e0b610e0354d79888f002acb4ea9f7` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-modp-base64-decoder.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-one-euro-filter.html` | 18354 | `10782894d4bde99104fa3b53b4aacbc4bae0f0ddab1b9335d5bd60927e5cb1a0` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-one-euro-filter.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-opus.html` | 18675 | `38195068d210eb24da1e341090f303b113c82a0fa173d0840934b0b41f1eff21` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-opus.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ots-opentype-sanitizer.html` | 18326 | `c2f0868d7dd6c30065ac113ede1e53d2cc603722cecf283e85ddf315defdae57` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ots-opentype-sanitizer.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-paul-hsieh-x27-s-superfasthash.html` | 18425 | `87be558cc6190c92198a8fa29864c3a4fec856d070edd31aa479a87b2f0c25ad` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-paul-hsieh-x27-s-superfasthash.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-pdfium.html` | 29992 | `274908c28e5a9c5d0537142827becb98b8170998aa5c57e2ca8c5700499eb208` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-pdfium.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-perfetto.html` | 31291 | `1ffe4f0ddf713d1d211205827214eeca09da70aa464824eb0d734af7899cea53` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-perfetto.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-pffft-a-pretty-fast-fft.html` | 18794 | `4a8dddbc16165c360a93e8a8ce8555c3f67ffbae22ff18bbb7e4d19f4ddba782` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-pffft-a-pretty-fast-fft.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-polymer.html` | 18308 | `5c7033113f29df9a8df6876a9366d02478224d49c18468b61d84154d265d9fba` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-polymer.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-private-join-and-compute-subset.html` | 28096 | `0f58ac70eaff2dc260c67e7f0065460d8520af337cc19f4ef4a69c53dc70ec0c` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-private-join-and-compute-subset.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-protocol-buffers-javascript.html` | 18406 | `6ff34d27dada8f8785bb02807adf6de3458779097ee07f014a97fe7d1309be09` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-protocol-buffers-javascript.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-protocol-buffers.html` | 18523 | `149ce0e5baddd80cf25d189514fc8c43c58d554816d95bcf5a06a76a85e1ae2f` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-protocol-buffers.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-puppeteer-core.html` | 28002 | `a40aa2aeb9c91d71456e558e047cc14bf0f863b5f26dba4f5c577add41eeffe1` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-puppeteer-core.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-puppeteer-replay.html` | 27996 | `ad85ed38e6b616d3d4b485a28a7bdb7f918816565a1bb2fb71ff9f89905301ba` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-puppeteer-replay.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-quiche.html` | 18294 | `d324b46d35eef38e3f813e6457fa63d97c6baac5e296a7f923dba3d62bd1b3fa` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-quiche.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-rapidhash.html` | 18514 | `8fffe4ee59c4dc0422cf28427495d471d7513cdb4129d71fe243519e19ce252f` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-rapidhash.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-re2---an-efficient-principled-regular-expression-library.html` | 18589 | `2dacbddd14e9eb20b092ddb080bd917d26858d94fce54cc90be2dbafc67d1916` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-re2---an-efficient-principled-regular-expression-library.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-recurrent-neural-network-for-audio-noise-reduction.html` | 18573 | `7d40cb8a5c4e11457dd159b7870b6a0c2fb0aae9608b3faaa7c5ceda5301be05` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-recurrent-neural-network-for-audio-noise-reduction.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-search-engines-resources.html` | 18342 | `099f2c54e29acd07744841909ebe9ea8e27e434ae4ed579abb053500fee0e861` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-search-engines-resources.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-selenium-atoms.html` | 28000 | `59f1e54740038cb8664d3664bf1c83521fb4fcc75cae267e60902476d93b6b0f` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-selenium-atoms.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-simdutf-unicode-transcoder.html` | 17919 | `0419a6d293913bf4721176a298d05fea47b38a28e93ca4a0d0f513f2df968355` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-simdutf-unicode-transcoder.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-sizzle.html` | 17799 | `cd89687a30d1326845e46da51add2b6575f815f6fff65cecada448843a962d94` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-sizzle.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-snappy-a-fast-compressor-decompressor.html` | 19591 | `dea3e4d0bc764ba8d2cf87814e8eee8a9786593021a032df251072ce6b98cb6d` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-snappy-a-fast-compressor-decompressor.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-source-map-scopes-codec.html` | 18336 | `89bc4543fce03e9e4e040befc8609f1441a01f82c01cc415a9be084f2c39fa54` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-source-map-scopes-codec.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-speech-dispatcher.html` | 43821 | `57624c2cd0659531a9f6977557b1871686e87f835d28796714c0c44765b94727` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-speech-dispatcher.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-spir-v-headers.html` | 27993 | `3f71a1e8736044cc40d2f603ae5298fb2fc66802596638bfa0a3aa7c7b8cae90` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-spir-v-headers.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-spir-v-tools.html` | 27979 | `916b258258934c94f3af615350024f1c1f7ab23fe431f13070d4a72ea876fb18` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-spir-v-tools.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-spl-sqrt-floor.html` | 17763 | `4150c6ceb932a95f6a3d8d1b91e8b0d3ef01ad329e892035ebb0b153fe941f1b` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-spl-sqrt-floor.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-sqlite.html` | 16961 | `684d2d8f9182ac901b2580065f7b3acd30733428f91ce1b6fea15cc09c6bd8fb` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-sqlite.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-the-chromium-project.html` | 18404 | `e4213606e6c3e40f5c6fa9aeddf37e6b9b9978df57520daf74c35a30dbc54dbb` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-the-chromium-project.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-the-diff-match-and-patch-libraries-offer-robust-algorithms-to-perform-the-operations-required-for-synchronizing-plain-text.html` | 28662 | `d32d77453046f2c84be5b6009eaec561a45a4bae396850263d1416d205c8d658` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-the-diff-match-and-patch-libraries-offer-robust-algorithms-to-perform-the-operations-required-for-synchronizing-plain-text.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-the-itu-g-722-codec-encode-and-decode-part.html` | 17579 | `1abf72de24f6812d64772d16e9c11cad191fb3b7f086092af9c70ee7dc35a407` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-the-itu-g-722-codec-encode-and-decode-part.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-third-party-web.html` | 17886 | `0b068f1b3e3d680918ad6558c2fab08f27e3e468daec902fe344d3cd92d02cf3` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-third-party-web.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-uri-template-parser.html` | 28022 | `8557c647314f90ff01d46d608ed6fa6b6b455af80b0090673ce22d799ba18006` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-uri-template-parser.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-url-pattern-library.html` | 17924 | `9d6ec6d57fd68068366ac968612576cb88e52bf1dc9d41a8a6bda1134409eb23` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-url-pattern-library.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-v8-fork-of-fdlibm.html` | 17070 | `5194741bcd439f0aa32a4095152dfa4ae901138253573e9cace98d39a574ce04` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-v8-fork-of-fdlibm.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-volk-meta-loader-for-vulkan-api.html` | 17950 | `4482475e247685edb11aeac1ff1c166cf948cd4a1c420f941207c72220d3b638` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-volk-meta-loader-for-vulkan-api.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-vscode-web-custom-data.html` | 17927 | `029431e8d52d9ba9f4c13fe8c73045e3bae15843a036e5be5340f6211de45559` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vscode-web-custom-data.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-vulkan-api-headers.html` | 28014 | `0c0bfa3e85bc3d0b171f4b1fa079b0238bfba64ea0f8dfad79a1214b9a77f2ff` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vulkan-api-headers.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-vulkan-loader-components.html` | 28878 | `b489523ba52199ebdd3ad6c8300555fe63f13f0b0cb493fa5964df555376b1ac` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vulkan-loader-components.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-vulkanmemoryallocator.html` | 17960 | `122d06a5d2e40fc8d79e09fa3d59b5e4dc8605f6ab70853488c485e0ed753d77` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vulkanmemoryallocator.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-wasmparser.html` | 26747 | `b3e010510b8db634ebfd064cfad09f297a15b2a3568e5e87760bdcf693870be5` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-wasmparser.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-web-vitals.html` | 27946 | `b019df1e3210057993eafb33594e0898564dc1de00a085bfaa653613bef768c5` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-web-vitals.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-webkit.html` | 69033 | `3428de2a0fa6641f2272518634caa15cac796b1500635fe5a9ffe58f7f2363b4` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webkit.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-webm-container-parser-and-writer.html` | 18399 | `b8486b35224f2b1080dd9de70b95cbeee43fb9353914ac0ca0948773732c319d` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webm-container-parser-and-writer.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-webp-image-encoder-decoder.html` | 18358 | `1bcce9d86305c2be66b707946512811ea229ac6114ae055a09f52364c2d22fd7` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webp-image-encoder-decoder.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-webrtc.html` | 18220 | `cb828883ceb7f1eba1cbf599e4ba1d6f4704f09900a76e30ed7d1ff7ee22b802` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webrtc.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-wicked-good-xpath.html` | 17924 | `9c097ebc741686049ed70d0fdb44538474c48214c03fc29f2e737c9eb482cb05` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-wicked-good-xpath.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-woff2.html` | 17802 | `6a927f58607378827aac80fc49616c5f4482e987ebd2472d3733d137a2a8f162` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-woff2.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-wuffs-wrangling-untrusted-file-formats-safely.html` | 28188 | `16d1ce02c22cd96e9a116d0b7da8efc6bfb5e5c491277ace334c0858bb89dd38` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-wuffs-wrangling-untrusted-file-formats-safely.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-xdg-user-dirs.html` | 17858 | `ec376b3de2721bda1d6331c392d7f1192e717b806cb7b85c6e69cd2e4a7a36d3` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-xdg-user-dirs.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-zlib.html` | 17603 | `c8fbcd1ae2295a4c73a48bc921f610d716ded4ea601f2b9aaf229ded21cc57c9` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-zlib.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-zod.html` | 17765 | `f726ad9169ea70f39ff87a6c0ed0839963137093b277e2e781c28a2139c78893` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-zod.html> |
| `licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-zstandard.html` | 18296 | `3b2d4225d5bc4af13ba5741d081222934bcf33e6ff19d5e3b6432dbf43293a02` | official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1 <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-zstandard.html> |
| `licenses/vendor/ViGEmBus-v1.17.333.0-LICENSE.txt` | 1545 | `3959f6ca50466675190590dfd024585744b6456ae7d39a3222e6550d62882586` | official ViGEmBus tag v1.17.333.0 LICENSE (BSD-3-Clause) <https://raw.githubusercontent.com/nefarius/ViGEmBus/v1.17.333.0/LICENSE> |
| `licenses/vendor/ViGEmClient-master-LICENSE.txt` | 1084 | `445b3bccd103d39cab7e9b276dd966d60269cf5c44b4b8a118e48bc4c7c4f0db` | official ViGEmClient master LICENSE at investigation time (MIT); exact binary source tag not established <https://raw.githubusercontent.com/nefarius/ViGEmClient/master/LICENSE> |
