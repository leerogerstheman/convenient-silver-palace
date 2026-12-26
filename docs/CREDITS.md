# 数据来源、第三方组件与声明

CSP（Convenient Silver Palace）是非官方、非营利的爱好者工具，与《白银之城》的开发/发行方 Elementa、乐元素及相关权利人**没有隶属、合作或背书关系**。《白银之城》的游戏画面、角色、卡面、图标、地图、界面素材和名称版权归各自权利人所有；CSP 只在本地运行所需的最小范围内使用这些素材（如界面识别模板、地图底图、抽卡图标），不主张任何所有权。若权利人认为某项素材不适合再分发，请联系仓库维护者移除。

## 游戏内数据与社区地图

| 来源 | 用途 | 说明 |
|---|---|---|
| **korv.top 白银城全收集地图** | 默认点位数据（`data/map_points.json`） | 玩家社区整理的数据；版权归原作者。CSP 仅用于本地路线规划与地图展示。 |
| **Gucia Library**（Bilibili：Hyperlayer / 五号；https://github.com/Mercynuonuo/gucia-library-map ） | 可选的本机点位数据源 | CSP **不包含**其 `data.js`、图片或美术；只有用户指定本机解压目录时才只读读取。其代码与数据/美术的许可并不相同，详见原仓库说明。 |
| 游戏内地图底图 | `data/map.webp` | 用于城市地图 SIFT 图像对齐与坐标投影；版权归游戏权利人。 |
| 游戏官方公开图标/立绘 | `gui/assets/gacha/*` 与 `data/gacha_icons.json` | 抽卡记录页的本地缩略图展示（来源列表见 `data/gacha_icons.json`）；缺少图标时自动退回文字卡片。 |
| 界面识别模板 | `templates/*.png`、`gui/assets/*` | 由本项目从游戏画面截取、裁剪或绘制，用于识别按钮、面板、图标与咖啡工坊等交互控件。 |

## 项目自绘图标与 AI 生成素材

| 来源 | 用途 | 说明 |
|---|---|---|
| 本项目自制应用图标（辛德瑞拉 Q 版） | `gui/assets/app.ico`、`gui/assets/app_256.png`、`gui/assets/app_1024.png` | 2026-12-26 使用本机 ComfyUI + Anima Turbo V1.2 与社区角色 LoRA 生成，经项目挑选后采用；**不是游戏官方图标**。`app_1024.png` 为未修改的原始生成图；`app.ico`（16–256 px）与 `app_256.png` 由母版等比缩放并加圆角透明蒙版。角色与游戏设定相关的权利仍归原权利人，本图标仅作为非官方爱好者工具的识别标志。 |

## 参考实现与第三方组件

- **vgamepad 0.2.0**（Yann Bouteiller）：虚拟手柄支持，MIT License；许可原文见 `vendor/vgamepad-0.2.0/LICENSE`。包内保留了第三方目录中的 LICENSE 与说明文件。
- **OK-SP（作者 Els00Qan，https://github.com/Els00Qan/ok-sp ）**：`tasks/combat_oksp.py` 的简化模式 HUD 识别思路，以及 `vendor/oksp_ref/` 下的参考模板/权重文件；来源与原作者见该目录原 README/CHANGELOG。**OK-SP 的 README 也明确提示：游戏公告禁止第三方辅助工具与自动挂机，使用有封号风险。** 本仓库未包含 OK-SP 的完整程序或安装包；如原作者对再分发参考片段有异议，请告知移除，并请以上游仓库的许可为准。
- **Python 运行库**：PySide6（Qt for Python）、OpenCV、NumPy、psutil、pywinauto、RapidOCR / onnxruntime、Pillow 等；它们分别遵循各自的开源许可（如 LGPL/GPL、Apache-2.0、BSD、MIT 等）。发布包中的二进制文件保留其各自的许可条款。
- 构建工具：PyInstaller（GPL with bootloader exception）。

## 攻略与资料参考

制作与验证过程中参考过以下公开资料（仅作事实核对，不代表其认可本项目）：

- GameTrek — *Cognito Pins: Fast Travel and City Cognition Guide*：<https://gmtreks.com/silver-palace/page/01M9T2D55YE58R5CS1QVMDGYXS>
- AllThingsHow — *Silver Palace Daily and Weekly Checklist and Reset Times*：<https://allthings.how/silver-palace-daily-and-weekly-checklist-resets-at-20-00-utc/>
- Wotpack — *Silver Mistletoe in Silver Palace*：<https://wotpack.ru/en/serebryanaya-omela-v-silver-palace-gde-nayti-i-kupit/>

## 本项目许可

- 仓库内 CSP 自有代码目前**没有单独附加开源许可证文件**，默认保留所有权利；若你需要复用或再分发，请先通过 Issues 联系维护者。
- 第三方组件、参考实现与游戏素材仍分别遵循其原有许可或权利归属（见上）。
- v0.1 Beta 为测试版，接口与文件格式可能在后续版本变化。

## 声明

- 使用 CSP 即表示你理解并接受：第三方自动化可能违反游戏服务条款并导致账号处罚；CSP 作者不对账号、数据或设备损失负责。
- CSP 不会上传任何日志、截图、UID、抽卡记录或设置到网络；发布包与仓库不包含作者个人的抽卡存档、日志或游戏账号信息。
- 如你是权利人并希望移除某项内容，请通过 GitHub Issues 联系；我们会尽快处理。
