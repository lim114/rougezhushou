# 项目结构优化与代码深化施工交接档（v1 · 已被 v2 总方案升级替代）

> [!IMPORTANT]
> **本文件已被 [2026-12-02-architecture-v2-handoff.md](2026-12-02-architecture-v2-handoff.md) 正式升级替代！**
> 施工模型请以 **v2 总方案** 为主流程执行（直接整合双进程视觉解耦、构建期 `knowledge.sqlite` 知识包、单实例 `QWebEngineView` 主资料浮窗与计算引擎规则化，避免先做 JSON 加载器/`QWidget` 折叠再返工）。本文件第四节（11 个循环依赖拆解表）、第五节（8 个动态 `import_module` 清单）与第七节（29 个快照测试清单）仍作为精确明细参考保留。

- **制定日期**：2026-12-02
- **基准分支与提交**：`main` @ `e225e2e14`（`Record long-row convolution trials and OCR handoff`）
- **当前功能节**：第 473 节（本任务属于**维护性结构重构**，**不增加功能节数**）
- **目标开发分支**：从 `main` 新建短期分支 `refactor/structure`，分阶段提交，验收通过后普通推送（禁止 force push）并合入 `main`
- **角色分工**：本文件由架构规划对话产出，**实际代码修改、测试、AOCI 同步与提交由后续施工模型按本文分阶段执行**

---

## 一、已获用户明确授权的决策范围

1. **重构深度**：**Layer 1（骨架重塑 + 零循环依赖 + 基础设施去重 + 仓库清理）+ Layer 2（巨型模块拆解 + 干员引擎/报告策略化 + 同质事件视图声明式折叠）全部实施**，必须按阶段拆分为可独立回归、可 `git bisect` 的提交序列。
2. **新增依赖（全部已获授权，须按 `AGENTS.md` 固定精确版本并在 `licenses/` 补齐上游许可原文）**：
   - **开发期依赖（新建 `requirements-dev.txt`，不打入运行环境）**：
     - `libcst`（MIT）：一次性无损重写 `import`、`from ... import`、`patch("rouge....")` 及静态模块路径。
     - `import-linter`（BSD-2-Clause）：在 `pyproject.toml` 强制执行分层与独立性架构契约。
     - `pytest`（MIT）：兼容既有全部 `unittest` 用例，用于分组/增量回归与耗时观测。
     - `ruff`（MIT）：静态检查未使用导入、死代码与基本规范（禁止无关全量格式化污染功能 diff）。
   - **运行期依赖（写入 `requirements.txt` 与 `pyproject.toml`）**：
     - `msgspec`（BSD-3-Clause）：用于严格 JSON 解码与容器/清单结构校验（替代 `run_state.py` 手写 150 行容器校验与散落 dict 校验；注意 `msgspec.Struct` 配合 strict 模式可严格区分 `bool`/`int` 并拒绝 JSON 非有限浮点）。
3. **测试保留与归档口径（已纠偏）**：
   - **禁止**按过时的 0.70 版 `CORE_0.70_VERIFICATION.json`（101 模块）裁剪测试。
   - 实际 `tests/` 下共 **998** 个 `test_*.py`：`verification/full-440` 维护清单含 **687** 个选择器（其中 641 个为行为测试），440 节之后另有 **326** 个行为测试（含第 441–473 节玩家功能、近期 OCR/GPU 识别及 2026-11 代码约束整改测试）。
   - **原则**：保留并用 LibCST 迁移全部约 **950+ 个有效行为测试**；仅将约 **29–45 个** 强绑定历史前件目录（`-preparation/before`、`batch-*-before`）、旧 AST 比对（`ast.dump`/`tree(old)`）或封存版本 JSON 摘要的历史快照测试移入 `tests/archive/`，日常不再执行。

---

## 二、施工红线（不可违背）

施工模型在任意阶段动代码前，必须逐条核对并遵守 [AGENTS.md](../../AGENTS.md)：

1. **三条代码约束与防御审批红线**：
   - **校验与异常**：同一可信快照入口校验一次，内部复用；仅在可明确处理错误的边界捕获异常。
   - **函数与抽象**：**禁止在最终合入态保留无实质职责的兼容转发空壳文件**（迁移中间态若短暂使用 shim，合入前必须彻底清除）。
   - **低概率防御审批**：收拢 68 处重复 `runtime-manifest.json` 加载器及拆分巨无霸模块时，**必须 100% 保持既有防御语义等价**（如 symlink 检查、路径穿越检查、异常捕获元组），**严禁私自删除或放宽既有低概率防御**；若盘点出疑似冗余防御，只写入待确认清单，不擅自改动。
2. **OCR `<500ms` 专项隔离**：
   - 严禁触碰 `.local/live-timing-20261123/` 及长行卷积量化/校正实验文件。
   - `rouge/vision/` 在本批仅做**纯文件迁入、破环与接口收口**，不修改 RapidOCR / OpenVINO / `held_icon_opencl.py` 的推理管线、阈值或算法逻辑。
3. **不替换已成熟复用的现有方案**：
   - 保留 `PySide6`、`third_party/qframelesswindow`、`collapsible_section`（vendored `superqt`）、`flow_layout`（vendored Qt 示例）、`wrapped_item_delegate`、`PyQtDarkTheme` 预生成 QSS、`mistune`、`windows-capture`、`pywin32`、`pynput`、`httpx`、`win32cred`（`credentials.py` 仅 23 行，不换 `keyring`）、`held_icon_opencl.py`（不换 `pyopencl`）。
   - **本批不迁移本地状态到 SQLite，不引入 `platformdirs` 改变 `.local/` 路径**。
4. **私有状态与真实入口保护**：
   - 全程使用隔离目录验证，**绝不读取、修改、备份或覆盖** `local-settings.json` 及 `.local/` 下任何私人记录（本局、账号、笔记、聊天绑定、样本）。
   - 必须保持 `run.cmd`（`pythonw.exe -m rouge.app`）启动路径零变更。
