#!/usr/bin/env bash
# AI Eval Platform — server-side deploy script. Invoked by Jenkins
# (deploy/Jenkinsfile-test.groovy) after backend/.env is installed and the
# repo is updated. Reads env vars exported by the Jenkinsfile entry file;
# defaults assume the staging EC2 (host nginx fronts TLS on the public domain).
set -euo pipefail

cd "$(dirname "$0")/.."   # repo root

: "${HTTP_PORT:=8086}"
: "${SITE_ADDRESS:=:80}"
: "${LOCAL_PROJECTS_HOST_PATH:?must be set (docker-compose volume mount source)}"
: "${TARGET_LOGS_HOST_PATH:?must be set (docker-compose volume mount source)}"

# Bind only loopback so the host nginx is the sole public entry. Override
# (e.g. WEB_BIND_IP=) only if you intentionally want the port public.
: "${WEB_BIND_IP:=127.0.0.1:}"

# HTTPS handled by host nginx; ai-eval doesn't expose 443. Use a high
# loopback port to keep `docker compose up` from complaining about the
# unused container :443 mapping.
: "${HTTPS_PORT:=18443}"

# Jenkins installs backend/.env before this script runs. Compose variable
# interpolation does not read env_file, so lift REDIS_URL into the shell env
# when present while keeping the actual secret out of logs.
if [ -f backend/.env ]; then
    redis_url_from_env="$(awk '/^REDIS_URL=/{sub(/^[^=]*=/, ""); print; exit}' backend/.env)"
    if [ -n "$redis_url_from_env" ]; then
        export REDIS_URL="$redis_url_from_env"
    fi
fi

export HTTP_PORT HTTPS_PORT SITE_ADDRESS WEB_BIND_IP \
       LOCAL_PROJECTS_HOST_PATH TARGET_LOGS_HOST_PATH

# Pre-create mount sources so `docker compose up` doesn't fail with
# "no such file or directory" on the very first deploy. Both vars point
# at the same physical directory in the standard staging config; mkdir
# is idempotent.
mkdir -p "$LOCAL_PROJECTS_HOST_PATH" "$TARGET_LOGS_HOST_PATH"

echo "=== docker compose build ==="
docker compose build api worker web

echo "=== docker compose up -d ==="
docker compose up -d

echo "=== docker compose ps ==="
docker compose ps

echo "=== waiting for /api/health on http://127.0.0.1:${HTTP_PORT} ==="
for i in $(seq 1 30); do
    if curl -fsS -o /dev/null "http://127.0.0.1:${HTTP_PORT}/api/health"; then
        echo "healthy after ${i}s"
        docker image prune -f
        exit 0
    fi
    sleep 1
done

echo "ERROR: /api/health did not return 200 within 30s" >&2
echo "=== docker compose logs (tail) ===" >&2
docker compose logs --tail=200 api worker web >&2
exit 1
