# 项目架构升级总施工交接档（v2 · 整合结构重塑与双进程 / SQLite 知识包 / 单实例 WebEngine / 引擎规则化）

- **制定日期**：2026-12-02
- **状态**：**当前唯一生效总方案**（取代 [2026-12-02-structure-refactor-handoff.md](2026-12-02-structure-refactor-handoff.md) 中会被二次返工的过渡步骤，复用其已完成的 Phase 0 成果）
- **当前基准分支与提交**：`refactor/structure` @ `e225e2e14`（Phase 0 依赖锁定与许可文件已就位，0 个新提交）
- **当前功能节**：第 473 节（本任务属**架构与结构升级维护批次**，**不增加功能节数**）
- **角色分工**：本交接档由规划对话定稿，交由**施工模型**按本文分阶段实施、验证并收尾

---

## 〇、接手时的现场状态与首要注意事项（必读！）

上一轮施工模型在执行 Phase 0 时中断，接手时请**立即核查并处理以下 3 件事**：

1. **检查并清理残留后台测试进程 + 纠正 Phase 0“全量 8,902 用例”耗时陷阱**：
   - 上一轮后台测试进程试图在 Phase 0 串行跑完全部 `998` 模块 / `8,902` 用例（约 10 例/分钟，跑完需 ~12 小时），违反了 [PROJECT_PROGRESS.md](../../PROJECT_PROGRESS.md) 第 57 行已确认的规则（**“所有原定全量与每 15 节周期均已取消……当前改动所需的定向检查保留”**）。
   - **接手第一步**：检查本机是否仍有上一轮残留的无主 `pytest`/`python` 测试子进程（仅限本项目虚拟环境启动的测试进程，切勿误杀用户其他进程）；保留已生成的 `verification/maintenance/structure-refactor-20261202/phase0-baseline.json` 作为局部参考，改用 **`scripts/verify_cloud.py` + 分模块定向 `pytest` 门禁**（每阶段控制在 1–5 分钟内）。
2. **复核 Phase 0 工作区既有改动**：
   - 已就位可直接复用：`requirements-dev.txt`（`libcst==1.8.2`、`import-linter==2.5.2`、`pytest==8.4.2`、`ruff==0.14.3`）、`requirements.txt` 与 `pyproject.toml` 中的 `msgspec==0.19.0`，以及 `licenses/` 下新增的 5 份上游许可原文。
   - **必须复核的一处改动**：`tests/test_core_calculation_review.py` 被改成了 `assertLessEqual(counts[1], 3)`（原为 `assertEqual(counts, [5, 3])`）。请先核实该计数变化原因：若无充分依据则恢复原断言；若确系缓存/调用链合理减少，须在维护回执中明确说明依据。
   - **切勿误提交/误删工作区既有未跟踪文件**：`.aoci/`、`aoci*.txt`、`.agents/` 及根目录 `.mp4` 录屏保持原状，按阶段定向 `git add`。
3. **为什么要直接切换为 v2 总方案（避免返工）**：
   - 用户已明确批准二期核心架构决策：
     - **里程碑 B（双进程）**：UI 前端进程与独立 Vision/OCR Worker 进程解耦；
     - **里程碑 A（SQLite 编译知识包）**：**接受将单文件 `research/` 篡改校验前移至构建期**，运行期统一读取只读 `rouge/data/knowledge.sqlite` 并校验整包/分区签名；
     - **里程碑 C2（统一单实例 `QWebEngineView`）**：保留 5 个原生 PySide6 实时/交互表面，主资料浮窗 `ReferenceWindow` 常驻**唯一共享 `QWebEngineView` 实例**（通过 `rouge://app/...` 自定义协议渲染本地 HTML/CSS 资料卡片，并安全桥接 Tomimi 等成熟网页）；
     - **里程碑 D（计算引擎规则化）**：将 `operator_engine.py` / `reporting.py` 拆解为通用属性乘区与帧/事件时间轴管线 + 特殊干员策略 Hook。
   - 因此，**不再做 v1 里会被推翻的过渡工作**（无需再写 68 模块运行期读 `research/` 的 JSON 加载器，直接一步到位进 `knowledge.sqlite`；无需再把 58 个 `current_*_view.py` 折成 `QWidget` 工厂，直接一步到位迁入 C2 的 `DocumentCard` Schema + 单实例 `QWebEngineView`；无需在 `MainWindow` 内拆进程内采集控制器，直接抽成独立 `VisionWorker` 进程）。

---

