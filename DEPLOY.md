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
#   ECOSA_GIT_ACCESS_TOKEN=...   # only if cloning private repos for white-box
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

**Local Docker (when 443 is used by another service, e.g. ecosa_au):**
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

## Jenkins Deployment (AU staging)

### Overview
For AU staging, the per-environment entry file `deploy/Jenkinsfile-test-AU.groovy` sets environment-specific variables and then loads the shared pipeline logic from `deploy/Jenkinsfile-test.groovy`. The pipeline SSHes to the EC2 server, uploads `backend/.env` from a Jenkins Secret-file credential, pulls the latest code, and runs `deploy/deploy.sh`. Host nginx already terminates TLS, while ai-eval binds only to loopback `127.0.0.1:8086`.

```mermaid
flowchart LR
    push[git push main] --> jenkins[Jenkins job<br/>Jenkinsfile-test-AU.groovy]
    jenkins -->|checkout scm| load[load Jenkinsfile-test.groovy]
    load -->|sshPublisher| server[EC2 3.24.134.131<br/>/home/auecosacom/ecosa-ai-eval-platform]
    server --> pull[git fetch && git pull]
    pull --> envFile[install backend/.env<br/>from Jenkins Secret file]
    envFile --> deploy[bash deploy/deploy.sh<br/>docker compose build/up + healthcheck]
    deploy --> nginx[host nginx<br/>:443 → 127.0.0.1:8086]
    nginx --> domain[https://ai-eval-platform-test.ecosa.com]
```

### 1. Server one-time setup

```bash
# As auecosacom on EC2 3.24.134.131
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-plugin git curl

# Clone repo to the canonical path used by the Jenkinsfile.
git clone https://gitlab.ecosa.com/leo/ecosa-ai-eval-platform.git /home/auecosacom/ecosa-ai-eval-platform
cd /home/auecosacom/ecosa-ai-eval-platform

# Mount-source dirs auto-created by deploy.sh, but pre-creating is harmless:
mkdir -p /home/auecosacom

# DNS: ask the ecosa.com zone admin to add an A record
#   ai-eval-platform-test.ecosa.com  A  3.24.134.131  TTL 300
# Verify with: dig +short ai-eval-platform-test.ecosa.com
```

Note: ports 80/443 are already handled by the host nginx (used by other ecosa apps). Nothing to add to the EC2 Security Group for ai-eval — it only binds to `127.0.0.1:8086`.

### 2. Host nginx + TLS (one-time) — Cloudflare Origin CA path

The `ecosa.com` zone runs on Cloudflare with `ai-eval-platform-test.ecosa.com` set to **Proxied** (orange-cloud). The committed `ai-eval-platform-test.conf` therefore expects a **Cloudflare Origin CA** cert at `/etc/ssl/cloudflare/`, not Let's Encrypt — Cloudflare terminates TLS at its edge for the end user, and uses its Origin CA to verify the origin when reaching back to EC2 over `:443`.

#### Step 1 — generate the Origin CA cert in Cloudflare

1. Cloudflare dashboard → select the `ecosa.com` zone
2. Left sidebar → **SSL/TLS** → **Origin Server**
3. **Create Certificate**
   - Private key type: `RSA (2048)` (default)
   - Hostnames: `ai-eval-platform-test.ecosa.com` (or `*.ecosa.com, ecosa.com` if you want one cert for many subdomains)
   - Validity: 15 years (default)
4. Click **Create** — a modal shows the cert + private key. **Copy the private key immediately, it's only shown once.**

Keep the two blocks handy for Step 3:
- `Origin Certificate` (begins `-----BEGIN CERTIFICATE-----`)
- `Private key` (begins `-----BEGIN RSA PRIVATE KEY-----`)

#### Step 2 — set the zone-wide SSL mode to Full (strict)

Cloudflare dashboard → **SSL/TLS** → **Overview** → set encryption mode to **Full (strict)**.

⚠️ **Zone-wide impact warning.** This affects every Proxied hostname under `ecosa.com`. If other proxied subdomains (e.g. `ai-agent-test01`) currently run on `Flexible` (HTTP origin) or `Full` (self-signed origin), switching to `Full (strict)` will break them until their origins also have a valid cert. Before flipping the mode, either:
- confirm all other proxied origins already have valid certs (LE / public CA / Cloudflare Origin CA), **or**
- skip this global flip and instead create a **Configuration Rule** scoped to `Host eq "ai-eval-platform-test.ecosa.com"` with the override `SSL → Full (strict)`. This leaves the rest of the zone alone.

#### Step 3 — install the cert on EC2

```bash
# As any sudoer on EC2
sudo mkdir -p /etc/ssl/cloudflare
sudo install -m 600 -o root -g root /dev/null /etc/ssl/cloudflare/ai-eval-platform-test.pem
sudo install -m 600 -o root -g root /dev/null /etc/ssl/cloudflare/ai-eval-platform-test.key

# Paste the cert block from Cloudflare Step 1 into:
sudo nano /etc/ssl/cloudflare/ai-eval-platform-test.pem
# Paste the private key block into:
sudo nano /etc/ssl/cloudflare/ai-eval-platform-test.key

# Verify
sudo ls -l /etc/ssl/cloudflare/
# expect: -rw------- root root  ai-eval-platform-test.pem  ai-eval-platform-test.key
```

#### Step 4 — symlink the site conf and reload

```bash
sudo ln -s /home/auecosacom/ecosa-ai-eval-platform/deploy/nginx/ai-eval-platform-test.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

`nginx -t` should print `syntax is ok` and `test is successful`. If it complains about the cert files, you missed Step 3.

#### Step 5 — verify end-to-end

```bash
# From your laptop (anywhere on the public internet)
curl -I https://ai-eval-platform-test.ecosa.com/api/health
# expect: HTTP/2 200 ... server: cloudflare ...

