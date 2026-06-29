# AI Eval Platform (EvalEngine)

Black-box + white-box LLM evaluation platform. Upload an eval set, point it at any HTTP target, run an LLM judge, and get structured reports with per-case breakdowns, run comparison, and optional root-cause analysis from source code.

UI supports **English and 中文** (sidebar language switch). Judge dimension labels, judge/analysis prompts, and Analyzer output follow the selected language.

## Features

- **Black-box evaluation** — runs eval sets against any HTTP target; configurable request templates and response extractors
- **Target presets** — built-in templates (generic chat, `/chat/complete`, sales query) plus JSON import/export on the Endpoints page
- **LLM judge** — provider-agnostic (OpenAI, Anthropic, DeepSeek, any LiteLLM-compatible model); per-dimension rubric scoring with rationale; optional custom `LLM_API_BASE`
- **Rich case detail** — each case shows: question, expected (golden) answer, target model answer, judge rationale, and per-dimension scores
- **Run comparison** — select any two runs and compare pass rates and per-case scores side by side
- **White-box analysis** — clone a git repo (including private GitLab), run an LLM analysis agent over failing cases for root-cause diagnosis; output locale follows the UI language switch
- **Multi-turn execution** — eval sets with `turns[]` arrays run as multi-turn conversations
- **Reports** — download HTML, Markdown, or JSON from each run page; exports include failing-case judge notes and Analyzer root-cause/fixes (UTF-8 safe for Chinese)
- **Settings** — configurable RQ job timeouts, target HTTP timeout (default 120s), judge and analysis model defaults
- **Run lifecycle** — cancel in-flight runs; stale queue jobs are reconciled after worker restarts

## Workflow

```mermaid
flowchart LR
    A[Upload Eval Set<br/>xlsx / csv / manual] --> B[Configure HTTP Target<br/>preset / JSON / template]
    B --> C[Start Run<br/>pick judge model]
    C --> D[RQ Worker<br/>orchestrator + queue]
    D --> E[Target Adapter<br/>single / multi-turn calls]
    E --> F[LLM Judge<br/>per-dimension rubric]
    F --> G{All cases<br/>scored?}
    G -- no --> E
    G -- yes --> H[Aggregate Report<br/>download HTML / MD / JSON]
    H --> I[Run Comparison<br/>side-by-side diff]
    H --> J[White-box Analysis<br/>clone repo + root-cause]
    H --> K[Monitoring Dashboard<br/>pass rate, latency, trends]
```

## Quick Start (local, no Docker)

```bash
cd backend
cp .env.example .env          # edit DATABASE_URL / REDIS_URL as needed
uv pip install -e ".[dev]"
uvicorn app.main:app --port 8080
```

In a second terminal (requires Redis on `localhost:6379`):

```bash
cd backend
OPENAI_API_KEY=<key> python worker.py
```

Frontend dev server:

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

## Docker Compose (Redis + API + Worker + Frontend)

```bash
cp backend/.env.example backend/.env
# Set OPENAI_API_KEY and any target auth tokens referenced by your HTTP target configs
# Optional: LLM_API_BASE for OpenAI-compatible proxies

# Optional: root .env for host port mapping (443 is often taken by other local services)
cat > .env <<'EOF'
HTTP_PORT=80
HTTPS_PORT=8443
SITE_ADDRESS=:80
EOF

docker compose up -d
```

Open **http://localhost** (Caddy serves the SPA and reverse-proxies `/api`).
SQLite is stored in the `evaldata` named volume shared by API and worker.

For production on a VPS, use ports 80/443 instead — see [DEPLOY.md](DEPLOY.md).

### Example: local chat API target (Docker → host service)

If your target runs on the host (e.g. `:8011`), create an endpoint in the UI or import:

```bash
curl -s -b cookies.txt -c cookies.txt -X POST localhost/api/targets \
  -H 'content-type: application/json' \
  -d @backend/scripts/anchenchat_local_target.json
```

Use `host.docker.internal` in `base_url` so containers can reach a process on your machine.

## Production Deployment (VPS + HTTPS)

See [DEPLOY.md](DEPLOY.md). Four services: Caddy edge (auto-HTTPS), API, Worker, Redis. Bring your own domain and `backend/.env`.

```bash
export SITE_ADDRESS=evalengine.example.com
export TLS_EMAIL=you@example.com
docker compose build && docker compose up -d
```

## Smoke Test

With Docker Compose running at **http://localhost** and a real `OPENAI_API_KEY`:

```bash
curl -s localhost/api/health

# When auth is enabled, log in through the web UI first. For scripted smoke
# tests, use a session cookie from POST /api/auth/login.

# Upload eval set
curl -s -b cookies.txt -c cookies.txt -F name=smoke -F file=@backend/scripts/sample_eval.csv localhost/api/eval-sets

# Create target (example chat API)
curl -s -b cookies.txt -c cookies.txt -X POST localhost/api/targets \
  -H 'content-type: application/json' \
  -d @backend/scripts/sample_target.json

# Create run
curl -s -b cookies.txt -c cookies.txt -X POST localhost/api/runs \
  -H 'content-type: application/json' \
  -d '{"eval_set_id":1,"target_config_id":1,"judge":{"provider_model":"openai/gpt-4o-mini","api_key_env":"OPENAI_API_KEY"}}'

# Poll until status=done, then fetch report (MD includes failing-case + Analyzer sections when analysis has run)
curl -s -b cookies.txt 'localhost/api/runs/1/report?format=md'
curl -s -b cookies.txt 'localhost/api/runs/1/report?format=json'
```