## 一、不可违背的红线（`AGENTS.md` + 产品与安全边界）

1. **三条代码约束与防御审批**：
   - 同一可信快照入口校验一次，内部复用；仅在能明确处理错误的边界捕获异常。
   - **不留长期空的兼容转发壳文件**（迁移期临时 shim 在阶段收口前必须清除）。
   - **低概率防御审批**：迁移存量逻辑（如持久化、状态恢复、计算引擎）时，**不得擅自删除或放宽既有低概率防御**；只有用户本次已明确批准的“将 `research/` 单文件校验前移至构建期、运行期改为 `knowledge.sqlite` 签名校验”属于已授权架构变更。
2. **产品与隐私硬边界**：
   - 仅局外计算、资料查阅与后台只读采样；**不操作游戏、不发按键、不分析实时站位、不推荐/排序路线**。
   - **助手不抢焦点**：透明地图叠加层与悬浮卡继续保持原生无焦点穿透；仅用户主动点击主资料窗/工具条时才激活，鼠标回游戏可点击区域归还焦点。
   - **零个人数据外传**：C2 中外部网页（如 Tomimi `https://...`）与本地 `rouge://app/...` **严禁共用挂载了用户本局历史/笔记/账号数据的特权 `QWebChannel`**！外部网页只允许注入纯公开口径的关卡定位与只读难度/藏品计算参数。
   - **私人状态零触碰**：全程使用隔离状态目录（`ROUGE_STATE_DIR`）测试，绝不修改或覆盖 `local-settings.json` 及 `.local/` 下任何文件。
3. **OCR `<500ms` 专项隔离**：
   - 绝不触碰 `.local/live-timing-20261123/` 及长行卷积实验产物。
   - `rouge/vision/` 搬入独立 Worker 进程时，保持现有 RapidOCR 1.4.4 + OpenVINO 2025.4.1 + `held_icon_opencl.py` 识别算法与模型逐位等价，不改阈值。
4. **入口、根文件与 Git 历史保护**：
   - 保持 `run.cmd`（`pythonw.exe -m rouge.app`）启动方式不变。
   - 根目录 **8 个活入口文件不可移动**：`AGENTS.md`、`CLOUD_HANDOFF.md`、`CLOUD_INDEX.json`、`DEVELOPMENT_CHECKPOINT.json`、`PROJECT_COMPLETED.md`、`PROJECT_PROGRESS.md`、`PROJECT_REQUIREMENTS.md`、`WORK_IN_PROGRESS.md`。
   - 严禁 force push 或 `git filter-repo` 改写历史。
5. **AOCI 认知索引维护门禁**：
   - 本机已接入 AOCI MCP（`0.2.0-rc2`）。`.aoci/config.json` 删除审批阈值为 `25` 条 / `25%`。
   - **严禁在中间阶段反复调用 `aoci_maintain`**；必须等全部阶段完成、文件结构彻底稳定后，在最后收尾阶段**只调用一次 `aoci_maintain`** 并按真实审批门禁处理。

---

## 二、目标总体架构与 `import-linter` 契约

