# 采集路线系统（预设 · 录制 · 跨区传送）

本文面向想了解采集路线原理、或想添加新材料/新城区路线的高级用户。普通使用者只需要看 [README](../README.md) 的「采集路线」和 [USER_GUIDE](USER_GUIDE.md)。

当前版本：v1.5.2（2027-01-01）；路线基础设施沿用 2026-12-22 的研究口径，采集成功率限制见 [GATHER_ROUTES_STATUS.md](GATHER_ROUTES_STATUS.md)。

## 1. 它解决什么问题

网站地图给出的是材料刷新点/图钉的**平面坐标**，没有墙、楼梯、屋顶、树篱、庭院和可达性。所以 CSP 不会拿网站坐标直接画直线让人物走；它把路线分成两部分：

1. **站点数据（选点）**：告诉我们目标材料在哪些图钉附近、候选采集点坐标。
2. **实机路线（录制）**：我们在游戏里实际走通一次，用世界地图定位、方向校准和移动闭环记录真实可走的路径点，再存成 `routes/<id>.json`。

回放时按预设真实走位，不会重新从网站选点。如果录制时某个点走不到/被挡住，就不会纳入（除非显式允许 partial 的录制）。

## 2. 数据来源

| 来源 | 内容 | 如何进入 CSP |
|---|---|---|
| **korv.top 白银城全收集地图** | 采集、宝箱、探索等点位坐标（随程序提供：`data/map_points.json`） | 默认数据源 |
| **Gucia Library**（Hyperlayer / 五号） | 更完整的采集物/图钉/区域坐标（用户本机的解压目录） | 仅在用户选择目录时只读读取；**不随 CSP 分发**其 `data.js` 和美术素材 |
| 游戏内地图底图 | `data/map.webp`（游戏城市地图图像） | 用于 SIFT 对齐与坐标投影 |

合并规则：`--source both` 会合并两边的点位并去重；`--source korv.top` 只用内置数据；`--source gucia` 只用本机 Gucia 目录。Gucia 数据不随包分发，因此默认情况下只能使用 korv.top。

## 3. 跨城区传送与地图定位

### 关键结论（2026-12-21 更正）

游戏城市地图是**一张连续地图**，不是每个城区互不相通的几张图。已解锁的**思维图钉（Cognito Pin）**可以在任意城区之间快速移动；图钉不在当前视野时，拖动地图就能找到。之前的研究笔记曾误记为“地图只显示/传送当前区域”，已更正。

### 回放时传送图钉的步骤

1. 回到游戏世界，打开城市地图（并关闭残留面板）。
2. 用 SIFT 将当前画面与完整城市地图对齐，把目标图钉的平面坐标投影到屏幕。
3. 如果图钉不在可点击区域：
   - 计算把图钉向画面中心移动所需的鼠标拖动向量；
   - 自动用左键拖动地图（每次最多 460px，最多 12 次；每次后重新对齐，最多 3 次对齐重试）；
   - 图钉移入可点击区域后停止，如果多次拖动仍不移动/仍不可见则中止并提示 `pin_offscreen`。
4. 点击图钉 → 点击「快速移动」→ 如有确认弹窗则确认 → 等待回到游戏世界。
5. 走到路线起点前会先做方向/速度校准（按 W 测位移），然后用闭环小步导航到每个路径点。

### 实测记录

- 2026-12-21 15:20（公司分部 → 桥前区）：TP0202 初始投影 `(-410,-76)`，拖动一次 `(+460,+200)` 到 `(50,124)`；点击图钉并快速移动成功，落地约 `(3308.15, 1822.7)`；走位回放到达 3/3 路径点。
- 2026-12-22 02:18（用户端 GUI「只运行选中的采集路线」）：TP0202 初始投影 `(-1497,-147)`，自动拖动 4 次 `(+460,+118)` 等后到 `(342,325)`；传送成功，3/3 路径点全部到达。
- 2026-12-20 23:30 前后：三个花坛采集点 `GM0205/GM0208/GM0211` 人工与旧脚本都实机按 F 采到过。
- 2026-12-21 15:20 与 2026-12-22 02:22：到达点位后按 F 均没有新的拾取提示；采集物距上次采集已超过 48 小时未刷新。因此当前路线验证状态是：**跨区传送与走位已回放验证，拾取待刷新复测**。

### 采集物刷新时间

- 已经确认：**不是随每日 04:00 重置**（12-20 23:30 采过，12-21 15:20 和 12-22 02:22 都未刷新）。
- 用户怀疑像原神一样每 3 天刷新；联网检索过 GameTrek、AllThingsHow、Wotpack 等页面，**没有找到官方或攻略明确说明“3 天刷新”的权威来源**。每日/周常重置清单通常只列任务、商店等，不包含开放世界采集物。
- 目前只能等待实际刷新后复测。如果按“72 小时”估算，应在 12-23 23:30 之后；若之后仍不刷新，则周期更长或有其他条件。届时再跑一次路线即可把 `auto_replay_verified` 改为 `true`。

> 采集节点未刷新时，路线仍会正常走完、按 F，只是拾取计数为 0。这不算传送或走位失败。

## 4. 内置预设

文件：`routes/mistletoe_bridgehead.json`