5. **根目录 8 个活入口文件不可移动**（`scripts/update_cloud_index.py` 直接绑定）：
   - `AGENTS.md`、`CLOUD_HANDOFF.md`、`CLOUD_INDEX.json`、`DEVELOPMENT_CHECKPOINT.json`、`PROJECT_COMPLETED.md`、`PROJECT_PROGRESS.md`、`PROJECT_REQUIREMENTS.md`、`WORK_IN_PROGRESS.md`。
6. **不重写 Git 历史**：
   - 根目录与脚本归档仅用 `git mv`，不执行 `git filter-repo` 等历史重写操作，避免破坏既有验收回执的 commit SHA-1。
7. **`research/` 运行期依赖策略**：
   - 当前有 **116 个**生产模块在运行期读取 `ROOT / 'research/...'` 并校验 `MANIFEST_SHA256`。本批通过 `rouge/core/resources.py` 的 `research_root()` 统一收口路径查找，**不改动 `research/` 内原件字节，不重算既有 `MANIFEST_SHA256`**（未来若要独立打包 wheel 再单独决策迁移）。
8. **AOCI 索引维护门禁**：
   - `.aoci/config.json` 监控 `rouge/`、`tests/`、`scripts/` 与 `rouge/data/`，且删除审批阈值为 `entry_removal_count=25` / `entry_removal_percent=25`。
   - **禁止在中间阶段反复调用 `aoci_maintain`**。必须等到全部代码与目录达到最终稳定态（Phase 9），再统一执行一次 `aoci_maintain` 并走对应的审批边界。

---

## 三、目标架构与 `import-linter` 强制契约

### 3.1 目标包结构（严格单向 DAG）

```text
rouge/
├── __init__.py
├── app.py                   # 极薄入口：仅做日志/参数解析、装配依赖并拉起 MainWindow（保持 python -m rouge.app）
├── core/                    # 第 0 层（零内部依赖、零 Qt、零 Win32）
│   ├── resources.py         #   importlib.resources('rouge.data') + repo_root()/research_root()/state_root()（收拢 210 处 Path(__file__)）
│   ├── verified_bundle.py   #   统一 runtime-manifest.json 加载校验器（收拢 68 处复制代码，保留全部原防御）+ msgspec 模型
│   ├── json_eq.py           #   严格结构等价 same(a, b)（收拢 14 处手抄实现，消灭 11 模块环）
│   ├── numeric.py           #   原 deployment 中的 _single/_fp/_fp_product/_Q32/NativeNumberError
│   ├── formatting.py        #   原 player_replay.observation_time、report_primitives(section/metric)、value_text 等纯格式化
│   ├── constants.py         #   原 run_config.NORMAL_GRADES、condition_inputs、record_flags、information_scope、operator_options
│   └── frame_buffer.py      #   有界时序帧缓冲（原 frame_buffer.py，零内部依赖）
├── platform/                # 第 1 层（仅允许依赖 core；严禁依赖 ui/engine/data_ref/storage/vision/app）
│   ├── win32_windows.py     #   抽自 app.py 的 list_game_windows 与窗口几何工具
│   ├── windows_dpi.py       #   线程 DPI 上下文
│   ├── capture.py           #   Windows Graphics Capture
│   ├── hotkey.py            #   原 player_hotkey.py
│   ├── game_binding.py      #   原 player_game_binding.py（不再反向导入 app）
│   ├── credentials.py       #   Windows Credential Manager
│   ├── chat.py              #   流式 HTTP 对话客户端
│   ├── desktop_backend.py   #   Node 桥接通信
│   ├── software_pointer.py  #   软件指针采样
│   └── bridge/              #   原 rouge/bridge/*.cjs（Node 桥接脚本）
├── data_ref/                # 第 1 层（仅允许依赖 core；零 Qt、零 Win32、零 engine）
│   ├── catalog.py           #   干员/藏品/节点基础目录（catalog、node_catalog、expansion_reference、public_compendium 等）
│   ├── battle_data.py       #   从 battle_preview / enemy_panel 抽出的纯静态数据加载
│   ├── events/              #   事件与选项静态资料（原 current_* 事件逻辑、event_planning 静态部分、registry 化数据定义）
│   ├── enemies/             #   敌人/首领/辅助机制固定文献资料
│   └── map_refs/            #   固定地图标记、地标、第六层、observed_map_symbols、stage_entry 等
├── storage/                 # 第 2 层（允许依赖 core, data_ref, platform；严禁依赖 ui/vision/PySide6）
│   ├── persistence_install.py
│   ├── run_state.py         #   本局状态（使用 msgspec 替代 150 行手写 _validate_saved_containers；剥离对 map/relic_recognition 的直接依赖）
│   ├── account_cache.py
│   ├── history_store.py     #   原 player_history_store + player_history_codec
│   ├── notes_store.py       #   从 player_notes.py 剥离出的纯文件存储/冲突检测 + player_note_library/export/scopes
│   ├── shop_memory_store.py #   从 player_shop_memory.py 剥离出的纯存储层
│   ├── floor_resources_store.py # 从 player_floor_resources.py 剥离出的纯存储层
│   ├── overlay_settings.py  #   原 player_overlay_settings.py
│   ├── scenario_library.py
│   ├── technology_state.py
│   └── session_recording.py
├── vision/                  # 第 2 层（允许依赖 core, data_ref, platform；严禁依赖 ui/storage/PySide6）
│   ├── ocr_engine.py / ocr_cpu_inference.py / page_ocr.py / dynamic_ocr.py
│   ├── held_icon_opencl.py / held_icon_gpu.py / held_cards.py / held_footer.py
│   ├── recognition.py / recognition_cache.py / recognition_priority.py / page_detection.py / page_features.py
│   ├── run_config_reader.py #   从原 run_config.py 剥离出的图像/徽章读取部分 + run_badges.py
│   └── *_recognition.py / counters / anchors / viewport / hud_* / map_art / map_text_preview / player_hover_match / player_shop_hover
├── engine/                  # 第 2 层（允许依赖 core, data_ref；零 Qt、零 Win32、零 vision/ui）
│   ├── operators/           #   Layer 2B：将 operator_engine.py(1995L) 的 29 个干员硬编码分支拆为注册表策略模块
│   ├── reporting/           #   Layer 2B：将 reporting.py(1600L, build_report 967L) 拆为段生成器注册表
│   ├── combat/              #   damage, timing, sp_events, relics, relic_attributes, deployment, summons, multi_melee, panel_native_*
│   ├── enemy/               #   enemy_environment, enemy_panel(计算部分), enemy_skills, battle_preview(聚合), battle_planning, spawn_reference
│   ├── exploration/         #   exploration_graph(原 _graph/_adjacency 抽离), exploration_planning, route_search, route_comparison, route_*
│   ├── calibration/         #   calibration_core(原 _scenario/LABELS), calibration, bounded/paired/timing_calibration, mechanist_shield_grants
│   └── statistics/          #   从 player_personal_statistics 剥离出的纯统计计算 + player_statistics_cohorts + player_resource_facts/history
└── ui/                      # 第 3 层（顶层展示与交互编排，唯一允许导入 PySide6 的生产子包）
    ├── chrome/              #   player_theme, player_window_frame, popover(ToolPopover), reference_style(原 player_map_reader 样式部分),
    │                        #   collapsible_section, flow_layout, wrapped_item_delegate, ui_state, reference_window, navigation.py(NavigationRouter)
    ├── widgets/             #   map_visuals(zone_info/node_sprite/node_style), battle_grid, reference_image, item_hover, source_cards,
    │                        #   notes_dialog, shop_memory_panel, floor_resources_view, resource_strip, catalog_grid, cohort_ui, replay_*
    ├── readers/             #   Layer 2C：声明式事件/机制通用阅读器 + registry + 仅保留确有定制控件的少数专用面板
    └── main/                #   Layer 2A：拆分后的 MainWindow 壳层 + damage_tab / capture_tab / map_tab / chat_tab + controllers + player_game_hover
```

