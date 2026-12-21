# 开发、测试与打包

面向想从源码运行、修改或构建 CSP 的用户。普通使用者请看 [README](../README.md) 和 [USER_GUIDE](USER_GUIDE.md)。

## 环境

- Windows 10 / 11 64 位，Python 3.12（64 位）。
- 依赖见根目录 `requirements.txt`：

```bat
python -m pip install -r requirements.txt
```

- 游戏需以管理员权限运行；源码 GUI 用 `gui.bat` 启动（请求管理员），或从管理员终端运行 `pythonw gui\qt_app.py`。
- 首次运行会生成 `logs/`、`shots/`、`config.json`（均已 `.gitignore`，不提交）。
- 个人抽卡存档 `data/gacha_history.json` **不提交、不进公开包、不进自检硬性要求**。

## 目录结构

```
main.py                       CLI 入口
gui_launcher.py               EXE / --selftest 入口
gui/
  qt_app.py                   PySide6 主界面与全部交互
  qt_i18n.py                  静态控件双语转换
sc/
  game.py, w32.py, live.py    游戏窗口/截图/输入/OCR 封装
  actions.py, screens.py      画面识别、安全点击、OCR 归一化
  config.py, stop.py, hotkey.py, logbus.py, shots_cleanup.py
  i18n.py, i18n_catalog.py    界面双语
  game_lang.py                英文游戏 OCR → 中文规范标签
  routelib.py, worldmap.py    路线读写/站点选点/地图 SIFT 定位与投影
  mapsite.py, gucia.py, minimap.py, record.py, macro.py, ...
  vision.py, fightdsl.py, gp.py, uikit.py, padnav.py
tasks/
  daily.py, training.py, roaming.py, todo.py, gift.py, estate.py, teleport.py
  gacha.py, gather.py, gather_route.py, combat.py, combat_oksp.py, autofight.py
  vine.py, coffee.py, game_settings.py, launch.py, launch_task.py
routes/mistletoe_bridgehead.json   内置采集路线
data/                       地图、点位、图标映射、战斗策略（不含个人抽卡历史）
templates/                  画面识别模板
vendor/vgamepad-0.2.0       虚拟手柄（MIT，保留 LICENSE）
vendor/oksp_ref             简化战斗参考模板/权重（见 CREDITS）
gui/assets/                 图标、背景、抽卡缩略图
docs/                       用户文档、图片与本开发说明
tools/                      测试与开发脚本
ConvenientSilverPalace.spec PyInstaller 打包配置
```

## 架构概览

1. `Game`/`Live` 负责找到 `SilverPalace` 窗口、按 BASE 1538×870 归一化截图，并把基准坐标按实际窗口尺寸换算成屏幕坐标。
2. 每次发送输入/截图前 `ensure_foreground()` 会确认游戏在前台；不是前台时尝试切回，失败就抛错中止，避免输入落到其他窗口。
3. `Actions` 提供 OCR、文本查找与白名单点击（`safe_click_text` 只接受完整按钮词，降低误点风险）。
4. `tasks/*` 是按画面状态推进的任务；GUI 只通过 `MainWindow` 的勾选状态和按钮把用户选择传给这些任务。
5. `sc/routelib.py` 管理路线 JSON 与站点数据；`tasks/gather_route.py` 回放预设（地图对齐 → 拖动寻找图钉 → 传送 → 闭环走位 → F 拾取）。
6. 后台状态轮询在独立线程中只做模板匹配；中文/异分辨率下若模板未命中，再用右下角 HUD 的局部 OCR（约 0.3 秒）识别世界画面，不阻塞界面。

## 运行与自检

```bat
python main.py selftest
python main.py daily --dry
python main.py routes
python main.py route_run mistletoe_bridgehead --dry
```

`gui_launcher.py --selftest`（冻结后使用 `ConvenientSilverPalace.exe --selftest`）只做导入、资源、OCR 和双语/路线自检并写 `logs/exe_selftest.txt`，不启动界面、不操作游戏。

## 自动测试

大多数测试为纯离线，不发送游戏输入；Qt 测试使用 offscreen 模式。以下测试在公开仓库内可直接运行：

```bat
set PYTHONPATH=%CD%
python tools/test_i18n_offline.py
python tools/test_routes_offline.py
python tools/test_gui_i18n_offline.py
python tools/test_gui_responsive_offline.py
python tools/test_gui_actions_offline.py
python tools/test_gather_offline.py
python tools/test_gucia_offline.py
python tools/test_worldmap_offline.py
python tools/test_minimap_offline.py
python tools/test_map_waypoint.py
python tools/test_p0_offline.py
python tools/test_vine_offline.py
python tools/test_todo.py
python tools/test_fast100.py
python tools/test_gacha_icons.py
python tools/test_screens_focus.py
python tools/test_fightdsl.py
```

说明：

