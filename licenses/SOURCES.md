# CSP 第三方软件许可见证与来源台账（v1 最终候选盘点）

> 本文件是工程来源记录，不是法律意见、不是清权或合规证明。权利风险、源代码/可链接义务、模型权重、OK-SP、ViGEm 与游戏/AI 素材仍见[第三方许可声明](../THIRD_PARTY_NOTICES.md) §6 和 [`manifest.json`](manifest.json) 的 `known_gaps_and_manual_review`。

## 1. 盘点范围、方法与证据上限

- 整理时间（UTC）：`2026-12-26T18:35:25Z`；分支 `release/v1-license`，基于 `76fbc43`。
- 只读候选：`F:\bsp\_research\release-five\final-integrated\dist\ConvenientSilverPalace`（启动 exe + `_internal`）。
- 干净环境元数据：`F:\bsp\_research\release-five\deps\venv-clean\Lib\site-packages` 的 30 个 `dist-info`（`METADATA`、`RECORD`、`WHEEL`及随 wheel/安装包根目录的 LICENSE）。
- 未运行/导入候选 exe 或第三方二进制，未安装包/驱动，未修改 spec，未推送 GitHub。
- 只读候选观测：**575 个文件 / 568,396,817 字节**；其中 `_internal` 574 个文件 / 560,752,135 字节，启动 exe 7,644,682 字节。启动 exe SHA-256：`2fa3ca2fd2e2a4d5408c90907a69925e2e397fb40b25274614802d22c6baf6de`。
- 整树摘要（按相对路径排序的 `<path>\t<bytes>\t<sha256>\n` 的 SHA-256）：`77445e1f2f775e421f598a93d2eeca425feea35b6df0ae5be8374bf931dbe763`。
- 这是**vendor 计划裁剪前的只读候选树**。lead 计划在 v1 spec 中缩小随包 vendor；该构建未由本工作完成，因此下面精确文件总数不是重建后的预测值。版本归属、非 vendor 的运行时文件与许可原文不受该计划影响；裁剪后的实际 `_internal/vendor` 与总文件数需在构建后复验。
- 归属方法：对每个 `_internal` 文件，在 venv-clean 的 `RECORD` 中按大小写不敏感的安装相对路径查归属，并比较候选文件与对应安装文件的 SHA-256。`numpy`、`rapidocr_onnxruntime` 的 `RECORD` 文件自身未在 RECORD 中带哈希，已用与安装原件逐字节相等补足。此处是磁盘文件证据，不推断 exe 内嵌 PYZ 的模块。
- 许可原文原则：版本已漂移的发行版从 venv-clean 当前版本 dist-info 或安装包根目录逐字节复制；不把旧版本文本改标成新版。RapidOCR 归档原文是版本未变的上游 v1.4.4 先前抓取文本，本轮外网不可达未重下，已单独标注。

### 1.1 文件核对总账

| 类别 | 文件数 | 说明 |
|---|---:|---|
| venv-clean wheel 归属文件 | 196 | 14 个运行时发行版；526,953,365 字节；含 wheel 自带 11 份 MSVC DLL |
| CPython 运行时顶层文件 | 22 | 16 个 `.pyd`、`python312.dll`、`python3.dll`、`libcrypto-3.dll`、`libssl-3.dll`、`libffi-8.dll`、`base_library.zip` |
| Microsoft VC 运行库副本总数 | 14 | 其中 11 已在 wheel 归属中，根目录另有 3 份 |
| 打包生成文件 | 1 | `PySide6/qt.conf` |
| 项目负载、vendor、游戏素材/模板与归档文档等剩余文件 | 352 | 预裁候选的剩余文件；包含预裁整目录 vendor 与归档许可材料；v1 vendor 计划将减少其中部分 |

剩余文件按 `_internal` 顶层目录的计数（原始候选实测）：`THIRD_PARTY_NOTICES.md=1, data=4, docs=1, gui=34, licenses=189, routes=1, templates=46, vendor=42, web=34`。

### 1.2 顶层文件组（读只读候选 `_internal`）

| 顶层项 | 文件数 | 字节数 |
|---|---:|---:|
| `_asyncio.pyd` | 1 | 74,096 |
| `_bz2.pyd` | 1 | 86,896 |
| `_ctypes.pyd` | 1 | 127,480 |
| `_decimal.pyd` | 1 | 262,000 |
| `_elementtree.pyd` | 1 | 135,160 |
| `_hashlib.pyd` | 1 | 68,976 |
| `_lzma.pyd` | 1 | 161,136 |
| `_multiprocessing.pyd` | 1 | 37,368 |
| `_overlapped.pyd` | 1 | 57,336 |
| `_queue.pyd` | 1 | 33,784 |
| `_socket.pyd` | 1 | 85,496 |
| `_ssl.pyd` | 1 | 179,432 |
| `_wmi.pyd` | 1 | 40,304 |
| `base_library.zip` | 1 | 1,333,717 |
| `cv2` | 14 | 105,614,648 |
| `data` | 4 | 5,032,967 |
| `docs` | 1 | 10,775 |
| `gui` | 34 | 2,212,105 |
| `libcrypto-3.dll` | 1 | 5,231,472 |
| `libffi-8.dll` | 1 | 39,696 |
| `libssl-3.dll` | 1 | 794,992 |
| `licenses` | 189 | 4,342,859 |
| `msvcp140.dll` | 1 | 652,224 |
| `numpy` | 13 | 6,373,888 |
| `numpy-2.5.5.dist-info` | 24 | 213,187 |
| `numpy.libs` | 2 | 21,164,624 |
| `onnxruntime` | 3 | 46,206,968 |
| `PIL` | 6 | 13,512,192 |
| `psutil` | 1 | 70,656 |
| `pyclipper` | 1 | 222,720 |
| `pyexpat.pyd` | 1 | 205,304 |
| `PySide6` | 78 | 309,218,734 |
| `python3.dll` | 1 | 70,376 |
| `python312.dll` | 1 | 6,945,272 |
| `pythonwin` | 1 | 1,027,584 |
| `pywin32_system32` | 2 | 826,880 |
| `rapidocr_onnxruntime` | 24 | 16,271,188 |
| `rapidocr_onnxruntime-1.4.4.dist-info` | 7 | 6,061 |
| `routes` | 1 | 4,834 |
| `select.pyd` | 1 | 33,136 |
| `shapely` | 3 | 452,608 |
| `Shapely.libs` | 3 | 3,686,760 |
| `shiboken6` | 6 | 1,168,720 |
| `templates` | 46 | 951,479 |
| `THIRD_PARTY_NOTICES.md` | 1 | 45,746 |
| `unicodedata.pyd` | 1 | 1,140,592 |
| `vcruntime140.dll` | 1 | 176,496 |
| `vcruntime140_1.dll` | 1 | 50,624 |
| `vendor` | 42 | 2,292,621 |
| `web` | 34 | 881,998 |
| `win32` | 8 | 663,552 |
| `yaml` | 1 | 252,416 |

## 2. 30 个 venv-clean 发行版的分类

### 2.1 A 类：实际随包且逐文件证明（14 个）

| 发行版 | 版本 | `dist-info` | METADATA SHA-256 | 候选命中文件/字节 | 归档原文数 |
|---|---:|---|---|---:|---:|
| numpy | 2.5.5 | `numpy-2.5.5.dist-info` | `b184c8d5951f32a8b8b080ff80744e0b80523783061402446a5dcaf52dc40bff` | 39 / 27,751,699 | 17 |
| onnxruntime | 1.32.0 | `onnxruntime-1.32.0.dist-info` | `206f37f65f1b4e61890ea454b9c66f352a4ccff3f43fcce6b857d7816e68a983` | 3 / 46,206,968 | 2 |
| opencv-python | 4.14.0.94 | `opencv_python-4.14.0.94.dist-info` | `8dbd67136cb48f292277a149a30bd28d2879c008ff236728fda006e6f0139fff` | 14 / 105,614,648 | 2 |
| pillow | 13.0.0 | `pillow-13.0.0.dist-info` | `140f39cb31ec9b46109828a6286f034a4848621263d6aab38d2f142083dd06c5` | 6 / 13,512,192 | 1 |
| psutil | 7.2.2 | `psutil-7.2.2.dist-info` | `a263a40220d921d9cb963fc636d34f817aa2eb72c2696e3e3465d088cdb1976b` | 1 / 70,656 | 1 |
| pyclipper | 1.4.0 | `pyclipper-1.4.0.dist-info` | `98fe70a18b29110448b184deeaa5bcd9d018ce9e9db6ef232dd03146b68f1f78` | 1 / 222,720 | 1 |
| PySide6_Addons | 6.12.1 | `pyside6_addons-6.12.1.dist-info` | `1c69ebf25435c61683bab73eb3471906b21ead82422a928b2ed28a600329352a` | 9 / 1,252,842 | 4 |
| PySide6_Essentials | 6.12.1 | `pyside6_essentials-6.12.1.dist-info` | `c93da3e92b9604da59294b2eab6327a3acfdbd0ae40043d257b4f8cfb6bed539` | 54 / 97,124,014 | 4 |
| PySide6_WebEngine | 6.12.1.140 | `pyside6_webengine-6.12.1.140.dist-info` | `10d5ea9ecc81eaa1741c91945c646e1d1589b09789e5b420c787e79e0f0a026d` | 14 / 210,841,857 | 4 |
| pywin32 | 312 | `pywin32-312.dist-info` | `77f53e90408dd3bdcf5f73a20d6548504313dee2ad34f8b3794b2202583a84b1` | 11 / 2,518,016 | 8 |
| PyYAML | 6.0.5 | `pyyaml-6.0.5.dist-info` | `e85e217823d3524c5b902015fd5beb4f4fa7c0d87b6bb3642fe2c2b33e34e834` | 1 / 252,416 | 1 |
| rapidocr-onnxruntime | 1.4.4 | `rapidocr_onnxruntime-1.4.4.dist-info` | `1ac15bed7c7fb77d3fac58c2aba0a4d3e2da48de5c65badd3503900acebcf1df` | 31 / 16,277,249 | 1 |
| shapely | 2.2.0 | `shapely-2.2.0.dist-info` | `f4fef957712e3a9e731434b4213dc72fd80b116cbd49f50f0d956c2237efb203` | 6 / 4,139,368 | 3 |
| shiboken6 | 6.12.1 | `shiboken6-6.12.1.dist-info` | `f4e2b8e6fb9570c4a382d32ccb659fb3bc8a6b85714e97e70acd1afa8a10955d` | 6 / 1,168,720 | 4 |

A 类各发行版逐文件哈希见 `manifest.json` → `final_candidate_inventory.wheel_file_attribution.by_distribution`；角色、许可索引见 `pip_components[*].role` 与 `license_index_summary`。

### 2.2 B 类：仅环境确认的运行时依赖候选（9 个，PYZ 未证明）

| 发行版 | 版本 | `dist-info` | METADATA SHA-256 | 候选独立文件 | 归档原文数 |
|---|---:|---|---|---|---:|---|
| colorama | 0.4.6 | `colorama-0.4.6.dist-info` | `7baed29eb50c3b29bdb33ff84e3177bf1bc05784f7685ecdcaa4471c7dd810cc` | 无，未证明 PYZ | 1 |
| comtypes | 1.5.1 | `comtypes-1.5.1.dist-info` | `e2d3a962842d23ad104dfee2903d4a0d39526be6e8dd3541695e61b1998c2a75` | 无，未证明 PYZ | 1 |
| flatbuffers | 26.12.11 | `flatbuffers-26.12.11.dist-info` | `584cce2444f861d05d9222b6b3fb1ab1cb9ffb729b4150fcbcbd6217b823bbaf` | 无，未证明 PYZ | 1 |
| packaging | 26.4 | `packaging-26.4.dist-info` | `f2fe7a3440ed0e67f703ec9cf0275c9f9b27be0eae3844258606caa7b0c56d62` | 无，未证明 PYZ | 3 |
| protobuf | 7.37.1 | `protobuf-7.37.1.dist-info` | `1c137f3cb701f475e94277f3d6d6155545c3bc6d8719965e0dc38a7050a6ec79` | 无，未证明 PYZ | 1 |
| pywinauto | 0.6.9 | `pywinauto-0.6.9.dist-info` | `0fb01036f7a99fb2ec0a341d10a424b753a16b23760a5356160685943122d2fb` | 无，未证明 PYZ | 1 |
| six | 1.17.0 | `six-1.17.0.dist-info` | `562042078c2752549f6d8a7c86dbc5dd708088a7be6d80672ec7b07100b72468` | 无，未证明 PYZ | 1 |
| tqdm | 4.70.2 | `tqdm-4.70.2.dist-info` | `b58a0f7908a7d7f3237756aca5f737864fc0ec4751ccc7dc81093853a01e6994` | 无，未证明 PYZ | 1 |
| vgamepad | 0.2.0 | `vgamepad-0.2.0.dist-info` | `5f0d5e3fedfb55898a3cc3f30c612b1b55a8e909741a6c0d87c7019a1515ef86` | 无，未证明 PYZ | 1 |

这些发行版存在于 venv-clean 运行时安装集，但预裁候选 `_internal` 没有可单独归属的物理文件。代码可能嵌入 exe 内嵌 PYZ，也可能未收集；**既不计为已证明随包，也不声称一定未随包**。许可证原文已按当前环境版本归档，若其代码嵌入则适用。

### 2.3 C 类：仅环境确认的构建/安装工具（7 个）

| 发行版 | 版本 | `dist-info` | METADATA SHA-256 | 候选独立文件 | 归档原文数 |
|---|---:|---|---|---|---:|---|
| altgraph | 0.17.5 | `altgraph-0.17.5.dist-info` | `dc60641dba229a3aef09f764f562c38d908b930c92615af2e626af31d6ff19b5` | 无，未证明 PYZ | 1 |
| pefile | 2024.8.26 | `pefile-2024.8.26.dist-info` | `8ad83a5f8659e8da6eeaabf2dafa0eebb8c05832a3def16a5db4dd0d52e72474` | 无，未证明 PYZ | 1 |
| pip | 25.0.1 | `pip-25.0.1.dist-info` | `4fa7318cf30f979db7cec45c12cbbc2b4f88a15f12eefbf59a6291d0a03af926` | 无，未证明 PYZ | 1 |
| pyinstaller | 6.22.3 | `pyinstaller-6.22.3.dist-info` | `2991d3dcd53fe9966b8c16586322a7f9bbc564dd4752c190bd4fe8d6747f7046` | 无，未证明 PYZ | 1 |
| pyinstaller-hooks-contrib | 2026.11 | `pyinstaller_hooks_contrib-2026.11.dist-info` | `043a75d7b701a2a22b7d4ff460d7e0a58a51be690c8f1ca97e6bbb8b28564b44` | 无，未证明 PYZ | 1 |
| pywin32-ctypes | 0.2.3 | `pywin32_ctypes-0.2.3.dist-info` | `1e3767d3faff4d5b9c347160883831098d1f25acf4306b02c9acdcc6bfb5883b` | 无，未证明 PYZ | 1 |
| setuptools | 84.2.1 | `setuptools-84.2.1.dist-info` | `24939b84ead30ff4581918c8d5a95aafd377f6a8afc61f30ea18358a8786bfa4` | 无，未证明 PYZ | 1 |

这些是 PyInstaller/构建/安装工具。`ConvenientSilverPalace.exe` 内含 PyInstaller 归档标记（MEI cookie、`pyi-contents-directory _internal`、PYZ TOC 错误字符串），但具体 bootloader 版本与嵌入了哪些 runtime hooks 不能仅从 `_internal` 证明。归档其许可证用于构建机制披露与参考，不把全部工具文件算作运行时依赖。

### 2.4 A 类发行版在候选中的精确文件归属（196 个）

**numpy-2.5.5.dist-info** — 39 个文件 / 27,751,699 字节，与 venv-clean 同名发行版文件逐字节一致。