> **跨层净化的直接收益**：`core`、`data_ref`、`engine`、`storage` 四层将做到 **100% 纯 Python（零 PySide6、零 Win32）**，与既有云端计算测试 `scripts/verify_cloud.py` 天然对齐，且可直接在 Linux/无头环境跑通绝大多数核心单测。

### 3.2 `pyproject.toml` 中的 `import-linter` 契约配置

Phase 4 完成包迁移后，在 `pyproject.toml` 加入以下契约并要求 `lint-imports` 退出码为 `0`：

```toml
[tool.importlinter]
root_package = "rouge"
include_external_packages = true

[[tool.importlinter.contracts]]
name = "Core is pure and dependency-free"
type = "forbidden"
source_modules = ["rouge.core"]
forbidden_modules = [
    "rouge.platform", "rouge.data_ref", "rouge.storage",
    "rouge.vision", "rouge.engine", "rouge.ui", "rouge.app",
    "PySide6", "win32gui", "win32api", "win32process", "win32cred",
]

[[tool.importlinter.contracts]]
name = "Headless domain layers never import UI or Qt"
type = "forbidden"
source_modules = ["rouge.data_ref", "rouge.engine", "rouge.storage", "rouge.vision"]
forbidden_modules = ["rouge.ui", "rouge.app", "PySide6"]

[[tool.importlinter.contracts]]
name = "Domain data and calculation stay Windows-independent"
type = "forbidden"
source_modules = ["rouge.data_ref", "rouge.engine"]
forbidden_modules = ["rouge.platform", "rouge.vision", "win32gui", "win32api", "win32process"]

[[tool.importlinter.contracts]]
name = "Platform is leaf above core"
type = "forbidden"
source_modules = ["rouge.platform"]
forbidden_modules = ["rouge.data_ref", "rouge.storage", "rouge.vision", "rouge.engine", "rouge.ui", "rouge.app"]

[[tool.importlinter.contracts]]
name = "Strict layer hierarchy"
type = "layers"
layers = [
    "rouge.app",
    "rouge.ui",
    "(rouge.engine | rouge.storage | rouge.vision)",
    "rouge.data_ref",
    "rouge.platform",
    "rouge.core",
]
exhaustive = true

[[tool.importlinter.contracts]]
name = "Engine, Storage, and Vision remain mutually independent"
type = "independence"
modules = ["rouge.engine", "rouge.storage", "rouge.vision"]
```

*(注：若所装 `import-linter` 版本对 `layers` 括号组语法或 `rouge.data` 命名空间包有细微差异，以实测 `lint-imports` 校验通过为准；若 `storage/run_state.py` 确实需要调用纯数据常量或 `engine/recipient_state`、`engine/relics`，施工时确认具体边后微调 `storage` 与 `engine` 的先后层级或下沉共享纯规则到 `data_ref`/`core`，严禁以 `ignore_imports` 掩盖双向环。)*

---

## 四、全部 11 个循环依赖的精确拆解清单

当前仓库靠 **943 处函数内延迟导入** 掩盖了 11 个强连通分量（SCC）。施工时必须**逐一消除（包含函数内导入在内，全量导入图 SCC 数必须归零）**：