For local dev without Docker (API on `:8080`, frontend on `:5173`), use `localhost:8080` in the commands above.

## Running Tests

```bash
# Backend (Python)
cd backend
uv run pytest --cov=app --cov-report=term-missing

# Frontend (TypeScript)
cd frontend
npm test
```

## Project Structure

```
backend/
  app/
    api/          REST endpoints (eval-sets, targets, repos, runs, settings, monitoring)
    db/           SQLAlchemy models + session factory + migrations
    ingest/       xlsx/csv eval set parser
    adapter/      HTTP target adapter (request template + JSONPath response extractor)
    runner/       Run orchestration (service, queue, orchestrator, cancel/reconcile)
    judge/        LLM judge (LiteLLM, per-dimension rubric, structured output)
    whitebox/     Repo clone + analysis agent (locale-aware prompts)
    report/       Report aggregation + export (HTML/MD/JSON)
  scripts/        Sample eval/target JSON for smoke tests and local targets
  worker.py       RQ worker entrypoint
  Dockerfile
frontend/
  src/
    pages/        RunsPage, RunPage, UploadPage, TargetsPage, ReposPage,
                  NewRunPage, ComparePage, SettingsPage, MonitoringPage
    components/   Sidebar, shared UI
    api.ts        Typed API client
    judgeDimensions.ts   Dimension i18n + judge/analysis language merge helpers
    targetPresets.ts     Endpoint presets + JSON import helpers
docker-compose.yml
DEPLOY.md
```

## Eval Set Format

xlsx or csv with these columns (only `question` is required):

| Column | Required | Description |
|---|---|---|
| `question` | yes | The user message sent to the target |
| `golden_answer` | no | Expected answer for judge comparison |
| `dimensions` | no | Override default judge dimensions (comma-separated) |
| `region` | no | Optional metadata passed into the target request template |
| `domain` / `tags` | no | Stored as metadata |

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `OPENAI_API_KEY` | yes (judge) | Key for OpenAI-compatible judge/analysis models |
| `ANTHROPIC_API_KEY` | if using Anthropic judge | |
| `GIT_ACCESS_TOKEN` | if cloning private repos | GitLab/GitHub PAT for white-box repo clone |
| `TARGET_BEARER_TOKEN` | if target uses bearer auth | Example env var name for a target token; configure per target in the UI |
| `ADMIN_USERNAME` | public deployments | Bootstrap first admin when no users exist |
| `ADMIN_PASSWORD` | public deployments | Bootstrap admin password (only used on first startup) |
| `APP_SESSION_SECRET` | public deployments | Secret for signing session cookies |
| `APP_SESSION_COOKIE_SECURE` | public HTTPS deploys | Set `true` when served over HTTPS |
| `DATABASE_URL` | no | Defaults to SQLite `ai_eval.db` |
| `REDIS_URL` | no | Defaults to `redis://localhost:6379` |
| `JUDGE_LLM_MODEL` | no | Defaults to `gpt-4o-mini` |
| `ANALYZE_LLM_MODEL` | no | Defaults to `gpt-4o` |
| `JUDGE_API_KEY_ENV` | no | Env var name for the judge/analysis API key (default `OPENAI_API_KEY`) |
| `LLM_API_BASE` | no | OpenAI-compatible API base URL for judge, analyzer, and model listing |
| `TARGET_REQUEST_TIMEOUT` | no | Per-case HTTP timeout when calling the target (default `120` seconds; also editable in Settings UI) |
| `RUN_JOB_TIMEOUT` | no | RQ timeout for evaluation jobs (default `3600` seconds) |
| `ANALYZE_JOB_TIMEOUT` | no | RQ timeout for analysis jobs (default `3600` seconds) |
| `ANALYZE_CONCURRENCY` | no | Parallel failing-case diagnoses (default `4`) |
| `HTTP_PORT` | no | Docker host port for Caddy HTTP (default `80`) |
| `HTTPS_PORT` | no | Docker host port for Caddy HTTPS (default `443`; use `8443` locally if 443 is taken) |
| `SITE_ADDRESS` | no | Caddy site address (`:80` for local HTTP, or your domain for prod HTTPS) |

## Known Limitations

- SQLite + shared volume is fine for single-node. Under concurrent load, `database is locked` can occur; affected runs are marked `failed` and can be re-run. Move to Postgres for multi-node.
- `POST /runs` commits the `pending` row before enqueuing. If Redis is unavailable, the pending row is orphaned until manually re-queued.
- White-box `faithfulness` scoring is approximate in black-box mode (no access to the target's retrieval context). Full groundedness requires exposing retrieval evidence from the target.
- Analyzer and judge text for a completed run is stored at generation time; switching UI language does not rewrite historical rationales or diagnoses — re-run judge/analysis to regenerate in another language.
- Single-node deployment only; horizontal scaling requires Postgres + managed Redis.
