# Deploying EvalEngine to a VPS

Single-node Docker Compose deployment. Four services: **web** (Caddy edge —
serves the SPA + reverse-proxies `/api`, auto-HTTPS), **api** (FastAPI),
**worker** (RQ), **redis**. State lives in a SQLite file on the `evaldata`
volume, shared by api + worker.

## Prerequisites on the server
- Docker + Docker Compose plugin.
- Ports **80** and **443** open to the internet (Caddy needs both for
  Let's Encrypt HTTP-01 / TLS-ALPN).
- A DNS **A record** pointing your domain at the server's public IP.

## 1. Get the code + secrets onto the server
```bash
git clone <this repo> ai-eval && cd ai-eval
# Create backend/.env (NOT committed). Required keys:
#   OPENAI_API_KEY=...           # judge (gpt-5.4-mini) + analysis (gpt-5.5)
#   JUDGE_LLM_MODEL=gpt-5.4-mini
#   ANALYZE_LLM_MODEL=gpt-5.5
#   ADMIN_USERNAME=admin
#   ADMIN_PASSWORD=...           # bootstrap first admin when users table is empty
#   APP_SESSION_SECRET=...       # generate with: openssl rand -base64 32
#   GIT_ACCESS_TOKEN=...         # only if cloning private repos for white-box
# DATABASE_URL is set by docker-compose. REDIS_URL is optional; omit it to use
# the bundled Redis service, or set it to an external Redis URL.
```

## 2. Configure the domain (HTTPS)

Set these in the shell (or a root `.env` that compose reads) before `up`:

**Production (VPS):**
```bash
export SITE_ADDRESS=evalengine.example.com   # your domain → Caddy auto-TLS
export TLS_EMAIL=you@example.com             # Let's Encrypt contact
export HTTP_PORT=80
export HTTPS_PORT=443
```

**Local Docker (when 443 is used by another service):**
```bash
export SITE_ADDRESS=:80
export HTTP_PORT=80
export HTTPS_PORT=8443
```

Or create a root `.env` file:
```bash
cat > .env <<'EOF'
SITE_ADDRESS=:80
HTTP_PORT=80
HTTPS_PORT=8443
EOF
```

Access at **http://localhost** (HTTPS on 8443 if needed: `https://localhost:8443`).

## 3. Build + launch
```bash
docker compose build
docker compose up -d
docker compose ps          # all four Up
```

## 4. Smoke-check
```bash
curl -s https://$SITE_ADDRESS/api/health     # {"status":"ok"}
# open https://$SITE_ADDRESS in a browser → EvalEngine loads
```

## Operations
- Logs: `docker compose logs -f api worker web`
- Update: `git pull && docker compose build && docker compose up -d`
- Backup the DB: copy the `evaldata` volume (contains `ai_eval.db`).
- The platform **only calls AI endpoints you configure** and **clones repos
  you add** — it never starts target services itself.

## Notes / limits (single-node)
- SQLite + shared volume is fine for one node; not for horizontal scaling.
- For multi-node later: move to Postgres + managed Redis (Phase 3).
- Secrets stay in `backend/.env` (gitignored); only env-var *names* are
  referenced in target/judge config, never raw secrets.

---

## Jenkins Deployment (optional)

For CI/CD deploys behind a host nginx, copy `deploy/Jenkinsfile-test.example.groovy` to an environment-specific entry file and customize the variables at the top (`DEPLOY_SSH_CONFIG`, `DEPLOY_PATH`, volume mount paths, etc.). The shared pipeline in `deploy/Jenkinsfile-test.groovy` SSHes to the server, uploads `backend/.env` from a Jenkins Secret-file credential, pulls the latest code, and runs `deploy/deploy.sh`.

### Overview

```mermaid
flowchart LR
    push[git push main] --> jenkins[Jenkins job<br/>Jenkinsfile-test.example.groovy]
    jenkins -->|checkout scm| load[load Jenkinsfile-test.groovy]
    load -->|sshPublisher| server[Your server<br/>/home/deploy/ai-eval-platform]
    server --> pull[git fetch && git pull]
    pull --> envFile[install backend/.env<br/>from Jenkins Secret file]
    envFile --> deploy[bash deploy/deploy.sh<br/>docker compose build/up + healthcheck]
    deploy --> nginx[host nginx<br/>:443 → 127.0.0.1:8086]
    nginx --> domain[https://evalengine-test.example.com]
```

### 1. Server one-time setup

```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-plugin git curl

git clone <your-repo-url> /home/deploy/ai-eval-platform
cd /home/deploy/ai-eval-platform
mkdir -p /home/deploy

# DNS: add an A record pointing your staging domain at the server IP
#   evalengine-test.example.com  A  <server-ip>  TTL 300
```

The app binds only to loopback `127.0.0.1:8086`; host nginx terminates TLS and reverse-proxies to it. See `deploy/nginx/ai-eval-platform.example.conf` as a starting point.

### 2. Host nginx + TLS (one-time)

If your domain is proxied through Cloudflare, generate a Cloudflare Origin CA cert and install it on the server. Alternatively, use Let's Encrypt with certbot. Symlink your site config into `/etc/nginx/sites-enabled/` and reload nginx:

```bash
sudo ln -s /home/deploy/ai-eval-platform/deploy/nginx/ai-eval-platform.example.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
curl -I https://evalengine-test.example.com/api/health
```

### 3. Jenkins one-time setup

- **Pipeline job**: SCM = your Git repo, Script Path = your customized entry Jenkinsfile
- **String parameter**: `ROLLBACK_BUILD_NUMBER` (default empty) — set when rolling back
- **Credentials**:
  - SSH config matching `DEPLOY_SSH_CONFIG` in your entry Jenkinsfile
  - Secret file credential (`BACKEND_ENV_CRED`) containing `backend/.env`. Must include at minimum:
    ```
    OPENAI_API_KEY=...
    JUDGE_LLM_MODEL=gpt-5.4-mini
    ANALYZE_LLM_MODEL=gpt-5.5
    ADMIN_USERNAME=admin
    ADMIN_PASSWORD=...
    APP_SESSION_SECRET=...
    APP_SESSION_COOKIE_SECURE=true
    GIT_ACCESS_TOKEN=...          # for white-box clone of private repos
    TARGET_BEARER_TOKEN=...       # only if your target uses bearer auth via env
    ```

### 4. Trigger a deploy

Push to your deploy branch (webhook) or run the Jenkins job manually. On the server, `deploy.sh` runs `docker compose build/up -d` and waits for `http://127.0.0.1:8086/api/health` to return 200 within 30s.

### 5. Rollback

Trigger "Build with Parameters" and set `ROLLBACK_BUILD_NUMBER` to a previous build number. The pipeline runs `git reset --hard <commit>` on the server then re-runs `deploy.sh`.

### 6. Volume mounts (white-box analysis)

| Var | Mounted as | UI configures |
|-----|-----------|---------------|
| `LOCAL_PROJECTS_HOST_PATH` | same path inside container | "Local Project" in Source Code = `/home/deploy/<app>` |
| `TARGET_LOGS_HOST_PATH` | remapped to `/data/target-logs:ro` | Per-Repo `log_source.path` = `/data/target-logs/<app>/logs` |

Adding white-box support for a new target requires no env or Jenkins change — just add a new Repo in the UI with the above conventions.

### 7. Troubleshooting

- **Health check fails**: check `docker compose logs api worker web` on the server
- **`backend.env` upload failed**: verify the Jenkins Secret-file credential ID matches `BACKEND_ENV_CRED`
- **nginx 502**: confirm ai-eval listens on `127.0.0.1:8086` and nginx `proxy_pass` matches