| # | 原 SCC 规模 | 核心模块与成环边 | 精确破环方案 |
|---|---|---|---|
| 1 | **92 模块（UI 大环 · 入口与样式）** | ① `player_map_reader.py`(50L) 混装了样式函数 `readable/prepare_reference_window`（被 44 个视图引用）与工厂 `make_reader`（反引各视图）；② `player_game_binding.py:70` 反向 `from .app import list_game_windows` | ① 拆出 `ui/chrome/reference_style.py`（纯样式/尺寸）与 `ui/chrome/navigation.py`（工厂/路由）；② `list_game_windows` 迁入 `platform/win32_windows.py`。**仅这两步即可将 92 环打散为 24+10+4+3+2**。 |
| 2 | **24 模块（原 92 环内 `player_*` 子环）** | ① 9 个模块引 `player_replay` 仅需 `observation_time`；② 6 个模块引 `player_map` 仅需 `zone_info/node_sprite/node_style`；③ `player_statistics_card` 引 `player_compact` 仅需 `ToolPopover`；④ `player_notes`/`player_shop_memory`/`player_floor_resources`/`player_personal_statistics` 混装了存储/计算与 UI | ① `observation_time` 迁入 `core/formatting.py`；② `zone_info/node_sprite/node_style` 迁入 `ui/widgets/map_visuals.py`；③ `ToolPopover` 迁入 `ui/chrome/popover.py`；④ 上述 4 个混层模块拆成纯 `storage`/`engine` 模块 + 对应 `ui` 面板。 |
| 3 | **10 模块（原 92 环内弹窗互跳子环）** | `current_battle_view` ↔ `current_cannot_view` ↔ `current_event_battles_view` ↔ `current_lake_view` ↔ `current_encounters_view` ↔ `documented_event_flow_view` ↔ `player_reference_links` 两两直接导入弹窗类 | 建立 `ui/chrome/navigation.py`（`NavigationRouter`），由 `app` 启动时统一注册各面板工厂；各面板仅通过 router key/信号请求跳转，彻底断绝面板间两两互引。 |
| 4 | **25 模块（战斗/伤害/敌方/时序环）** | ① `deployment` 含底层定点原语 `_single/_fp/_fp_product/_Q32/NativeNumberError` 却反引 `relics`；② `reporting` 的 `section/metric` 被下层 `panel_native_bridge` 反引；③ `battle_preview`/`enemy_panel` 混装原始数据读取(`battle_data`/`panel_data`/`value_text`)与高层聚合；④ `timing`/`sp_events` 与 `relics.recharge_requirement` 互引；⑤ `enemy_configuration` 与 `enemy_skills` 互引；⑥ `relic_attributes` 与 `panel_native_bridge` 互引 | ① 抽 `core/numeric.py`；② 抽 `core/formatting.py`（`section/metric/value_text`）；③ 拆 `data_ref/battle_data.py` 与 `data_ref/enemy_data.py` 下沉至 `data_ref`；④ 将 `recharge_requirement` 等纯藏品规则下沉至 `engine/combat/relic_rules.py`（或以参数注入）；⑤ 将敌方技能定义文本基础函数下沉；⑥ 将 `panel_native_bridge` 与 `relic_attributes` 共享的 `FIELDS/rune_operand` 抽入 `engine/combat/attribute_types.py`。 |
| 5 | **11 模块（`current_node_readers` 环）** | 10 个 `current_*.py`（`agency/cave/exit/lone_dog/memory_tree/portal/reconstruction/scout/shadow/vine_events`）反向导入 `current_node_readers` 仅为了 `same(a, b)` | 将 `same(a, b)` 统一迁至 `core/json_eq.py`（同时替换全库 14 处手抄副本）。 |
| 6 | **4 模块（`choice_*` / `event_planning`）** | `choice_annotations` 调用 `event_planning`，而 `event_planning` 顶层导入 `choice_recruitment_results`、`peace_guardian_results`（二者又导 `choice_annotations`） | 把 `choice_document_files` 与 `same_choice_json` 抽到 `data_ref/events/choice_files.py`，让 `choice_annotations` 居于 `event_planning` 上方或以回调注入。 |
| 7 | **4 模块（`player_note_*`）** | `player_note_library`/`player_note_scopes`/`player_note_selector`/`player_notes` 互引 | 拆分 `storage/notes_store.py` + `storage/note_scopes.py` 与 `ui/widgets/notes_dialog.py` + `ui/widgets/note_selector.py`。 |
| 8 | **3 模块（`base_settlement_planning` / `node_catalog` / `stage_floor_reference`）** | `stage_floor_reference` 顶层读取 `base_settlement_planning._data` | 把基础结算数据加载抽到 `data_ref/settlement_data.py` 供两者共用。 |
| 9 | **3 模块（`calibration` / `mechanist_shield_grants` / `relic_panel_diagnostics`）** | 后两者函数内反引 `calibration` 的 `_scenario`/`_normalized_panel_calculation`/`LABELS`/`BOUNDARY` | 将共享的校准场景构造与常量抽入 `engine/calibration/calibration_core.py`。 |
| 10 | **3 模块（`current_battle_reference` / `current_enemy_environment` / `current_enemy_forecast`）** | `current_battle_reference.enemy_text` 调 `current_enemy_forecast.component_numbers`；forecast 调 environment；environment 调 battle_reference | 拆分静态关卡参考（`data_ref`）与带预计数值的展示拼装（`engine` / `ui`）。 |
| 11 | **3 模块（`exploration_planning` / `route_comparison` / `route_search`）** | `route_search`/`route_comparison` 反引 `exploration_planning` 的 `_graph/_adjacency/_type_candidates/itinerary` | 将图结构与邻接原语下沉到 `engine/exploration/graph.py`。 |
| 12 | **3 个 2 模块小环 + 2 个其余 UI 小环** | ① `run_badges` ↔ `run_config`（仅需 `NORMAL_GRADES`）；② `fixed_landmark_mapping` ↔ `map_projection`（仅需 `finite_coordinate/matches_ground_source`）；③ `player_theme` ↔ `player_window_frame`（互查 `PlayerDialog`）；④ `player_note_reference` ↔ `player_reference_notes`；⑤ `current_non_event_origins_view`/`current_upgrade_tickets_view`/`expansion_view` | ① 抽常量到 `core/constants.py`；② 抽几何辅助到 `engine/map_geometry.py`；③ `apply_theme` 改用 Qt widget property（如 `dialog.property("rouge_frameless")`）替代 `isinstance(..., PlayerDialog)`；④⑤ 走统一 `NavigationRouter` / 单向分层。 |
| — | **隐性跨层点（非环但违契约）** | ① `observed_map_symbols -> expansion_reference`；② `public_event_samples -> node_catalog_view`；③ `player_game_hover` 跨 `vision/ui/storage`；④ `capture -> frame_buffer` | ① `observed_map_symbols` 归入 `data_ref`；② 剥离 `public_event_samples` 的 UI 依赖；③ `player_game_hover` 归入 `ui/main/` 控制器；④ `frame_buffer` 归入 `core`。 |

