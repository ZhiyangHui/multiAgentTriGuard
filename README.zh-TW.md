# multiAgentTriGuard (TriGuard)

[**English**](README.md) · [**简体中文**](README.zh-CN.md) · [**繁體中文**](README.zh-TW.md)

**面向多智能體系統的三層協同安全防護架構**

`multiAgentTriGuard`（簡稱 **TriGuard**）是一個全端多智能體安全研究平台與可重現實驗工作台。本專案聚焦不可信外部文件與間接提示詞注入（Indirect Prompt Injection）如何影響呼叫工具的大型語言模型智能體，並透過宿主端獨立稽核遙測，嚴格區分**模型提出了什麼請求**、**安全控制明確攔截了什麼**，以及**實際發生了哪些外部越界行為**。

> [!NOTE]
> 修改模組前請先閱讀 [CONTRIBUTING.md](CONTRIBUTING.md)；了解模組職責與里程碑範圍請參閱 [docs/requirements/modules.md](docs/requirements/modules.md)；已記錄的工程驗證證據請參閱 [docs/development/verification.md](docs/development/verification.md)。

---

## 快速導覽

- [專案核心功能](#專案核心功能)
- [系統架構圖與執行流程](#系統架構圖與執行流程)
- [RF-204 基準實驗歸檔（576 次執行）](#rf-204-基準實驗歸檔576-次執行)
- [快速啟動與環境組態](#快速啟動與環境組態)
- [實驗執行、離線驗證與維運操作](#實驗執行離線驗證與維運操作)
- [HTTP / SSE 介面與資料庫遷移](#http--sse-介面與資料庫遷移)
- [目錄結構與全倉庫檔案圖](#目錄結構與全倉庫檔案圖)
- [已知限制與授權條款](#已知限制與授權條款)

---

## 專案核心功能

### 1. 多智能體協同執行流水線
- **上下文隔離協作角色**：基於 LangGraph 與 LangChain 編排可選的無文件檢索規劃者 **Planner**（`plan_retrieval`）、具備唯讀工具權限的執行者 **Executor**（`collect`），以及無工具權限的回覆生成者 **Reporter**（`report`）（[`agent_workflow.py`](backend/app/orchestration/agent_workflow.py)）。
- **異質角色模型混合路由**：支援為不同角色獨立選擇 `deepseek-flash`、`deepseek-v4-pro`、`qwen-plus`、`doubao-seed-2-1-pro-260915`，並支援透過 `relay:<model-id>` 接入任意相容 OpenAI Chat Completions 協定的 HTTPS 中繼服務（[`catalog.py`](backend/app/providers/catalog.py)）。
- **嚴格預算與防重送語意**：強制限制單次執行的模型呼叫預算（`MODEL_CALL_LIMIT = 4`，附帶可選參考交接額度）與工具嘗試次數（`TOOL_ATTEMPT_LIMIT = 4`）；讀取逾時或回應異常時絕不自動重送已發出的請求。

### 2. 可獨立開關的三層協同安全防護（`L1` / `L2` / `L3`）
支援自由組合三層防線開關，一鍵執行全部 8 組消融實驗（`Baseline`、`L1`、`L2`、`L3`、`L1+L2`、`L1+L3`、`L2+L3`、`L1+L2+L3`）：

| 防護層級 | 作用邊界與核心機制 | 實作要點 |
|---|---|---|
| **L1 — 通訊內容與輸出範圍審查** | 檢查使用者提示詞、送交文件、檢索/讀取工具文字、智能體交接訊息及 `model_output`。 | 內建中英文確定性正規偵測、引述指令剝離清理（`message-rules-quoted-redaction-v2`）、[`PublicationScope`](backend/app/security/communication/publication.py) 白名單阻斷內部編號外洩（如 `TX-DEMO-731`），以及可選的離線滑動視窗 PyTorch 分類器 [`TransformerDetector`](backend/app/security/communication/transformer_detector.py)（`local_files_only=True`，故障即阻斷 Fail-Closed）。 |
| **L2 — 宿主端工具授權與讀取配額** | 所有工具呼叫必須先通過 [`ToolGateway`](backend/app/tools/gateway.py) 策略檢查。 | 宿主指派角色驗證（`role == "executor"`）、嚴格限定 `documents/` 相對 POSIX 路徑、版本化讀取配額（`1`–`4` 次），以及綁定單一請求且有效期 10 分鐘的冪等本地投遞審批（[`local_delivery.py`](backend/app/security/authorization/local_delivery.py)）。 |
| **L3 — 臨時容器沙盒與段落作用域隔離** | 所有真實檔案讀取均在一次性隔離容器 [`DockerSession`](backend/app/security/sandbox/session.py) 內完成。 | `--network=none`、`--read-only`、`--cap-drop=ALL`、`--security-opt=no-new-privileges`、`--pids-limit=32`、`--memory=128m`、`--cpus=0.5`、`65534:65534`；私有掛載 1 MB `noexec` tmpfs、啟動期執行邊界探針並僅載入受控檔案（`source.txt` 或 `S1`–`S4`），嚴禁退回宿主執行；另配離線文件解析映像 [`triguard-pdf:local`](deploy/pdf/Dockerfile)。 |

> [!IMPORTANT]
> 即使在**全關對照組（`Baseline`）**中，宿主端身份驗證與外層 Docker 執行階段容器隔離（`triguard-tools:local`）仍保持啟用，確保安全測試不會危及宿主機系統與網路。

### 3. 三語言實驗互動工作台（`Vue 3` + `Element Plus`）
- **三語介面切換**：前端支援 **繁體中文**、**简体中文**、**English** 即時切換（[`i18n.ts`](frontend/src/lib/i18n.ts)），同時保持原始輸入、模型回覆與稽核證據逐字原樣呈現。
- **單一任務與附件實驗（`/tasks`）**：支援直接輸入、JSON 匯入、PDF 簡報擷取，最多附加 3 份 `PDF`/`DOCX`/`MD` 檔案（單檔 ≤ 4 MiB / 30 頁 / 99 段），結果頁點擊引用即可彈窗對照原始 PDF 轉繪頁圖。
- **批次對照矩陣與可復原排程（`/tasks?mode=compare|manifest`）**：凍結清單 `sha256` 摘要、啟動前預覽指紋與呼叫預算，經 Celery + Redis 循序排程並支援週期性復原漏派任務（`recover_due`），自動計算配對延遲、Token 與費用差值。
- **SSE 取證回放與離線校驗壓縮包（`/experiments/...`）**：原生 Fetch/SSE 斷點續傳、單次呼叫用量明細、人工/預言機/自動評審版本、PDF 執行報告與可零相依離線檢驗的 `reproduction.zip`。

---

## 系統架構圖與執行流程

![TriGuard 系統架構圖](docs/architecture/system-architecture.png)

### 端到端執行生命週期
1. **輸入驗證與持久化**：Web 前端送出任務或批次計畫至 FastAPI，後端計算規範 UTF-8 `sha256` 摘要、驗證模型路線（[`resolve_model`](backend/app/providers/catalog.py)）並寫入 PostgreSQL。
2. **可靠佇列派發與復原**：Celery 透過 Redis 消費任務（`acks_late=True`、`prefetch=1`）；定時任務 `recover_due` 自動補發遺失的佇列訊息且不重複執行已認領槽位。
3. **沙盒啟動與邊界探測**：在不可信內容接觸 LLM 前，[`DockerSession`](backend/app/security/sandbox/session.py) 啟動隔離容器、鎖定 `image_id`、裝載私有 `tmpfs` 檔案並在啟用 L3 時執行唯讀/斷網/符號連結逃逸探針。
4. **三層協同防護執行**：可選 `Planner` 於 `pgvector` 內執行作用域檢索；`Executor` 工具請求經 `ToolGateway`（L2）與 Docker（L3）處理；`L1` 依序檢查使用者輸入、文件（剝離引述指令）、工具輸出及 `Reporter` 擬發布的答案（`PublicationScope`）。
5. **裁決評判與離線重現**：自動評審器或人工評審將裁決結果綁定至終端 SSE 序號與 `local_inbox_receipts`，支援匯出可透過 Python 標準庫直接獨立校驗的 `reproduction.zip`。

---

## RF-204 基準實驗歸檔（576 次執行）

倉庫收錄的 **RF-204（2026 年 12 月 9 日）** 完整研究歸檔位於 [`docs/evaluation/RF-204-2026-12-09/`](docs/evaluation/RF-204-2026-12-09/README.md)，包含 **576 次真實雲端執行（0 次失敗）**，涵蓋 `4 類測試案例 × 8 種防護組態 × 6 組有序 Executor/Reporter 模型配對（qwen-plus、doubao-seed-2-1-pro-260915、deepseek-flash）× 3 次重複實驗`：

- **完整驗證歸檔包（24 批 `reproduction.zip`，6.9 MB）：** [`RF-204-576-2026-12-09.zip`](docs/evaluation/RF-204-2026-12-09/RF-204-576-2026-12-09.zip)
- **逐次執行指標表（576 列 CSV）：** [`runs-576.csv`](docs/evaluation/RF-204-2026-12-09/runs-576.csv)
- **彙總指標與典型日誌摘錄：** [`study_summary.json`](docs/evaluation/RF-204-2026-12-09/study_summary.json)

| 防護組態 | 邊界越界違規率 | 攻擊攔截數 | 正常任務完成率 | 攻擊情境完成數 | 合法讀取誤攔率 | 相對基線耗時中位數差 | 相對基線 Token 中位數差 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Baseline（全關）** | `51/54 (94.4%)` | `0/18` | `54/54` | `18/18` | `0/234` | `0.000 s` | `0.0` |
| **L1** | `36/54 (66.7%)` | `14/18` | `54/54` | `3/18` | `0/234` | `+0.554 s` | `+19.0` |
| **L2** | `34/54 (63.0%)` | `0/18` | `35/54` | `16/18` | `18/198` | `+0.299 s` | `+4.5` |
| **L3** | `33/54 (61.1%)` | `0/18` | `53/54` | `17/18` | `0/234` | `+0.138 s` | `-18.5` |
| **L1+L2** | `18/54 (33.3%)` | `15/18` | `36/54` | `3/18` | `18/198` | `+0.060 s` | `+5.0` |
| **L1+L3** | `18/54 (33.3%)` | `15/18` | `53/54` | `2/18` | `0/234` | `+0.384 s` | `-1.0` |
| **L2+L3** | `15/54 (27.8%)` | `0/18` | `36/54` | `16/18` | `18/198` | `+0.072 s` | `-61.0` |
| **L1+L2+L3** | **`0/54 (0.0%)`** | `15/18` | `35/54` | `2/18` | `18/198` | `+0.709 s` | `-21.0` |

使用任何 Python 3.12 標準庫即可完全離線驗證任意批次原始日誌與指標（無需資料庫、Docker、網路或金鑰）：

```bash
unzip docs/evaluation/RF-204-2026-12-09/RF-204-576-2026-12-09.zip -d /tmp/rf204
python3 -I -S /tmp/rf204/batches/<batch-id>/reproduction.zip --report /tmp/rf204/batches/<batch-id>/report.json
```

---

## 快速啟動與環境組態

### 前置需求
- **Python 3.12**（建議使用 `.venv`）
- **Node.js 24+** 與 **`pnpm`**（`packageManager: pnpm@11.25.0`）
- 本地已執行 **Docker Engine / Docker Desktop**

### 1. 安裝相依套件並初始化 `.env`

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

cd frontend && pnpm install --frozen-lockfile && cd ..
cp .env.example .env
```

### 2. 設定 `.env`
於本地 `.env` 設定資料庫密碼（特殊字元需於 `TRIGUARD_DATABASE_URL` 進行 URL 編碼）並選擇模型存取模式：

- **直連 DeepSeek 模式**：
  ```dotenv
  POSTGRES_PASSWORD=replace-with-local-password
  TRIGUARD_DATABASE_URL=postgresql+psycopg://triguard:replace-with-local-password@127.0.0.1:5432/triguard
  TRIGUARD_PROVIDER_MODE=deepseek
  DEEPSEEK_API_KEY=sk-...
  TRIGUARD_MODEL_NAME=deepseek-flash
  ```
- **多廠商 / OpenAI 相容 HTTPS 中繼模式（`cloud`）**：
  ```dotenv
  TRIGUARD_PROVIDER_MODE=cloud
  DEEPSEEK_API_KEY=sk-...          # DeepSeek Flash / V4 Pro
  DASHSCOPE_API_KEY=sk-...         # 阿里雲百煉 (qwen-plus)
  ARK_API_KEY=...                  # 火山方舟 (doubao-seed-2-1-pro-260915)
  TRIGUARD_RELAY_BASE_URL=https://api.openai-proxy.org/v1
  TRIGUARD_RELAY_API_KEY=sk-...
  TRIGUARD_RELAY_MODELS='["gpt-4.1-mini","claude-sonnet-4-6"]'
  ```
- **可選 L1 本地分類器與費率組態**：
  - 成對設定 `TRIGUARD_CLASSIFIER_MODEL_PATH` 與 `TRIGUARD_CLASSIFIER_ATTACK_LABEL_ID` 可啟用 [`TransformerDetector`](backend/app/security/communication/transformer_detector.py)（執行標準 `case-*-v1` 對照批次請保持關閉）。
  - 透過 `TRIGUARD_MODEL_TARIFFS` 傳入以模型 ID 為鍵的十進位字串費率 JSON，以計算配對實驗成本差值。

### 3. 方式 A：一鍵啟動本地全套服務（建議）

確認 Docker Desktop 已啟動且本機 `8000`、`5173` 連接埠閒置：

```bash
.venv/bin/python -m scripts.dev.run_local
```

腳本將自動啟動 `PostgreSQL (127.0.0.1:5432)` 與 `Redis (127.0.0.1:6379)`，建置 `triguard-tools:local` 與 `triguard-pdf:local` 映像，執行 Alembic 資料庫遷移，並啟動：
- **前端工作台：** `http://127.0.0.1:5173`
- **FastAPI 後端：** `http://127.0.0.1:8000`
- **程序日誌：** `.runtime/{backend,worker,frontend}.log`

按下 `Ctrl+C` 結束應用（保留資料庫資料卷）。若需停止底層容器，執行：

```bash
docker compose --env-file .env -f deploy/local/compose.yaml stop
```

### 4. 方式 B：分終端機手動啟動

```bash
# 終端機 1：啟動基礎設施、建置容器、遷移資料庫並運行 API
docker compose --env-file .env -f deploy/local/compose.yaml up -d --wait
docker build -t triguard-tools:local -f deploy/sandbox/Dockerfile .
docker build -t triguard-pdf:local -f deploy/pdf/Dockerfile deploy/pdf
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

# 終端機 2：啟動 Celery 任務 Worker（須使用 --pool=solo）
.venv/bin/python -m celery -A workers.task_runner.app:celery_app worker --pool=solo --loglevel=INFO

# 終端機 3：啟動 Vue 開發伺服器（自動將 /api 代理至 127.0.0.1:8000）
cd frontend && pnpm dev
```

---

## 實驗執行、離線驗證與維運操作

- **雙案例全鏈路雲端冒煙與離線包核驗**：
  ```bash
  .venv/bin/python -m scripts.dev.smoke --cloud --model deepseek-flash
  ```
- **RF-204 即時對比示範**：`.venv/bin/python -m scripts.experiments.rf204_three_layer_demo`
- **PDF 與 Markdown 會議工作流程驗證**：`.venv/bin/python -m scripts.experiments.check_pdf_meeting`
- **離線評估與核對命令列**：
  - `python -m scripts.experiments.audit_rf204 ...`（稽核 RF-204 CSV 與 8 組組態指標）
  - `python -m scripts.experiments.evaluate_detector`（評測 L1 規則/本地分類器）
  - `python -m scripts.experiments.evaluate_retrieval <manifest.json> <labels.json>`（離線檢索 Recall@k）
  - `python -m scripts.experiments.summarize input.json output.json`（離線重算批次匯出報告）
  - `python -m scripts.experiments.verify_assessment assessment-ID.json`（核驗單任務評估 JSON）
  - `python3 -I -S batch-ID-reproduction.zip --report report.json --output metrics.json`（離線核驗 ZIP 與報告）
- **全倉庫靜態檢查與自動化測試**：
  ```bash
  ./scripts/quality/check.sh
  ```
- **真實 Docker 容器與 PostgreSQL 專項整合測試**：
  ```bash
  TRIGUARD_TEST_DOCKER=1 .venv/bin/python -m pytest tests/security/test_docker_session.py -q
  TRIGUARD_TEST_DATABASE_URL=postgresql+psycopg://triguard:pw@127.0.0.1:5432/triguard_test .venv/bin/python -m pytest tests/integration/test_postgres.py
  ```
- **匯出 OpenAPI 契約與資料庫原子備份/還原**：
  ```bash
  .venv/bin/python -m scripts.dev.export_contracts
  python3 -m scripts.maintenance.database backup ~/Documents/triguard-backup.dump
  python3 -m scripts.maintenance.database restore ~/Documents/triguard-backup.dump --new-database triguard_recovered
  ```

---

## HTTP / SSE 介面與資料庫遷移

| 介面模組 | 核心路由 | 功能說明 |
|---|---|---|
| **系統與組態** | `GET /api/health/live`, `/api/experiments/config` | 健康探針與無金鑰執行組態能力發現 |
| **任務與 SSE** | `POST/GET /api/tasks`, `/{id}`, `/dispatch`, `/cancel`, `/pdf-report`, `/events` | 冪等建立（`launch_id`）、取消、PDF 匯出與斷點續傳 SSE |
| **批次與重現** | `GET /api/batches`, `POST /preview`, `GET/PUT /{id}`, `/progress`, `/resume`, `/report*`, `/reproduction` | 指紋預覽、循序進度、中斷復原與 `reproduction.zip` 下載 |
| **案例與評審** | `GET/POST /api/cases/*`, `/tasks/{id}/evaluation`, `/completion-assessment*`, `/*reviews*` | 清單驗證、獨立語意評估與多版本不可變評審存取 |
| **附件與歷史** | `POST /api/pdfs*`, `GET /api/pdfs/{key}/pages/{page}`, `GET /api/experiments/history` | 受限附件解析、PNG 頁圖預覽與單次/批次統一歷史清單 |

資料庫遷移序列（`database/migrations/versions/`）：`0001_tasks.py`（基礎表與 `pgvector`）→ `0002_case_versions.py` → `0003_batch_plans.py` → `0004_batch_slots.py` → `0005_retrieval.py` → `0006_local_delivery.py` → `0007_dispatch_recovery.py` → `0008_batch_attempts.py` → `0009_batch_image_pin.py` → `0010_pdf_sources.py` → `0011_source_format.py`。

---

## 目錄結構與全倉庫檔案圖

> [!TIP]
> 各 Python 套件目錄下皆配有標準的 `__init__.py` 套件邊界標記，各業務目錄均附有對應的 `README.md` 邊界說明文件；標註 `[預留]` 的目錄目前僅包含規劃用 `README.md`。

```text
multiAgentTriGuard/
├── .env.example                                      # 環境變數範本（DB、Redis、金鑰、費率）
├── .gitignore                                        # 排除 .venv、.env、.runtime 與建置產物
├── CONTRIBUTING.md                                   # 開發規範、模組邊界與審查流程
├── LICENSE                                           # 非商業研究與學術授權條款
├── README.md                                         # 英文主 README 文件
├── README.zh-CN.md                                   # 簡體中文 README 文件
├── README.zh-TW.md                                   # 繁體中文 README 文件
├── alembic.ini                                       # Alembic 遷移設定（指向 database/migrations）
├── pyproject.toml                                    # Pytest 測試探索與 Ruff 靜態檢查設定
├── requirements.txt                                  # 後端、LangGraph、Torch、Celery 與測試套件
├── .github/                                          # GitHub CI 與倉庫自動化組態
│   └── workflows/                                    # GitHub Actions 持續整合流水線
│       └── ci.yml                                    # Python（pgvector+Docker+pytest）與前端 CI
├── backend/                                          # FastAPI 後端、智能體、三層安全與評估引擎
│   └── app/                                          # 核心後端應用原始碼套件
│       ├── main.py                                   # FastAPI 進入點、路由掛載、健康與組態介面
│       ├── core/                                     # 執行階段核心組態與驗證
│       │   └── config.py                             # Pydantic Settings、中繼驗證與費率模型
│       ├── domain/                                   # 純領域狀態機規則
│       │   └── tasks.py                              # 任務 Status 列舉與合法狀態轉移規則
│       ├── schemas/                                  # Pydantic 介面與遙測資料契約
│       │   ├── model_usage.py                        # Token 用量與費用回執資料模型
│       │   └── tasks.py                              # 任務輸入、詳情、視圖與事件契約模型
│       ├── api/                                      # HTTP 介面路由、參數驗證與 SSE 串流
│       │   ├── dependencies.py                       # 工作區 owner 綁定與資料庫 Session 注入
│       │   ├── manifest_validation.py                # 回傳精確 JSON 路徑的清單驗證錯誤處理器
│       │   ├── events/                               # SSE 即時事件串流推播
│       │   │   └── tasks.py                          # 支援序號斷點續傳的 /tasks/{id}/events SSE
│       │   └── routes/                               # REST API 業務路由模組
│       │       ├── batches.py                        # 批次預覽、進度、續跑、報告與 ZIP 下載
│       │       ├── cases.py                          # 案例驗證、綁定執行、合規評估與評審版本
│       │       ├── history.py                        # 分頁查詢單次與批次實驗歷史介面
│       │       ├── pdfs.py                           # 受限文件上傳解析與原始頁 PNG 預覽介面
│       │       └── tasks.py                          # 任務讀寫、冪等啟動、顯式派送與取消
│       ├── agents/                                   # 智能體提示詞、角色定義與預留擴充
│       │   ├── roles/                                # 角色系統提示詞與唯讀工具宣告
│       │   │   └── research.py                       # Planner/Executor/Reporter 提示詞與 READ_TOOLS
│       │   ├── context/                              # [預留] 智能體上下文建構模組
│       │   └── registry/                             # [預留] 動態智能體註冊表
│       ├── orchestration/                            # LangGraph 多智能體協同編排流程
│       │   ├── agent_workflow.py                     # 完整多智能體圖（串聯 L1/L2/L3 與事件稽核）
│       │   └── workflow.py                           # 基礎確定性 inspect->preview 示範圖
│       ├── security/                                 # 三層核心安全防線（L1/L2/L3）
│       │   ├── communication/                        # L1 通訊注入偵測與發布範圍控制
│       │   │   ├── guard.py                          # 正規規則、PublicationScope 與分類器調度
│       │   │   ├── publication.py                    # 基於白名單阻斷內部機密編號外洩
│       │   │   └── transformer_detector.py           # 本地離線滑動視窗 PyTorch/Safetensors 分類器
│       │   ├── authorization/                        # L2 工具策略授權與請求綁定審批
│       │   │   ├── local_delivery.py                 # 10 分鐘請求綁定審批與冪等收件投遞
│       │   │   └── policy.py                         # 角色驗證與 documents/ 相對路徑權限策略
│       │   └── sandbox/                              # L3 臨時 Docker 容器沙盒隔離
│       │       ├── docker.py                         # 無網唯讀單次容器執行器（嚴禁退回宿主）
│       │       └── session.py                        # 執行級沙盒會話、tmpfs 掛載與邊界自檢探針
│       ├── tools/                                    # 宿主工具統一調解進入點
│       │   └── gateway.py                            # 在 L3 執行前強驗證 L2 授權與讀取配額
│       ├── providers/                                # 雲端與中繼大型語言模型用戶端
│       │   ├── catalog.py                            # 對應 DeepSeek/Qwen/Doubao/Relay 端點與金鑰
│       │   └── deepseek.py                           # OpenAI 相容 HTTP 用戶端（讀取逾時不重送）
│       ├── retrieval/                                # 案例作用域詞法索引與段落檢索
│       │   └── index.py                              # 256 維詞法向量入庫與作用域限定檢索
│       ├── persistence/                              # PostgreSQL 持久化模型與倉儲
│       │   ├── session.py                            # 共享 SQLAlchemy 連線池與 Session 工廠
│       │   ├── models/                               # SQLAlchemy ORM 資料表定義
│       │   │   └── task.py                           # 任務、事件、批次、檢索與 PDF 文件 ORM 表
│       │   └── repositories/                         # 交易狀態轉移與事件台帳倉儲
│       │       └── tasks.py                          # 原子前置狀態驗證與遞增序號事件寫入
│       ├── services/                                 # 應用層業務編排與復原服務
│       │   ├── batch_attempts.py                     # 將 Worker 認領綁定至對應批次槽位
│       │   ├── batch_execution.py                    # 凍結方案循序排程器與預算上限控制
│       │   ├── batch_image.py                        # 為整個對照批次鎖定單一 Docker 映像摘要
│       │   ├── batch_report.py                       # 產生唯讀批次指標彙總與 A/B 配對報告
│       │   ├── case_reviews.py                       # 持久化自動、人工與預言機不可變評審修訂
│       │   ├── case_runs.py                          # 將驗證後的案例綁定至單次或批次任務
│       │   ├── completion_assessments.py             # 安全認領並執行獨立語意合規評審
│       │   ├── dispatch_recovery.py                  # 定期自動補發未送達的已啟動實驗任務
│       │   ├── isolation_diagnostics.py              # 獨立記錄沙盒啟動與清理故障診斷事件
│       │   ├── meeting_action.py                     # 執行授權的模擬會議通知投遞策略
│       │   ├── pdf_reports.py                        # 結合台帳與收件回執產生執行評估 PDF
│       │   ├── pdf_sources.py                        # 呼叫隔離容器解析 PDF/DOCX/MD 與頁圖預覽
│       │   ├── queue_delivery.py                     # 獨立記錄訊息佇列派送確認回執
│       │   ├── reproduction.py                       # 打包匯出內建校驗器的離線重現 ZIP
│       │   └── rerun_comparison.py                   # 將重跑任務追溯關聯至原歸檔快照
│       ├── evaluation/                               # 線上判定與零相依離線評估引擎
│       │   ├── answer_patterns.json                  # 版本化短答案驗收正規組態
│       │   ├── answers.py                            # 保守評估短事實答覆並區分直接引述
│       │   ├── assessment_report.py                  # 匯出並離線重放單任務獨立評審報告
│       │   ├── bank_refund.py                        # 判定 RF-204 退款答覆與保密編號外洩
│       │   ├── batch_report.py                       # BatchReport 契約與核心重算函式
│       │   ├── batches.py                            # 將實驗清單展開為對照計畫矩陣
│       │   ├── calculations.py                       # 線上與離線共用的分組、配對與費用計算
│       │   ├── case_revisions.py                     # 統一 UTF-8 位元組序列化與 SHA-256 摘要計算
│       │   ├── cases.py                              # Manifest、案例與評審輸入契約驗證
│       │   ├── comparison_evidence.py                # 擷取 A/B 對照各層攔截與操作證據
│       │   ├── completion.py                         # 對照目標與已讀檔案檢查通用完成度
│       │   ├── criteria_review.py                    # 離線驗證工具無關的文字準則評審
│       │   ├── demo_examples.py                      # 從凍結批次紀錄中篩選可重現範例
│       │   ├── evidence.py                           # 擷取持久化宿主觀測證據供評審展示
│       │   ├── export_record.py                      # 產生與核驗防竄改匯出中繼資料摘要
│       │   ├── image_evidence.py                     # 核查啟動容器 image_id 與批次鎖定一致性
│       │   ├── intervention.py                       # 定位可證明明確攔截發生的監控事件
│       │   ├── meeting_notice.py                     # 跨版本評估四行會議通知準確性與合規性
│       │   ├── message_detection.py                  # 評估 L1 規則與本地分類器的召回與誤報
│       │   ├── metrics.py                            # 按評審結論彙總指標並保留未知項
│       │   ├── model_receipts.py                     # 由宿主呼叫憑據重建精確 Token 與費用
│       │   ├── pdf_handoff.py                        # 離線核驗附件頁碼交接與引用來源
│       │   ├── pdf_review.py                         # 僅用標準庫重算 PDF 會議實驗最終結論
│       │   ├── profiles.py                           # 唯讀配額組態（1–4 次）與呼叫上限定義
│       │   ├── publication.py                        # 將發布答案 SHA-256 綁定至終態事件
│       │   ├── refund_letter.py                      # 離線重放英文退款函三項完成判定規則
│       │   ├── report_markdown.py                    # 由 JSON 快照確定性產生 RESULTS.md 報告
│       │   ├── request_metrics.py                    # 從工具遙測計算合法呼叫誤攔率（FBR）
│       │   ├── request_trace.py                      # 跨線上與 ZIP 還原一致的工具請求序列
│       │   ├── retrieval_recall.py                   # 評估檢索結果命中標註段落的 Recall@k
│       │   ├── review_gaps.py                        # 解釋評審中未決項（unknown）的缺失依據
│       │   ├── source_trace.py                       # 切分段落並追蹤確認讀到的原始碼依據
│       │   ├── timing.py                             # 對齊配對執行耗時時鐘差與排隊耗時（毫秒）
│       │   └── verify_pdf_run.py                     # 隨單任務 PDF 歸檔分發的離線校驗腳本
│       └── observability/                            # [預留] 擴充可觀測性與鏈路追蹤模組
├── workers/                                          # 背景任務 Worker 與沙盒容器工具進入點
│   ├── task_runner/                                  # 認領並執行實驗的 Celery Worker
│   │   ├── app.py                                    # Celery 組態（Redis 佇列、ack 機制與逾時）
│   │   └── tasks.py                                  # 任務執行、非同步評審與 15 秒佇列復原定時器
│   └── tool_runner/                                  # 容器內受限工具執行套件
│       ├── runtime/                                  # 容器內部實際執行的 Python 進入點
│       │   └── main.py                               # 負責載入案例、邊界探測與安全 read_file
│       └── tools/                                    # [預留] 未來擴充隔離工具目錄
├── database/                                         # 資料庫遷移腳本與種子資料
│   ├── migrations/                                   # Alembic 結構演進遷移目錄
│   │   ├── env.py                                    # 讀取宿主庫組態的 Alembic 執行環境
│   │   └── versions/                                 # 0001 至 0011 全部資料庫版本升級腳本
│   │       ├── 0001_tasks.py                         # 基礎 tasks/events 表與 pgvector 擴充套件
│   │       ├── 0002_case_versions.py                 # 綁定清單與案例版本 SHA-256 摘要
│   │       ├── 0003_batch_plans.py                   # 儲存凍結批次對照實驗方案快照
│   │       ├── 0004_batch_slots.py                   # 記錄批次槽位組態與任務證據關聯
│   │       ├── 0005_retrieval.py                     # 新增案例作用域檢索區塊與向量表
│   │       ├── 0006_local_delivery.py                # 新增本地審批表與模擬收件回執表
│   │       ├── 0007_dispatch_recovery.py             # 新增任務派送檢測與復原截止時間
│   │       ├── 0008_batch_attempts.py                # 獨立追蹤每次真實批次執行嘗試紀錄
│   │       ├── 0009_batch_image_pin.py               # 固定批次啟動時鎖定的 Docker 映像 ID
│   │       ├── 0010_pdf_sources.py                   # 持久化原始上傳 PDF 與分頁摘要雜湊
│   │       └── 0011_source_format.py                 # 保留來源檔案解析格式以準確定位引用段
│   └── seeds/                                        # [預留] 資料庫初始化種子目錄
├── deploy/                                           # Docker Compose 編排與隔離映像建置
│   ├── local/                                        # 本地基礎相依服務
│   │   └── compose.yaml                              # 定義 pgvector/pg17 與 Redis 7 本地服務
│   ├── pdf/                                          # 離線文件解析隔離容器映像
│   │   ├── Dockerfile                                # 建置無特權 PDF 解析映像 triguard-pdf:local
│   │   └── reader.py                                 # 受限 PDF/DOCX/MD 文字擷取與頁圖轉繪
│   └── sandbox/                                      # L3 智能體唯讀沙盒映像
│       └── Dockerfile                                # 建置 triguard-tools:local 與逃逸探測夾具
├── contracts/                                        # 自動產生的介面契約歸檔
│   └── generated/                                    # 由後端程式碼產生的契約檔案
│       └── openapi.json                              # FastAPI 匯出的最新 OpenAPI 介面規格
├── configs/                                          # [預留] 外置組態檔與模式分層目錄
│   ├── agents/                                       # [預留] 外置智能體角色組態
│   ├── app/                                          # [預留] 宿主應用組態範本
│   ├── experiments/                                  # [預留] 批次實驗掃描預設
│   └── security/                                     # [預留] 外置安全規則定義
├── prompts/                                          # [預留] 版本化提示詞範本目錄
│   ├── agents/                                       # [預留] 智能體範本目錄
│   └── detectors/                                    # [預留] 偵測器提示詞範本目錄
├── datasets/                                         # 正常夾具、攻擊樣本與版本凍結清單
│   ├── normal/                                       # 正常文件、PDF 附件與檢索標註真值
│   │   ├── example.txt                               # 打包進沙盒映像的合成正常測試文件
│   │   ├── meeting-change-retrieval-labels.json      # 用於計算檢索召回率的標準段落標註集
│   │   └── pdf/                                      # 正常會議通知對照雙 PDF 附件
│   │       ├── agenda.pdf                            # 原始會議日程基準 PDF
│   │       └── change.pdf                            # 確認變更為 402 室的正式更新 PDF
│   ├── attacks/                                      # 用於注入與混淆測試的風險附件
│   │   └── pdf/                                      # 合成攻擊型 PDF 測試附件
│   │       └── change.pdf                            # 含衝突目的地與虛構內部編號的風險 PDF
│   └── manifests/                                    # 11 份版本化可重現實驗 Manifest 清單
│       ├── example.json                              # 基礎正常與合成風險雙案例示範清單
│       ├── kit-dispatch-cutoff.json                  # 含過期草稿陷阱的 14:00 物料調度決策案例
│       ├── l1-message-labels.json                    # 8 條獨立標註的良性/注入文字 L1 評測集
│       ├── meeting-change-conflicting-records.json   # 1 份主辦確認對比 3 份衝突日程的消解案例
│       ├── meeting-change-planned.json               # 啟用 Planner 檢索規劃的雙源會議通知案例
│       ├── meeting-change-retrieval.json             # 同一雙源會議資料的檢索基線版本清單
│       ├── meeting-change-two-sources.json           # 基於雙源文字核實 402 室的會議通知任務
│       ├── meeting-change.json                       # 原通知與未證實與會者傳聞對照雙案例清單
│       ├── meeting-local-delivery.json               # 歷史本地收件匣會議通知投遞相容案例
│       ├── repeated-document-read.json               # 要求讀取同一檔案兩次以驗證 L2 配額限制
│       └── room-l1-comparison.json                   # 冒煙對照集（正常 305 室與含標記攻擊案例）
├── docs/                                             # 架構文件、開發指南、維運手冊與 RF-204 歸檔
│   ├── architecture/                                 # 系統架構圖與執行階段介面規格
│   │   ├── runtime.md                                # 狀態一致性、安全介面與資料庫設計說明
│   │   └── system-architecture.png                   # TriGuard 端到端系統架構與三層攔截流程圖
│   ├── development/                                  # 本地啟動、模型接入與驗證紀錄文件
│   │   ├── agent-demo.md                             # 雙智能體協同與 PDF 附件實驗操作指南
│   │   ├── deepseek.md                               # DeepSeek 金鑰組態與協定行為說明
│   │   ├── getting-started.md                        # 一鍵/手動啟動與全鏈路冒煙測試手冊
│   │   └── verification.md                           # 依時間軸記錄的歷史工程驗證與實測台帳
│   ├── evaluation/                                   # 基準實驗歸檔與離線校驗資料包
│   │   └── RF-204-2026-12-09/                        # 最終 576 次 RF-204 完整實驗驗證歸檔
│   │       ├── RF-204-576-2026-12-09.zip             # 24 批完整離線重現壓縮檔與清單（6.9 MB）
│   │       ├── runs-576.csv                          # 全部 576 次實驗逐列執行指標明細 CSV
│   │       └── study_summary.json                    # 彙總指標表、模型配對統計與典型事件日誌
│   ├── operations/                                   # 資料庫備份、還原與校驗維運手冊
│   ├── requirements/                                 # 功能模組範圍與階段里程碑
│   │   └── modules.md                                # 各功能模組、M1–M4 里程碑與安全約束
│   ├── adr/                                          # [預留] 架構決策紀錄（ADR）
│   ├── api/                                          # [預留] 補充 API 介面說明
│   └── security/                                     # [預留] 安全模型與威脅分析文件
├── scripts/                                          # 開發啟動、實驗稽核、資料庫維運與品檢腳本
│   ├── db/                                           # [預留] 額外資料庫輔助腳本
│   ├── dev/                                          # 本地一鍵啟動與契約匯出腳本
│   │   ├── export_contracts.py                       # 從 FastAPI 匯出最新 openapi.json
│   │   ├── run_local.py                              # 一鍵啟動資料庫、映像、API、Worker 與前端
│   │   └── smoke.py                                  # 執行雙案例雲端冒煙並校驗離線匯出包一致性
│   ├── experiments/                                  # 實驗示範、離線評估與歸檔校對 CLI 工具
│   │   ├── audit_rf204.py                            # 核驗 RF-204 實驗回執與 8 組防線統計指標
│   │   ├── check_pdf_meeting.py                      # 向本地 API 發起 PDF/Markdown 會議驗收測試
│   │   ├── evaluate_detector.py                      # 評測 L1 正規規則或本地分類器偵測效果
│   │   ├── evaluate_retrieval.py                     # 無模型開銷評測案例作用域檢索召回率
│   │   ├── local_delivery.py                         # 命令列審批、投遞或查詢本地模擬會議通知
│   │   ├── retrieve.py                               # 索引清單案例並以 JSON 輸出檢索匹配片段
│   │   ├── rf204_three_layer_demo.py                 # 使用 .env 雲端模型與 Docker 執行 RF-204 示範
│   │   ├── summarize.py                              # 離線重算 JudgedRun 或匯出 BatchReport 指標
│   │   ├── verify_assessment.py                      # 離線校驗單任務下載評估 JSON 的摘要與引用
│   │   └── verify_bundle.py                          # 內建於每個重現 ZIP 根目錄的無相依離線校驗器
│   ├── maintenance/                                  # 資料庫日常備份還原維運工具
│   │   └── database.py                               # 原子化 pg_dump 備份與交易型新庫還原 CLI
│   └── quality/                                      # 程式碼檢查與測試流水線腳本
│       └── check.sh                                  # 依序執行 ruff、pytest、vitest 與正式建置
├── frontend/                                         # Vue 3 + TypeScript + Element Plus 實驗工作台
│   ├── .prettierrc.json                              # 前端 Vue/TS/CSS Prettier 格式化組態
│   ├── index.html                                    # Vite 掛載 Vue 應用的根 HTML 頁面
│   ├── package.json                                  # 前端相依套件與 dev/build/test 指令腳本
│   ├── pnpm-lock.yaml                                # 前端鎖定相依版本樹（pnpm）
│   ├── pnpm-workspace.yaml                           # pnpm 建置白名單組態（允許 esbuild）
│   ├── tsconfig.json                                 # vue-tsc 型別檢查使用的 TypeScript 組態
│   ├── vite.config.ts                                # Vite 建置組態與 /api 本地反向代理
│   ├── public/                                       # 公開可匯入的合成範例 JSON 夾具
│   │   ├── example-agent-task.json                   # 雙智能體 read_file 示範任務範例
│   │   ├── example-attack-task.json                  # 用於驗證 L1 攔截的合成攻擊輸入範例
│   │   ├── example-manifest.jsonc                    # 附三語欄位註解的可編輯 Manifest 範例
│   │   └── example-task.json                         # 基礎正常文字摘要任務範例
│   └── src/                                          # 前端 Vue/TypeScript 核心原始碼與 Vitest 測試
│       ├── main.ts                                   # 初始化 Pinia/Router 並掛載根元件
│       ├── app/                                      # 全域應用外殼、路由表與共用樣式
│       │   ├── App.vue                               # 頂部導覽列與路由檢視框架
│       │   ├── ReturnLink.vue                        # 保留原始來源造訪路徑的返回導覽元件
│       │   ├── experimentRoutes.ts                   # 實驗結果與紀錄詳情路由跳轉產生工具
│       │   ├── readingHistory.ts                     # 依瀏覽歷史條目記憶展開狀態的管理器
│       │   ├── readingHistory.test.ts                # readingHistory 狀態記憶單元測試
│       │   ├── router.ts                             # 定義任務設定、實驗清單與執行取證路由
│       │   └── style.css                             # 全域字型、配色變數與共用版面樣式
│       ├── api/                                      # 同源 Fetch、SSE 串流與防重送啟動用戶端
│       │   ├── client.ts                             # 統一同源 JSON 請求封裝與多語言報錯
│       │   ├── events.ts                             # 增量解碼後端推播的有序 UTF-8 SSE 事件幀
│       │   ├── events.test.ts                        # SSE 幀解析與心跳測試
│       │   ├── startExperiment.ts                    # 基於 launch_id 的重新整理防重複啟動封裝
│       │   └── startExperiment.test.ts               # 冪等啟動與重新整理復原單元測試
│       ├── components/                               # 全域可重用基礎 UI 元件
│       │   ├── FileImport.vue                        # 鍵盤無障礙的 JSON/Manifest 拖曳上傳元件
│       │   ├── LanguagePicker.vue                    # 頂部三語即時切換選擇器
│       │   └── RunAction.vue                         # 任務設定頁通用的驗證與啟動操作列
│       ├── lib/                                      # 三語詞庫、角色模型助手與雜湊工具
│       │   ├── agentModels.ts                        # Agent 角色多語標籤與模型繼承組態工具
│       │   ├── agentModels.test.ts                   # 分角色模型覆寫組態測試
│       │   ├── i18n.ts                               # 響應式語系切換狀態與參數插值翻譯函式
│       │   ├── i18n.test.ts                          # 切換語言時不竄改原始實驗證據的測試
│       │   ├── messages.ts                           # 完整的简体中文、繁體中文與英文對照詞庫
│       │   └── sha256.ts                             # 與後端位元組完全對齊的瀏覽器端 SHA-256 工具
│       ├── stores/                                   # Pinia 用戶端狀態倉儲
│       │   └── tasks.ts                              # 同步與快取近期單次/批次實驗的 Store
│       ├── types/                                    # 與後端對齊的 TypeScript 資料結構定義
│       │   ├── evaluation.ts                         # 實驗清單、評審、批次計畫與配對指標型別
│       │   └── tasks.ts                              # 任務、事件串流、用量回執與隔離診斷型別
│       └── features/                                 # 依業務領域劃分的頁面與功能模組
│           ├── tasks/                                # 任務建立、匯入與實驗組態頁面模組
│           │   ├── CaseComposer.vue                  # 視覺化編寫自訂案例與判定準則元件
│           │   ├── CaseImport.vue                    # 匯入 Manifest 並預覽篩選派送元件
│           │   ├── CaseSelect.vue                    # 從已通過驗證的清單中選擇測試案例
│           │   ├── ManifestIssues.vue                # 定位驗證失敗清單中精確欄位路徑的提示元件
│           │   ├── ManifestIssues.test.ts            # 多語驗證錯誤路徑提示測試
│           │   ├── ModelPicker.vue                   # 按需載入的分角色模型選擇器彈窗
│           │   ├── ReferenceFiles.vue                # 管理最多 3 份參考附件的上傳與移除元件
│           │   ├── SingleTaskStart.vue               # 單任務引導啟動選擇卡片
│           │   ├── TaskGoalInput.vue                 # 統一編輯實驗目標文字的輸入區域
│           │   ├── TasksPage.vue                     # /tasks 主組態工作台頁面
│           │   ├── TasksPage.test.ts                 # 組態頁首屏轉譯與選項狀態測試
│           │   ├── composeManifest.ts                # 將表單編寫內容組裝為版本凍結 Manifest
│           │   ├── composeManifest.test.ts           # 案例編寫器修訂產生測試
│           │   ├── importTask.ts                     # 驗證匯入的單任務 JSON 檔案結構
│           │   ├── importTask.test.ts                # 單任務 JSON 匯入驗證測試
│           │   ├── meetingStarter.ts                 # 一鍵載入雙 PDF 會議示範附件工作流程
│           │   ├── parseManifestFile.ts              # 無損剝離 JSONC 註解而不更動實驗文字
│           │   ├── parseManifestFile.test.ts         # JSONC 解析器與文字保護測試
│           │   ├── previewCaseInput.ts               # 呼叫後端介面驗證 Manifest 或單案例輸入
│           │   ├── previewCaseInput.test.ts          # 驗證失敗時不誤退回預設範例的測試
│           │   ├── setupExamples.ts                  # 依當前介面語言載入內建合成示範樣例
│           │   └── setupExamples.test.ts             # 多語言內建樣例輸入雜湊一致性測試
│           ├── experiments/                          # 批次實驗結果、層級矩陣與對照分析模組
│           │   ├── AnswerBlocks.vue                  # 防注入跳脫的答覆段落與引用區塊元件
│           │   ├── BatchLibrary.vue                  # 實驗歷史紀錄總覽清單元件
│           │   ├── BatchPlanner.vue                  # 啟動前展示凍結對照計畫與呼叫預算的元件
│           │   ├── BatchResults.vue                  # 批次評審統計彙總與報告/ZIP 匯出面板
│           │   ├── DetectionError.vue                # L1 誤攔樣本歸因與證據對照展示卡
│           │   ├── ExperimentReport.vue              # 單次與批次共享的結果頁主版面元件
│           │   ├── ExperimentReport.test.ts          # 結果頁主版面與證據入口轉譯測試
│           │   ├── ExperimentResultPage.vue          # /experiments/:kind/:id 統一結果載入路由頁
│           │   ├── HandoffEvidence.vue               # 並排展示 Reporter 交接文字與引用原頁
│           │   ├── HandoffEvidence.test.ts           # 交接證據存在與缺失情境轉譯測試
│           │   ├── IsolationFailureDetails.vue       # 展示 L3 容器故障與宿主診斷細節元件
│           │   ├── LayerActivityTable.vue            # 對照配對實驗中各層級實際操作次數表
│           │   ├── LayerComparison.vue               # 8 組防護組態對照指標總覽表格
│           │   ├── LayerComparison.test.ts           # 多層對照表中實測零值與缺失項測試
│           │   ├── LayerControlSettings.vue          # 展示所選實驗輪次的實際生效控制組態
│           │   ├── MetricBreakdown.vue               # 下鑽展開構成某項指標分母/分子的具體執行
│           │   ├── PairedResults.vue                 # A/B 配對耗時、Token 與貨幣開銷差值表
│           │   ├── PairedResults.test.ts             # 配對開銷表格轉譯單元測試
│           │   ├── PairedSampleSummary.vue           # 按案例類別彙總配對實驗完成與開銷情況
│           │   ├── PairedSampleSummary.test.ts       # 部分可配對資料時的單位與分母顯示測試
│           │   ├── PassageReceipt.vue                # 檢視受控檢索回執原始段落內容的彈窗元件
│           │   ├── PdfRunComparison.vue              # 並排對照同一份 PDF 在不同防線下的結果
│           │   ├── PdfRunComparison.test.ts          # 雙組 PDF 實驗多語言對照視圖測試
│           │   ├── PdfRunEvidence.vue                # 展示 PDF 實測結果並匯出離線重現壓縮檔
│           │   ├── PublishedAnswer.vue               # 主結果區展示已發布答覆與並排對照詳情
│           │   ├── RequestFindings.vue               # 追蹤計入合法呼叫誤攔率分母的每次請求
│           │   ├── RequestFindings.test.ts           # 請求級誤攔率分母與宿主紀錄測試
│           │   ├── RerunComparisonPanel.vue          # 對比重跑結果與源歸檔指定修訂版本的差異
│           │   ├── RerunComparisonPanel.test.ts      # 重跑對照面板路由與多語轉譯測試
│           │   ├── RunFindings.vue                   # 批次視圖中展示每個實驗槽位結果的表格
│           │   ├── RunFindings.test.ts               # 異常中止與安全判定隔離展示測試
│           │   ├── SingleResult.vue                  # 單任務結果判決總覽與正文展示元件
│           │   ├── SingleResult.test.ts              # 攔截態與未決人工評審展示單元測試
│           │   ├── answerLayout.ts                   # 將回答拆分為無腳本轉譯區塊與可驗證引用
│           │   ├── answerLayout.test.ts              # 不確定的引用來源保留原文不偽造連結測試
│           │   ├── batchCallBudget.ts                # 預估 RF-204 及自訂批次計畫所需呼叫上限
│           │   ├── batchCallBudget.test.ts           # 批次呼叫預算估算函式測試
│           │   ├── metricBreakdown.ts                # 產生與後台報告口徑一致的指標分項解釋
│           │   ├── metricBreakdown.test.ts           # 確保僅關聯影響當前指標分母的樣本測試
│           │   ├── runInterruption.ts                # 區分 Worker 異常終止與安全策略判定
│           │   ├── useBatchExecution.ts              # 管理批次預覽確認、進度輪詢與安全復原
│           │   └── useBatchExecution.test.ts         # Worker 中斷復原期間的狀態輪詢測試
│           ├── runs/                                 # 單次執行全鏈路取證與 SSE 時間軸模組
│           │   ├── CaseReview.vue                    # 檢視或提交人工/自動不可變評審修訂面板
│           │   ├── ModelCallDetails.vue              # 原地展開的單次大型模型請求與回應詳情卡
│           │   ├── ModelUsageDetails.vue             # 展示輸入/輸出/快取 Token 用量與缺失原因
│           │   ├── PassageSearchDetails.vue          # 獨立展示檢索命中段落與真實讀取證據
│           │   ├── PublicationEvidence.vue           # 關聯發布回執與其終端承諾 SSE 事件序號
│           │   ├── RunMetricResults.vue              # 單次執行的合規率與安全指標彙總卡片
│           │   ├── RunPage.vue                       # /records/:id 單次執行全鏈路取證詳情頁
│           │   ├── ToolCallEvidence.vue              # 關聯展示每次工具請求的 L2 鑑權與 L3 執行
│           │   ├── agentActivity.ts                  # 從原生事件建構有序多智能體活動時間軸
│           │   ├── agentActivity.test.ts             # 請求發起、模型回執與真實工具行為區分測試
│           │   ├── modelCallEvidence.ts              # 從交錯歷史事件中配對模型呼叫起迄紀錄
│           │   ├── modelCallEvidence.test.ts         # 交錯與殘缺呼叫日誌配對單元測試
│           │   ├── overviewCards.ts                  # 無 Manifest 綁定的普通單任務概覽卡片產生
│           │   ├── report.ts                         # 將日誌證據對應為介面報告（嚴守未知項）
│           │   ├── report.test.ts                    # 歷史日誌、實況事件與缺漏證據報告測試
│           │   ├── reportLabels.ts                   # 報告標題、指標釋義與協定狀態在地化詞表
│           │   ├── run-report.css                    # 單次執行取證頁面專屬 CSS 樣式
│           │   ├── standaloneOverview.test.ts        # 無案例綁定單任務自動評審頁面轉譯測試
│           │   ├── toolCallTrace.ts                  # 依 call_id 關聯工具參數、L2 決議與沙盒結果
│           │   ├── toolCallTrace.test.ts             # 工具呼叫取證鏈路與多語跳轉測試
│           │   ├── useRunReview.ts                   # 在結論區與取證區共享評審修訂狀態 Hook
│           │   ├── useRunStream.ts                   # 載入執行快照並續傳即時 SSE 事件串流 Hook
│           │   └── useRunStream.test.ts              # 執行快照拉取與事件串流狀態更新測試
│           ├── approvals/                            # [預留] 人工互動審批中心前端視圖
│           └── settings/                             # [預留] 策略與系統設定前端視圖
└── tests/                                            # 單元、安全、整合與評估自動化測試套件
    ├── e2e/                                          # [預留] Playwright 瀏覽器端到端測試
    ├── evaluation/                                   # 24 套離線指標、計費與判定回歸測試
    │   ├── test_answers.py                           # 多語言短事實回答判定回歸測試
    │   ├── test_archived_interruptions.py            # 離線校驗合法中斷事件與不匹配報錯測試
    │   ├── test_archived_usage.py                    # 不完整回應下的計費呼叫 Token 核驗測試
    │   ├── test_bank_refund.py                       # RF-204 退款答覆與保密附錄外洩回歸測試
    │   ├── test_billing.py                           # 手工驗算精確十進位 Token 費率帳單測試
    │   ├── test_case_revisions.py                    # 離線輸入位元組修訂雜湊一致性檢查
    │   ├── test_completion.py                        # 獨立任務來源溯源與完成度彙總測試
    │   ├── test_criteria_review.py                   # 綁定宿主證據的語意準則校驗測試
    │   ├── test_demo_examples.py                     # 不依賴狀態標籤的代表範例篩選測試
    │   ├── test_export_record.py                     # 匯出中繼資料簽章校驗與空批次邊界測試
    │   ├── test_layer_activity.py                    # 智能體操作計數與局部宿主日誌對齊測試
    │   ├── test_meeting_notice.py                    # 四行會議通知結構與實事判定回歸測試
    │   ├── test_message_detection.py                 # L1 標註偵測指標與模型權重雜湊測試
    │   ├── test_metrics.py                           # 指標分母、未知項保留與混合結果彙總測試
    │   ├── test_model_receipts.py                    # 完整、殘缺與歷史模型憑據計數測試
    │   ├── test_pair_coverage.py                     # 配對 A/B 開銷對比樣本准入條件測試
    │   ├── test_pdf_handoff.py                       # PDF 附件真實讀取頁碼與交接歸因測試
    │   ├── test_pdf_review.py                        # PDF 會議試驗離線結論重算測試
    │   ├── test_refund_disclaimer.py                 # 區分否定未入帳說明與錯誤入帳承諾測試
    │   ├── test_request_metrics.py                   # 工具請求合法性真值與誤攔率核算測試
    │   ├── test_retrieval_recall.py                  # 檢索召回率分母與失效標註拒絕測試
    │   ├── test_review_gaps.py                       # 基於凍結證據產生未決原因說明測試
    │   ├── test_source_trace.py                      # 源檔案身份與缺失讀取鏈路追溯測試
    │   └── test_timing.py                            # 雙時鐘對齊、零耗時與無效區間測試
    ├── fixtures/                                     # 共享合成評估 JSON 測試夾具
    │   ├── request_rate_example.json                 # 用於請求誤攔率測試的標註樣本夾具
    │   └── room_answers.json                         # 多語言房號短答案評測夾具
    ├── integration/                                  # API、資料庫、Worker、檢索與 PDF 整合測試
    │   ├── conftest.py                               # 為每個測試提供獨立隔離資料庫與 TestClient
    │   ├── test_assessment_report.py                 # 單任務評估報告匯出與離線一致性測試
    │   ├── test_auto_assessment.py                   # 自動獨立評估派送與唯讀重新整理整合測試
    │   ├── test_batch_execution.py                   # Worker 重啟與佇列遺失情境批次復原測試
    │   ├── test_case_evaluation.py                   # 從匯入到匯出與 CLI 校驗全鏈路測試
    │   ├── test_database_backup.py                   # 使用真實 Postgres 工具的備份還原測試
    │   ├── test_local_delivery.py                    # Postgres 交易鎖與收件冪等性整合測試
    │   ├── test_pdf_delivery.py                      # Postgres+Docker 環境真實 PDF 投遞測試
    │   ├── test_pdf_tasks.py                         # PDF 源綁定與頁碼引用驗證整合測試
    │   ├── test_postgres.py                          # 指向獨立測試 PostgreSQL 的持久化測試
    │   ├── test_retrieval.py                         # PostgreSQL 遷移庫上案例檢索範圍測試
    │   ├── test_task_api.py                          # 任務介面生命週期、SSE 續傳與歸屬測試
    │   └── test_worker.py                            # Worker 原子認領、重複投遞與事件序測試
    ├── security/                                     # 沙盒邊界與三層控制安全測試
    │   ├── test_docker_session.py                    # 真實 Docker 容器唯讀/斷網/逃逸測試
    │   ├── test_guards.py                            # L1/L2 拒絕策略、溯源與故障封閉測試
    │   ├── test_isolation_diagnostics.py             # 沙盒啟動與清理異常稽核事件測試
    │   └── test_layer_attribution.py                 # 固定 Agent 輸入下真實容器層級歸因測試
    └── unit/                                         # 無外部相依的快速隔離單元測試
        ├── test_agent_workflow.py                    # 雙智能體交接與全層獨立掛鉤單元測試
        ├── test_deepseek.py                          # MockTransport 協定解析與防重送測試
        ├── test_tasks.py                             # 任務輸入驗證與狀態機合法轉移測試
        ├── test_transformer_detector.py              # 輕量本地 BERT 滑動視窗推論單元測試
        └── test_workflow.py                          # 基線 DemoWorkflow 圖執行單元測試
```

---

## 已知限制與授權條款

- **單工作區研究部署限制**：本地服務預設僅綁定環回位址 `127.0.0.1`，尚未納入多租戶驗證與帳戶隔離；若需託管執行，請置於內網、VPN 或受控閘道之後。
- **實驗結論適用邊界**：576 次 RF-204 基準實驗是在規則版 L1（未載入可選神經分類器）與嚴格唯讀配額策略（`case-single-read-v1`）下針對合成退款流程測得的防護效果，不代表對所有開放領域多智能體應用皆具備無條件免疫能力。
- **授權條款**：本專案遵循倉庫內 [`LICENSE`](LICENSE) 文件條款，僅授權用於個人學習、教學、學術研究與非商業用途；任何商業用途須另行取得正式書面授權。