- `numpy-2.5.5.dist-info/DELVEWHEEL` — 462 bytes — `cc37620df30a7d0a7b9b48d47bd91f589f42cf40fe69703a769d5df1f8576ea5`
- `numpy-2.5.5.dist-info/INSTALLER` — 4 bytes — `ceebae7b8927a3227e5303cf5e0f1f7b34bb542ad7250ac03fbcde36ec2f1508`
- `numpy-2.5.5.dist-info/METADATA` — 6,635 bytes — `b184c8d5951f32a8b8b080ff80744e0b80523783061402446a5dcaf52dc40bff`
- `numpy-2.5.5.dist-info/RECORD` — 113,361 bytes — `01febdcc0ba2e0b20b6ee9aea5d8bdfe868b4dd516b50cfc582b345178ae3a04`
- `numpy-2.5.5.dist-info/REQUESTED` — 0 bytes — `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- `numpy-2.5.5.dist-info/WHEEL` — 85 bytes — `e743de01ba6503a3e4234858398a1e69c07d512d51e8482ec9f3a7b1c707d165`
- `numpy-2.5.5.dist-info/entry_points.txt` — 220 bytes — `ec26fade0c8bdac211a6c1dd003a65eb16885b925395423e93fcaa115af4052c`
- `numpy-2.5.5.dist-info/licenses/LICENSE.txt` — 45,831 bytes — `a804dff0ead9fadc5293456410bcbfc32bf024be9c4513459663fb7b442d2341`
- `numpy-2.5.5.dist-info/licenses/numpy/_core/include/numpy/libdivide/LICENSE.txt` — 1,039 bytes — `d544761558b510866c21f7e8a2d5716fca76e0b98117e3b6b86314db7244d150`
- `numpy-2.5.5.dist-info/licenses/numpy/_core/src/common/pythoncapi-compat/COPYING` — 704 bytes — `aea41976c720f91bd19725c16916a1ace40eb1ea42620d340e587a5de4bbcea0`
- `numpy-2.5.5.dist-info/licenses/numpy/_core/src/highway/LICENSE` — 21,155 bytes — `d208152e2777ffd0126eacc1bd21c0320d69e4e6b622d21a2a12a47e8ef73763`
- `numpy-2.5.5.dist-info/licenses/numpy/_core/src/multiarray/dragon4_LICENSE.txt` — 1,441 bytes — `b0fd592d4ead563148e3977e7b589169d46a5ef2ff133c755a81af880a3fc919`
- `numpy-2.5.5.dist-info/licenses/numpy/_core/src/npysort/x86-simd-sort/LICENSE.md` — 1,542 bytes — `a732977853530066790c42817087f4829b518dd98d340c916acbfd227e39d3cb`
- `numpy-2.5.5.dist-info/licenses/numpy/_core/src/umath/svml/LICENSE` — 1,573 bytes — `585483905b13d4b42f800c55ba99e89d6e2e33ccd5f503e201c07531d148ff41`
- `numpy-2.5.5.dist-info/licenses/numpy/fft/pocketfft/LICENSE.md` — 1,523 bytes — `8db000e158c162e7249787852d8c69764706502ccee725c06641b31c1e95c8af`
- `numpy-2.5.5.dist-info/licenses/numpy/linalg/lapack_lite/LICENSE.txt` — 2,314 bytes — `19060ef465e1797d682ee0fc3081bd25ab1395e995e43d25c9d13c95d9a3cd6b`
- `numpy-2.5.5.dist-info/licenses/numpy/ma/LICENSE` — 1,616 bytes — `d78dbb208b80d92b4d333e41a4baae50d12444f46e53199fa7726a91de6e2da7`
- `numpy-2.5.5.dist-info/licenses/numpy/random/LICENSE.md` — 3,582 bytes — `b4bc2f4fa1c95778f1ed3dd8f14706bece399475b978f9f34b5d3cd72521b48a`
- `numpy-2.5.5.dist-info/licenses/numpy/random/src/distributions/LICENSE.md` — 2,805 bytes — `cf5619f25b112d5ce7c896efffc8e610bcb345dfadcc19f2c1460aa48fff2c9e`
- `numpy-2.5.5.dist-info/licenses/numpy/random/src/mt19937/LICENSE.md` — 2,986 bytes — `92c10699884321f1c2947fe2a70ab23b0fbf1507f756d89dd08f38c61fc3d4fa`
- `numpy-2.5.5.dist-info/licenses/numpy/random/src/pcg64/LICENSE.md` — 1,176 bytes — `41190663b77bee5302386495a07b7eabfbfa571aa0ae2f11da6764162062fc4f`
- `numpy-2.5.5.dist-info/licenses/numpy/random/src/philox/LICENSE.md` — 1,540 bytes — `322ac46d870c8aeead6c53adcccc839296fb3c8e456eae155081297daf7f8013`
- `numpy-2.5.5.dist-info/licenses/numpy/random/src/sfc64/LICENSE.md` — 1,253 bytes — `28cad82ce1379dc529df30da78ec012d7d0d1d576b03ddcb93388aee53659f59`
- `numpy-2.5.5.dist-info/licenses/numpy/random/src/splitmix64/LICENSE.md` — 340 bytes — `454ec7350e478e037061850b67395753b425b1cb0a34bbc26290b020bf89d763`
- `numpy.libs/libscipy_openblas64_-4e39871015dc1470c682dc512497ee22.dll` — 20,589,568 bytes — `4e39871015dc1470c682dc512497ee22cc0dd189fc35aac1d6767605843f2a7a`
- `numpy.libs/msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll` — 575,056 bytes — `a4c2229bdc2a2a630acdc095b4d86008e5c3e3bc7773174354f3da4f5beb9cde`
- `numpy/_core/_multiarray_tests.cp312-win_amd64.pyd` — 66,048 bytes — `0493a4809f9c427ad266d3b9a2bc1208247757395329fc38baafeff6a2dc3352`
- `numpy/_core/_multiarray_umath.cp312-win_amd64.pyd` — 3,855,872 bytes — `50fee2706de28b9bc1d10f8bdbd198668f5a0ddfa8830a4074e7638db8fcccd2`
- `numpy/fft/_pocketfft_umath.cp312-win_amd64.pyd` — 276,480 bytes — `940cdb765d44d03e2c6d590381cf74a9eb48fa30afb4474e09ea436d36268fae`
- `numpy/linalg/_umath_linalg.cp312-win_amd64.pyd` — 112,640 bytes — `cae021d0778d9dfc900002916ed1284b252552b4139788098522a0abf4a15b82`
- `numpy/random/_bounded_integers.cp312-win_amd64.pyd` — 208,896 bytes — `9dc80bbfba29388cac97134a15dac0511cc75b7c30a53ba802bd780cde3d20d6`
- `numpy/random/_common.cp312-win_amd64.pyd` — 177,152 bytes — `8872db9eb8eb82368465293020d1467d1a345a4d963ecdb72262f1c3a4dea10a`
- `numpy/random/_generator.cp312-win_amd64.pyd` — 624,640 bytes — `8513c2d0b08481365e4980f3dcb9cd8bbe8e8a153026d5f50eaae46476e9f35c`
- `numpy/random/_mt19937.cp312-win_amd64.pyd` — 93,184 bytes — `fa73341778575309bd9634f96872ee4e266cd134ae7e241b42c82184f68739cb`
- `numpy/random/_pcg64.cp312-win_amd64.pyd` — 105,984 bytes — `03c2c316438742c28d01897a186a8ecfeb939de40836c6392b58a2b16440eb08`
- `numpy/random/_philox.cp312-win_amd64.pyd` — 92,672 bytes — `2c39a1ff19d02c696ac487f1d69d3aa690edaf071405d034a11d96ad2e63fe30`
- `numpy/random/_sfc64.cp312-win_amd64.pyd` — 64,000 bytes — `b7ebb2f54e0b6f5aac932a047a8250d29d591bc313169c3a97afdfa726bec7d6`
- `numpy/random/bit_generator.cp312-win_amd64.pyd` — 173,568 bytes — `79cad5a9390b7d946e70f67670abf302a1e9f2183f783fa92c8c90b8ec8b43cf`
- `numpy/random/mtrand.cp312-win_amd64.pyd` — 522,752 bytes — `c19336d2cd2c57fc3a046f3e3dcbf3f30b5fbed9db5d725019f16dac15397b6a`

**onnxruntime-1.32.0.dist-info** — 3 个文件 / 46,206,968 字节，与 venv-clean 同名发行版文件逐字节一致。

- `onnxruntime/capi/onnxruntime.dll` — 22,668,640 bytes — `443c0065fcdba17618ddef05050308f4b471893c5c7da0337d6957c9073ad8a7`
- `onnxruntime/capi/onnxruntime_providers_shared.dll` — 21,816 bytes — `b7ce00a1246473401b9b7fed2816852c1f9ecd70f2e68a136761c40d6523b712`
- `onnxruntime/capi/onnxruntime_pybind11_state.pyd` — 23,516,512 bytes — `d4d9df764064dee9216dfa9a3933beaefc480b9c421a62d3f681168cec90c23c`

**opencv_python-4.14.0.94.dist-info** — 14 个文件 / 105,614,648 字节，与 venv-clean 同名发行版文件逐字节一致。

- `cv2/__init__.py` — 6,811 bytes — `674817e87409bc589608ef9f4dd4c1a49f600b5e85ca8b106b3b0a9eab5c46cc`
- `cv2/config-3.py` — 748 bytes — `de28c7b5213cca148f09469916584611b3d66c1c8c432880259d6a3a92380213`
- `cv2/config.py` — 123 bytes — `6c6367abce55995ae4a8d3c199420ec53afab287cb17dfc2f430378af75dd301`
- `cv2/cv2.pyd` — 75,069,952 bytes — `8a0cade25da0aa443139dd28acdddefe5480fa2592897ba7a76d292a37a50437`
- `cv2/data/__init__.py` — 73 bytes — `f4ce16721ed7f623a4dcc443ba600d1856db610cb2c3d53c13a8ca028cc68f6d`
- `cv2/gapi/__init__.py` — 10,621 bytes — `74f5fd2a142a31b0a4707b70c0be3637f0fbf8a940eec4372e7ba87e5a5cedb8`
- `cv2/load_config_py3.py` — 253 bytes — `074dfaf20ac94f2ca3815393de3a394944470334c51a85b9521f452e0e17bb85`
- `cv2/mat_wrapper/__init__.py` — 1,164 bytes — `c44707ea1c76f35518ae572b6c1989d76c2ada7e850432e41805dfe112d4e306`
- `cv2/misc/__init__.py` — 38 bytes — `495bd79594cce174673e372c85c4dd8f4ffdf2b3a73fd4623955b0d55de0d462`
- `cv2/misc/version.py` — 95 bytes — `c93a418793fcb15b9b4316c0741b8336740e490e94f3b7d1ebe8cd5f6f23815c`
- `cv2/opencv_videoio_ffmpeg4140_64.dll` — 30,518,784 bytes — `131d7657a173f659de69e1e331916e4a9c0d8cf7bde7201a6988af6056b94853`
- `cv2/typing/__init__.py` — 5,545 bytes — `2e8b6326034e525854464c887c7af53efeecfc324ed24205848433b5c254824c`
- `cv2/utils/__init__.py` — 344 bytes — `2b16990b35b569af1ca7239dc10f7b24ec62f27a46626b1e2f1271d2e1aa3554`
- `cv2/version.py` — 97 bytes — `faf044817e33c211d22faf985b86c9d901b43440bcc33d816ff1afd448f10e3d`

**pillow-13.0.0.dist-info** — 6 个文件 / 13,512,192 字节，与 venv-clean 同名发行版文件逐字节一致。

- `PIL/_avif.cp312-win_amd64.pyd` — 7,893,504 bytes — `3c31d65c8b3b4c91ac2838d5c843a6b2479d775b6904fe654d60b56d41772411`
- `PIL/_imaging.cp312-win_amd64.pyd` — 2,662,400 bytes — `7140f56d38dd6cd51512f8122386bcb914c5df2a82eb5f719c973527d9213cee`
- `PIL/_imagingcms.cp312-win_amd64.pyd` — 275,456 bytes — `2640857cace64d69735bdcaa3987e9ad70f85168abc1a8662079c77ac44b5301`
- `PIL/_imagingft.cp312-win_amd64.pyd` — 2,250,752 bytes — `985228f6086171978abb5d04f2f625c489fdc9d7f0a92f2077a621ff184a599e`
- `PIL/_imagingtk.cp312-win_amd64.pyd` — 14,336 bytes — `e1c87f73e96d2269395624d03b3808300f4b0f795f5fad1ecc3d1492e5dcc7c2`
- `PIL/_webp.cp312-win_amd64.pyd` — 415,744 bytes — `bb9c64d38a6e4857bd3358e14dbe6cf3a4593b1efcd1185fdba1ef8931550896`

**psutil-7.2.2.dist-info** — 1 个文件 / 70,656 字节，与 venv-clean 同名发行版文件逐字节一致。

- `psutil/_psutil_windows.pyd` — 70,656 bytes — `0035450801bd7d938e9e146c5ec28e619cb5a5f4a18cdc53ac7e9734c7f94f78`

**pyclipper-1.4.0.dist-info** — 1 个文件 / 222,720 字节，与 venv-clean 同名发行版文件逐字节一致。

- `pyclipper/_pyclipper.cp312-win_amd64.pyd` — 222,720 bytes — `19123cdf15a7cfc6611f69bd13214c817a15d995cedc4f3d4bc777eb39348baa`

**pyside6_addons-6.12.1.dist-info** — 9 个文件 / 1,252,842 字节，与 venv-clean 同名发行版文件逐字节一致。

- `PySide6/Qt6Positioning.dll` — 513,848 bytes — `e0077129a36ab4f3f8108f8777fe5d14bdcf9d93856f91b6e0d446d2dfdb66b4`
- `PySide6/Qt6SerialPort.dll` — 130,360 bytes — `51f75d692a38efeda9919842216a563a1a40ef8503986b28be31b25a75e81288`
- `PySide6/Qt6WebChannel.dll` — 255,800 bytes — `898f71e858f67022800f057aaa74395fb8cae32a3b258ce4aaf904e4359beb0f`
- `PySide6/QtWebChannel.pyd` — 93,496 bytes — `5ee5f161f50607e15438df5fa567172988e0466cd2e4f33c9e8dec812b8d16fe`
- `PySide6/plugins/position/qtposition_nmea.dll` — 85,304 bytes — `7338b01fd183703d9d2cba479e41b7364424010eb5c82fd2a1ea2957976a86f5`
- `PySide6/plugins/position/qtposition_positionpoll.dll` — 74,040 bytes — `2887ae38b66ffd9205d58b1e3d44fae553e1a1c22dca3cdaa44b77790ce8a6bf`
- `PySide6/plugins/position/qtposition_winrt.dll` — 67,384 bytes — `1ef404ebee0b51b6e3edb50ac840f3e225ea1e6919032a189f298557e1f49b61`
- `PySide6/translations/qtlocation_en.qm` — 33 bytes — `494ac9a2b2cb2fdeced353f4a9f898ed8dcf616e9bc667438c62681e3f7f79cf`
- `PySide6/translations/qtlocation_zh_CN.qm` — 32,577 bytes — `6dbd2ce62c3235bac50aa322fd8db809c8ad5d48c0d70a9923cde8b2c938923a`

**pyside6_essentials-6.12.1.dist-info** — 54 个文件 / 97,124,014 字节，与 venv-clean 同名发行版文件逐字节一致。

- `PySide6/MSVCP140.dll` — 549,176 bytes — `2869f84e6de14c91502fddde24b2e5922bffa7fc5bcf15148f062bd689c5bc78`
- `PySide6/MSVCP140_1.dll` — 27,448 bytes — `bda93874952535bd1e6a0d681f0858a1876c5eccd5734b0b3ad6558a0009e682`
- `PySide6/MSVCP140_2.dll` — 271,672 bytes — `ce032ef5f4b479dce9ec5535660957b77ddd17087038c8074a2cce376ca34334`
- `PySide6/Qt6Core.dll` — 10,501,944 bytes — `2ddd0de52a60683fb8ae000e81755334a2892eb75e3b7a720a5cf721e6539835`
- `PySide6/Qt6Gui.dll` — 9,795,896 bytes — `a03a55835fc415136c6853b3606dbf2bfb54869deffefb7b9529a2c56a8ca62e`
- `PySide6/Qt6Network.dll` — 1,753,912 bytes — `95736d63efbe7a83af21c48302ee943e3b3b81e06da218c42e6db0d1ceeaa9c9`
- `PySide6/Qt6OpenGL.dll` — 1,987,384 bytes — `aa09334eca3cf0f4fd5e12e3ae7ff5df32f041df6413df67574db63bfd5a407e`
- `PySide6/Qt6PrintSupport.dll` — 403,768 bytes — `80553771c1218a852634533ba77720e36e93ebb1d0649490983db0a9dfea23fd`
- `PySide6/Qt6Qml.dll` — 5,369,144 bytes — `957b99622ba20133757d44bc5d290afc2b0170cac7783aa65436fd1f77844cbf`
- `PySide6/Qt6QmlMeta.dll` — 157,496 bytes — `a7952036f322034c40b0a35d459fdeea588734f23e9539754f7a3b7af0e5f031`
- `PySide6/Qt6QmlModels.dll` — 1,013,560 bytes — `652c0a5c68e6c64f4fa45459b25949d5bd362ab06dc6eeb9af646ebb443cd173`
- `PySide6/Qt6QmlWorkerScript.dll` — 78,648 bytes — `52bba466373c30cdd8895bd358cfd05100911b751847b771805bb8ce46522296`
- `PySide6/Qt6Quick.dll` — 6,717,240 bytes — `7817eefa478ee1372fabe60a59de433fb24b225f4227db7d46894a9835928e56`
- `PySide6/Qt6QuickWidgets.dll` — 132,920 bytes — `64a88246d6c946228d03e42b3a718a1d98d37898ed3ca62bed07bdc796a3d1bd`
- `PySide6/Qt6Svg.dll` — 609,592 bytes — `503533ea63d81c49a75edbb792bc05ca95184f7cc7dc1b957652ebe261633b72`
- `PySide6/Qt6Widgets.dll` — 6,488,376 bytes — `2cc6d2221d25d95c2571baabf6afbf7f014f2831e38939f1a206883db264ac76`
- `PySide6/QtCore.pyd` — 3,518,776 bytes — `ecc4112cb22e01739b93020a0a6ffb2e518abb8e743fa32aacc4b8ca0205e1ea`
- `PySide6/QtGui.pyd` — 3,940,664 bytes — `e777a631975e6b0af4cab322ac8b36a9cc635c6935d158e208c1888cdadc2653`
- `PySide6/QtNetwork.pyd` — 1,040,184 bytes — `9253c448f5a0859e0bb9d857bd564695b0a398093ef9cf577512e0a7f30fa4a3`
- `PySide6/QtPrintSupport.pyd` — 281,912 bytes — `ff6eec5ee8c9f4b07b67c30bdbd948a4c93c8a9b82ab4d1f3c831ae814d5108f`
- `PySide6/QtWidgets.pyd` — 4,910,904 bytes — `1421084e9bd8423ba39b218ad7c5666515b517ec322580fc6dd94959dbe5581b`
- `PySide6/VCRUNTIME140.dll` — 116,024 bytes — `656637d48fd0a54d07dbde30db0a0c95fd78b6f5f14f152608e98fc437d5b4bf`
- `PySide6/VCRUNTIME140_1.dll` — 41,272 bytes — `8340fe33fa8de1a3173676bdaec686746affb8e6082d3b7201b2dc7492c0d552`
- `PySide6/opengl32sw.dll` — 20,639,544 bytes — `f1bc949f81f758f4c22357cf157e30409caf104d3c6b7293c15bd27c79434b9b`
- `PySide6/plugins/generic/qtuiotouchplugin.dll` — 101,176 bytes — `f4ff303109c8abe1328715133c096d9e6d658726b0f0045ac8d76dac119749af`
- `PySide6/plugins/iconengines/qsvgicon.dll` — 72,504 bytes — `a6e0966c300aff1be7c24c3e15d0147b6c6febab4b04e6496d5a795b7398bcf7`
- `PySide6/plugins/imageformats/qgif.dll` — 45,368 bytes — `b85f6ca86f7aaee4399a74b479a6e5db0a89fc3fd65aad3e4d90a3efe5ca07f9`
- `PySide6/plugins/imageformats/qicns.dll` — 56,632 bytes — `3c5e10b58dea33c3e0ef560d579dea95f90cab0ebbd129b50aff59b0062230a9`
- `PySide6/plugins/imageformats/qico.dll` — 46,392 bytes — `10c3cdab01620d0aeff37cec3ecd31426524c2419caf34d0e005539720ef4e86`
- `PySide6/plugins/imageformats/qjpeg.dll` — 592,184 bytes — `7ba4675b056c0ffe6bc71d64287fd84a85bf5cf806f7c2f3263af092d1b661cf`
- `PySide6/plugins/imageformats/qsvg.dll` — 39,736 bytes — `77ac199821d7f4d458c266bdddf39e1df61d41215dd2bd8134a7d41769e6a452`
- `PySide6/plugins/imageformats/qtga.dll` — 38,712 bytes — `526dd436293ebdd777e9864b5df0cea2606102788784aab1dd7fec6a64681f6f`
- `PySide6/plugins/imageformats/qtiff.dll` — 991,544 bytes — `b467060b22942e7dc2a4dd94d16f135cbf74067c55478e79ab116a64c12c21b3`
- `PySide6/plugins/imageformats/qwbmp.dll` — 36,664 bytes — `ae7386d7cc402c500ba3142fb1f671cfab8a0470ae1d2a057c4757d44c59a661`
- `PySide6/plugins/imageformats/qwebp.dll` — 565,048 bytes — `0cc2bfaeb94bbb7bfafade139b30074c3c7dea233d9f3d1f026dafa38b83564b`
- `PySide6/plugins/networkinformation/qnetworklistmanager.dll` — 79,160 bytes — `0e549c5d1ae0aeeabd8da9939f33bae21f8a7193a9cf4fdcc3bb30ad9cee996e`
- `PySide6/plugins/platforms/qdirect2d.dll` — 1,083,704 bytes — `1cdf49297db22d76b52794272bd0ed3a0bd3a1ccbe3430bf47d09569da610772`
- `PySide6/plugins/platforms/qminimal.dll` — 62,264 bytes — `4786e50b37427519598d2fbd4657e0023cced2041fd6023c811a5c15151fc347`
- `PySide6/plugins/platforms/qoffscreen.dll` — 111,416 bytes — `a5db827c70745f2c48f100a2077374fb0e7bdecb94d18c4abd19297810cfe070`
- `PySide6/plugins/platforms/qwindows.dll` — 1,004,344 bytes — `876b67dfb5157bd3193c4a7827d71bb5a80a1d9ebf9ac6b81347a17a2a3eecdc`
- `PySide6/plugins/styles/qmodernwindowsstyle.dll` — 240,440 bytes — `34c07709cdf0cbfd2192d02a2fcc4b0e1a298cfb77f2ae6cbd5611e2ac902358`
- `PySide6/plugins/tls/qcertonlybackend.dll` — 103,736 bytes — `6cbcb3a2a96f0faa800b5f8ad72a0d20b954221b5e4abcf01ef2cea0c124177d`
- `PySide6/plugins/tls/qopensslbackend.dll` — 315,192 bytes — `2a4a8c00de0c475415d8a8c4f34e66d2e16a92e63641f9c25c047f879ac19a8e`
- `PySide6/plugins/tls/qschannelbackend.dll` — 244,536 bytes — `f516af5fc205612431183f868734fa063567a7f862a5bc2d8e99b24d0f690680`
- `PySide6/pyside6.abi3.dll` — 261,944 bytes — `13b84605e0f3f40d63d628040430d0417a8e5482a07b463acbdd93df23a85773`
- `PySide6/resources/icudtl.dat` — 10,467,680 bytes — `5070de99fbd8a48378543511fb7a072f85bf36f94b4f4e1d420d54be1435d6f1`
- `PySide6/translations/qt_en.qm` — 33 bytes — `494ac9a2b2cb2fdeced353f4a9f898ed8dcf616e9bc667438c62681e3f7f79cf`
- `PySide6/translations/qt_help_en.qm` — 33 bytes — `494ac9a2b2cb2fdeced353f4a9f898ed8dcf616e9bc667438c62681e3f7f79cf`
- `PySide6/translations/qt_help_zh_CN.qm` — 5,115 bytes — `e256d1f6034a5a5521c62f129f91731216e474f71e1d9caea3d3dcb11b670deb`
- `PySide6/translations/qt_zh_CN.qm` — 99 bytes — `c0e29d32c9540a7e78643b74214e633c56f6ab11f018e516629f2c11b1fb09fc`
- `PySide6/translations/qtbase_en.qm` — 33 bytes — `494ac9a2b2cb2fdeced353f4a9f898ed8dcf616e9bc667438c62681e3f7f79cf`
- `PySide6/translations/qtbase_zh_CN.qm` — 147,222 bytes — `0481a9b92a6f0578400e960a7d5ee70217a6a450eaf7f98b7d32b8dbd0d58616`
- `PySide6/translations/qtdeclarative_en.qm` — 33 bytes — `494ac9a2b2cb2fdeced353f4a9f898ed8dcf616e9bc667438c62681e3f7f79cf`
- `PySide6/translations/qtdeclarative_zh_CN.qm` — 63,614 bytes — `5a194172014b9615e405e2a5b478438a9ca685143c61194e19dcae720c020802`

**pyside6_webengine-6.12.1.140.dist-info** — 14 个文件 / 210,841,857 字节，与 venv-clean 同名发行版文件逐字节一致。

- `PySide6/Qt6WebEngineCore.dll` — 204,218,168 bytes — `c85ad4183f1bbca3bd8da16e89a156c4e47e1ed1485b4a4ef755dde0917a61c9`
- `PySide6/Qt6WebEngineWidgets.dll` — 186,168 bytes — `84f9d87c2ac8098b27e52c04f7f30c504a75941ec1450f3a83bc03cc3ec4ea96`
- `PySide6/QtWebEngineCore.pyd` — 531,256 bytes — `cfa873faff2adf82af9b8857f5c78ed57f717214ae4e4fc3dfad55fe1f40fa07`
- `PySide6/QtWebEngineProcess.exe` — 802,104 bytes — `807dcd3939338265fa2b569c1706273c2c13476ad6fe92826aa6de63b06867ff`
- `PySide6/QtWebEngineWidgets.pyd` — 133,432 bytes — `78c83641a7a1431b2a8eb17816ebb9c73ea5aec0f0c1884847fae547bb08f9c0`
- `PySide6/resources/qtwebengine_resources.pak` — 2,268,488 bytes — `2c2b2927269ccfa299bfba88bfb43915bdc305f4f08443116292db3938c338ab`
- `PySide6/resources/qtwebengine_resources_100p.pak` — 151,129 bytes — `92ce86175f403820f3d8c7aedd0e875ea16de44c1407aa1c4fd05c0d8ac2767f`
- `PySide6/resources/qtwebengine_resources_200p.pak` — 195,817 bytes — `8ea74bd87e90b76a3645e947c79a00e1c4b1aba5d11878c5be82c944b67224e7`
- `PySide6/resources/v8_context_snapshot.bin` — 694,465 bytes — `a24009cfc5ee85bde183ff591382f1bd123aacb88d90f240e94bea489b1c50f8`
- `PySide6/translations/qtwebengine_en.qm` — 33 bytes — `494ac9a2b2cb2fdeced353f4a9f898ed8dcf616e9bc667438c62681e3f7f79cf`
- `PySide6/translations/qtwebengine_locales/en-GB.pak` — 544,729 bytes — `3c60c21035f23fa80d75a02eb846fe9dddb45a7c47e570ae22925123935ea7d6`
- `PySide6/translations/qtwebengine_locales/en-US.pak` — 550,316 bytes — `3d3967a20a78e66e73bd5293f431e8cd2f08a3275594d9e8aaa998e4b42e6e13`
- `PySide6/translations/qtwebengine_locales/zh-CN.pak` — 556,019 bytes — `6686ff701e473c5c76f5f1a0b6bee41fa2928f98548903e2627238894ee24414`
- `PySide6/translations/qtwebengine_zh_CN.qm` — 9,733 bytes — `7bb6a9681ac9a2937cf65eb909ac9fdeed79cd06ead6903f4a00cf7403c8856c`

**pywin32-312.dist-info** — 11 个文件 / 2,518,016 字节，与 venv-clean 同名发行版文件逐字节一致。

- `pythonwin/win32ui.pyd` — 1,027,584 bytes — `1fc9f8875056b175077ed04e7d93599f58b3cff80bd2077f5f8c8aaa144ab833`
- `pywin32_system32/pythoncom312.dll` — 690,688 bytes — `18e5d69b62110f48da01842f9ddfd99d06cc561f0866371714ec6534fcb4e5ec`
- `pywin32_system32/pywintypes312.dll` — 136,192 bytes — `9bd7f8c39a84d7b1ea43bfcd33c04631c60f4ff28167e82bb21987cc1c353766`
- `win32/_win32sysloader.pyd` — 15,872 bytes — `db277aae2b8417dbd01435a8691cc74707f6699ae3199e1b205f609cefa5ad24`
- `win32/win32api.pyd` — 138,752 bytes — `8e09d7aa57dc33b663afd219fab21b6a70e9d98cc74a044df4d6cd94799d98c2`
- `win32/win32event.pyd` — 30,208 bytes — `a6b896456443447a663fe25783dfa95929dc8ade8d7970fd78d3b4e65100371e`
- `win32/win32file.pyd` — 142,848 bytes — `359ef2dc11546f619a9ac53c01a399d621c093b7cfc843fb9d7b211d0b15e103`
- `win32/win32gui.pyd` — 223,232 bytes — `f468a03be44633fdeabc08b4a9f8b135f9e31d74b935f85631c23c7fbb9367fa`
- `win32/win32pdh.pyd` — 33,792 bytes — `653c4424eb62bba350b920d2ddedfaa3e4cc1b132a52b34dc9fc37aed619a2a2`
- `win32/win32process.pyd` — 53,760 bytes — `6d02ff9b22afa97bdb26d99454462a612848efdc3d0beb54cea2b4912d07a14c`
- `win32/win32trace.pyd` — 25,088 bytes — `3dd640518a4fb1084cfc38a0e312b87ff1b0b0a74535e320bb9936441b9ed8ca`

**pyyaml-6.0.5.dist-info** — 1 个文件 / 252,416 字节，与 venv-clean 同名发行版文件逐字节一致。

- `yaml/_yaml.cp312-win_amd64.pyd` — 252,416 bytes — `6d77b68020d9af2c4643e9fada99d46fa1ad8da4228805db182b19837e1d8fc7`

**rapidocr_onnxruntime-1.4.4.dist-info** — 31 个文件 / 16,277,249 字节，与 venv-clean 同名发行版文件逐字节一致。

- `rapidocr_onnxruntime-1.4.4.dist-info/INSTALLER` — 4 bytes — `ceebae7b8927a3227e5303cf5e0f1f7b34bb542ad7250ac03fbcde36ec2f1508`
- `rapidocr_onnxruntime-1.4.4.dist-info/METADATA` — 1,264 bytes — `1ac15bed7c7fb77d3fac58c2aba0a4d3e2da48de5c65badd3503900acebcf1df`
- `rapidocr_onnxruntime-1.4.4.dist-info/RECORD` — 4,608 bytes — `c1e4aec36134ebc792bdc549ff68ea1362eabd345f645eb28526fc0ff90e0a8d`
- `rapidocr_onnxruntime-1.4.4.dist-info/REQUESTED` — 0 bytes — `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- `rapidocr_onnxruntime-1.4.4.dist-info/WHEEL` — 92 bytes — `b59a1e1a3b56c5645f769944ec4ddde3954f94b3509ef6ca8989f1ee0c00cbc0`
- `rapidocr_onnxruntime-1.4.4.dist-info/entry_points.txt` — 72 bytes — `b67da401ac093d142470cb61c3f9fbc484c635c022a67ff3629a6ed8b24ab17b`
- `rapidocr_onnxruntime-1.4.4.dist-info/top_level.txt` — 21 bytes — `c2eabcaf5c3656287e8d066e4bd33fbbe66a24a7f3390125942ebc56697c2a88`
- `rapidocr_onnxruntime/__init__.py` — 143 bytes — `25e7859135d306af5eb626086e2211a9b4da01cff1327beb0fb2298dcba33a51`
- `rapidocr_onnxruntime/cal_rec_boxes/__init__.py` — 104 bytes — `485d5bca0cd84c80ea4576ff4ed5e906828851b287c581c746a9a272a7ce945c`
- `rapidocr_onnxruntime/cal_rec_boxes/main.py` — 10,493 bytes — `d7cf9cb01f189a873cef9897150e379085608f9908a7288857ea2599ff7eee76`
- `rapidocr_onnxruntime/ch_ppocr_cls/__init__.py` — 111 bytes — `aeaf19b49fb6b5a361547544e7cb98972dd0b6756e9ad320d9fe7008891ae9b2`
- `rapidocr_onnxruntime/ch_ppocr_cls/text_cls.py` — 4,229 bytes — `ead555ddeb7a8a0da067f4d2f9e2760e93db9e46d906888e0522277dda6620c8`
- `rapidocr_onnxruntime/ch_ppocr_cls/utils.py` — 1,025 bytes — `a6d3debaaf21b092731b20a249b816512070b8e932db7b0f15d5536dcda2328a`
- `rapidocr_onnxruntime/ch_ppocr_det/__init__.py` — 112 bytes — `8f33f181e76809c609ead8f5d44afed1e83f74e752239c0f30ca961fdf152e63`
- `rapidocr_onnxruntime/ch_ppocr_det/text_detect.py` — 4,556 bytes — `fc9d63ba47940d3e5bfefe6738f310b583cd4de4708fefe114fce11236f2c199`
- `rapidocr_onnxruntime/ch_ppocr_det/utils.py` — 7,930 bytes — `0b3405390c37c7d6f0c9c7099eeec36b050b8e0dee7659fbd82a73bcbd265cd0`
- `rapidocr_onnxruntime/ch_ppocr_rec/__init__.py` — 117 bytes — `989f6e9e87508f91cdfc496c7c4ef7580bbb6cc1a0f87a90e139029d10970de0`
- `rapidocr_onnxruntime/ch_ppocr_rec/text_recognize.py` — 4,700 bytes — `48d8656d11403d09b2ed32b65a686906b9502ca1a4e16a3934d91b35129d032a`
- `rapidocr_onnxruntime/ch_ppocr_rec/utils.py` — 6,907 bytes — `4a1dc2e8602d12374b12124bbe99a1b42080d72a337799760beaf0d51a32ca90`
- `rapidocr_onnxruntime/config.yaml` — 1,221 bytes — `bf94a1da4cba828e67b1d61e27cee14d9e7da27c9f272e04048a17e41ae97332`
- `rapidocr_onnxruntime/main.py` — 12,799 bytes — `156c49e683fddd26f04280f391f882b857a74d2f020497870f7dd8d850ed5a2c`
- `rapidocr_onnxruntime/models/ch_PP-OCRv4_det_infer.onnx` — 4,745,517 bytes — `d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9`
- `rapidocr_onnxruntime/models/ch_PP-OCRv4_rec_infer.onnx` — 10,857,958 bytes — `48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b`
- `rapidocr_onnxruntime/models/ch_ppocr_mobile_v2.0_cls_infer.onnx` — 585,532 bytes — `e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c`
- `rapidocr_onnxruntime/utils/__init__.py` — 619 bytes — `2623808f8f540452cc02951858cb65ef5dacd615b5409ec6c970bc375b1f946d`
- `rapidocr_onnxruntime/utils/infer_engine.py` — 8,152 bytes — `3e402c95026ab793533b0de296b0b7e897ad50618d089b2b2214bd90833c3f29`
- `rapidocr_onnxruntime/utils/load_image.py` — 3,755 bytes — `2335171bf0574b56fc4d6d7261bd9bf0dc955db6cec3b5aaf060d345256e65a4`
- `rapidocr_onnxruntime/utils/logger.py` — 510 bytes — `2efcad9f0f7afb77c6734d9ec2fcce60f3045b3e6ce7e4752f69ed9e1e647f17`
- `rapidocr_onnxruntime/utils/parse_parameters.py` — 7,476 bytes — `a59078f844649e9b08638345a32cd3981a27fd731f4f844a1155f850cb7a6c9e`
- `rapidocr_onnxruntime/utils/process_img.py` — 2,145 bytes — `c54bfd7cb592e40c7be9042fce4a40e5fa5359e8c11a26c3492534065f42f236`
- `rapidocr_onnxruntime/utils/vis_res.py` — 5,077 bytes — `5225cfd945fd99968cfe2883960949e043d760a8d0dab92ec912e98b01e42205`