---

## 五、全部 8 个动态 `import_module` 调度器清单（LibCST 漏网高危区）

静态 AST/CST 重写**无法自动覆盖**拼接字符串后调用 `importlib.import_module` 的地方。施工模型在 Phase 4（及 Phase 8 折叠事件阅读器）必须逐个核对并改写这 8 个文件（改为指向新子包全路径或直接注册表引用，不再硬拼 `'.' + name` 扁平包路径）：

1. `rouge/battle_enemy_readers.py`（`_READERS` 映射 `current_elbert_reference` 等，L55/L100 动态拼接 `_view`）
2. `rouge/battle_tool_readers.py`（面板表映射 `current_spawn_candidates_view`、`current_enemy_spawns_view`、`current_stage_objects_view`、`current_route_itinerary_view`、`current_map_position_view`、`current_action_positions_view`，L35/L64）
3. `rouge/current_event_directory.py`（`PROVIDERS` 映射 20+ 个事件逻辑模块，L33）
4. `rouge/current_event_directory_view.py`（`DIRECTORY_READERS` 复用 `READERS` 并加 `documented_event_flow_view`，L27）
5. `rouge/current_named_reward_origins.py`（`PROVIDER_MODULES` 映射事件模块，L12）
6. `rouge/current_node_readers.py`（`PROVIDERS` 及模块名表，L43/L60）
7. `rouge/current_node_readers_view.py`（`READERS` 映射 20 个 `current_*_view` + `box_event_view`，L38）
8. `rouge/documented_readers.py`（`READERS` 元组表 + 动态 `.removesuffix('_reference') + '_view'`，L31/L47）

**同时注意测试侧的动态加载**：仓库 `tests/` 中有 **34 个**文件使用 `spec_from_file_location`、**39 个**文件包含字面量 `rouge/xxx.py`、**172 个**文件含 `patch("rouge....")`（共 369 处）——LibCST codemod 必须显式处理 `unittest.mock.patch` / `patch.object` 的字符串参数、动态路径表及 `spec_from_file_location`！

---

## 六、分阶段施工路线图（Phase 0 → Phase 9）

> **强制节奏**：每个 Phase 结束后必须形成**独立、测试全绿的 commit**；任何阶段验收失败不得跨阶段推进。

### Phase 0：分支、工具链与基线固化
1. 核对工作区状态，从 `main` 创建并切换到 `refactor/structure`（注意保留未提交的 `.aoci/`、AOCI 文件及工作区既有未跟踪大视频不被误删或误提交）。
2. 新建 `requirements-dev.txt`，固定版本安装 `libcst`、`import-linter`、`pytest`、`ruff`；在 `requirements.txt` 与 `pyproject.toml` 新增并固定版本安装 `msgspec`。
3. 核实以上 5 个包的真实上游许可文件，将 `msgspec-BSD-3-Clause.txt`（及 dev 工具声明如适用）保存至 `licenses/`。
4. 在隔离环境下跑一轮基线测试（记录当前有效测试基线及任何既有的环境/基线失败项，例如 [PROJECT_PROGRESS.md](../../PROJECT_PROGRESS.md) 中已记录的既有失败，确保后续对比口径客观）。

### Phase 1：建立 `rouge/core/` 基础设施并消除底层重复（不改外部模块路径）
1. 新建 `rouge/core/resources.py`：
   - 用 `importlib.resources.files("rouge.data")` 封装 `data_path(*parts)`、`read_data_json(*parts)`、`read_data_bytes(*parts)`。
   - 提供 `repo_root()`、`research_root()`、`state_root()`（支持 `ROUGE_STATE_DIR` 环境变量以简化测试隔离，默认仍为 `repo_root() / '.local'`，**不改变真实用户路径**）。
   - 分批把全库 **210 处** `Path(__file__)` 替换为 `rouge.core.resources` 调用。
2. 新建 `rouge/core/json_eq.py`（统一 `same(a, b)`，替换 14 处手抄实现）与 `rouge/core/verified_bundle.py`：
   - 统一 **68 个**复制粘贴 `runtime-manifest.json` 校验循环的模块（包含路径规范化、`PurePosixPath` 穿越拒绝、逐级 `is_symlink()` 检查、字节长度与 `sha256` 校验，以及与原模块完全一致的异常边界返回 `None`）。
   - 使用 `msgspec.Struct` 定义清单与严格校验结构（同时验证与原 dict 返回契约 100% 兼容）。
   - 核对：不得擅自删减任何既有安全检查。
3. 新建 `rouge/core/numeric.py`（定点/单精度数学原语）、`rouge/core/formatting.py`（`observation_time`、`section`/`metric`、`value_text`）、`rouge/core/constants.py`（`NORMAL_GRADES` 等基础常量）。
4. **Phase 1 门禁**：运行相关行为测试 + `scripts/verify_cloud.py` 全通过，独立提交。

