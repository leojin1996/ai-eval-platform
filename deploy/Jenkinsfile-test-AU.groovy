// AI Eval Platform — AU staging entry. Only edit env vars here; deploy/rollback
// logic lives in deploy/Jenkinsfile-test.groovy. Modeled on ecosa-ai's
// Jenkinsfile-test-AU.groovy.

env.ECOSA_SSH_CONFIG  = 'Ecosa-auecosacom-AI-Staging'
env.ECOSA_ENV_NAME    = 'Ecosa-CS-AI-Eval-AU-Staging'
env.ECOSA_DEPLOY_PATH = '/home/auecosacom/ecosa-ai-eval-platform'

// Caddy listens on container :80; host binds 127.0.0.1:8086 so host nginx
// is the only public entry (TLS terminated by nginx, see deploy/nginx/).
env.SITE_ADDRESS      = ':80'
env.HTTP_PORT         = '8086'
env.WEB_BIND_IP       = '127.0.0.1:'  // trailing colon — concatenated into "127.0.0.1:8086:80"

// docker-compose volume mounts (consumed at `docker compose up` time, not by the app).
// Both point at /home/auecosacom on purpose:
//   - LOCAL_PROJECTS_HOST_PATH: same-path mount so a "Local Project" path entered in the
//     UI resolves verbatim inside api/worker containers.
//   - TARGET_LOGS_HOST_PATH: remapped to /data/target-logs:ro for the white-box grep_log
//     tool. UI per-Repo log_source.path follows /data/target-logs/<app>/logs convention,
//     so adding a new target later needs no env/compose change.
env.LOCAL_PROJECTS_HOST_PATH = '/home/auecosacom'
env.TARGET_LOGS_HOST_PATH    = '/home/auecosacom'

// Jenkins Secret-file credential ID holding the contents of backend/.env
// (OPENAI_API_KEY, JUDGE_LLM_MODEL, ANALYZE_LLM_MODEL, ECOSA_GIT_ACCESS_TOKEN, etc.).
// The shared pipeline withCredentials-streams it to the server each deploy.
env.BACKEND_ENV_CRED  = 'ai-eval-backend-env-au-staging'

node {
    stage('Checkout SCM') {
        def scmVars = checkout scm
        // 脚本式 pipeline 不会自动把 GIT_* 写入 env，需手动回填，
        // 否则 commit.txt 备份与后续日志/通知都会是空的。
        env.GIT_COMMIT = scmVars.GIT_COMMIT
        env.GIT_PREVIOUS_COMMIT = scmVars.GIT_PREVIOUS_COMMIT ?: scmVars.GIT_PREVIOUS_SUCCESSFUL_COMMIT
    }
    load 'deploy/Jenkinsfile-test.groovy'
}