**shapely-2.2.0.dist-info** — 6 个文件 / 4,139,368 字节，与 venv-clean 同名发行版文件逐字节一致。

- `Shapely.libs/geos-bf067cd6ff74ee0ad5f3ff52c7ef08c9.dll` — 2,627,584 bytes — `0948bdb5c70b82e5055b55e9419b78d68372b1d0ec877277fa6e79276f6299b9`
- `Shapely.libs/geos_c-6dd9fd915eef8a7928285416bef1e666.dll` — 501,760 bytes — `6e65985b30831761887de3217853a720147626b18cb41668cd2bdc43d1bcded1`
- `Shapely.libs/msvcp140-0fa7eb792d3fbcf2233e4ea47e9144b9.dll` — 557,416 bytes — `0fa7eb792d3fbcf2233e4ea47e9144b9b1309ba8ed5d4731a72fffa8f4f556d6`
- `shapely/_geometry_helpers.cp312-win_amd64.pyd` — 234,496 bytes — `707cb47e19233d313681192f086b22268e72b98adcc21c41e131891c51569180`
- `shapely/_geos.cp312-win_amd64.pyd` — 51,200 bytes — `5de4fb9704e89549eab873cc7b0e92b49e602d407f61d8eb8d2575a67edd83cd`
- `shapely/lib.cp312-win_amd64.pyd` — 166,912 bytes — `13aa4a38abab3e313cd42704e258bbc40cb2a68b6820224b9508708d7863ae85`

**shiboken6-6.12.1.dist-info** — 6 个文件 / 1,168,720 字节，与 venv-clean 同名发行版文件逐字节一致。

- `shiboken6/MSVCP140.dll` — 549,176 bytes — `2fb24e1c0f24b4f151a9b1675438050f5c7e5e7c136d00405b49e94f1deead8a`
- `shiboken6/MSVCP140_1.dll` — 27,448 bytes — `9be10e9f6e97e16a0d8ab85dce76fa27e46ddb3a841eb01f9ad6314c8fe01a01`
- `shiboken6/Shiboken.pyd` — 33,080 bytes — `b2b93e18a3f2ffe36dba31a3449de30fe49cd9daafe308eaa84afe75a06c6394`
- `shiboken6/VCRUNTIME140.dll` — 116,024 bytes — `4e58698afb96bdb81a954f55861238577331da333c0bcfdbb0b8b5d5bd722f7b`
- `shiboken6/VCRUNTIME140_1.dll` — 41,272 bytes — `55261fe7c673bcbe4e0623f798bac4e45f2187f44387a8c2bf3208a3402e99e6`
- `shiboken6/shiboken6.abi3.dll` — 401,720 bytes — `64634a0f9591481a8ff4ec218d6fa42c1d9712906a8cf6bdd5a419d42469885b`

## 3. 非 pip 组件与候选证据

### CPython runtime and bundled native dependencies (`python-runtime`)

- 版本/标识：3.12.10。
- 角色：python312.dll/python3.dll、16 个顶层 .pyd（含 pyexpat/select/unicodedata/_wmi 等）、libcrypto-3.dll、libssl-3.dll、libffi-8.dll 与 PyInstaller 生成的 base_library.zip，共 22 个 _internal 文件。
- 许可索引：PSF-2.0 及归档 LICENSE.txt 所载历史许可；OpenSSL 3.0.16；zlib/expat 补充原文保留自先前运行时证据。
- 说明：python312.dll 与 D:\Python312\python312.dll SHA-256 相同；PE ProductVersion：python312.dll/OpenSSL 3.0.16/Qt 等见 manifest；候选未运行。归档 LICENSE.txt 与 D:\Python312\LICENSE.txt 一致。未逐符号枚举静态库。
- 关联许可文本：[`licenses/python/LICENSE.txt`](python/LICENSE.txt)、[`licenses/python/OpenSSL-3.0.16-LICENSE.txt`](python/OpenSSL-3.0.16-LICENSE.txt)、[`licenses/python/zlib-1.3.1-LICENSE.txt`](python/zlib-1.3.1-LICENSE.txt)、[`licenses/python/expat-2.7.1-COPYING.txt`](python/expat-2.7.1-COPYING.txt)。
- 逐文件字节/SHA-256：见 `manifest.json` 的 `other_bundled_software[id=python-runtime].bundle_files`。

### Microsoft Visual C++ runtime DLL copies (`microsoft-vc-runtime`)