### Phase 2：移出生产包内 50 个 `*_acceptance.py` 验收模块
1. 用 `git mv` 将 `rouge/*_acceptance.py`（共 50 个文件，确认生产代码引用为 0）迁至 `tests/acceptance/`，补建 `tests/acceptance/__init__.py`。
2. 更新引用它们的 **26 个 `scripts/`**（含 `scripts/player_ui_verification.py` 等）与 **20 个 `tests/`** 导入路径。
3. **Phase 2 门禁**：跑受影响的 20 个测试及代表性验收脚本，确认生产包不再含任何 `TQ` 验收模块，独立提交。

### Phase 3：先破全部 11 个循环依赖 + 拆解混层模块
1. 按第四节清单逐条解除全部 11 个环（先解决 `player_map_reader`、`player_game_binding -> app`、混层存储/计算/UI 拆分、弹窗 `NavigationRouter`、`deployment`/`battle_preview`/`enemy_panel`/`reporting`/`relics` 分层、8 个小环及 4 个隐性跨层点）。
2. 运行静态图检验脚本（覆盖顶层导入 + 函数内导入）：**确认全量导入图 SCC 数为 0**，同步清理已不再需要的函数内延迟导入（原 943 处应大幅收敛，仅保留确有启动耗时收益的如 PySide6/OCR 重型依赖延迟加载，并加注释说明）。
3. **Phase 3 门禁**：全量非归档行为测试通过，独立提交。

### Phase 4：8 子包迁移 + LibCST 一次性重写 + `import-linter` 锁死
1. 编写并审阅一份精确映射表 `old_module -> new_qualified_module`（覆盖全部 520+ 剩余生产模块）以及对应的 LibCST Codemod 脚本（放入临时脚本执行后清理或存于 `scripts/tools/`）：
   - 重写 `rouge/`、`tests/`（非归档）、活 `scripts/` 的全部 `import` / `from ... import`（含相对导入转新包相对/绝对导入）。
   - 重写 `unittest.mock.patch("rouge.xxx...")`（369 处）及测试里的模块路径字符串。
   - **手动核对并重写第五节全部 8 个动态 `import_module` 调度器**。
2. 用 `git mv` 执行物理迁移（保留 Git 重命名追踪），同步更新 [pyproject.toml](../../pyproject.toml) 的 `packages`、`package-data`（**注意同步将原 `"rouge.bridge" = ["*.cjs"]` 更新为 `"rouge.platform.bridge" = ["*.cjs"]`**，并核对 `desktop_backend.py` 定位 `.cjs` 桥接文件的路径）与 `[tool.importlinter]` 契约。
3. 删除所有临时过渡 shim（遵守 `AGENTS.md` 代码约束 #2）。
4. **Phase 4 门禁**：
   - `lint-imports` 返回 0（0 环、0 跨层违规）。
   - `python -c "import rouge.app"` 正常。
   - 约 950+ 个非归档行为测试全部通过（若有少量因 `spec_from_file_location` 或字符串断言未覆盖的测试，逐条定点修正），独立提交。

### Phase 5：历史测试、历史脚本与根目录归档清理
1. **历史快照测试归档至 `tests/archive/`**：
   - 核查附录 A 列出的 **29 个**明确做 `-preparation/before` / `batch-*-before` / `ast.dump` / `tree(old)` / `source_sha256` / 根 `*_VERIFICATION.json` 比对的测试（及迁移扫描中发现的同类历史冻结测试），若确属“仅校验历史某节源码未变”则 `git mv` 到 `tests/archive/`；若同一文件内混有有效行为断言，先拆留有效断言再归档冻结部分。
   - 在 `pyproject.toml` 配置 `[tool.pytest.ini_options]`：`testpaths = ["tests"]`、`norecursedirs = ["tests/archive", "tests/acceptance"]`（验收单独执行）。
2. **历史节号脚本归档至 `scripts/archive/`**：
   - 将带历史版本号/节号的 **574 个**一次性校验/封存脚本（先核对不在活测试/活构建链中被引用）`git mv` 至 `scripts/archive/`；保留约 168 个活工具、`build_*`、`fetch_*`、`verify_cloud.py`、`update_cloud_index.py`、`player_ui_verification.py` 等在 `scripts/`。
3. **根目录归档清理（472 文件 → ~63 文件）**：
   - `git mv` 根目录 **341 个 `*_VERIFICATION.json`**（及 5 个历史 `TIMING_0.*`/`RELIC_RECOGNITION_022_*` JSON）至 `verification/legacy-root/`。
   - `git mv` 根目录 **68 个 `BATCH_*.md`** 至 `docs/history/batches/`。
   - **严禁移动根目录 8 个活入口文件**，运行 `python scripts/update_cloud_index.py` 核验绑定仍完全通过。
4. **Phase 5 门禁**：`pytest` 全绿、`lint-imports` 通过、`scripts/verify_cloud.py` 通过、`scripts/update_cloud_index.py` 校验通过，独立提交。

---

### Phase 6（Layer 2A）：拆解 `app.py`（2,897 行 / 115 方法）
目标：把 god class `MainWindow` 拆成职责单一的壳层 + 控制器 + 各标签页组件，每模块控制在 200–450 行以内：
1. `rouge/app.py`（<120 行）：保留 `main()`、`python -m rouge.app` 入口与最小装配，保持 `run.cmd` 零改动。
2. `rouge/ui/main/window.py`（<400 行）：`MainWindow` 壳层，仅负责顶层布局、标签页容器、托盘/紧凑模式切换、生命周期与信号连接。
3. 按已实测的方法体量拆出独立标签页与控制器：
   - `rouge/ui/main/damage_tab.py`（原 `make_damage_tab` 363L + `update_skill_options` 74L + `update_operator` 58L + `update_skill_rank_source` 34L + 伤害对比弹窗入口）
   - `rouge/ui/main/calculation_controller.py`（原 `_calculate_current` 179L + `supplemental_run_environment` + `sync_target_buffs` + `sync_animation_references`）
   - `rouge/ui/main/capture_controller.py` + `capture_tab.py`（原 `sample_now` 196L + `sample_received` 143L + `make_capture_tab` 88L + `prepare_settling_page`）
   - `rouge/ui/main/map_tab.py`（原 `make_map_tab` + `render_map` + `map_node_selected` + `show_catalog_map_node`）
   - `rouge/ui/main/chat_tab.py`（原 `make_chat_tab` 72L + `send_chat` 57L + `desktop_state_received`）
   - 其余几十个 `show_*`/`open_*` 弹窗方法统一收口至 `ui/chrome/navigation.py`（`NavigationRouter`）。