# Open in a browser — should show the EvalEngine SPA over HTTPS without warnings.
# Inspect the cert: should be "Cloudflare Inc ECC CA-X" (Cloudflare Universal SSL),
# NOT the Origin CA cert (that one only lives between Cloudflare and the EC2).
```

#### Renewal

Cloudflare Origin CA certs are valid 15 years (default) — no auto-renew daemon needed. Set a calendar reminder for ~14 years out, or rotate sooner if your security policy requires.

#### Want to swap back to direct Let's Encrypt later?

Flip the DNS record to **DNS only** (grey cloud), then on EC2 run `sudo certbot certonly --standalone --pre-hook "systemctl stop nginx" --post-hook "systemctl start nginx" -d ai-eval-platform-test.ecosa.com`, then point the two `ssl_certificate*` lines in `deploy/nginx/ai-eval-platform-test.conf` back at `/etc/letsencrypt/live/<domain>/{fullchain,privkey}.pem` and reload nginx.

### 3. Jenkins one-time setup

- **Pipeline job**:
  - Name: `ai-eval-platform-test-au`
  - Type: Pipeline
  - SCM: Git, URL `https://gitlab.ecosa.com/leo/ecosa-ai-eval-platform.git`, branch `main`, credentials = (use existing GitLab read credential)
  - Script Path: `deploy/Jenkinsfile-test-AU.groovy`
  - Build trigger: GitLab push webhook on `main` (or "Poll SCM" if webhook unavailable)
- **String parameter**: `ROLLBACK_BUILD_NUMBER` (default empty) — set when rolling back; leave empty for normal deploys.
- **Credentials**:
  - Already exists: SSH config `Ecosa-auecosacom-AI-Staging` (host = `3.24.134.131`, user = `auecosacom`)
  - New: add a **Secret file** credential with ID `ai-eval-backend-env-au-staging`, file content = contents of `backend/.env`. Must include at minimum:
    ```
    OPENAI_API_KEY=...
    JUDGE_LLM_MODEL=gpt-5.4-mini
    ANALYZE_LLM_MODEL=gpt-5.5
    ADMIN_USERNAME=admin
    ADMIN_PASSWORD=...           # bootstrap first admin when users table is empty
    APP_SESSION_SECRET=...       # generate with: openssl rand -base64 32
    APP_SESSION_COOKIE_SECURE=true
    REDIS_URL=redis://:<url-encoded-password>@host.docker.internal:6388/0
    ECOSA_GIT_ACCESS_TOKEN=...    # for white-box clone of private repos
    ECOSA_TOKEN=...               # only if testing ecosa-ai chat target
    ```
    When users exist, every `/api/*` route except `/api/health` and `/api/auth/*`
    requires a valid login session cookie. Jenkins health checks continue to work
    without auth because `/api/health` is public. Sign in through the web UI with
    the bootstrap admin account, then create additional users from the Users page.
    Use `REDIS_URL` rather than `REDIS_HOST` / `REDIS_PORT` / `REDIS_PASSWORD`.
    In Docker, `localhost` means the container itself, so the AU staging host
    Redis is reached through `host.docker.internal` (mapped to the Docker host
    by `docker-compose.yml`). URL-encode special characters in the password
    (for example, `@` becomes `%40`).

### 4. Trigger a deploy

- **Normal deploy**: push to `main` (webhook fires). Or click "Build with Parameters" in Jenkins UI and leave `ROLLBACK_BUILD_NUMBER` empty.
- The pipeline runs Checkout SCM → Deploy → (skip Rollback) → Post Actions (saves `bak/<N>/commit.txt`).
- On the server, `deploy.sh` does `docker compose build/up -d` and waits for `http://127.0.0.1:8086/api/health` to return 200 within 30s. Logs are dumped on failure.

### 5. Rollback

Trigger "Build with Parameters" in Jenkins and set `ROLLBACK_BUILD_NUMBER` to a previous build number whose `bak/<N>/commit.txt` you want to roll back to. The Deploy stage is skipped (grayed in Stage View); Rollback runs `git reset --hard <commit>` on the server then re-runs `deploy.sh`. Up to 200 backups are retained.

### 6. Volume mounts (white-box analysis)

Two `docker-compose.yml` mount sources, both set to `/home/auecosacom` for AU staging:

| Var | Mounted as | UI configures |
|-----|-----------|---------------|
| `LOCAL_PROJECTS_HOST_PATH` | same path inside container (`/home/auecosacom:/home/auecosacom:ro`) | "Local Project" in Source Code = `/home/auecosacom/<app>` |
| `TARGET_LOGS_HOST_PATH` | remapped to `/data/target-logs:ro` | Per-Repo `log_source.path` = `/data/target-logs/<app>/logs` |

Adding white-box support for a new target (e.g. `ecosa-scm`) requires zero env or Jenkins change — just add a new Repo in the UI with the above conventions.

### 7. Troubleshooting

- **Health check fails**: pipeline tail-200 logs are dumped to console. Look for compose service errors. Repeat: `bash deploy/deploy.sh` on the server.
- **`backend.env` upload failed**: verify the Jenkins Secret-file credential ID matches `BACKEND_ENV_CRED` in the entry Jenkinsfile.
- **nginx 502 from the public domain**: confirm ai-eval is listening on `127.0.0.1:8086` (`ss -tln | grep :8086`) and `proxy_pass` in `/etc/nginx/sites-enabled/ai-eval-platform-test.conf` matches.
- **Stuck `pending` runs after a deploy that crashed mid-execution**: see existing "Known limitations" in README — affected runs can be re-queued or marked failed manually.