- 版本/标识：multiple PE/file versions; see bundle_files。
- 角色：14 份 MSVC 运行库副本：_internal 根 3 份、PySide6 5 份、shiboken6 4 份、numpy.libs 1 份哈希名、Shapely.libs 1 份哈希名。
- 许可索引：Microsoft 再分发条款；仓库未附 Microsoft 许可全文，未核实每份再分发资格。
- 说明：其中 11 份与 venv-clean wheel 中文件逐字节一致，根目录 3 份未匹配 D:\Python312 或 venv-clean；不应由周围开源组件许可推定为已覆盖。
- 预裁候选实测证据文件：14 个。
  - `PySide6/MSVCP140.dll`
  - `PySide6/MSVCP140_1.dll`
  - `PySide6/MSVCP140_2.dll`
  - `PySide6/VCRUNTIME140.dll`
  - `PySide6/VCRUNTIME140_1.dll`
  - `Shapely.libs/msvcp140-0fa7eb792d3fbcf2233e4ea47e9144b9.dll`
  - `msvcp140.dll`
  - `numpy.libs/msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll`
  - `shiboken6/MSVCP140.dll`
  - `shiboken6/MSVCP140_1.dll`
  - `shiboken6/VCRUNTIME140.dll`
  - `shiboken6/VCRUNTIME140_1.dll`
  - `vcruntime140.dll`
  - `vcruntime140_1.dll`
- 逐文件字节/SHA-256：见 `manifest.json` 的 `other_bundled_software[id=microsoft-vc-runtime].bundle_files`。

### qwebchannel.js (Qt WebChannel JavaScript client) (`qwebchannel-js`)

- 版本/标识：source header: Copyright (C) 2016 The Qt Company Ltd. / Klaralvdalens Datakonsult AB; no version in file。
- 角色：本地 HTML 前端加载的 WebChannel JS 传输层
- 许可索引：SPDX header: LicenseRef-Qt-Commercial OR LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only
- 说明：随包源码，非 pip 组件，不在 PySide wheel 归属表；遵循 Qt 许可选项与限制。
- 预裁候选实测证据文件：1 个。
  - `web/qwebchannel.js`
- 关联许可文本：[`licenses/qt/LGPL-3.0-only.txt`](qt/LGPL-3.0-only.txt)、[`licenses/qt/GPL-3.0-only.txt`](qt/GPL-3.0-only.txt)、[`licenses/qt/GPL-2.0-only.txt`](qt/GPL-2.0-only.txt)、[`licenses/qt/LicenseRef-Qt-Commercial.txt`](qt/LicenseRef-Qt-Commercial.txt)。
- 逐文件字节/SHA-256：见 `manifest.json` 的 `other_bundled_software[id=qwebchannel-js].bundle_files`。

### vgamepad 0.2.0 vendored runtime package subset (`vgamepad-vendored-source`)