4. **注意测试兼容性**：若大量既有 UI 测试直接访问 `window.<widget_or_method>`，在壳层保留必要公开属性/委托方法并在重构完成后审查是否可进一步收窄测试面。
5. **Phase 6 门禁**：全部 UI/MainWindow 相关 `pytest` 用例 + `lint-imports` 通过，独立提交。

### Phase 7（Layer 2B）：深化 `operator_engine.py`、`reporting.py` 及剩余大户
1. **`operator_engine.py`（1,995 行，单个 `Combat` 类 1,918 行含 29 个干员硬编码分支）**：
   - 抽离通用计算骨架 `rouge/engine/combat/engine.py`（定义 `OperatorHook` / `SkillStrategy` 协议与 `@register_operator("char_...")` 注册表）。
   - 将 29 个干员的专属分支按干员/职业组拆入 `rouge/engine/operators/` 子模块（每个文件聚焦单一干员或明确机制族，消除 1,918 行巨型 `if/elif`）。
   - **严格数值等价验收**：所有既有伤害/时序测试 + 全部公开算例输出**逐项数值完全一致**（不允许任何浮点漂移或口径变动）。
2. **`reporting.py`（1,600 行，单函数 `build_report` 967 行）**：
   - 将 `build_report` 拆为可独立单测的段生成器管道（`rouge/engine/reporting/`：基础面板段、技能与时序段、藏品与本局修正段、干员专属机制段、来源与未证项说明段）。
   - 保持 `format_report` 与结构化报告 dict 输出完全兼容。
3. **`run_state.py`（972 行）**：
   - 使用 `msgspec.Struct` + 集中校验函数重写 150 行手写 `_validate_saved_containers`，保持原有拒绝坏数据、不覆盖原件、宽容缺失字段的精确语义。
   - 拆分“持久化读写/容器校验”与“观测合入/本局记忆归并逻辑”。
4. **视图大户按同一深度模块原则瘦身**：
   - `offline_tools_view.py`（1,570L）：分离数据表构建（12 个 `*_tables` + `render_offline_result` 389L）与 Qt 面板控件。
   - `node_catalog_view.py`（1,270L）、`current_battle_view.py`（971L）、`battle_view.py`（921L）、`expansion_view.py`（881L）：分离数据组装/筛选模型与 Qt 渲染控件，消除重复子窗开关样板（统一交由 `NavigationRouter` / `ReferenceWindow` 管理）。
5. **Phase 7 门禁**：全量 `pytest`（尤其全部数值、时序、伤害报告、状态恢复回归）+ `scripts/verify_cloud.py` + `lint-imports` 全通过，独立提交。

### Phase 8（Layer 2C）：声明式折叠同质 `current_*` 与 `current_*_view`
1. 盘点全部 64 个 `current_*`（逻辑）与 58 个 `current_*_view`（视图，其中 21 个为极薄 `DocumentedEventFlowPanel` 子类，20 个视图 <60 行）：
   - **纯样板事件逻辑模块**（只声明常量 `PACK`/`DATA`/`MANIFEST`/`MANIFEST_SHA256`/`UNAVAILABLE` + 标准 `packet/reference/locate/player_text`）：合并为 `rouge/data_ref/events/registry.py` 中的 `EventBundleSpec` 声明表 + 统一深模块 `DocumentedEventProvider`。
   - **纯薄壳视图模块**（仅传参继承 `DocumentedEventFlowPanel` + 套壳 `QDialog` + `readable(self)`）：全部折叠为 `rouge/ui/readers/documented_event_reader.py` 的工厂函数（按 spec 实例化）；**仅对确有专属自定义控件的少数面板**（如 `current_agency_view` 的职业组下拉与双图标对照）保留独立子类文件。
   - 同步清理第五节的 8 个动态 `import_module` 调度器——此时大部分事件阅读器可直接走**静态注册表查表**，彻底摆脱脆弱的反射字符串拼接！
2. 同步更新调用上述模块的测试，删除被折叠的冗余薄文件（不留空壳转发）。
3. **Phase 8 门禁**：全部事件阅读器/节点目录/跨窗跳转 `pytest` 用例 + `lint-imports` + `ruff check` 通过，独立提交。

### Phase 9：最终验收、AOCI 同步、回执与合入 `main`
1. **自动化全检**：
   - `pytest` 运行全部非归档行为测试（约 950+ 文件）全绿（若存在既有基线已知环境失败，逐条比对基线确认零新增回归）。
   - `lint-imports` 0 违规；静态脚本复检全量导入图（含函数内导入）SCC = **0**。
   - `ruff check rouge tests` 无严重错误（未定义名、无效导入、无用导入）。
   - `.venv\Scripts\python.exe scripts/verify_cloud.py` 全通过。
   - 运行 `tests/acceptance/` 代表性玩家黄金路径验收。
2. **Windows 真实窗口验收（按 `AGENTS.md` 必填）**：
   - 启动前记录私人 5 路径（`local-settings.json`、`.local/run-state.json`、`.local/operator-state.json`、`.local/player-notes`、`.local/desktop-chat`）哈希/状态。
   - 用隔离状态实机拉起 `run.cmd` / `python -m rouge.app`，确认主窗口与紧凑模式可见、响应、核心标签页与事件/战斗资料阅读器打开正常、stderr 为空。
   - 关闭窗口后复核私人 5 路径字节完全不变。