- 名称：金枝槲寄生 · 桥前区（Golden Mistletoe · Bridgehead）
- 材料：`gather_mistletoe`（金枝槲寄生）
- 区域：桥前区（Bridgehead）
- 数据源：Gucia Library + korv.top（合并）
- 站点：TP0202 周围 120px 内 6 个候选中的 3 个实机可达花坛点：`GM0205`、`GM0208`、`GM0211`；树篱侧的 `GM0207/GM0209/GM0210` 没有纳入。
- 传送图钉：TP0202（Gucia 平面坐标 `[3304.4, 1823.0]`）
- 路径点（录制得到的实际到达位置，`action=pickup`）：
  - `GM0205`: `(3293.4, 1806.2)`
  - `GM0208`: `(3286.82, 1808.26)`
  - `GM0211`: `(3270.84, 1811.54)`
- 到达容差：`tolerance=4.0`（Gucia 坐标单位）；到达后按 F。
- 验证字段：
  - `verified=true`：至少有一次实机拾取完成；
  - `auto_replay_walk_verified=true`：预设回放器的跨区传送 + 走位已实机跑通；
  - `auto_replay_verified=false`：预设回放器尚未在一次运行中完成全部 3 次拾取（等待刷新复测）。

## 5. JSON 结构

```json
{
  "schema": 1,
  "id": "mistletoe_bridgehead",
  "name": {"zh": "金枝槲寄生 · 桥前区", "en": "Golden Mistletoe · Bridgehead"},
  "material": {"id": "gather_mistletoe", "zh": "金枝槲寄生", "en": "Golden Mistletoe"},
  "region": {"zh": "桥前区", "en": "Bridgehead"},
  "teleport": {"pin_id": "TP0202", "pos": [3304.4, 1823.0]},
  "waypoints": [
    {"x": 3293.4, "y": 1806.2, "action": "pickup", "target_id": "GM0205", "tolerance": 4.0}
  ],
  "recorded": true,
  "verified": true,
  "auto_replay_walk_verified": true,
  "auto_replay_verified": false,
  "source_sites": ["gucia", "korv.top"],
  "verification": {},
  "notes": {}
}
```

字段说明：

- `action`: `pickup` 到达后按 F；`goto` 只走到，不按 F；省略等同 `goto`。
- `tolerance`: 到达判定距离，默认 3.0；单位是 Gucia 地图坐标（不是像素）。
- `recorded`: 是否经过实机录制；未录制的站点草稿在 GUI 中不可勾选。
- `verified`: 是否曾实机到达并完成拾取（人工或自动录制都算）。
- `auto_replay_walk_verified`: 预设回放器是否已实机通过跨区传送和全部路径点。
- `auto_replay_verified`: 预设回放器是否在一次运行中完成全部 `pickup`。
- `source_sites` / `verification` / `notes`: 元数据，不影响回放。

## 6. 命令

```bat
:: 列出所有路线
python main.py routes

:: 根据站点数据规划候选（不写入预设；默认用内置 korv.top 数据）
python main.py route_plan gather_mistletoe --region 桥前区 --source korv.top

:: 如果本机有 Gucia Library 解压目录，可合并两边数据：
python main.py route_plan gather_mistletoe --region 桥前区 --source both --gucia-dir F:\GuciaLibrary

:: 实机录制一条新路线（管理员；会实际移动和按 F）
python main.py route_record gather_mistletoe --region 桥前区 --id mistletoe_bridgehead --material gather_mistletoe --source korv.top --targets GM0205,GM0208,GM0211

:: 干跑校验
python main.py route_run mistletoe_bridgehead --dry

:: 实机回放
python main.py route_run mistletoe_bridgehead
```

`route_record` 只有所有目标都拾取成功才会写预设；失败或部分成功不会覆盖已有预设（除非在代码调用中显式允许 partial）。录制会记录实际到达的位置作为 `waypoints`，并填入 `recorded_at`、`record_stats`、`verification`。

`route_plan` / `route_record` 默认使用内置 korv.top 数据即可（`--source korv.top`）；选择 `--source gucia` 或 `both` 时需提供本机 Gucia 目录（`--gucia-dir` 或配置里的 `gucia_dir`）。内置预设的 `source_sites` 记录了录制时合并了 Gucia + korv.top 数据。站点数据的版权见 [CREDITS](CREDITS.md)。

## 7. 限制

- **站点坐标不含可行走信息**：必须实机录制；录制失败的路线不会保存。
- **2D 站点不含高度层（2026-12-22 补充）**：其他 3 种采集物（小罐螺 / 可回收白砂 / 短效电激核心）大量节点位于屋顶、屋顶花园、平台、檐口、下水道；当前地面直线路线器会被楼体/花坛阻挡，水平 3–4 米内按 F 也不会触发（垂直有高差）。实测记录见 [GATHER_ROUTES_STATUS.md](GATHER_ROUTES_STATUS.md)。
- **速度较慢**：每个移动小步都会重新打开地图做 SIFT 定位（约 20 秒/次），一条 3 点路线约 3–5 分钟。后续版本可研究小地图定位或航点缓存，但 v0.1 未接入。
- **图钉必须已解锁且地图可拖动**：未解锁或多次拖动都找不到图钉会中止；不盲点。
- **路线列表在 GUI 启动时读取**：新增/删除路线 JSON 后需重启 CSP 才会出现在列表里。
- **游戏更新**：地图底图、窗口布局、OCR 文案变化都可能导致定位失败；需要更新模板/词表并重新实测。
- **不处理跨图/副本内采集**：目前仅支持城市大世界路线。

更多界面操作见 [USER_GUIDE.md](USER_GUIDE.md)。