- 状态：`planned_runtime_subset_not_yet_measured`。
- 版本/标识：0.2.0 (PKG-INFO)。
- 角色：应用由 sc/gp.py 将 vendor/vgamepad-0.2.0 插入 sys.path 并导入。按 lead 的 v1 打包计划，v1 发布包仅保留运行时 vgamepad 包、ViGEmClient x64/x86 与 LICENSE；仓库 vendor 继续保留完整源码/测试/元数据供参考。只读检查的预裁候选仍含旧的整目录副本，v1 实际子集须在构建完成后实测。
- 许可索引：vgamepad MIT；vendor/vgamepad-0.2.0/LICENSE 与 vgamepad-0.2.0.dist-info/licenses/LICENSE 哈希一致。
- 说明：预裁候选目录 31 个文件；与仓库 vendor 目录相比仅多 5 个 __pycache__/*.pyc，其余逐字节一致。test/*.py 与 vigem/install/*.msi 不属于应用运行导入链；setup.py 的安装钩子才可能调用 msiexec，应用启动不调用 setup.py。v1 计划不随 setup/test/README/PKG-INFO/安装器等非运行文件，实际结果待复验。
- v1 计划保留：`vendor/vgamepad-0.2.0/vgamepad/（运行所需 Python 包）`、`vgamepad/win/vigem/client/x64/ViGEmClient.dll`、`vgamepad/win/vigem/client/x86/ViGEmClient.dll`、`LICENSE`。
- v1 计划不随包（仓库参考仍保留）：`setup.py`、`setup.cfg`、`pyproject.toml`、`PKG-INFO`、`README.md`、`test/`、`vgamepad.egg-info/`、`vgamepad/win/vigem/install/（MSI）`、`__pycache__/（不属必需运行时内容）`。
- 关联许可文本：[`licenses/python-packages/vgamepad-0.2.0/LICENSE`](python-packages/vgamepad-0.2.0/LICENSE)。
- 逐文件字节/SHA-256：见 `manifest.json` 的 `other_bundled_software[id=vgamepad-vendored-source].bundle_files`。

### ViGEmClient native DLLs (x64 and x86) (`vigem-client-dlls`)

- 版本/标识：PE FileVersion/ProductVersion 1.0.0.1; Copyright (C) 2017-2020 Nefarius Software Solutions e.U.。
- 角色：vendor/vgamepad 的 vgamepad.win.vigem_client 按架构加载的客户端 DLL（运行需要）
- 许可索引：上游 ViGEmClient master LICENSE 为 MIT（Benjamin Höglinger-Stelzer，2018）；未证明旧版 1.0.0.1 二进制和该 master 提交精确对应。
- 说明：vgamepad 的 MIT 不自动覆盖 Nefarius 二进制；上方上游原文保留。
- 预裁候选实测证据文件：2 个。
  - `vendor/vgamepad-0.2.0/vgamepad/win/vigem/client/x64/ViGEmClient.dll`
  - `vendor/vgamepad-0.2.0/vgamepad/win/vigem/client/x86/ViGEmClient.dll`
- 关联许可文本：[`licenses/vendor/ViGEmClient-master-LICENSE.txt`](vendor/ViGEmClient-master-LICENSE.txt)。
- 逐文件字节/SHA-256：见 `manifest.json` 的 `other_bundled_software[id=vigem-client-dlls].bundle_files`。

### ViGEmBus driver installers x64/x86 (MSI) — reference / expected absent from v1 (`vigem-bus-installers`)

- 状态：`planned_absent_from_v1_package_not_yet_measured`。
- 版本/标识：filename/PKG README v1.17.333; binary EULA/internal component audit not performed。
- 角色：预裁候选的整目录副本曾带入这两个 MSI；lead 的 v1 计划不随安装器，仓库 vendor 仅供参考。应用导入链不调用，仅 vgamepad setup.py 安装钩子可能调用 msiexec。
- 许可索引：上游 ViGEmBus tag v1.17.333.0 LICENSE 为 BSD-3-Clause；MSI 自带 EULA 与内嵌组件未审。
- 说明：该上游原文为归档参考；如果重新构建后的 v1 实际仍带 MSI，则 EULA/内嵌组件/分发授权风险继续适用。本轮仅做预裁候选哈希/存在性盘点，未执行安装器；未改 spec。
- 预裁候选实测证据文件：2 个。
  - `vendor/vgamepad-0.2.0/vgamepad/win/vigem/install/x64/ViGEmBusSetup_x64.msi`
  - `vendor/vgamepad-0.2.0/vgamepad/win/vigem/install/x86/ViGEmBusSetup_x86.msi`
- 关联许可文本：[`licenses/vendor/ViGEmBus-v1.17.333.0-LICENSE.txt`](vendor/ViGEmBus-v1.17.333.0-LICENSE.txt)。
- 逐文件字节/SHA-256：见 `manifest.json` 的 `other_bundled_software[id=vigem-bus-installers].bundle_files`。

### opengl32sw.dll (Qt software OpenGL fallback) (`opengl32sw`)

- 版本/标识：not identified in wheel metadata/SBOM。
- 角色：PySide6_Essentials 带入的软件 OpenGL 后备库（实际随包）
- 许可索引：未单独确认；可能与 Mesa 3D 有关，但 wheel 未给出可直接归档的独立许可原文。
- 说明：作为未决第三方二进制保留，不能仅凭 Qt LGPL 文本认定覆盖；见 gap。
- 预裁候选实测证据文件：1 个。
  - `PySide6/opengl32sw.dll`
- 逐文件字节/SHA-256：见 `manifest.json` 的 `other_bundled_software[id=opengl32sw].bundle_files`。

### OK-SP runtime HUD templates/model data subset (`oksp-ref`)

- 状态：`planned_runtime_subset_not_yet_measured`。
- 版本/标识：unknown; local snapshot, no release or license file。
- 角色：按 lead 的 v1 计划，发布包仅保留运行所需 5 个数据文件：combat_hud.npz、simple_hud.npz、tutorial_hud.npz、combat_model.json、red_model.json；仓库 vendor 仍保留完整 11 文件参考副本。预裁候选仍含 11 个文件。
- 许可索引：无许可授予证据；上游未发现明确许可；即使只随 5 个运行时数据/权重文件，权利仍未清。
- 说明：五份计划随包的运行时数据/权重仍需作者书面许可或移除；不能标为 MIT/Apache/开源可用。v1 实际子集须在构建完成后复验。
- v1 计划保留：`vendor/oksp_ref/combat_hud.npz`、`vendor/oksp_ref/simple_hud.npz`、`vendor/oksp_ref/tutorial_hud.npz`、`vendor/oksp_ref/combat_model.json`、`vendor/oksp_ref/red_model.json`。
- v1 计划不随包（仓库参考仍保留）：`vendor/oksp_ref/combat.py`、`vendor/oksp_ref/simple_combat.py`、`vendor/oksp_ref/test_defense.py`、`vendor/oksp_ref/CHANGELOG.md`、`vendor/oksp_ref/README.md`、`vendor/oksp_ref/使用说明.md`。
- 预裁候选实测证据文件：11 个。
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
- 逐文件字节/SHA-256：见 `manifest.json` 的 `other_bundled_software[id=oksp-ref].bundle_files`。

### 3.1 v1 vendor 范围（计划；尚未在重建包上实测）

- **vgamepad**：v1 发布包仅随运行所需的 `vgamepad` Python 包、`vgamepad/win/vigem/client/x64|x86/ViGEmClient.dll`、`LICENSE`。仓库 `vendor/vgamepad-0.2.0/` 保留完整参考副本，包括 `setup.py`、`setup.cfg`、`pyproject.toml`、`PKG-INFO`、`README.md`、`test/`、`vgamepad.egg-info/`、Linux 源码、ViGEmBus MSI 安装器及安装器可能生成的缓存。预裁候选是完整 31 文件的 vgamepad 目录，并比仓库多 5 个 `__pycache__/*.pyc`；计划裁剪后的实际文件清单待构建后复验。
- **OK-SP**：v1 发布包仅随运行所需 `combat_hud.npz`、`simple_hud.npz`、`tutorial_hud.npz`、`combat_model.json`、`red_model.json` 五个数据/权重文件；仓库 `vendor/oksp_ref/` 保留全部 11 文件参考副本（另含 `combat.py`、`simple_combat.py`、`test_defense.py`、`README.md`、`CHANGELOG.md`、`使用说明.md`），源码/说明不随 v1 包。预裁候选仍含 11 文件。**五个运行时文件仍未取得再分发许可。**
- 已确认运行导入链：`sc/gp.py` → `vendor/vgamepad-0.2.0` 的 `vgamepad` → `win.virtual_gamepad` → `win.vigem_client` → 按架构加载 `ViGEmClient.dll`。`test/*.py`、`setup.py`、MSI 不在该导入链；MSI 仅可能由 vgamepad `setup.py` 安装钩子调用，应用启动不调用。依据：[`sc/gp.py`](../sc/gp.py)、[`vgamepad/__init__.py`](../vendor/vgamepad-0.2.0/vgamepad/__init__.py)、[`win/virtual_gamepad.py`](../vendor/vgamepad-0.2.0/vgamepad/win/virtual_gamepad.py)、[`win/vigem_client.py`](../vendor/vgamepad-0.2.0/vgamepad/win/vigem_client.py)、[`setup.py`](../vendor/vgamepad-0.2.0/setup.py)。

## 4. 许可文本注册表（192 条：65 条非 HTML 文本 + 127 个官方 HTML，含 126 个 Qt WebEngine 第三方页面）

表中 `origin` 是取证来源；`installed_relative` 相对于所检查的 `site-packages`（`onnxruntime/LICENSE` 等为安装包根目录，其余多为 `*.dist-info/licenses/...`）。Qt 的 126 个页面由 `archive_path_shortening` 记录旧名映射与官方标题；官方索引未改名，126 个 href 均映射到短路径页面。

### 4.1 Qt WebEngine 官方第三方页面（126 个 HTML 快照）

- [`licenses/qt/qte3p/qte3p-abseil.html`](qt/qte3p/qte3p-abseil.html) — 27,934 bytes — SHA-256 `02eebeb58e56a960639078706041795e468564f39ee652f6159340b666705cef`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-abseil.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-abseil.html`
- [`licenses/qt/qte3p/qte3p-acorn-a-tiny-fast-javascript-parser-written-in.html`](qt/qte3p/qte3p-acorn-a-tiny-fast-javascript-parser-written-in.html) — 18,158 bytes — SHA-256 `babee5167a8d05f12af7c28808af2a9b9652e0c31a8c03bfb85efc5edd701bf9`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-acorn-a-tiny-fast-javascript-parser-written-in-javascript.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-acorn-a-tiny-fast-javascript-parser-written-in-javascript.html`
- [`licenses/qt/qte3p/qte3p-alliance-for-open-media-video-codec.html`](qt/qte3p/qte3p-alliance-for-open-media-video-codec.html) — 24,192 bytes — SHA-256 `8e6e51f1296c8a238b5e4ee547a3e351f463111bd530f5a7ed6b6ddb3cd8116f`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-alliance-for-open-media-video-codec.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-alliance-for-open-media-video-codec.html`
- [`licenses/qt/qte3p/qte3p-almost-native-graphics-layer-engine.html`](qt/qte3p/qte3p-almost-native-graphics-layer-engine.html) — 18,551 bytes — SHA-256 `c6ca26f790054bbe686ae0d862bb1c053a214ced79833c55635c32260cb43b6e`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-almost-native-graphics-layer-engine.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-almost-native-graphics-layer-engine.html`
- [`licenses/qt/qte3p/qte3p-android-explicit-synchronization.html`](qt/qte3p/qte3p-android-explicit-synchronization.html) — 28,077 bytes — SHA-256 `da7e7345895c810aeb046db0863c2ef74e399dde951049be633409bd1c4beb73`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-android-explicit-synchronization.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-android-explicit-synchronization.html`
- [`licenses/qt/qte3p/qte3p-anti-grain-geometry.html`](qt/qte3p/qte3p-anti-grain-geometry.html) — 17,242 bytes — SHA-256 `7cc2edf65e513b3f8b268e5b34b5ea5987cc79b310b2e2d2a6361fc088702aa3`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-anti-grain-geometry.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-anti-grain-geometry.html`
- [`licenses/qt/qte3p/qte3p-boringssl.html`](qt/qte3p/qte3p-boringssl.html) — 30,269 bytes — SHA-256 `74c946ea4af928fc5ed7f62f9d83b8c27d06267ae13f256df3406f57aa8b8c2f`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-boringssl.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-boringssl.html`
- [`licenses/qt/qte3p/qte3p-brotli.html`](qt/qte3p/qte3p-brotli.html) — 17,822 bytes — SHA-256 `a75ff87af2c187be0528b46daaa6a8c7abc37452441667cbc5e017712d430934`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-brotli.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-brotli.html`
- [`licenses/qt/qte3p/qte3p-c-big-interger-library.html`](qt/qte3p/qte3p-c-big-interger-library.html) — 20,322 bytes — SHA-256 `11698c1fa972f8ebc56b2cc3a88e4c907db99052b007efcbcde358eafe3a2215`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-c-big-interger-library.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-c-big-interger-library.html`
- [`licenses/qt/qte3p/qte3p-c-signal-slot-library.html`](qt/qte3p/qte3p-c-signal-slot-library.html) — 17,069 bytes — SHA-256 `ceff91bded51b35cc4daf472d1903363e36182576b1667b908ec8ca3c638a212`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-c-signal-slot-library.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-c-signal-slot-library.html`
- [`licenses/qt/qte3p/qte3p-chromium-global.html`](qt/qte3p/qte3p-chromium-global.html) — 19,228 bytes — SHA-256 `05109d0b9fc88b8478a360024340ed4a770a09d13090c8134009558342206dd6`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-chromium-global.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-chromium-global.html`
- [`licenses/qt/qte3p/qte3p-cityhash.html`](qt/qte3p/qte3p-cityhash.html) — 17,862 bytes — SHA-256 `a9e91d86887337c713bf05ee99ef691825df79a490b9e05b5affcf10823703fc`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-cityhash.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-cityhash.html`
- [`licenses/qt/qte3p/qte3p-codemirror-5.html`](qt/qte3p/qte3p-codemirror-5.html) — 17,904 bytes — SHA-256 `87c30482a79fb1afce6431bceead0b5b69564034dafca019868116f9fe866cbe`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-codemirror-5.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-codemirror-5.html`
- [`licenses/qt/qte3p/qte3p-codemirror-6.html`](qt/qte3p/qte3p-codemirror-6.html) — 17,914 bytes — SHA-256 `81e6e0cbdae9ed5b7b9ecd1486ce48a0c77c74b18cba3e0966e5738a13b24558`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-codemirror-6.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-codemirror-6.html`
- [`licenses/qt/qte3p/qte3p-compact-encoding-detection.html`](qt/qte3p/qte3p-compact-encoding-detection.html) — 28,057 bytes — SHA-256 `e0db039b21680da5254e36b23cf35111da9650d46e5fa063cf58817593d8698a`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-compact-encoding-detection.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-compact-encoding-detection.html`
- [`licenses/qt/qte3p/qte3p-compact-language-detector-v3.html`](qt/qte3p/qte3p-compact-language-detector-v3.html) — 28,600 bytes — SHA-256 `6ba0ba3e4777d997d1c3ef0418bfa2e771dad225c032a21750ac1f27747a410f`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-compact-language-detector-v3.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-compact-language-detector-v3.html`
- [`licenses/qt/qte3p/qte3p-cpuinfo.html`](qt/qte3p/qte3p-cpuinfo.html) — 18,161 bytes — SHA-256 `01c12ab8cae47e532d3b00d3a2f7997296c8812ff0325a023559de3d0ea00dd6`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-cpuinfo.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-cpuinfo.html`
- [`licenses/qt/qte3p/qte3p-crashpad.html`](qt/qte3p/qte3p-crashpad.html) — 27,938 bytes — SHA-256 `710892cdf8cdd5aa978c3eaed49781e37aee82c7d23cc136f63c728be586b98e`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-crashpad.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-crashpad.html`
- [`licenses/qt/qte3p/qte3p-crc32c.html`](qt/qte3p/qte3p-crc32c.html) — 18,189 bytes — SHA-256 `b979c428bb0ec2c319c5ccec7ff06506086e1c83879ae023c3e2a072af96becf`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-crc32c.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-crc32c.html`
- [`licenses/qt/qte3p/qte3p-csp-evaluator-core-library-a-tool-that-allows.html`](qt/qte3p/qte3p-csp-evaluator-core-library-a-tool-that-allows.html) — 28,752 bytes — SHA-256 `f7a2c75e31503db814c2860f747e30b641d483f48566b666672cb4ff0ab0e0f9`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-csp-evaluator-core-library-a-tool-that-allows-developers-to-check-if-a-content-security-policy-csp-serves-as-mitigation-against-xss-attacks.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-csp-evaluator-core-library-a-tool-that-allows-developers-to-check-if-a-content-security-policy-csp-serves-as-mitigation-against-xss-attacks.html`
- [`licenses/qt/qte3p/qte3p-d3.html`](qt/qte3p/qte3p-d3.html) — 17,419 bytes — SHA-256 `2931d49feb909b5d225191c73a04adbdf1739462bc3dcd58eb6b2a1cdb570e5a`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-d3.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-d3.html`
- [`licenses/qt/qte3p/qte3p-dav1d-is-an-av1-decoder-.html`](qt/qte3p/qte3p-dav1d-is-an-av1-decoder-.html) — 18,167 bytes — SHA-256 `ee581317afdc5e02aea0922df4f82e5142856ec42f568f2687335b93dcd074f0`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-dav1d-is-an-av1-decoder-.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-dav1d-is-an-av1-decoder-.html`
- [`licenses/qt/qte3p/qte3p-dawn.html`](qt/qte3p/qte3p-dawn.html) — 18,288 bytes — SHA-256 `27d37af92f98d6f77b9eb4e52a8e452c357fe3071ebe9b1cc08dff2afbe61e05`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-dawn.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-dawn.html`
- [`licenses/qt/qte3p/qte3p-devtools-frontend.html`](qt/qte3p/qte3p-devtools-frontend.html) — 18,382 bytes — SHA-256 `e9668869d108dbaa75c5d3bed2e0538fe43a2f9e02f5176fd7aca0af1e07e807`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-devtools-frontend.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-devtools-frontend.html`
- [`licenses/qt/qte3p/qte3p-dragonbox.html`](qt/qte3p/qte3p-dragonbox.html) — 18,102 bytes — SHA-256 `6667b10f1b48ebfc78fd37ae134113a3c1e886bc083741f8a66eab9d7c78bbd9`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-dragonbox.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-dragonbox.html`
- [`licenses/qt/qte3p/qte3p-emoji-segmenter.html`](qt/qte3p/qte3p-emoji-segmenter.html) — 27,995 bytes — SHA-256 `eb0c1c1fe64adedabcd043b30bf243a055254ba1ae1273194f6c42d6d48f03f1`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-emoji-segmenter.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-emoji-segmenter.html`
- [`licenses/qt/qte3p/qte3p-expat-xml-parser.html`](qt/qte3p/qte3p-expat-xml-parser.html) — 17,946 bytes — SHA-256 `bbc1f22f9eefdfe1218caf0881483ccdcabf6d548461979d2a3b88325083f11d`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-expat-xml-parser.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-expat-xml-parser.html`
- [`licenses/qt/qte3p/qte3p-fast-float.html`](qt/qte3p/qte3p-fast-float.html) — 17,848 bytes — SHA-256 `26a944f1cf794d2ffa72414870e811510c209aa5a50716344e47cc00ba4c8089`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fast-float.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fast-float.html`
- [`licenses/qt/qte3p/qte3p-ffmpeg.html`](qt/qte3p/qte3p-ffmpeg.html) — 65,568 bytes — SHA-256 `62172e627617a3f8affad4da29785f378b5758dcfe3f19f62574d8ed5a2af095`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ffmpeg.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ffmpeg.html`
- [`licenses/qt/qte3p/qte3p-fft.html`](qt/qte3p/qte3p-fft.html) — 17,833 bytes — SHA-256 `06d75fb4d04bf9aa92a086bd2cbcd024cf3fc9d8d9ec6e07d55eb0e98ff25f08`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fft.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fft.html`
- [`licenses/qt/qte3p/qte3p-fiat-crypto-synthesizing-correct-by-construction.html`](qt/qte3p/qte3p-fiat-crypto-synthesizing-correct-by-construction.html) — 17,850 bytes — SHA-256 `db55f89deee96a88dd3d15cfd91dc76a75e4c64d9054ad7707baf1b5d97f7744`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fiat-crypto-synthesizing-correct-by-construction-code-for-cryptographic-primitives.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fiat-crypto-synthesizing-correct-by-construction-code-for-cryptographic-primitives.html`
- [`licenses/qt/qte3p/qte3p-flac.html`](qt/qte3p/qte3p-flac.html) — 18,241 bytes — SHA-256 `16a5b38a908fce915192d0ee4d763e0572219982c412743770b4545d2d04b03f`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-flac.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-flac.html`
- [`licenses/qt/qte3p/qte3p-flatbuffers.html`](qt/qte3p/qte3p-flatbuffers.html) — 27,947 bytes — SHA-256 `0204e4af2992cc49751c8b17aa7382f97ccaf622524635582dd68ba01e643cc5`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-flatbuffers.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-flatbuffers.html`
- [`licenses/qt/qte3p/qte3p-fontconfig.html`](qt/qte3p/qte3p-fontconfig.html) — 25,643 bytes — SHA-256 `03dd2365763a12f5f0d6fe60903c784a8128db2393da06c60d594c46386c8e43`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fontconfig.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fontconfig.html`
- [`licenses/qt/qte3p/qte3p-fp16.html`](qt/qte3p/qte3p-fp16.html) — 17,886 bytes — SHA-256 `e458a1cf6fa3064a1642a17dab4570447f2a079bda5a1b6f23c108134e1486b8`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fp16.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-fp16.html`
- [`licenses/qt/qte3p/qte3p-general-purpose-fft-fast-fourier-cosine-sine.html`](qt/qte3p/qte3p-general-purpose-fft-fast-fourier-cosine-sine.html) — 17,356 bytes — SHA-256 `1be0d4b98ceaa301f319a792ff68458fb0335dc9ee6785baf9bd9fb1e0b796bf`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-general-purpose-fft-fast-fourier-cosine-sine-transform-package.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-general-purpose-fft-fast-fourier-cosine-sine-transform-package.html`
- [`licenses/qt/qte3p/qte3p-google-double-conversion.html`](qt/qte3p/qte3p-google-double-conversion.html) — 18,375 bytes — SHA-256 `28ec857dc79ee78fd2bf14f478ed326ebef01c310e63d10473bf4dfc9fd956a6`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-google-double-conversion.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-google-double-conversion.html`
- [`licenses/qt/qte3p/qte3p-google-glog-x27-s-symbolization-library.html`](qt/qte3p/qte3p-google-glog-x27-s-symbolization-library.html) — 18,498 bytes — SHA-256 `e252cbd0be410e1f6b5f77838605e35aa301b09aac63b1da3eb31d2b3fd4d9d7`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-google-glog-x27-s-symbolization-library.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-google-glog-x27-s-symbolization-library.html`
- [`licenses/qt/qte3p/qte3p-harfbuzz.html`](qt/qte3p/qte3p-harfbuzz.html) — 18,723 bytes — SHA-256 `391aaac27dabbe055165efa173e7a215e1783f718d70911e6b3d4fd808c2457d`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-harfbuzz.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-harfbuzz.html`
- [`licenses/qt/qte3p/qte3p-headers-for-the-windows-10-webauthn-api-webauthn.html`](qt/qte3p/qte3p-headers-for-the-windows-10-webauthn-api-webauthn.html) — 18,124 bytes — SHA-256 `5c6cd240c49c39388271366634ace938b1f0947f92748ea390648ae88dbe94b5`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-headers-for-the-windows-10-webauthn-api-webauthn-dll.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-headers-for-the-windows-10-webauthn-api-webauthn-dll.html`
- [`licenses/qt/qte3p/qte3p-highway-c-library-for-simd.html`](qt/qte3p/qte3p-highway-c-library-for-simd.html) — 28,064 bytes — SHA-256 `dabcae86efbc6b45d0f9d071441e146af204b7f99193d702eaa237016e48cc8c`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-highway-c-library-for-simd.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-highway-c-library-for-simd.html`
- [`licenses/qt/qte3p/qte3p-hunspell.html`](qt/qte3p/qte3p-hunspell.html) — 43,255 bytes — SHA-256 `8ba111537fb924a1e1eed6cfe7973f55d1d94fc8faeed126538e3952a55cedb8`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-hunspell.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-hunspell.html`
- [`licenses/qt/qte3p/qte3p-icu.html`](qt/qte3p/qte3p-icu.html) — 44,905 bytes — SHA-256 `7f3d86edcde06e37a6887a2bfac38e36195ecaf11677f9ce8904f1562abad00a`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-icu.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-icu.html`
- [`licenses/qt/qte3p/qte3p-implementation-of-webdriver-bidi-standard.html`](qt/qte3p/qte3p-implementation-of-webdriver-bidi-standard.html) — 28,172 bytes — SHA-256 `1dfcd5cfd74bc8cb72d66bb8d2f5f0c58a0f4fc99693ccb4cb83c5796ba80d92`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-implementation-of-webdriver-bidi-standard.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-implementation-of-webdriver-bidi-standard.html`
- [`licenses/qt/qte3p/qte3p-in-line-a-law-and-u-law-conversion-routines.html`](qt/qte3p/qte3p-in-line-a-law-and-u-law-conversion-routines.html) — 17,393 bytes — SHA-256 `8196a530d34dae82e67bf269faadd3b8b2d823e8619d13fd0b5ad75e8717804d`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-in-line-a-law-and-u-law-conversion-routines.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-in-line-a-law-and-u-law-conversion-routines.html`
- [`licenses/qt/qte3p/qte3p-ink-stroke-modeler.html`](qt/qte3p/qte3p-ink-stroke-modeler.html) — 28,012 bytes — SHA-256 `609966054683693abfe79ba41b72a1ca2b1f4bd04915ed53b705e08f551364b5`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ink-stroke-modeler.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ink-stroke-modeler.html`
- [`licenses/qt/qte3p/qte3p-ink.html`](qt/qte3p/qte3p-ink.html) — 27,911 bytes — SHA-256 `f88f45c267a3c1cf66b82e35347b4b2293036014b69663906df7cb034c5398d4`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ink.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ink.html`
- [`licenses/qt/qte3p/qte3p-inspector-protocol.html`](qt/qte3p/qte3p-inspector-protocol.html) — 18,386 bytes — SHA-256 `420dbeb43dc26a37debf41ee61fe2bdfcb9879a5b69edd4e8716a15eb30dabca`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-inspector-protocol.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-inspector-protocol.html`
- [`licenses/qt/qte3p/qte3p-intl-messageformat.html`](qt/qte3p/qte3p-intl-messageformat.html) — 18,365 bytes — SHA-256 `8b0bcf10cd156f7e5f6db64a94e11c429f7277fa0add1061209303d2d1a29336`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-intl-messageformat.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-intl-messageformat.html`
- [`licenses/qt/qte3p/qte3p-ipcz.html`](qt/qte3p/qte3p-ipcz.html) — 18,275 bytes — SHA-256 `6f0d7baf0eeccd083e8f8a1b69ef864975d91bb1b4af0996436dc4befc6529f7`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ipcz.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ipcz.html`
- [`licenses/qt/qte3p/qte3p-json5.html`](qt/qte3p/qte3p-json5.html) — 17,875 bytes — SHA-256 `fdf80ecec79af61bafcb7af3f489a5829c66cacf6277b888578c599911be61b7`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-json5.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-json5.html`
- [`licenses/qt/qte3p/qte3p-jsoncpp.html`](qt/qte3p/qte3p-jsoncpp.html) — 19,445 bytes — SHA-256 `052a1a89f7a1fe0f511bbe1bd46bbec3be251b53aba1bb433e08db2fd6057179`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-jsoncpp.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-jsoncpp.html`
- [`licenses/qt/qte3p/qte3p-legacy-javascript.html`](qt/qte3p/qte3p-legacy-javascript.html) — 28,037 bytes — SHA-256 `34ec3bd624f304c7754d5d2649e81151858a28bc0ea7ebe74e0787cf2555152b`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-legacy-javascript.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-legacy-javascript.html`
- [`licenses/qt/qte3p/qte3p-leveldb-a-fast-persistent-key-value-store.html`](qt/qte3p/qte3p-leveldb-a-fast-persistent-key-value-store.html) — 18,433 bytes — SHA-256 `59a52c9fd0d3f78d866622780e35b8c10cfaf9d7cce86361e6fa51b58090e269`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-leveldb-a-fast-persistent-key-value-store.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-leveldb-a-fast-persistent-key-value-store.html`
- [`licenses/qt/qte3p/qte3p-libaddressinput.html`](qt/qte3p/qte3p-libaddressinput.html) — 27,991 bytes — SHA-256 `c179f6db4d315d8ed2ff91aaebf3f2132d6576b71574409cf20b0b3f0643f380`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libaddressinput.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libaddressinput.html`
- [`licenses/qt/qte3p/qte3p-libavif---library-for-encoding-and-decoding-avif.html`](qt/qte3p/qte3p-libavif---library-for-encoding-and-decoding-avif.html) — 38,025 bytes — SHA-256 `2bbb29a203437a925e61cf68ea428b9080dc3d9cfc809021ff25eddbf4f2c075`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libavif---library-for-encoding-and-decoding-avif-files.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libavif---library-for-encoding-and-decoding-avif-files.html`
- [`licenses/qt/qte3p/qte3p-libgav1.html`](qt/qte3p/qte3p-libgav1.html) — 27,951 bytes — SHA-256 `e49b76d2f3837016e08d5498f52fbed08868bc7b43ea0fe88ca62a50a219a6a5`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libgav1.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libgav1.html`
- [`licenses/qt/qte3p/qte3p-libsrtp.html`](qt/qte3p/qte3p-libsrtp.html) — 18,344 bytes — SHA-256 `47cb33bde7a558cd9426f59ec16586309335d56fc52a94c9c6e1238049b347eb`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libsrtp.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libsrtp.html`
- [`licenses/qt/qte3p/qte3p-libtess2.html`](qt/qte3p/qte3p-libtess2.html) — 18,334 bytes — SHA-256 `81435bfc595f01956096652e9038efd168939b19c1244e89e8da240ab61b5785`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libtess2.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libtess2.html`
- [`licenses/qt/qte3p/qte3p-libvpx.html`](qt/qte3p/qte3p-libvpx.html) — 18,278 bytes — SHA-256 `640dfd49681db3f69d901fe36b589f0390edaeeae87e38e30f69d6948663ebd1`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libvpx.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libvpx.html`
- [`licenses/qt/qte3p/qte3p-libxml.html`](qt/qte3p/qte3p-libxml.html) — 18,038 bytes — SHA-256 `442e2f880d9b98070b987b65793bafa608640666b7c79b43d24472efd9a49334`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libxml.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libxml.html`
- [`licenses/qt/qte3p/qte3p-libxslt.html`](qt/qte3p/qte3p-libxslt.html) — 19,739 bytes — SHA-256 `e13f935cbb26b9d9af18f310c2f065abc38df0bf867be2786af6491e362d61b4`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libxslt.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libxslt.html`
- [`licenses/qt/qte3p/qte3p-libyuv.html`](qt/qte3p/qte3p-libyuv.html) — 18,251 bytes — SHA-256 `4b38da12a26beea0a65de65038a216a4c78714220e646f75bedfd4302933966d`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libyuv.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-libyuv.html`
- [`licenses/qt/qte3p/qte3p-lighthouse-i18n-js.html`](qt/qte3p/qte3p-lighthouse-i18n-js.html) — 27,994 bytes — SHA-256 `4681aee4f3db1a0edc42ff06082da04b6068a8b4a155f2e58fb243c094f01a42`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lighthouse-i18n-js.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-lighthouse-i18n-js.html`
- [`licenses/qt/qte3p/qte3p-lighthouse.html`](qt/qte3p/qte3p-lighthouse.html) — 27,954 bytes — SHA-256 `050cc4ede37ecece91194b2c78ca5cce37a1e0efd76c86d3987b3568e17f1a16`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lighthouse.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-lighthouse.html`
- [`licenses/qt/qte3p/qte3p-lit.html`](qt/qte3p/qte3p-lit.html) — 18,212 bytes — SHA-256 `0eaa253619eddf56d208d12beb7294dbd1bf641b869298c54917be37f50a05a5`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lit.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-lit.html`
- [`licenses/qt/qte3p/qte3p-lzma-sdk.html`](qt/qte3p/qte3p-lzma-sdk.html) — 16,983 bytes — SHA-256 `e6d491d1227c2696fe1936d0a87c8cc6f1b1aa2901c50b6fa868a8d39ede9a2d`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lzma-sdk.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-lzma-sdk.html`
- [`licenses/qt/qte3p/qte3p-marked.html`](qt/qte3p/qte3p-marked.html) — 19,372 bytes — SHA-256 `5befdd7a7ec425f405ffb6a3cf4adfa325884cdb32071013d812372fc90edea6`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-marked.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-marked.html`
- [`licenses/qt/qte3p/qte3p-material-color-utilities.html`](qt/qte3p/qte3p-material-color-utilities.html) — 28,067 bytes — SHA-256 `2e6b66cdba8e80893a9114d7adcdc9c71a03e0e85362b5d30676169561656196`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-material-color-utilities.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-material-color-utilities.html`
- [`licenses/qt/qte3p/qte3p-metrics-protos.html`](qt/qte3p/qte3p-metrics-protos.html) — 18,283 bytes — SHA-256 `9104597ad31b66b8df2800e1cf1032eb9d2b36afd419e560898d08b9e439fe70`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-metrics-protos.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-metrics-protos.html`
- [`licenses/qt/qte3p/qte3p-minigbm.html`](qt/qte3p/qte3p-minigbm.html) — 18,326 bytes — SHA-256 `9058cf6572b92128fb91712630308ff38239ac5606cdeea3fd489581e9e6482a`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-minigbm.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-minigbm.html`
- [`licenses/qt/qte3p/qte3p-mitt.html`](qt/qte3p/qte3p-mitt.html) — 17,796 bytes — SHA-256 `544325f9f0ef7e222084470b9d46b4e2dab1bd73e9256cfee8a5bd9391c92558`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-mitt.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-mitt.html`
- [`licenses/qt/qte3p/qte3p-modp-base64-decoder.html`](qt/qte3p/qte3p-modp-base64-decoder.html) — 18,504 bytes — SHA-256 `3da960947afb3209314ecca7b4aeddbf46e0b610e0354d79888f002acb4ea9f7`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-modp-base64-decoder.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-modp-base64-decoder.html`
- [`licenses/qt/qte3p/qte3p-one-euro-filter.html`](qt/qte3p/qte3p-one-euro-filter.html) — 18,354 bytes — SHA-256 `10782894d4bde99104fa3b53b4aacbc4bae0f0ddab1b9335d5bd60927e5cb1a0`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-one-euro-filter.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-one-euro-filter.html`
- [`licenses/qt/qte3p/qte3p-opus.html`](qt/qte3p/qte3p-opus.html) — 18,675 bytes — SHA-256 `38195068d210eb24da1e341090f303b113c82a0fa173d0840934b0b41f1eff21`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-opus.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-opus.html`
- [`licenses/qt/qte3p/qte3p-ots-opentype-sanitizer.html`](qt/qte3p/qte3p-ots-opentype-sanitizer.html) — 18,326 bytes — SHA-256 `c2f0868d7dd6c30065ac113ede1e53d2cc603722cecf283e85ddf315defdae57`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ots-opentype-sanitizer.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-ots-opentype-sanitizer.html`
- [`licenses/qt/qte3p/qte3p-paul-hsieh-x27-s-superfasthash.html`](qt/qte3p/qte3p-paul-hsieh-x27-s-superfasthash.html) — 18,425 bytes — SHA-256 `87be558cc6190c92198a8fa29864c3a4fec856d070edd31aa479a87b2f0c25ad`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-paul-hsieh-x27-s-superfasthash.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-paul-hsieh-x27-s-superfasthash.html`
- [`licenses/qt/qte3p/qte3p-pdfium.html`](qt/qte3p/qte3p-pdfium.html) — 29,992 bytes — SHA-256 `274908c28e5a9c5d0537142827becb98b8170998aa5c57e2ca8c5700499eb208`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-pdfium.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-pdfium.html`
- [`licenses/qt/qte3p/qte3p-perfetto.html`](qt/qte3p/qte3p-perfetto.html) — 31,291 bytes — SHA-256 `1ffe4f0ddf713d1d211205827214eeca09da70aa464824eb0d734af7899cea53`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-perfetto.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-perfetto.html`
- [`licenses/qt/qte3p/qte3p-pffft-a-pretty-fast-fft.html`](qt/qte3p/qte3p-pffft-a-pretty-fast-fft.html) — 18,794 bytes — SHA-256 `4a8dddbc16165c360a93e8a8ce8555c3f67ffbae22ff18bbb7e4d19f4ddba782`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-pffft-a-pretty-fast-fft.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-pffft-a-pretty-fast-fft.html`
- [`licenses/qt/qte3p/qte3p-polymer.html`](qt/qte3p/qte3p-polymer.html) — 18,308 bytes — SHA-256 `5c7033113f29df9a8df6876a9366d02478224d49c18468b61d84154d265d9fba`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-polymer.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-polymer.html`
- [`licenses/qt/qte3p/qte3p-private-join-and-compute-subset.html`](qt/qte3p/qte3p-private-join-and-compute-subset.html) — 28,096 bytes — SHA-256 `0f58ac70eaff2dc260c67e7f0065460d8520af337cc19f4ef4a69c53dc70ec0c`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-private-join-and-compute-subset.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-private-join-and-compute-subset.html`
- [`licenses/qt/qte3p/qte3p-protocol-buffers-javascript.html`](qt/qte3p/qte3p-protocol-buffers-javascript.html) — 18,406 bytes — SHA-256 `6ff34d27dada8f8785bb02807adf6de3458779097ee07f014a97fe7d1309be09`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-protocol-buffers-javascript.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-protocol-buffers-javascript.html`
- [`licenses/qt/qte3p/qte3p-protocol-buffers.html`](qt/qte3p/qte3p-protocol-buffers.html) — 18,523 bytes — SHA-256 `149ce0e5baddd80cf25d189514fc8c43c58d554816d95bcf5a06a76a85e1ae2f`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-protocol-buffers.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-protocol-buffers.html`
- [`licenses/qt/qte3p/qte3p-puppeteer-core.html`](qt/qte3p/qte3p-puppeteer-core.html) — 28,002 bytes — SHA-256 `a40aa2aeb9c91d71456e558e047cc14bf0f863b5f26dba4f5c577add41eeffe1`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-puppeteer-core.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-puppeteer-core.html`
- [`licenses/qt/qte3p/qte3p-puppeteer-replay.html`](qt/qte3p/qte3p-puppeteer-replay.html) — 27,996 bytes — SHA-256 `ad85ed38e6b616d3d4b485a28a7bdb7f918816565a1bb2fb71ff9f89905301ba`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-puppeteer-replay.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-puppeteer-replay.html`
- [`licenses/qt/qte3p/qte3p-quiche.html`](qt/qte3p/qte3p-quiche.html) — 18,294 bytes — SHA-256 `d324b46d35eef38e3f813e6457fa63d97c6baac5e296a7f923dba3d62bd1b3fa`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-quiche.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-quiche.html`
- [`licenses/qt/qte3p/qte3p-rapidhash.html`](qt/qte3p/qte3p-rapidhash.html) — 18,514 bytes — SHA-256 `8fffe4ee59c4dc0422cf28427495d471d7513cdb4129d71fe243519e19ce252f`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-rapidhash.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-rapidhash.html`
- [`licenses/qt/qte3p/qte3p-re2---an-efficient-principled-regular-expression.html`](qt/qte3p/qte3p-re2---an-efficient-principled-regular-expression.html) — 18,589 bytes — SHA-256 `2dacbddd14e9eb20b092ddb080bd917d26858d94fce54cc90be2dbafc67d1916`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-re2---an-efficient-principled-regular-expression-library.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-re2---an-efficient-principled-regular-expression-library.html`
- [`licenses/qt/qte3p/qte3p-recurrent-neural-network-for-audio-noise-reduction.html`](qt/qte3p/qte3p-recurrent-neural-network-for-audio-noise-reduction.html) — 18,573 bytes — SHA-256 `7d40cb8a5c4e11457dd159b7870b6a0c2fb0aae9608b3faaa7c5ceda5301be05`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-recurrent-neural-network-for-audio-noise-reduction.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-recurrent-neural-network-for-audio-noise-reduction.html`
- [`licenses/qt/qte3p/qte3p-search-engines-resources.html`](qt/qte3p/qte3p-search-engines-resources.html) — 18,342 bytes — SHA-256 `099f2c54e29acd07744841909ebe9ea8e27e434ae4ed579abb053500fee0e861`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-search-engines-resources.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-search-engines-resources.html`
- [`licenses/qt/qte3p/qte3p-selenium-atoms.html`](qt/qte3p/qte3p-selenium-atoms.html) — 28,000 bytes — SHA-256 `59f1e54740038cb8664d3664bf1c83521fb4fcc75cae267e60902476d93b6b0f`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-selenium-atoms.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-selenium-atoms.html`
- [`licenses/qt/qte3p/qte3p-simdutf-unicode-transcoder.html`](qt/qte3p/qte3p-simdutf-unicode-transcoder.html) — 17,919 bytes — SHA-256 `0419a6d293913bf4721176a298d05fea47b38a28e93ca4a0d0f513f2df968355`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-simdutf-unicode-transcoder.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-simdutf-unicode-transcoder.html`
- [`licenses/qt/qte3p/qte3p-sizzle.html`](qt/qte3p/qte3p-sizzle.html) — 17,799 bytes — SHA-256 `cd89687a30d1326845e46da51add2b6575f815f6fff65cecada448843a962d94`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-sizzle.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-sizzle.html`
- [`licenses/qt/qte3p/qte3p-snappy-a-fast-compressor-decompressor.html`](qt/qte3p/qte3p-snappy-a-fast-compressor-decompressor.html) — 19,591 bytes — SHA-256 `dea3e4d0bc764ba8d2cf87814e8eee8a9786593021a032df251072ce6b98cb6d`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-snappy-a-fast-compressor-decompressor.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-snappy-a-fast-compressor-decompressor.html`
- [`licenses/qt/qte3p/qte3p-source-map-scopes-codec.html`](qt/qte3p/qte3p-source-map-scopes-codec.html) — 18,336 bytes — SHA-256 `89bc4543fce03e9e4e040befc8609f1441a01f82c01cc415a9be084f2c39fa54`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-source-map-scopes-codec.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-source-map-scopes-codec.html`
- [`licenses/qt/qte3p/qte3p-speech-dispatcher.html`](qt/qte3p/qte3p-speech-dispatcher.html) — 43,821 bytes — SHA-256 `57624c2cd0659531a9f6977557b1871686e87f835d28796714c0c44765b94727`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-speech-dispatcher.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-speech-dispatcher.html`
- [`licenses/qt/qte3p/qte3p-spir-v-headers.html`](qt/qte3p/qte3p-spir-v-headers.html) — 27,993 bytes — SHA-256 `3f71a1e8736044cc40d2f603ae5298fb2fc66802596638bfa0a3aa7c7b8cae90`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-spir-v-headers.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-spir-v-headers.html`
- [`licenses/qt/qte3p/qte3p-spir-v-tools.html`](qt/qte3p/qte3p-spir-v-tools.html) — 27,979 bytes — SHA-256 `916b258258934c94f3af615350024f1c1f7ab23fe431f13070d4a72ea876fb18`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-spir-v-tools.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-spir-v-tools.html`
- [`licenses/qt/qte3p/qte3p-spl-sqrt-floor.html`](qt/qte3p/qte3p-spl-sqrt-floor.html) — 17,763 bytes — SHA-256 `4150c6ceb932a95f6a3d8d1b91e8b0d3ef01ad329e892035ebb0b153fe941f1b`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-spl-sqrt-floor.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-spl-sqrt-floor.html`
- [`licenses/qt/qte3p/qte3p-sqlite.html`](qt/qte3p/qte3p-sqlite.html) — 16,961 bytes — SHA-256 `684d2d8f9182ac901b2580065f7b3acd30733428f91ce1b6fea15cc09c6bd8fb`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-sqlite.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-sqlite.html`
- [`licenses/qt/qte3p/qte3p-the-chromium-project.html`](qt/qte3p/qte3p-the-chromium-project.html) — 18,404 bytes — SHA-256 `e4213606e6c3e40f5c6fa9aeddf37e6b9b9978df57520daf74c35a30dbc54dbb`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-the-chromium-project.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-the-chromium-project.html`
- [`licenses/qt/qte3p/qte3p-the-diff-match-and-patch-libraries-offer-robust.html`](qt/qte3p/qte3p-the-diff-match-and-patch-libraries-offer-robust.html) — 28,662 bytes — SHA-256 `d32d77453046f2c84be5b6009eaec561a45a4bae396850263d1416d205c8d658`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-the-diff-match-and-patch-libraries-offer-robust-algorithms-to-perform-the-operations-required-for-synchronizing-plain-text.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-the-diff-match-and-patch-libraries-offer-robust-algorithms-to-perform-the-operations-required-for-synchronizing-plain-text.html`
- [`licenses/qt/qte3p/qte3p-the-itu-g-722-codec-encode-and-decode-part.html`](qt/qte3p/qte3p-the-itu-g-722-codec-encode-and-decode-part.html) — 17,579 bytes — SHA-256 `1abf72de24f6812d64772d16e9c11cad191fb3b7f086092af9c70ee7dc35a407`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-the-itu-g-722-codec-encode-and-decode-part.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-the-itu-g-722-codec-encode-and-decode-part.html`
- [`licenses/qt/qte3p/qte3p-third-party-web.html`](qt/qte3p/qte3p-third-party-web.html) — 17,886 bytes — SHA-256 `0b068f1b3e3d680918ad6558c2fab08f27e3e468daec902fe344d3cd92d02cf3`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-third-party-web.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-third-party-web.html`
- [`licenses/qt/qte3p/qte3p-uri-template-parser.html`](qt/qte3p/qte3p-uri-template-parser.html) — 28,022 bytes — SHA-256 `8557c647314f90ff01d46d608ed6fa6b6b455af80b0090673ce22d799ba18006`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-uri-template-parser.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-uri-template-parser.html`
- [`licenses/qt/qte3p/qte3p-url-pattern-library.html`](qt/qte3p/qte3p-url-pattern-library.html) — 17,924 bytes — SHA-256 `9d6ec6d57fd68068366ac968612576cb88e52bf1dc9d41a8a6bda1134409eb23`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-url-pattern-library.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-url-pattern-library.html`
- [`licenses/qt/qte3p/qte3p-v8-fork-of-fdlibm.html`](qt/qte3p/qte3p-v8-fork-of-fdlibm.html) — 17,070 bytes — SHA-256 `5194741bcd439f0aa32a4095152dfa4ae901138253573e9cace98d39a574ce04`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-v8-fork-of-fdlibm.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-v8-fork-of-fdlibm.html`
- [`licenses/qt/qte3p/qte3p-volk-meta-loader-for-vulkan-api.html`](qt/qte3p/qte3p-volk-meta-loader-for-vulkan-api.html) — 17,950 bytes — SHA-256 `4482475e247685edb11aeac1ff1c166cf948cd4a1c420f941207c72220d3b638`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-volk-meta-loader-for-vulkan-api.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-volk-meta-loader-for-vulkan-api.html`
- [`licenses/qt/qte3p/qte3p-vscode-web-custom-data.html`](qt/qte3p/qte3p-vscode-web-custom-data.html) — 17,927 bytes — SHA-256 `029431e8d52d9ba9f4c13fe8c73045e3bae15843a036e5be5340f6211de45559`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vscode-web-custom-data.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-vscode-web-custom-data.html`
- [`licenses/qt/qte3p/qte3p-vulkan-api-headers.html`](qt/qte3p/qte3p-vulkan-api-headers.html) — 28,014 bytes — SHA-256 `0c0bfa3e85bc3d0b171f4b1fa079b0238bfba64ea0f8dfad79a1214b9a77f2ff`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vulkan-api-headers.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-vulkan-api-headers.html`
- [`licenses/qt/qte3p/qte3p-vulkan-loader-components.html`](qt/qte3p/qte3p-vulkan-loader-components.html) — 28,878 bytes — SHA-256 `b489523ba52199ebdd3ad6c8300555fe63f13f0b0cb493fa5964df555376b1ac`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vulkan-loader-components.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-vulkan-loader-components.html`
- [`licenses/qt/qte3p/qte3p-vulkanmemoryallocator.html`](qt/qte3p/qte3p-vulkanmemoryallocator.html) — 17,960 bytes — SHA-256 `122d06a5d2e40fc8d79e09fa3d59b5e4dc8605f6ab70853488c485e0ed753d77`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vulkanmemoryallocator.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-vulkanmemoryallocator.html`
- [`licenses/qt/qte3p/qte3p-wasmparser.html`](qt/qte3p/qte3p-wasmparser.html) — 26,747 bytes — SHA-256 `b3e010510b8db634ebfd064cfad09f297a15b2a3568e5e87760bdcf693870be5`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-wasmparser.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-wasmparser.html`
- [`licenses/qt/qte3p/qte3p-web-vitals.html`](qt/qte3p/qte3p-web-vitals.html) — 27,946 bytes — SHA-256 `b019df1e3210057993eafb33594e0898564dc1de00a085bfaa653613bef768c5`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-web-vitals.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-web-vitals.html`
- [`licenses/qt/qte3p/qte3p-webkit.html`](qt/qte3p/qte3p-webkit.html) — 69,033 bytes — SHA-256 `3428de2a0fa6641f2272518634caa15cac796b1500635fe5a9ffe58f7f2363b4`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webkit.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-webkit.html`
- [`licenses/qt/qte3p/qte3p-webm-container-parser-and-writer.html`](qt/qte3p/qte3p-webm-container-parser-and-writer.html) — 18,399 bytes — SHA-256 `b8486b35224f2b1080dd9de70b95cbeee43fb9353914ac0ca0948773732c319d`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webm-container-parser-and-writer.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-webm-container-parser-and-writer.html`
- [`licenses/qt/qte3p/qte3p-webp-image-encoder-decoder.html`](qt/qte3p/qte3p-webp-image-encoder-decoder.html) — 18,358 bytes — SHA-256 `1bcce9d86305c2be66b707946512811ea229ac6114ae055a09f52364c2d22fd7`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webp-image-encoder-decoder.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-webp-image-encoder-decoder.html`
- [`licenses/qt/qte3p/qte3p-webrtc.html`](qt/qte3p/qte3p-webrtc.html) — 18,220 bytes — SHA-256 `cb828883ceb7f1eba1cbf599e4ba1d6f4704f09900a76e30ed7d1ff7ee22b802`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webrtc.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-webrtc.html`
- [`licenses/qt/qte3p/qte3p-wicked-good-xpath.html`](qt/qte3p/qte3p-wicked-good-xpath.html) — 17,924 bytes — SHA-256 `9c097ebc741686049ed70d0fdb44538474c48214c03fc29f2e737c9eb482cb05`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-wicked-good-xpath.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-wicked-good-xpath.html`
- [`licenses/qt/qte3p/qte3p-woff2.html`](qt/qte3p/qte3p-woff2.html) — 17,802 bytes — SHA-256 `6a927f58607378827aac80fc49616c5f4482e987ebd2472d3733d137a2a8f162`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-woff2.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-woff2.html`
- [`licenses/qt/qte3p/qte3p-wuffs-wrangling-untrusted-file-formats-safely.html`](qt/qte3p/qte3p-wuffs-wrangling-untrusted-file-formats-safely.html) — 28,188 bytes — SHA-256 `16d1ce02c22cd96e9a116d0b7da8efc6bfb5e5c491277ace334c0858bb89dd38`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-wuffs-wrangling-untrusted-file-formats-safely.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-wuffs-wrangling-untrusted-file-formats-safely.html`
- [`licenses/qt/qte3p/qte3p-xdg-user-dirs.html`](qt/qte3p/qte3p-xdg-user-dirs.html) — 17,858 bytes — SHA-256 `ec376b3de2721bda1d6331c392d7f1192e717b806cb7b85c6e69cd2e4a7a36d3`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-xdg-user-dirs.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-xdg-user-dirs.html`
- [`licenses/qt/qte3p/qte3p-zlib.html`](qt/qte3p/qte3p-zlib.html) — 17,603 bytes — SHA-256 `c8fbcd1ae2295a4c73a48bc921f610d716ded4ea601f2b9aaf229ded21cc57c9`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-zlib.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-zlib.html`
- [`licenses/qt/qte3p/qte3p-zod.html`](qt/qte3p/qte3p-zod.html) — 17,765 bytes — SHA-256 `f726ad9169ea70f39ff87a6c0ed0839963137093b277e2e781c28a2139c78893`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-zod.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-zod.html`
- [`licenses/qt/qte3p/qte3p-zstandard.html`](qt/qte3p/qte3p-zstandard.html) — 18,296 bytes — SHA-256 `3b2d4225d5bc4af13ba5741d081222934bcf33e6ff19d5e3b6432dbf43293a02`
  - 来源：official Qt online documentation snapshot for each third-party entry linked by the index; title reports Qt WebEngine 6.140.1；URL：https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-zstandard.html；路径缩短前：`licenses/qt/qtwebengine-3rdparty/qtwebengine-3rdparty-zstandard.html`

### 4.2 Qt 许可/参考文本与官方索引

- [`licenses/qt/GPL-2.0-only.txt`](qt/GPL-2.0-only.txt) — 18,092 bytes — SHA-256 `8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643`
  - 来源：official PySide v6.12.1 source tag LICENSES/ (not included in wheel)；URL：https://code.qt.io/cgit/pyside/pyside-setup.git/plain/LICENSES/GPL-2.0-only.txt?h=v6.12.1
- [`licenses/qt/GPL-3.0-only.txt`](qt/GPL-3.0-only.txt) — 35,147 bytes — SHA-256 `8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903`
  - 来源：official PySide v6.12.1 source tag LICENSES/ (not included in wheel)；URL：https://code.qt.io/cgit/pyside/pyside-setup.git/plain/LICENSES/GPL-3.0-only.txt?h=v6.12.1
- [`licenses/qt/LGPL-3.0-only.txt`](qt/LGPL-3.0-only.txt) — 7,651 bytes — SHA-256 `da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768`
  - 来源：official PySide v6.12.1 source tag LICENSES/ (not included in wheel)；URL：https://code.qt.io/cgit/pyside/pyside-setup.git/plain/LICENSES/LGPL-3.0-only.txt?h=v6.12.1
- [`licenses/qt/LicenseRef-Qt-Commercial.txt`](qt/LicenseRef-Qt-Commercial.txt) — 470 bytes — SHA-256 `4f54763ac0fe2abd8f7f8d8fe370a94a08ebf84786aa0b91045bd6628deb08a3`
  - 来源：installed PySide6 wheel dist-info/licenses notice copied byte-for-byte; commercial reference only, not an open-source grant；同样出现在：`pyside6_addons-6.12.1.dist-info/licenses/LicenseRef-Qt-Commercial.txt`、`pyside6_essentials-6.12.1.dist-info/licenses/LicenseRef-Qt-Commercial.txt`、`pyside6_webengine-6.12.1.140.dist-info/licenses/LicenseRef-Qt-Commercial.txt`、`shiboken6-6.12.1.dist-info/licenses/LicenseRef-Qt-Commercial.txt`
- [`licenses/qt/qtwebengine-3rdparty-index.html`](qt/qtwebengine-3rdparty-index.html) — 46,537 bytes — SHA-256 `8f2f8cd6cb88bec41577fba15fcb9203d8c3477a2c30d0aee82e11026dc65801`
  - 来源：official Qt online documentation snapshot: index page for Qt WebEngine third-party licenses；URL：https://doc.qt.io/qtwebengine/qtwebengine-licensing.html

### 4.3 CPython 与补充上游原文

- [`licenses/python/LICENSE.txt`](python/LICENSE.txt) — 36,874 bytes — SHA-256 `e502c6b880ff58d614901495a9009c136539cd0b1e2a2abb8fc00b934c203419`
  - 来源：installed Python 3.12.10 runtime file D:\Python312\LICENSE.txt copied byte-for-byte；URL：https://github.com/python/cpython/blob/v3.12.10/LICENSE
- [`licenses/python/OpenSSL-3.0.16-LICENSE.txt`](python/OpenSSL-3.0.16-LICENSE.txt) — 10,175 bytes — SHA-256 `7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a`
  - 来源：official OpenSSL tag openssl-3.0.16; supplemental because installed Windows Python LICENSE.txt does not include the full OpenSSL text；URL：https://raw.githubusercontent.com/openssl/openssl/openssl-3.0.16/LICENSE.txt
- [`licenses/python/expat-2.7.1-COPYING.txt`](python/expat-2.7.1-COPYING.txt) — 1,144 bytes — SHA-256 `31b15de82aa19a845156169a17a5488bf597e561b2c318d159ed583139b25e87`
  - 来源：official libexpat tag R_2_7_1; supplemental for pyexpat (runtime reports expat_2.7.1)；URL：https://raw.githubusercontent.com/libexpat/libexpat/R_2_7_1/expat/COPYING
- [`licenses/python/zlib-1.3.1-LICENSE.txt`](python/zlib-1.3.1-LICENSE.txt) — 1,002 bytes — SHA-256 `845efc77857d485d91fb3e0b884aaa929368c717ae8186b66fe1ed2495753243`
  - 来源：official zlib tag v1.3.1; supplemental for statically included zlib (runtime reports 1.3.1)；URL：https://raw.githubusercontent.com/madler/zlib/v1.3.1/LICENSE

### 4.4 ViGEm 上游参考原文

- [`licenses/vendor/ViGEmBus-v1.17.333.0-LICENSE.txt`](vendor/ViGEmBus-v1.17.333.0-LICENSE.txt) — 1,545 bytes — SHA-256 `3959f6ca50466675190590dfd024585744b6456ae7d39a3222e6550d62882586`
  - 来源：official ViGEmBus tag v1.17.333.0 LICENSE (BSD-3-Clause)；URL：https://raw.githubusercontent.com/nefarius/ViGEmBus/v1.17.333.0/LICENSE
- [`licenses/vendor/ViGEmClient-master-LICENSE.txt`](vendor/ViGEmClient-master-LICENSE.txt) — 1,084 bytes — SHA-256 `445b3bccd103d39cab7e9b276dd966d60269cf5c44b4b8a118e48bc4c7c4f0db`
  - 来源：official ViGEmClient master LICENSE at investigation time (MIT); exact binary source tag not established；URL：https://raw.githubusercontent.com/nefarius/ViGEmClient/master/LICENSE

### 4.5 Python 环境发行版原文

- [`licenses/python-packages/altgraph-0.17.5/LICENSE`](python-packages/altgraph-0.17.5/LICENSE) — 1,002 bytes — SHA-256 `6c194d6db0c64d45535d10c95142b9b0cda7b7dcc7f1ddee302b3d536f3dbe46`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`altgraph-0.17.5.dist-info/LICENSE`
- [`licenses/python-packages/colorama-0.4.6/LICENSE.txt`](python-packages/colorama-0.4.6/LICENSE.txt) — 1,491 bytes — SHA-256 `cac35c02686e5d04a5a7140bfb3b36e73aed496656e891102e428886d7930318`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`colorama-0.4.6.dist-info/licenses/LICENSE.txt`
- [`licenses/python-packages/comtypes-1.5.1/LICENSE.txt`](python-packages/comtypes-1.5.1/LICENSE.txt) — 1,273 bytes — SHA-256 `3b1767f010980b46926b23bf0afce5d72f3359ee5e2b27baca71b9b4209ab383`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`comtypes-1.5.1.dist-info/licenses/LICENSE.txt`
- [`licenses/python-packages/flatbuffers-26.12.11/LICENSE`](python-packages/flatbuffers-26.12.11/LICENSE) — 11,358 bytes — SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`flatbuffers-26.12.11.dist-info/licenses/LICENSE`
- [`licenses/python-packages/numpy-2.5.5/LICENSE.txt`](python-packages/numpy-2.5.5/LICENSE.txt) — 45,831 bytes — SHA-256 `a804dff0ead9fadc5293456410bcbfc32bf024be9c4513459663fb7b442d2341`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/LICENSE.txt`
- [`licenses/python-packages/numpy-2.5.5/numpy/_core/src/highway/LICENSE`](python-packages/numpy-2.5.5/numpy/_core/src/highway/LICENSE) — 21,155 bytes — SHA-256 `d208152e2777ffd0126eacc1bd21c0320d69e4e6b622d21a2a12a47e8ef73763`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/_core/src/highway/LICENSE`
- [`licenses/python-packages/numpy-2.5.5/numpy/_core/src/umath/svml/LICENSE`](python-packages/numpy-2.5.5/numpy/_core/src/umath/svml/LICENSE) — 1,573 bytes — SHA-256 `585483905b13d4b42f800c55ba99e89d6e2e33ccd5f503e201c07531d148ff41`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/_core/src/umath/svml/LICENSE`
- [`licenses/python-packages/numpy-2.5.5/numpy/fft/pocketfft/LICENSE.md`](python-packages/numpy-2.5.5/numpy/fft/pocketfft/LICENSE.md) — 1,523 bytes — SHA-256 `8db000e158c162e7249787852d8c69764706502ccee725c06641b31c1e95c8af`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/fft/pocketfft/LICENSE.md`
- [`licenses/python-packages/numpy-2.5.5/numpy/linalg/lapack_lite/LICENSE.txt`](python-packages/numpy-2.5.5/numpy/linalg/lapack_lite/LICENSE.txt) — 2,314 bytes — SHA-256 `19060ef465e1797d682ee0fc3081bd25ab1395e995e43d25c9d13c95d9a3cd6b`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/linalg/lapack_lite/LICENSE.txt`
- [`licenses/python-packages/numpy-2.5.5/numpy/ma/LICENSE`](python-packages/numpy-2.5.5/numpy/ma/LICENSE) — 1,616 bytes — SHA-256 `d78dbb208b80d92b4d333e41a4baae50d12444f46e53199fa7726a91de6e2da7`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/ma/LICENSE`
- [`licenses/python-packages/numpy-2.5.5/numpy/random/LICENSE.md`](python-packages/numpy-2.5.5/numpy/random/LICENSE.md) — 3,582 bytes — SHA-256 `b4bc2f4fa1c95778f1ed3dd8f14706bece399475b978f9f34b5d3cd72521b48a`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/random/LICENSE.md`
- [`licenses/python-packages/numpy-2.5.5/numpy/random/src/distributions/LICENSE.md`](python-packages/numpy-2.5.5/numpy/random/src/distributions/LICENSE.md) — 2,805 bytes — SHA-256 `cf5619f25b112d5ce7c896efffc8e610bcb345dfadcc19f2c1460aa48fff2c9e`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/random/src/distributions/LICENSE.md`
- [`licenses/python-packages/numpy-2.5.5/numpy/random/src/mt19937/LICENSE.md`](python-packages/numpy-2.5.5/numpy/random/src/mt19937/LICENSE.md) — 2,986 bytes — SHA-256 `92c10699884321f1c2947fe2a70ab23b0fbf1507f756d89dd08f38c61fc3d4fa`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/random/src/mt19937/LICENSE.md`
- [`licenses/python-packages/numpy-2.5.5/numpy/random/src/pcg64/LICENSE.md`](python-packages/numpy-2.5.5/numpy/random/src/pcg64/LICENSE.md) — 1,176 bytes — SHA-256 `41190663b77bee5302386495a07b7eabfbfa571aa0ae2f11da6764162062fc4f`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/random/src/pcg64/LICENSE.md`
- [`licenses/python-packages/numpy-2.5.5/numpy/random/src/philox/LICENSE.md`](python-packages/numpy-2.5.5/numpy/random/src/philox/LICENSE.md) — 1,540 bytes — SHA-256 `322ac46d870c8aeead6c53adcccc839296fb3c8e456eae155081297daf7f8013`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/random/src/philox/LICENSE.md`
- [`licenses/python-packages/numpy-2.5.5/numpy/random/src/sfc64/LICENSE.md`](python-packages/numpy-2.5.5/numpy/random/src/sfc64/LICENSE.md) — 1,253 bytes — SHA-256 `28cad82ce1379dc529df30da78ec012d7d0d1d576b03ddcb93388aee53659f59`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/random/src/sfc64/LICENSE.md`
- [`licenses/python-packages/numpy-2.5.5/numpy/random/src/splitmix64/LICENSE.md`](python-packages/numpy-2.5.5/numpy/random/src/splitmix64/LICENSE.md) — 340 bytes — SHA-256 `454ec7350e478e037061850b67395753b425b1cb0a34bbc26290b020bf89d763`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/random/src/splitmix64/LICENSE.md`
- [`licenses/python-packages/numpy-2.5.5/short/dragon4_LICENSE.txt`](python-packages/numpy-2.5.5/short/dragon4_LICENSE.txt) — 1,441 bytes — SHA-256 `b0fd592d4ead563148e3977e7b589169d46a5ef2ff133c755a81af880a3fc919`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/_core/src/multiarray/dragon4_LICENSE.txt`；路径缩短前：`licenses/python-packages/numpy-2.5.5/numpy/_core/src/multiarray/dragon4_LICENSE.txt`
- [`licenses/python-packages/numpy-2.5.5/short/libdivide-LICENSE.txt`](python-packages/numpy-2.5.5/short/libdivide-LICENSE.txt) — 1,039 bytes — SHA-256 `d544761558b510866c21f7e8a2d5716fca76e0b98117e3b6b86314db7244d150`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/_core/include/numpy/libdivide/LICENSE.txt`；路径缩短前：`licenses/python-packages/numpy-2.5.5/numpy/_core/include/numpy/libdivide/LICENSE.txt`
- [`licenses/python-packages/numpy-2.5.5/short/pythoncapi-compat-COPYING`](python-packages/numpy-2.5.5/short/pythoncapi-compat-COPYING) — 704 bytes — SHA-256 `aea41976c720f91bd19725c16916a1ace40eb1ea42620d340e587a5de4bbcea0`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/_core/src/common/pythoncapi-compat/COPYING`；路径缩短前：`licenses/python-packages/numpy-2.5.5/numpy/_core/src/common/pythoncapi-compat/COPYING`
- [`licenses/python-packages/numpy-2.5.5/short/x86-simd-sort-LICENSE.md`](python-packages/numpy-2.5.5/short/x86-simd-sort-LICENSE.md) — 1,542 bytes — SHA-256 `a732977853530066790c42817087f4829b518dd98d340c916acbfd227e39d3cb`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`numpy-2.5.5.dist-info/licenses/numpy/_core/src/npysort/x86-simd-sort/LICENSE.md`；路径缩短前：`licenses/python-packages/numpy-2.5.5/numpy/_core/src/npysort/x86-simd-sort/LICENSE.md`
- [`licenses/python-packages/onnxruntime-1.32.0/LICENSE`](python-packages/onnxruntime-1.32.0/LICENSE) — 1,094 bytes — SHA-256 `c250d6278f0b47a6439fb7592b08b58a55eb9f535aa49a1db63211c3f982b674`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`onnxruntime/LICENSE`
- [`licenses/python-packages/onnxruntime-1.32.0/ThirdPartyNotices.txt`](python-packages/onnxruntime-1.32.0/ThirdPartyNotices.txt) — 341,120 bytes — SHA-256 `bf8073fd6a112ac2a656bb60799652127e881689e51d37ad20df446cd5188b2d`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`onnxruntime/ThirdPartyNotices.txt`
- [`licenses/python-packages/opencv_python-4.14.0.94/LICENSE-3RD-PARTY.txt`](python-packages/opencv_python-4.14.0.94/LICENSE-3RD-PARTY.txt) — 182,909 bytes — SHA-256 `e24e3768561906cc7ccba808f2e8bb4b4bcb2988fece11656b7b56cf14da6bc5`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`opencv_python-4.14.0.94.dist-info/LICENSE-3RD-PARTY.txt`
- [`licenses/python-packages/opencv_python-4.14.0.94/LICENSE.txt`](python-packages/opencv_python-4.14.0.94/LICENSE.txt) — 1,090 bytes — SHA-256 `edef0fac1eb08d29d34563f724742e078da2513e196133a12c6ad9ff01e26107`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`opencv_python-4.14.0.94.dist-info/LICENSE.txt`
- [`licenses/python-packages/packaging-26.4/LICENSE`](python-packages/packaging-26.4/LICENSE) — 197 bytes — SHA-256 `cad1ef5bd340d73e074ba614d26f7deaca5c7940c3d8c34852e65c4909686c48`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`packaging-26.4.dist-info/licenses/LICENSE`
- [`licenses/python-packages/packaging-26.4/LICENSE.APACHE`](python-packages/packaging-26.4/LICENSE.APACHE) — 10,174 bytes — SHA-256 `0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`packaging-26.4.dist-info/licenses/LICENSE.APACHE`
- [`licenses/python-packages/packaging-26.4/LICENSE.BSD`](python-packages/packaging-26.4/LICENSE.BSD) — 1,344 bytes — SHA-256 `b70e7e9b742f1cc6f948b34c16aa39ffece94196364bc88ff0d2180f0028fac5`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`packaging-26.4.dist-info/licenses/LICENSE.BSD`
- [`licenses/python-packages/pefile-2024.8.26/LICENSE`](python-packages/pefile-2024.8.26/LICENSE) — 1,083 bytes — SHA-256 `b44409c067c6da52bfb54bb6624fb11a7b52157c3a13ae1400232f8196e86ad3`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`pefile-2024.8.26.dist-info/LICENSE`
- [`licenses/python-packages/pillow-13.0.0/LICENSE`](python-packages/pillow-13.0.0/LICENSE) — 78,481 bytes — SHA-256 `988ffe8ab3480b0f4e9a0ab2702bffd73d9fb6b47198043fb3ba101a62fac236`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`pillow-13.0.0.dist-info/licenses/LICENSE`
- [`licenses/python-packages/pip-25.0.1/LICENSE.txt`](python-packages/pip-25.0.1/LICENSE.txt) — 1,093 bytes — SHA-256 `634300a669d49aeae65b12c6c48c924c51a4cdf3d1ff086dc3456dc8bcaa2104`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`pip-25.0.1.dist-info/LICENSE.txt`
- [`licenses/python-packages/protobuf-7.37.1/LICENSE`](python-packages/protobuf-7.37.1/LICENSE) — 1,732 bytes — SHA-256 `6e5e117324afd944dcf67f36cf329843bc1a92229a8cd9bb573d7a83130fea7d`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`protobuf-7.37.1.dist-info/LICENSE`
- [`licenses/python-packages/psutil-7.2.2/LICENSE`](python-packages/psutil-7.2.2/LICENSE) — 1,577 bytes — SHA-256 `c7adc4d5d1337a548b967421f1fbe258b93033a0417708fd6f4e38f8ecbceb80`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`psutil-7.2.2.dist-info/LICENSE`
- [`licenses/python-packages/pyclipper-1.4.0/LICENSE`](python-packages/pyclipper-1.4.0/LICENSE) — 1,131 bytes — SHA-256 `73c25539e7fb486b834c33747d579e0bc56c0f984294c88f3cb2329420ba300f`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pyclipper-1.4.0.dist-info/licenses/LICENSE`
- [`licenses/python-packages/pyinstaller-6.22.3/COPYING.txt`](python-packages/pyinstaller-6.22.3/COPYING.txt) — 32,604 bytes — SHA-256 `0598064c7d2718e38d7914a7d08343b2fa008e3bea9ebba2aa7a6ffa5900dd64`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pyinstaller-6.22.3.dist-info/licenses/COPYING.txt`
- [`licenses/python-packages/pyinstaller_hooks_contrib-2026.11/LICENSE`](python-packages/pyinstaller_hooks_contrib-2026.11/LICENSE) — 27,666 bytes — SHA-256 `91d0baaff00773038e72c0a1fc9d5d2d38706b7a2b9c04f34296608f931b9cd0`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pyinstaller_hooks_contrib-2026.11.dist-info/licenses/LICENSE`
- [`licenses/python-packages/pywin32-312/adodbapi/license.txt`](python-packages/pywin32-312/adodbapi/license.txt) — 26,925 bytes — SHA-256 `5ea2f23c7f00c3006bacf267183e816d8d4b6dc95ea57a4ddb0ff81de6d8719e`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pywin32-312.dist-info/licenses/adodbapi/license.txt`
- [`licenses/python-packages/pywin32-312/com/License.txt`](python-packages/pywin32-312/com/License.txt) — 1,570 bytes — SHA-256 `fad39c18fc3825fa278db1c86fd52cf88d7c525b3c2fbf7817fa383cbae4d423`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pywin32-312.dist-info/licenses/com/License.txt`
- [`licenses/python-packages/pywin32-312/isapi/README.txt`](python-packages/pywin32-312/isapi/README.txt) — 330 bytes — SHA-256 `41383bcc95edb8138d37077ae54bfdcbd2a3b77bf745a8529a9c161146e22303`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pywin32-312.dist-info/licenses/isapi/README.txt`
- [`licenses/python-packages/pywin32-312/pythonwin/License.txt`](python-packages/pywin32-312/pythonwin/License.txt) — 1,541 bytes — SHA-256 `a74d826efb242db087b850348e20abbfd591b51e2081f2048735290913872924`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pywin32-312.dist-info/licenses/pythonwin/License.txt`
- [`licenses/python-packages/pywin32-312/pythonwin/Scintilla/License.txt`](python-packages/pywin32-312/pythonwin/Scintilla/License.txt) — 873 bytes — SHA-256 `57ec79bbeab4fd1cf7460a7ad450d2ab01471810459aeae9e75e4c66b472095f`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pywin32-312.dist-info/licenses/pythonwin/Scintilla/License.txt`
- [`licenses/python-packages/pywin32-312/pythonwin/pywin/idle/LICENSE.txt`](python-packages/pywin32-312/pythonwin/pywin/idle/LICENSE.txt) — 12,540 bytes — SHA-256 `a0fa1e7b8a4230055685e796548ac084a6c0eea395294574093bba72efd9191b`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pywin32-312.dist-info/licenses/pythonwin/pywin/idle/LICENSE.txt`
- [`licenses/python-packages/pywin32-312/short/MAPIStubLibrary-LICENSE`](python-packages/pywin32-312/short/MAPIStubLibrary-LICENSE) — 1,087 bytes — SHA-256 `1c4cf44d2fb8bf2d10214d6da80cc9e05502824cc4460f35be4c7bcb4cde53da`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pywin32-312.dist-info/licenses/com/win32comext/mapi/src/MAPIStubLibrary/LICENSE`；路径缩短前：`licenses/python-packages/pywin32-312/com/win32comext/mapi/src/MAPIStubLibrary/LICENSE`
- [`licenses/python-packages/pywin32-312/win32/License.txt`](python-packages/pywin32-312/win32/License.txt) — 1,541 bytes — SHA-256 `a74d826efb242db087b850348e20abbfd591b51e2081f2048735290913872924`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pywin32-312.dist-info/licenses/win32/License.txt`
- [`licenses/python-packages/pywin32_ctypes-0.2.3/LICENSE.txt`](python-packages/pywin32_ctypes-0.2.3/LICENSE.txt) — 1,644 bytes — SHA-256 `dfa83b3e2709adfcdb838d9ad55823ca674abb780e60563d9dd9544ccbf785e9`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`pywin32_ctypes-0.2.3.dist-info/LICENSE.txt`
- [`licenses/python-packages/pywinauto-0.6.9/LICENSE`](python-packages/pywinauto-0.6.9/LICENSE) — 1,504 bytes — SHA-256 `18a999a95b7b23d86c410b4534e44d69f6d8ce13c3a53719b06ab895d8a2e73a`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`pywinauto-0.6.9.dist-info/LICENSE`
- [`licenses/python-packages/pyyaml-6.0.5/LICENSE`](python-packages/pyyaml-6.0.5/LICENSE) — 1,101 bytes — SHA-256 `8d3928f9dc4490fd635707cb88eb26bd764102a7282954307d3e5167a577e8a4`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`pyyaml-6.0.5.dist-info/licenses/LICENSE`
- [`licenses/python-packages/rapidocr_onnxruntime-1.4.4/LICENSE`](python-packages/rapidocr_onnxruntime-1.4.4/LICENSE) — 11,422 bytes — SHA-256 `3e0af25fdd06aa9586ae97adb00ea927ebe5a3805ac77d2d3a81ce5f55693333`
  - 来源：official upstream tag v1.4.4 (installed wheel omitted license text)；URL：https://raw.githubusercontent.com/RapidAI/RapidOCR/v1.4.4/LICENSE
  - Retained from the earlier upstream tag v1.4.4 fetch recorded in origin/url. Version is unchanged; outbound network was unavailable during this refresh, so the upstream URL was not re-downloaded. Candidate versions were verified from dist-info and file hashes.
- [`licenses/python-packages/setuptools-84.2.1/LICENSE`](python-packages/setuptools-84.2.1/LICENSE) — 1,023 bytes — SHA-256 `86da0f01aeae46348a3c3d465195dc1ceccde79f79e87769a64b8da04b2a4741`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`setuptools-84.2.1.dist-info/licenses/LICENSE`
- [`licenses/python-packages/shapely-2.2.0/LICENSE.txt`](python-packages/shapely-2.2.0/LICENSE.txt) — 1,612 bytes — SHA-256 `e8cd7d34604d2758ff589f0f34d6ed79c3f7fb14aaf5e12fb09221421391a3bf`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`shapely-2.2.0.dist-info/licenses/LICENSE.txt`
- [`licenses/python-packages/shapely-2.2.0/LICENSE_GEOS`](python-packages/shapely-2.2.0/LICENSE_GEOS) — 27,296 bytes — SHA-256 `7233baa9a7d4a17257b357706b7dbdc4b675e5ca45425b3418673b16990cf239`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`shapely-2.2.0.dist-info/licenses/LICENSE_GEOS`
- [`licenses/python-packages/shapely-2.2.0/LICENSE_win32`](python-packages/shapely-2.2.0/LICENSE_win32) — 1,180 bytes — SHA-256 `fdbb2abb8c598c8888755b52340bddcee38668a2def23e51e7d9e3f187bb8d51`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`shapely-2.2.0.dist-info/licenses/LICENSE_win32`
- [`licenses/python-packages/six-1.17.0/LICENSE`](python-packages/six-1.17.0/LICENSE) — 1,066 bytes — SHA-256 `4375ba20e2b9c6c4e7cad2940a628fd90e95cc3d50ee92aae755715d8ba1fbd0`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`six-1.17.0.dist-info/LICENSE`
- [`licenses/python-packages/tqdm-4.70.2/LICENCE`](python-packages/tqdm-4.70.2/LICENCE) — 1,985 bytes — SHA-256 `fcff87c3a47ce8028a8512aa182d4fcf0ad1c90544ee75cf9b343684cac194de`
  - 来源：venv-clean installed original copied byte-for-byte for the final observed version；安装原件：`tqdm-4.70.2.dist-info/licenses/LICENCE`
- [`licenses/python-packages/vgamepad-0.2.0/LICENSE`](python-packages/vgamepad-0.2.0/LICENSE) — 1,093 bytes — SHA-256 `4210df3ca4cd1b85e84b1210dcb8c46e93dce722e5f9f448d428b246478b8aef`
  - 来源：installed distribution file copied byte-for-byte；安装原件：`vgamepad-0.2.0.dist-info/licenses/LICENSE`

## 5. 文本刷新、保留与删除记录

### 5.1 按当前环境版本新建/替换的原文

- [`python-packages/opencv_python-4.14.0.94/LICENSE.txt`](python-packages/opencv_python-4.14.0.94/LICENSE.txt) ← venv-clean `opencv_python-4.14.0.94.dist-info/LICENSE.txt`；1,090 bytes；SHA-256 `edef0fac1eb08d29d34563f724742e078da2513e196133a12c6ad9ff01e26107`。
- [`python-packages/opencv_python-4.14.0.94/LICENSE-3RD-PARTY.txt`](python-packages/opencv_python-4.14.0.94/LICENSE-3RD-PARTY.txt) ← venv-clean `opencv_python-4.14.0.94.dist-info/LICENSE-3RD-PARTY.txt`；182,909 bytes；SHA-256 `e24e3768561906cc7ccba808f2e8bb4b4bcb2988fece11656b7b56cf14da6bc5`。
- [`python-packages/pillow-13.0.0/LICENSE`](python-packages/pillow-13.0.0/LICENSE) ← venv-clean `pillow-13.0.0.dist-info/licenses/LICENSE`；78,481 bytes；SHA-256 `988ffe8ab3480b0f4e9a0ab2702bffd73d9fb6b47198043fb3ba101a62fac236`。
- [`python-packages/pyyaml-6.0.5/LICENSE`](python-packages/pyyaml-6.0.5/LICENSE) ← venv-clean `pyyaml-6.0.5.dist-info/licenses/LICENSE`；1,101 bytes；SHA-256 `8d3928f9dc4490fd635707cb88eb26bd764102a7282954307d3e5167a577e8a4`。
- [`python-packages/comtypes-1.5.1/LICENSE.txt`](python-packages/comtypes-1.5.1/LICENSE.txt) ← venv-clean `comtypes-1.5.1.dist-info/licenses/LICENSE.txt`；1,273 bytes；SHA-256 `3b1767f010980b46926b23bf0afce5d72f3359ee5e2b27baca71b9b4209ab383`。
- [`python-packages/onnxruntime-1.32.0/LICENSE`](python-packages/onnxruntime-1.32.0/LICENSE) ← venv-clean `onnxruntime/LICENSE`；1,094 bytes；SHA-256 `c250d6278f0b47a6439fb7592b08b58a55eb9f535aa49a1db63211c3f982b674`。
- [`python-packages/onnxruntime-1.32.0/ThirdPartyNotices.txt`](python-packages/onnxruntime-1.32.0/ThirdPartyNotices.txt) ← venv-clean `onnxruntime/ThirdPartyNotices.txt`；341,120 bytes；SHA-256 `bf8073fd6a112ac2a656bb60799652127e881689e51d37ad20df446cd5188b2d`。

说明：PyYAML 与 comtypes 的许可正文与旧版本逐字节相同，但归档路径/来源已按当前版本 6.0.5/1.5.1 重建，不再沿用旧版本标签。OpenCV wrapper LICENSE 文本也与旧样本相同，但本归档从 4.14.0.94 dist-info 重新复制；`LICENSE-3RD-PARTY.txt` 已更新为新版 182,909 字节文本。onnxruntime 1.32.0 wheel 的 dist-info 无许可文件，因此从**同版本安装包的包根目录** `onnxruntime/LICENSE` 与 `ThirdPartyNotices.txt` 逐字节复制（不是旧 1.31.0 版本）。

### 5.2 新增的环境依赖/构建工具原文

- [`python-packages/altgraph-0.17.5/LICENSE`](python-packages/altgraph-0.17.5/LICENSE) ← `altgraph-0.17.5.dist-info/LICENSE`；SHA-256 `6c194d6db0c64d45535d10c95142b9b0cda7b7dcc7f1ddee302b3d536f3dbe46`。
- [`python-packages/colorama-0.4.6/LICENSE.txt`](python-packages/colorama-0.4.6/LICENSE.txt) ← `colorama-0.4.6.dist-info/licenses/LICENSE.txt`；SHA-256 `cac35c02686e5d04a5a7140bfb3b36e73aed496656e891102e428886d7930318`。
- [`python-packages/comtypes-1.5.1/LICENSE.txt`](python-packages/comtypes-1.5.1/LICENSE.txt) ← `comtypes-1.5.1.dist-info/licenses/LICENSE.txt`；SHA-256 `3b1767f010980b46926b23bf0afce5d72f3359ee5e2b27baca71b9b4209ab383`。
- [`python-packages/flatbuffers-26.12.11/LICENSE`](python-packages/flatbuffers-26.12.11/LICENSE) ← `flatbuffers-26.12.11.dist-info/licenses/LICENSE`；SHA-256 `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`。
- [`python-packages/packaging-26.4/LICENSE`](python-packages/packaging-26.4/LICENSE) ← `packaging-26.4.dist-info/licenses/LICENSE`；SHA-256 `cad1ef5bd340d73e074ba614d26f7deaca5c7940c3d8c34852e65c4909686c48`。
- [`python-packages/packaging-26.4/LICENSE.APACHE`](python-packages/packaging-26.4/LICENSE.APACHE) ← `packaging-26.4.dist-info/licenses/LICENSE.APACHE`；SHA-256 `0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594`。
- [`python-packages/packaging-26.4/LICENSE.BSD`](python-packages/packaging-26.4/LICENSE.BSD) ← `packaging-26.4.dist-info/licenses/LICENSE.BSD`；SHA-256 `b70e7e9b742f1cc6f948b34c16aa39ffece94196364bc88ff0d2180f0028fac5`。
- [`python-packages/pefile-2024.8.26/LICENSE`](python-packages/pefile-2024.8.26/LICENSE) ← `pefile-2024.8.26.dist-info/LICENSE`；SHA-256 `b44409c067c6da52bfb54bb6624fb11a7b52157c3a13ae1400232f8196e86ad3`。
- [`python-packages/pip-25.0.1/LICENSE.txt`](python-packages/pip-25.0.1/LICENSE.txt) ← `pip-25.0.1.dist-info/LICENSE.txt`；SHA-256 `634300a669d49aeae65b12c6c48c924c51a4cdf3d1ff086dc3456dc8bcaa2104`。
- [`python-packages/protobuf-7.37.1/LICENSE`](python-packages/protobuf-7.37.1/LICENSE) ← `protobuf-7.37.1.dist-info/LICENSE`；SHA-256 `6e5e117324afd944dcf67f36cf329843bc1a92229a8cd9bb573d7a83130fea7d`。
- [`python-packages/pyinstaller-6.22.3/COPYING.txt`](python-packages/pyinstaller-6.22.3/COPYING.txt) ← `pyinstaller-6.22.3.dist-info/licenses/COPYING.txt`；SHA-256 `0598064c7d2718e38d7914a7d08343b2fa008e3bea9ebba2aa7a6ffa5900dd64`。
- [`python-packages/pyinstaller_hooks_contrib-2026.11/LICENSE`](python-packages/pyinstaller_hooks_contrib-2026.11/LICENSE) ← `pyinstaller_hooks_contrib-2026.11.dist-info/licenses/LICENSE`；SHA-256 `91d0baaff00773038e72c0a1fc9d5d2d38706b7a2b9c04f34296608f931b9cd0`。
- [`python-packages/pywin32_ctypes-0.2.3/LICENSE.txt`](python-packages/pywin32_ctypes-0.2.3/LICENSE.txt) ← `pywin32_ctypes-0.2.3.dist-info/LICENSE.txt`；SHA-256 `dfa83b3e2709adfcdb838d9ad55823ca674abb780e60563d9dd9544ccbf785e9`。
- [`python-packages/pywinauto-0.6.9/LICENSE`](python-packages/pywinauto-0.6.9/LICENSE) ← `pywinauto-0.6.9.dist-info/LICENSE`；SHA-256 `18a999a95b7b23d86c410b4534e44d69f6d8ce13c3a53719b06ab895d8a2e73a`。
- [`python-packages/setuptools-84.2.1/LICENSE`](python-packages/setuptools-84.2.1/LICENSE) ← `setuptools-84.2.1.dist-info/licenses/LICENSE`；SHA-256 `86da0f01aeae46348a3c3d465195dc1ceccde79f79e87769a64b8da04b2a4741`。
- [`python-packages/six-1.17.0/LICENSE`](python-packages/six-1.17.0/LICENSE) ← `six-1.17.0.dist-info/LICENSE`；SHA-256 `4375ba20e2b9c6c4e7cad2940a628fd90e95cc3d50ee92aae755715d8ba1fbd0`。
- [`python-packages/tqdm-4.70.2/LICENCE`](python-packages/tqdm-4.70.2/LICENCE) ← `tqdm-4.70.2.dist-info/licenses/LICENCE`；SHA-256 `fcff87c3a47ce8028a8512aa182d4fcf0ad1c90544ee75cf9b343684cac194de`。
- [`python-packages/vgamepad-0.2.0/LICENSE`](python-packages/vgamepad-0.2.0/LICENSE) ← `vgamepad-0.2.0.dist-info/licenses/LICENSE`；SHA-256 `4210df3ca4cd1b85e84b1210dcb8c46e93dce722e5f9f448d428b246478b8aef`。

B/C 类文本在 manifest 中明确标为环境依赖候选/构建工具，不因归档而改称实际随包运行时。

### 5.3 从当前归档移除的历史版本专属文本

以下旧参考样本目录不再出现在当前 manifest/归档（Git 历史仍可追溯）：`charset_normalizer-3.5.2`（1 条）、`threadpoolctl-3.7.0`（1 条）、`typing_extensions-4.16.0`（1 条）、`opencv_python_headless-4.10.0.84`（2 条）、`opencv_contrib_python-4.11.0.86`（2 条）、`pillow-12.3.0`（1 条）、`comtypes-1.5.0`（1 条）、`onnxruntime-1.31.0`（2 条）、`pyyaml-6.0.3`（1 条），共 12 条。前 3 个发行版不在 venv-clean；其余 6 个使用当前版本的新目录/新原文。当前环境无 charset-normalizer/threadpoolctl/typing_extensions 安装证据；不据此断言最终 exe PYZ 内绝无相关代码，只是不再把旧版本登记为实际随包。

### 5.4 路径缩短记录

- 历史路径缩短规则仍有效：126 个 Qt WebEngine 官方页面移至 `licenses/qt/qte3p/qte3p-<short>.html`，5 个过长非 Qt 文本移至各自发行版目录的 `short/`。共 131 个 relocated；8 个 Qt slug 被截短。原始官方页面字节未改，官方索引字节未改。该历史记录**不**声称后来按版本刷新/新增的文本与旧提交逐字节相同。
- 当前 192 个登记文本最长 `_internal/<path>` 为 **89** 字符，最长 basename 为 **61** 字符；>100 字符的路径 0 条。

## 6. 校验命令与结果口径

从仓库/worktree 根运行：

```powershell
python licenses/verify_third_party_licenses.py --root .
python licenses/verify_third_party_licenses.py --root . --check-installed --site-packages F:\bsp\_research\release-five\deps\venv-clean\Lib\site-packages
python licenses/verify_third_party_licenses.py --root . --package-root F:\bsp\_research\release-five\final-integrated\dist\ConvenientSilverPalace
```

实测：三个命令均 exit 0；30 个发行版分类为 A=14/B=9/C=7；192 个登记文本逐个字节数/SHA-256/UTF-8/内容特征通过；435 条本地 Markdown 链接有效；126 个 Qt 官方索引 href 全部映射至哈希一致的本地短名页面；`--check-installed` 验证 30/30 个 METADATA 与 58 个安装原文路径；`--package-root` 复核 575 文件/568,396,817 字节、整树摘要 `77445e1f2f775e421f598a93d2eeca425feea35b6df0ae5be8374bf931dbe763` 与 196 个归属文件。校验通过仅证明证据记录一致，不证明法律义务已履行。

## 7. 发布衔接与证据限制

- **只读候选仍含旧说明材料**：检查时 `_internal` 的 `THIRD_PARTY_NOTICES.md`、`docs/CREDITS.md`、`licenses/manifest.json` 哈希见 `manifest.final_candidate_inventory.candidate_license_material_observed`。本提交刷新的是 `release/v1-license` 分支发布材料；正式发布前须把它们放入发布 staging/重建产物并重跑校验，否则实际候选仍会分发旧通知与旧归档。
- **v1 vendor 裁剪未实测**：lead 计划只随 vgamepad 运行时包/Client DLL/LICENSE 与 OK-SP 五个运行时数据/权重文件；仓库保留完整参考副本。构建后应更新候选树哈希、文件计数、vendor 归属、风险表并重跑 `--package-root`。
- **工程无法解决的风险**：Qt 多许可/商业与 LGPL-GPL 义务、源码/要约/可重链接、Chromium notices、`opengl32sw.dll` 及其他 Qt 内第三方、RapidOCR 权重、OK-SP、游戏/AI 素材、MSVC 再分发资格、ViGEmClient 版本对应、CPython 静态库穷尽性，以及未解包 PYZ 的依赖状态，均不以校验通过表示已解决。