3. **AOCI 认知索引统一收尾**：
   - 此时全部代码文件与目录已达最终稳定态，**只调用一次 `aoci_maintain`**。
   - 预期触发 `.aoci/config.json` 中 `entry_removal_count > 25` / `entry_removal_percent > 25%` 审批门禁，按 AOCI 工具返回的真实审批/更新批次流程逐步完成，绝不手工改写或截断批次。
4. **记录、索引与发布**：
   - 写入本批维护回执：`verification/maintenance/structure-refactor-20261202/summary.json`（含基线对比、各阶段 commit、模块数前后对比、SCC 11→0 证明、`lint-imports` 结果、`pytest` 统计、实机窗口核验与私人 5 路径未变证明、新增依赖与许可清单）。
   - 更新 `WORK_IN_PROGRESS.md`、`DEVELOPMENT_CHECKPOINT.json`（仅更新维护记录，**保持第 473 节不变，不覆盖 OCR 专项交接摘要**）。
   - 运行 `python scripts/update_cloud_index.py` 验证云端索引绑定通过。
   - 普通推送 `refactor/structure` 到远端，经用户确认后合入 `main` 并普通推送，核对远端字节一致。

---

## 七、附录：施工核查明细

### 附录 A：已识别的 29 个历史前件/AST 冻结/根回执比对测试（Phase 5 优先审查归档候选）

以下 29 个测试文件经静态扫描命中 `-preparation/before`、`batch-*-before`、`ast.dump`/`tree(old)`、`source_sha256` 或根目录 `*_VERIFICATION.json`：

- `tests/test_battle_entry_compatibility_299.py` (`prep-before`, `ast-freeze`)
- `tests/test_documented_item_integration_295.py` (`prep-before`, `ast-freeze`)
- `tests/test_duel_reward_planning.py` (`source-sha256`)
- `tests/test_enemy_skills_042.py` (`batch-before`)
- `tests/test_event_node_requirements_integration_298.py` (`prep-before`)
- `tests/test_event_reader_layout_review.py` (`ast-freeze`)
- `tests/test_expedition_integration_297.py` (`prep-before`)
- `tests/test_extended_skill_native_284.py` (`ast-freeze`)
- `tests/test_future_region_integration_300.py` (`prep-before`)
- `tests/test_gray_counters_055.py` (`batch-before`, `ast-freeze`)
- `tests/test_gummy_back_animation_reference.py` (`source-sha256`)
- `tests/test_local_counters_054.py` (`ast-freeze`)
- `tests/test_map_overlay_video.py` (`ast-freeze`)
- `tests/test_map_projection_048.py` (`batch-before`)
- `tests/test_map_projection_049.py` (`batch-before`)
- `tests/test_original_destinations.py` (`source-sha256`)
- `tests/test_page_features_059.py` (`batch-before`)
- `tests/test_peace_guardian_integration_291.py` (`prep-before`)
- `tests/test_player_battle_information_286.py` (`ast-freeze`)
- `tests/test_readable_battle_047.py` (`ast-freeze`, `source-sha256`, `root-verif-json`)
- `tests/test_readable_battle_047_current_guard.py` (`ast-freeze`, `source-sha256`, `root-verif-json`)
- `tests/test_recipient_binding_050.py` (`batch-before`)
- `tests/test_recognition_059.py` (`root-verif-json`)
- `tests/test_remaining_runtime_guards.py` (`ast-freeze`)
- `tests/test_river_reporting_060_successor.py` (`source-sha256`, `root-verif-json`)
- `tests/test_runtime_reference_review.py` (`ast-freeze`)
- `tests/test_spawn_candidates_299.py` (`source-sha256`)
- `tests/test_squad_unlock_reference.py` (`source-sha256`)
- `tests/test_token_level_reference.py` (`source-sha256`)

> **处理原则**：上述文件中仅做“对比旧快照 AST/文件哈希”的直接归档至 `tests/archive/`；若某个文件同时包含独立的行为断言（例如部分 `source-sha256` 校验的是固定公开数据原件而非 Python 源码），则**保留该行为测试**，只归档绑死旧源码路径/AST 的测试。

### 附录 B：重构前后核心指标验收目标

| 指标 | 重构前基线（`e225e2e14`） | 验收目标 |
|---|---|---|
| `rouge/` 顶层扁平 `.py` 文件数 | 570（总 90,188 行） | 仅剩 `__init__.py` + 薄入口 `app.py`（≤2 个顶层文件），业务按 8 子包分层 |
| 生产包内 `*_acceptance.py` 数 | 50 | **0**（全部迁至 `tests/acceptance/`） |
| 全量导入图循环依赖 SCC（含函数内导入） | 11（最大 92 / 25 / 11） | **0** |
| `import-linter` 分层/独立性违规数 | 未接入 | **0** |
| `Path(__file__)` 散落调用 | 210 处 | 集中收口至 `rouge/core/resources.py` |
| 复制粘贴的 manifest+symlink+sha256 加载器 | 68 份 | **1 份**（`rouge/core/verified_bundle.py`，防御语义 100% 等价） |
| 手抄 `same(a, b)` 副本 | 14 份 | **1 份**（`rouge/core/json_eq.py`） |
| `app.py` / `operator_engine.py` / `reporting.py` 单文件行数 | 2,897 / 1,995 / 1,600 | `app.py` < 120L；核心控制器、干员策略、报告段单文件普遍 < 400L |
| 动态 `import_module` 反射调度器 | 8 个字符串拼接表 | 全部改为显式子包映射或静态注册表 |
| 根目录文件数 | 472（含 409 历史回执/批次） | ~63（8 个活入口文件原位不变） |
| `scripts/` 顶层文件数 | 742（含 574 历史节号脚本） | ~168 活脚本（历史脚本归档至 `scripts/archive/`） |
| 有效行为测试通过率 | 约 950+ 行为测试 | 零新增失败（100% 匹配或优于基线） |