### 2.1 双进程 + 8 子包单向分层图

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ 进程 1：UI 与领域主进程 (pythonw -m rouge.app) — 极轻启动 (<2s)，零视觉重库 │
│                                                                            │
│  rouge/app.py (薄启动器：必须先注册 rouge:// WebEngine scheme 再建 QApp！) │
│       │                                                                    │
│       ▼                                                                    │
│  rouge/ui/                                                                 │
│   ├── overlays/   [原生 PySide6 无焦点] player_game_map, toolbar, hovers   │
│   ├── interactive/[原生 PySide6 强交互] damage_tab, battle_grid_canvas     │
│   ├── web_host/   [C2 核心] 单实例共享 QWebEngineView + rouge:// Scheme    │
│   │               Handler + 隔离 Profile + DocumentCard HTML/CSS 渲染器     │
│   ├── chrome/     PlayerDialog(qframelesswindow), theme, popover, router   │
│   └── vision_client.py  非阻塞异步 IPC 客户端 + Worker 守护/自动重连        │
│       │                  │                      │                          │
│       ▼                  ▼                      ▼                          │
│  rouge/engine/      rouge/storage/        rouge/platform/                  │
│  (属性管道+时序状态机  (run_state[msgspec],  (win32窗口/DPI/热键/凭据/     │
│   +特殊干员Hook+报告)   notes/history/shop)   JobObject/NamedPipe/bridge)  │
│       │                  │                      │                          │
│       └────────► rouge/data_ref/ ◄──────────────┘                          │
│                  (只读挂载 knowledge.sqlite + FTS5 全文检索 + 签名复核)    │
│                          │                                                 │
│                          ▼                                                 │
│                     rouge/core/                                            │
│                  (resources, numeric, formatting, schemas[msgspec], ...)   │
└──────────────────────────┬─────────────────────────────────────────────────┘
                           │ Win32 Named Pipe (4字节长度前缀 + msgspec.msgpack)
                           │ + Win32 JobObject (KILL_ON_JOB_CLOSE 防孤儿进程)
                           │ + 按需单槽 SharedMemory (仅诊断预览/悬停裁片)
                           ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ 进程 2：独立视觉采集与推理进程 (pythonw -m rouge.vision.worker)             │
│  - 独占 Windows Graphics Capture + FrameBuffer (96 MiB / 16 帧)            │
│  - 独占 RapidOCR + OpenVINO (reader / secondary / reserve) + OpenCL 核显   │
│  - 独占 settling_detection + busy_gold                                     │
│  - 常规观察仅推送 ~2–15 KB 结构化 ObservationEvent（零整帧跨进程拷贝）     │
└────────────────────────────────────────────────────────────────────────────┘
```

### 2.2 `pyproject.toml` 中的 `import-linter` 强约束（锁死进程与分层边界）

```toml
[tool.importlinter]
root_package = "rouge"
include_external_packages = true

[[tool.importlinter.contracts]]
name = "Core has zero internal or platform/UI dependencies"
type = "forbidden"
source_modules = ["rouge.core"]
forbidden_modules = [
    "rouge.platform", "rouge.data_ref", "rouge.storage",
    "rouge.vision", "rouge.engine", "rouge.ui", "rouge.app",
    "PySide6", "cv2", "openvino", "rapidocr_onnxruntime",
    "win32gui", "win32api", "win32process", "win32cred",
]

[[tool.importlinter.contracts]]
name = "UI process never imports heavy vision/OCR runtime or vision internals"
type = "forbidden"
source_modules = ["rouge.app", "rouge.ui", "rouge.engine", "rouge.data_ref", "rouge.storage"]
forbidden_modules = [
    "rouge.vision.worker", "rouge.vision.ocr_engine", "rouge.vision.ocr_cpu_inference",
    "rouge.vision.held_icon_opencl", "cv2", "openvino", "rapidocr_onnxruntime", "windows_capture",
]
# 注：允许共享纯 msgspec IPC 协议模块 rouge.core.vision_protocol（放于 core 层）

[[tool.importlinter.contracts]]
name = "Headless layers never import UI or Qt"
type = "forbidden"
source_modules = ["rouge.data_ref", "rouge.engine", "rouge.storage", "rouge.vision", "rouge.platform"]
forbidden_modules = ["rouge.ui", "rouge.app", "PySide6"]

[[tool.importlinter.contracts]]
name = "Domain data and calculation stay OS-independent"
type = "forbidden"
source_modules = ["rouge.data_ref", "rouge.engine"]
forbidden_modules = ["rouge.platform", "rouge.vision", "win32gui", "win32api", "win32process"]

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
```

---

## 三、四大核心架构升级的精确技术规格（含必防工程坑）

### 3.1 里程碑 A：构建期数据编译器 → `rouge/data/knowledge.sqlite`

1. **已核实本机环境支持**：`.venv` 内 Python `3.12.14` 自带 `sqlite3 3.53.1`，**原生支持 FTS5**，配合 `msgspec 0.19.0` 零额外依赖。
2. **构建期编译器（`scripts/build_knowledge_pack.py`）**：
   - 输入：`rouge/data/*.json`（原 173 个 JSON 共 44.27 MiB）+ 原 116 个模块引用的 `research/` 文献清单与原表摘录。
   - **构建期强校验（原单模块防篡改逻辑全部在此执行，一条不漏）**：逐条校验 `runtime-manifest.json` 的 `MANIFEST_SHA256`、`game_commit`、成员文件字节数与 `sha256`、以及与 `expansion_reference` 原表的精确等价性；任何一项不匹配直接非零退出拒绝出包！
   - 输出：
     - `rouge/data/knowledge.sqlite`（构建结束前执行 `VACUUM`，不留 `-wal`/`-shm`）
     - `rouge/data/knowledge.manifest.json`（含构建版本、整包 `sqlite_sha256`、`sqlite_bytes`，以及按 `bundle_id` 记录的逻辑分区摘要表）
   - 核心表结构：
     - `meta(key TEXT PRIMARY KEY, value BLOB NOT NULL)`
     - `bundles(bundle_id TEXT PRIMARY KEY, schema TEXT NOT NULL, game_commit TEXT, manifest_sha256 TEXT NOT NULL, source_identity BLOB NOT NULL, provenance_msgpack BLOB NOT NULL)`
     - `records(bundle_id TEXT NOT NULL, kind TEXT NOT NULL, record_id TEXT NOT NULL, version_scope TEXT NOT NULL, title TEXT, payload_msgpack BLOB NOT NULL, PRIMARY KEY (kind, version_scope, record_id))`
     - `edges(src_kind TEXT NOT NULL, src_id TEXT NOT NULL, rel TEXT NOT NULL, dst_kind TEXT NOT NULL, dst_id TEXT NOT NULL, payload_msgpack BLOB, PRIMARY KEY (src_kind, src_id, rel, dst_kind, dst_id))`
     - `search_fts`（`USING fts5(kind, record_id, version_scope, title, body_text, tags, tokenize='unicode61')`）
3. **运行期只读访问层（`rouge/data_ref/knowledge_store.py`）**：
   - **必防坑 #1（只读无锁挂载）**：必须以 SQLite URI `file:.../knowledge.sqlite?mode=ro` 打开（绝不在 `rouge/data/` 下生成 `-wal`/`-shm` 脏文件）。
   - **必防坑 #2（保留“来源失效撤下旧展示”产品边界）**：
     - 首次打开时校验 `knowledge.manifest.json` 与 `knowledge.sqlite` 的字节长度和 `sha256`，缓存 `(mtime_ns, size)` 与已验证连接。
     - 当 UI 触发 `refresh_reference()` 时，先做 `stat()`（微秒级）：若文件被删除、替换、字节/时间戳变化且重算签名失败，或对应 `bundle_id` 不存在/被标记失效，立即关闭旧连接并返回 `None`，驱动 UI 撤下旧内容显示 `UNAVAILABLE` 提示；恢复正常文件后再次手动刷新即可恢复。
   - 同步更新 `pyproject.toml` 的 `package-data` 加入 `data/knowledge.sqlite` 与 `data/knowledge.manifest.json`——**至此彻底解除 116 个生产模块对未打包 `research/` 目录的运行期依赖**！

---

### 3.2 里程碑 B：双进程视觉解耦（`VisionClient` ↔ `rouge.vision.worker`）

1. **进程通信与防孤儿进程（必防坑 #3 & #4）**：
   - **必防坑 #3（严禁直接用普通 `sys.stdout` 文本管道传 JSON）**：C++ 底层（OpenVINO / ONNX Runtime / OpenCV）偶发向 `stdout` 打印警告会直接打坏 JSON 流！
     - **标准做法**：由 UI 主进程创建带唯一随机名的 **Win32 Named Pipe**（`\\.\pipe\rouge-vision-<pid>-<uuid>`，使用已安装的 `pywin32` `win32pipe` / `win32file` 或 `multiprocessing.connection.Listener/Client` `AF_PIPE`），采用 **4 字节大端长度前缀 + `msgspec.msgpack`** 二进制帧传输！Worker 的 `stdout`/`stderr` 仅用于日志采集，与数据通道物理隔离。
   - **必防坑 #4（严防主进程异常退出留下孤儿 Worker 占核显/WGC 句柄）**：
     - 在 `rouge/platform/job_object.py` 用 `ctypes` `kernel32` 创建 **Win32 Job Object**，设置 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` 并绑定 Worker 子进程句柄；同时 Worker 监听管道断开自动优雅退出。双保险保证任务管理器强杀主进程时 Worker 毫秒级随同销毁！
2. **协议模型（`rouge/core/vision_protocol.py`，基于 `msgspec.Struct`，带 `tag=True` 联合类型）**：
   - **UI → Worker (`VisionCommand`)**：
     - `ConfigureWorker(recognition_mode: str, gpu_ocr: bool, prioritize_scene_changes: bool)`
     - `BindGameWindow(hwnd: int, pid: int, epoch: int)` / `UnbindGameWindow(epoch: int)`
     - `SyncRunContext(epoch: int, run_id: str, inventory_visible: bool, whole_page_visible: bool, config_snapshot: dict)`
     - `RequestSample(epoch: int, automatic: bool)`
     - `InspectHover(request_id: int, epoch: int, phys_x: int, phys_y: int)`
     - `SetPreviewStream(enabled: bool, max_width: int = 640)`
     - `Shutdown()`
   - **Worker → UI (`VisionEvent`)**：
     - `WorkerReady(backend: str, warmup_ms: float)`
     - `ObservationReady(epoch: int, generation: int, seq: int, job_id: int, phase: str, captured_at: float, current_map_preview: bool, observation: dict)` —— 严格保留原 `app.py` `sample_received` 的 `(epoch, generation, seq, job_id, captured_at)` 判新与去重语义！
     - `BusyGoldReady(epoch: int, generation: int, run_id: str, seq: int, gold: int)`
     - `HoverMatched(request_id: int, epoch: int, payload: dict | None)`
     - `PreviewFrameUpdated(shm_name: str, width: int, height: int, stride: int, seq: int)`（仅诊断采集页可见时才更新单槽 `SharedMemory`）
     - `WorkerStatus(busy: bool, competing_jobs: int, last_error: str | None)`
3. **启动时序**：
   - `python -m rouge.app` 先秒开主界面/悬浮工具条（冷启动目标 **<2 秒**），随后在后台异步拉起 `rouge.vision.worker`；Worker 预热期间状态栏显示“识别引擎初始化中”，查资料、看历史、写笔记、算伤害立即可用！

---

### 3.3 里程碑 C2：5 个原生实时表面 + 单实例 `QWebEngineView` 统一主资料浮窗

1. **明确界面二分边界**：
   - **保留纯原生 PySide6（仅限这 5 类高实时/无焦点/画布表面）**：
     1. 探索地图透明叠加层（`ui/overlays/game_map_overlay.py`，原 `player_game_map.py`）
     2. 顶部/侧边悬浮工具条（`ui/overlays/compact_toolbar.py`，原 `player_compact.py`）
     3. 游戏画面/列表轻量临时悬浮卡（`ui/overlays/item_hover_card.py`、`map_hover_card.py`）
     4. 固定战斗地图格子标注画布（`ui/interactive/battle_map_canvas.py`，原 `BattleGrid`/`MapOriginal`，可嵌入或并列联动）
     5. 伤害测试与干员培养计算控制面板（`ui/interactive/damage_calculator.py`） + 本地 Markdown 笔记编辑器控件
   - **全部迁入单实例 `QWebEngineView` 主资料浮窗（`ui/web_host/reference_hub.py`）**：
     - 原 58 个 `current_*_view.py` + 其余几十个只读机制/首领/节点/图鉴/统计明细/更新目录 `*_view.py` **不再各自维护手写 `QDialog`/`QVBoxLayout` 类**！
     - 统一由领域层产出标准 `DocumentPage` / `DocumentSection` / `DocumentCard`（`msgspec.Struct`）→ 交由 `ReferenceHub` 内的**唯一共享 `QWebEngineView` SPA** 渲染。
2. **三个必防 WebEngine 工程坑（已实测 `.venv` 中 `PySide6 6.11.2` 支持全部 API）**：
   - **必防坑 #5（`QWebEngineUrlScheme` 注册时机铁律）**：
     - 必须在 **`QApplication(sys.argv)` 创建之前** 执行 `register_rouge_url_scheme()`（注册 `rouge` scheme，开启 `SecureScheme | LocalAccessAllowed | CorsEnabled`）！放在 `QApplication` 之后注册会导致自定义协议与 `QWebChannel` 失效。
   - **必防坑 #6（内外部页面严格的权限与隐私隔离）**：
     - 本地资料页走 `rouge://app/index.html`（由 `RougeSchemeHandler(QWebEngineUrlSchemeHandler)` 直接从内存/`rouge/data` 喂 HTML/CSS/JS、藏品/敌人/地图原图 `rouge://asset/...` 及 API 数据），挂载内部 `QWebChannel` 处理应用内跳转（如点选关卡跳地图、打开笔记、切换筛选并自动记忆每个路由的滚动位置与展开项，100% 满足“刷新保留阅读位置、换源失效清旧展示”）。
     - 外部成熟网页（如 Tomimi `https://...`）切换至**不挂载内部特权 `QWebChannel` 的独立无痕 `QWebEnginePage`**（共用同一个 `QWebEngineView` 视图容器切换 `setPage()`，不增开第二个窗口，且严禁暴露任何本局历史/笔记/私人接口，仅传入公开关卡 URL 或纯公开计算参数）。
   - **必防坑 #7（延迟实例化保冷启动）**：
     - `QWebEngineView` 不阻塞首屏窗口创建：在 `MainWindow`/`CompactAssistant` 显示后通过 `QTimer.singleShot(200, ...)` 后台预热或首次打开 `ReferenceWindow` 时创建，确保主程序首屏立即可见。

---

### 3.4 里程碑 D（含原 Layer 2B）：计算与报告引擎的数据驱动 + Hook 化

1. 将原 1,995 行的 `operator_engine.py`（1,918 行 `Combat` 类 / 29 干员硬编码分支）与 1,600 行的 `reporting.py`（967 行 `build_report`）重构为 `rouge/engine/`：
   - **公共确定性内核（`engine/combat/pipeline.py` & `timeline.py`）**：收拢已核实的五主属性乘区、攻速上下限、定点/单精度舍入（`core/numeric.py`）、标准自然/攻击/受击充能与弹药消耗帧时间轴。常规干员直接由 `knowledge.sqlite` 的干员/技能表驱动。
   - **特殊干员策略注册表（`engine/operators/`）**：仅对打破通用规则的特殊机制（机械师共享屏障、酒神神经损伤相位、维什戴尔残影、望棋子、异格阿米娅、新约能天使末包五连击等）以 `@register_operator("char_...")` Hook 模块承载，单文件 <300 行。
   - **分段报告管道（`engine/reporting/`）**：将 `build_report` 拆为独立段生成器，输出 dict 与 `format_report` 文本与重构前**逐字/逐数值 100% 一致**；**所有未核实机制继续严格标记未知，绝不近似猜测**。

---

## 四、统一分阶段施工路线（Phase 1 → Phase 8，接续已完成半程的 Phase 0）

> **铁律**：每完成一个 Phase 必须跑通该阶段定向测试门禁（1–5 分钟级）并**独立 `git commit`**，严禁攒成一个上千文件大爆炸提交！

### Phase 0（收尾当前未提交基线）
1. 停止任何残留的全量 8,902 慢速测试进程；复核并妥善处理 `tests/test_core_calculation_review.py`。
2. 跑通快速基线门禁：`.venv\Scripts\python.exe scripts/verify_cloud.py`（确认核心计算全绿）。
3. 定向暂存并提交 Phase 0（`requirements.txt`、`requirements-dev.txt`、`pyproject.toml`、`licenses/*`）。

### Phase 1：`rouge/core/` + 构建期编译器 `knowledge.sqlite`（里程碑 A 落地）
1. 建立 `rouge/core/`（`resources.py`、`numeric.py`、`formatting.py`、`json_eq.py`、`constants.py`、`frame_buffer.py`、`vision_protocol.py`）。
2. 编写并运行 `scripts/build_knowledge_pack.py`：
   - 对全部 `rouge/data/*.json` 与 116 个模块涉及的 `research/` 清单执行完整构建期字节/SHA-256/原表对齐校验，生成 `rouge/data/knowledge.sqlite` + `rouge/data/knowledge.manifest.json`。
   - 编写构建期防篡改单测（验证任一源清单哈希不符即拒编）与运行期 `KnowledgeStore` 只读单测（验证 URI 只读无 `-wal`、FTS5 检索毫秒级响应、`knowledge.sqlite` 损坏/失效时返回 `None` 撤下展示）。
3. 将 `data_ref` 静态查询模块切换至 `KnowledgeStore` + `core/resources.py`（消除 210 处 `Path(__file__)`、68 处运行期 `research/` 逐文件算哈希循环、14 处手抄 `same()`）。
4. **门禁**：`scripts/build_knowledge_pack.py --check` + `scripts/verify_cloud.py` + `KnowledgeStore` 与资料查询定向 `pytest` 全绿 → **Commit Phase 1**。

### Phase 2：移出 50 个 `*_acceptance.py` + 解除全部 11 个循环依赖 + 8 子包就位 + `import-linter`
1. `git mv rouge/*_acceptance.py tests/acceptance/`，更新相关测试与脚本导入。
2. 按分层拆解混层模块（拆 `player_notes`/`player_shop_memory`/`player_floor_resources`/`player_personal_statistics`/`run_config`，抽离 `win32_windows.py` 等），解除全部 11 个 SCC。
3. 用 `git mv` + **LibCST codemod** 一次性将生产模块归入 `core / platform / data_ref / storage / vision / engine / ui`，重写 `import`、`patch("rouge....")` 及动态调度表；更新 `pyproject.toml`（含 `"rouge.platform.bridge" = ["*.cjs"]` 与 `[tool.importlinter]`）。
4. 同步用 `msgspec.Struct` 重构 `storage/run_state.py` 的 150 行手写容器校验（保持严格类型与坏数据拒绝语义完全不变）。
5. **门禁**：`lint-imports` 0 违规 + 全量导入图（含函数内导入）SCC=0 + 核心行为 `pytest` 全绿 → **Commit Phase 2**。

### Phase 3：双进程视觉解耦落地（里程碑 B 落地）
1. 实现 `rouge/platform/job_object.py`（`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`）与 Named Pipe 二进制 `msgspec` 帧通道。
2. 实现 `rouge/vision/worker.py`（承载 `GameCapture`、`FrameBuffer`、`reader`/`secondary_reader`/`reserve_reader`、`settling_detection`、`busy_gold` 及按需单槽 `SharedMemory` 预览/悬停裁片）。
3. 实现 `rouge/ui/vision_client.py` 接入主窗与悬浮工具条，剥离 UI 进程内全部 `cv2`/`openvino`/`rapidocr`/`windows_capture`/`opencl` 导入，启用 `[tool.importlinter]` 进程隔离禁令。
4. **门禁**：
   - `lint-imports` 验证 UI 进程零重型视觉库导入；
   - 双进程集成测试（启动握手、`ObservationReady` 纪元/乱序过滤、模拟 kill Worker 后 UI 不崩且自动重拉起、退出主进程后零残留 Worker 进程）；
   - 测量并记录冷启动窗口首显耗时对比 → **Commit Phase 3**。

### Phase 4：计算引擎与报告深化（里程碑 D + 原 Layer 2B 落地）
1. 将 `operator_engine.py`（1,995L）拆为 `rouge/engine/combat/`（通用属性管道 + 帧时间轴内核）与 `rouge/engine/operators/`（特殊干员 Hook 注册表）。
2. 将 `reporting.py`（1,600L）拆为 `rouge/engine/reporting/` 段生成器管道。
3. **门禁**：`scripts/verify_cloud.py` + 全部 732 公开算例与全套伤害/时序/藏品/敌人 `pytest` **100% 数值与文本等价** → **Commit Phase 4**。

### Phase 5：单实例 `QWebEngineView` 主资料浮窗落地（里程碑 C2 + `MainWindow` 瘦身）
> **必读关联规范**：进入本阶段前请先完整阅读 [2026-12-02-final-product-spec.md](2026-12-02-final-product-spec.md)（用户已确认的最终产品形态：普通启动默认隐藏传统 `MainWindow`、仅 `--diagnostic` 开启；主推本地自研作战/路线演算、事件与敌人详情、DPS 三大 `rouge://app/...` 页面替代外部网站，严禁扒取无许可外部网站代码）。

1. 在 `rouge/app.py` 入口（`QApplication` 实例化前！）注册 `rouge://` 自定义协议；实现 `rouge/ui/web_host/`（`RougeSchemeHandler`、隔离 `QWebEngineProfile`、本地页 `QWebChannel` 路由与阅读状态保持、外部 Tomimi 无特权独立 `QWebEnginePage`）。
2. 定义统一 `DocumentPage` / `DocumentCard`（`msgspec.Struct`）与响应式暗色主题 HTML/CSS 前端模板（直接对齐 `player_theme` 视觉风格，支持极小窗口自适应、搜索高亮、折叠技术来源、原图查看与跨条目跳转）。
3. 将原 58 个 `current_*_view.py` 及同质只读机制/首领/图鉴/更新目录面板迁移为产出 `DocumentPage` 的数据适配器，接入共享 `ReferenceWindow`（退役并删除冗余手写 `QDialog` 薄壳文件，消除 8 个反射 `import_module` 拼接器）；保留 5 个原生 PySide6 表面与瘦身后的 `ui/main/` 壳层。
4. **门禁**：
   - WebHost 路由、搜索、刷新保留滚动/展开状态、来源失效清空、外部页零特权隔离测试全通过；
   - 5 个原生表面（透明地图叠加、工具条、悬停卡、战斗格子画布、伤害计算器）交互测试全通过 → **Commit Phase 5**。

### Phase 6：测试、脚本与根目录归档治理
1. **测试治理**：更新并保留全部有效行为测试（目标全绿）；将仅校验旧扁平目录 AST、历史前件快照（`-preparation/before`、`batch-*-before`）或已被构建期编译器替代的旧单文件运行期路径测试归档至 `tests/archive/`，并在构建期测试中补齐同等严度的来源校验覆盖。配置 `pyproject.toml` `[tool.pytest.ini_options]`。
2. **脚本与根目录归档**：
   - 574 个带历史节号/版本号的一次性脚本（确认不被活流程引用后）`git mv` 至 `scripts/archive/`。
   - 根目录 341 个 `*_VERIFICATION.json`（及 5 个旧归档 JSON）`git mv` 至 `verification/legacy-root/`；68 个 `BATCH_*.md` `git mv` 至 `docs/history/batches/`。
   - **根目录 8 个活入口文件保持原位**，运行 `python scripts/update_cloud_index.py` 验证通过 → **Commit Phase 6**。

### Phase 7：实机窗口验收、AOCI 一次性同步、回执与发布准备
1. **自动化终检**：
   - `lint-imports` 0 违规；全量导入图 SCC = 0；
   - `ruff check rouge tests` 无未定义名/坏导入；
   - `scripts/build_knowledge_pack.py --check` 通过；
   - `scripts/verify_cloud.py` 与 `pytest`（全部非归档行为测试）通过。
2. **Windows 实机隔离验收（必填）**：
   - 记录私人 5 路径（`local-settings.json`、`.local/run-state.json`、`.local/operator-state.json`、`.local/player-notes`、`.local/desktop-chat`）启动前哈希。
   - 用隔离环境实机启动 `run.cmd` / `python -m rouge.app`：实测记录**冷启动首显秒数**、主窗与悬浮工具条响应、C2 单实例 `ReferenceWindow` 打开事件/首领/图鉴/Tomimi 页面表现、双进程 Vision Worker 握手与无孤儿退出、stderr 为空。
   - 关闭后核对私人 5 路径字节 **100% 未变**。
3. **AOCI 统一维护（只在此最终稳定态执行一次）**：
   - 调用一次 `aoci_maintain`（预期因大规模重构/删除超过 25 条阈值触发审批边界，严格按 AOCI 返回的 Guide/审批流程与 `aoci_update_entry` 完整批次提交，绝不截断或猜写）。
4. **回执与同步**：
   - 写入完整维护回执 `verification/maintenance/architecture-v2-20261202/summary.json`（记录前后模块数、代码行数、SCC 11→0、冷启动耗时前后实测对比、`knowledge.sqlite` 体积与查询耗时、双进程内存与孤儿进程核验、测试通过数、私人 5 路径未变证明）。
   - 更新 `WORK_IN_PROGRESS.md`、`DEVELOPMENT_CHECKPOINT.json`（保持第 473 节不变，保留顶部 OCR `<500ms` 专项交接不丢失），运行 `python scripts/update_cloud_index.py` 校验通过。
   - 普通推送 `refactor/structure` 到远端，汇报完整结果等待用户确认合入 `main`。

---

## 五、核心量化验收目标一览

| 维度 | 改造前（`e225e2e14`） | v2 验收目标 |
|---|---|---|
| **进程模型与冷启动** | 单进程混跑 Qt + 3 个 OCR 实例 + OpenVINO/OpenCL，冷启动 11.49s–17.62s | **UI / Vision 双进程物理隔离**（JobObject 防孤儿），UI 冷启动首显 **< 2.0s** |
| **静态知识与打包能力** | 173 个散落 JSON (44.27 MiB) + 116 模块运行期直读 `research/` + 每次点击算 SHA-256 | **构建期全量核验 → 单一只读 `knowledge.sqlite` (含 FTS5)**，点查 **< 1ms**，彻底解除 `research/` 运行期依赖 |
| **资料界面架构** | 121 个手写 `QWidget`/`QDialog` 视图文件（~2.1 万行布局胶水） | **5 个原生 PySide6 实时/交互表面 + 单实例共享 `QWebEngineView` (`rouge://app/...`)**（内外部权限隔离） |
| **包结构与循环依赖** | 扁平 570 文件（含 50 个验收模块）、11 个循环依赖 SCC（943 处延迟导入） | **8 子包严格单向 DAG**，`import-linter` **0 违规**，全量导入图 **0 SCC**，生产包 **0 验收模块** |
| **计算与报告引擎** | `operator_engine.py` 1,995L / `reporting.py` 1,600L 硬编码巨无霸 | 通用属性与时序内核 + 特殊干员 Hook 注册表 + 分段报告管道，**732 公开算例 100% 等价** |
| **仓库整洁度** | 根目录 472 文件、`scripts/` 742 文件 | 根目录仅留 ~63 文件（8 个活入口不动），历史回执/批次/节号脚本全部归档 |