- 依赖本机实机截图/日志的测试会在缺少素材时自动跳过对应断言；纯函数与合成数据测试仍会执行。
- 公开仓库不包含 `shots/`、`logs/`、个人抽卡历史与 Gucia Library 数据。
- `tools/test_gui_actions_offline.py` 是 v0.1 新增的用户端交互回归测试：用真实的 Qt 控件点击/勾选/下拉/输入，检查每日页、任务页、工具页、抽卡、设置与一键菜单是否按用户选择分发，并用临时目录保存配置，不修改真实配置。
- `tools/test_gui_responsive_offline.py` 检验慢检测（0.4 秒）时界面定时器仍能在约 30 毫秒触发。
- `tools/test_gui_i18n_offline.py` 检查英文界面无漏翻中文（游戏专名/示例名称/抽卡数据除外）。

开发机上的额外测试夹具脚本（`job_*.py` 等）不随公开仓库分发。

## 实机验证记录（v0.1）

2026-12-22 01:45–04:54，游戏客户端 1.0.1.16，中文客户端，通过真实 PySide6 界面（真实控件点击/勾选、真实后台线程）完成：

- **01:59–02:23（重置前）**：只读读取今日待办与回世界；默认 8 步每日流程；签到兼容修复后单步复测；任务页「日常筹备 / 实战锻炼 / 一阶 / 1 轮 / 30 精力」单独历练成功；抽卡页刷新 112 → 157 条；采集路线跨区传送并到达 3/3 路径点（节点未刷新）；干跑无操作。
- **04:05–04:16（04:00 重置后）**：默认 8 步完整执行。实测发现并随后修复：送礼任务在第 4 行导致步骤误跳过；活跃数字 70/90 的 OCR 漏读/截断。
- **04:18–04:19**：只读滚动探测，确认任务共 5 条；修复后 `read_roaming` 返回 5 条、活跃 70。
- **04:21–04:27**：送礼步骤修复后连续两次实机测试：第一次暴露 `/800` 丢失解析错误，修正后成功送出永生花束 +200（次数 3→2）。
- **04:27–04:45**：快速 100 分多段复测（最初一轮因驱动测试超时 520 秒被中止，属于测试脚本超时，不是产品异常；随后用 760 秒超时续跑）。修复后正确读取活跃 90，完成 1 轮历练、领奖并升至 150，按目标 100 停止。历次测试合计消耗约 120 精力。
- **04:45–04:46**：概览「一键」实测：已在世界时 4 秒检测到世界，执行勾选邮件并回世界（冷启动/登录分支未重跑）。
- **04:47–04:49**：城中大事补领（实验）扫描 9 个活动页，当前账号无可领奖励（0 次），正常回世界。
- **04:49–04:53**：每日抽卡记录录入：四个卡池 OCR，196 行，新增 39 条，存档共 196 条，约 210 秒，回世界。
- **04:53–04:54**：概览 → 任务页只读读取：自动只读滚动后读到 5 条，再点工具「回世界」成功。

**未覆盖或待验证**：英文客户端逐屏 OCR、采集物刷新后的 F 拾取、红藤/咖啡/自动战斗/战斗探测/观战采样的完整实机重跑、地图 tab 重做、城中大事实际领取分支；一键冷启动/登录链本轮未重跑。

**公开测试**：`tools/` 下 17 个测试文件在仅含 Git 跟踪文件的干净副本中全部通过（清空 `PYTHONPATH` 从副本根目录运行）。`test_gui_actions_offline.py` 覆盖所有工具/任务/每日/设置按钮按用户选择分发；`test_fast100.py` 覆盖礼物预览在缺少 `/800` 时的增量拆分；`test_todo.py` 覆盖滚动任务合并和垃圾行过滤。

## 打包

使用 PyInstaller，配置在 `ConvenientSilverPalace.spec`：

```bat
set SP_EXE_ADMIN=1
python -m PyInstaller --noconfirm --clean ConvenientSilverPalace.spec
```

产物：

- `dist\ConvenientSilverPalace\ConvenientSilverPalace.exe` 加 `_internal\`（整个文件夹分发）。
- `ConvenientSilverPalace.exe --selftest` 在管理员上下文运行自检。
- 发布压缩包命名：`CSP-v0.1-beta-win64.zip`（只压缩 `dist\ConvenientSilverPalace`，不含 `logs/`、`shots/`、个人配置或 `data/gacha_history.json`）。
- 公开构建的 spec 显式列出 `data/` 下的 4 个文件，**不会打包你的 gacha_history.json**。首次运行默认配置由 `sc/config.py` 生成。
- 不要把 `dist/`、`build/`、`logs/`、`shots/`、`config.json` 提交到 Git；`.gitignore` 已处理。

版本信息：v0.1 Beta / 2026-12-22；内部包入口 `ConvenientSilverPalace.exe`。计划任务兼容名仍为 `SilverPalaceAutoLaunch`（由 `python main.py launch` 首次注册）。

## 发布前检查清单

- 运行全部离线测试并通过。
- 构建后运行 `ConvenientSilverPalace.exe --selftest`，确认 `SELFTEST_RC=0`。
- 检查 zip 中没有 `logs/`、`shots/`、`config.json`、`data/gacha_history.json`、UID 截图。
- 更新 `README.md` 的验证状态、`docs/CHANGELOG.md` 和版本标签。
- 确认 `gh auth status` 登录正确账号，再创建 tag 与预发布版本。
