// AI Eval Platform — example staging entry. Copy and customize for your environment.
// Deploy/rollback logic lives in deploy/Jenkinsfile-test.groovy.

env.DEPLOY_SSH_CONFIG  = 'your-jenkins-ssh-config-name'
env.DEPLOY_ENV_NAME    = 'AI-Eval-Staging'
env.DEPLOY_PATH        = '/home/deploy/ai-eval-platform'

// Caddy listens on container :80; host binds 127.0.0.1:8086 so host nginx
// is the only public entry (TLS terminated by nginx, see deploy/nginx/).
env.SITE_ADDRESS      = ':80'
env.HTTP_PORT         = '8086'
env.WEB_BIND_IP       = '127.0.0.1:'  // trailing colon — concatenated into "127.0.0.1:8086:80"

// docker-compose volume mounts (consumed at `docker compose up` time, not by the app).
// LOCAL_PROJECTS_HOST_PATH: same-path mount so a "Local Project" path entered in the
// UI resolves verbatim inside api/worker containers.
// TARGET_LOGS_HOST_PATH: remapped to /data/target-logs:ro for the white-box grep_log tool.
env.LOCAL_PROJECTS_HOST_PATH = '/home/deploy'
env.TARGET_LOGS_HOST_PATH    = '/home/deploy'

// Jenkins Secret-file credential ID holding the contents of backend/.env
// (OPENAI_API_KEY, JUDGE_LLM_MODEL, ANALYZE_LLM_MODEL, GIT_ACCESS_TOKEN, etc.).
env.BACKEND_ENV_CRED  = 'ai-eval-backend-env-staging'

node {
    stage('Checkout SCM') {
        def scmVars = checkout scm
        env.GIT_COMMIT = scmVars.GIT_COMMIT
        env.GIT_PREVIOUS_COMMIT = scmVars.GIT_PREVIOUS_COMMIT ?: scmVars.GIT_PREVIOUS_SUCCESSFUL_COMMIT
    }
    load 'deploy/Jenkinsfile-test.groovy'
}
