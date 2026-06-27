// AI Eval Platform — shared deploy logic.
// Loaded by per-environment entry files (e.g. Jenkinsfile-test-AU.groovy)
// after they set ECOSA_SSH_CONFIG / ECOSA_ENV_NAME / ECOSA_DEPLOY_PATH /
// SITE_ADDRESS / HTTP_PORT / WEB_BIND_IP / LOCAL_PROJECTS_HOST_PATH /
// TARGET_LOGS_HOST_PATH / BACKEND_ENV_CRED.
//
// Stage View shows 4 stages (incl. entry's Checkout SCM):
//   Checkout SCM / Deploy / Rollback / Post Actions
// Unused branches are marked skipped (gray) via markStageSkippedForConditional.
//
// Trigger rollback: build with String parameter ROLLBACK_BUILD_NUMBER = <previous build #>.
import org.jenkinsci.plugins.pipeline.modeldefinition.Utils

def isRollback = env.ROLLBACK_BUILD_NUMBER?.trim()

def stageAndExecOnServers(boolean rollback, String rollbackCommit) {
    for (def server in env.ECOSA_SSH_CONFIG.split(',')) {
        echo "${rollback ? '正在Rollback' : '正在Deploy'}到服务器: ${server}"
        withCredentials([file(credentialsId: env.BACKEND_ENV_CRED, variable: 'BACKEND_ENV_FILE')]) {
            // Stage the secret into the workspace so sshPublisher can upload it
            // (sshPublisher's sourceFiles is workspace-relative). Cleaned up after.
            sh '''
                mkdir -p .jenkins-stage
                install -m 600 "$BACKEND_ENV_FILE" .jenkins-stage/backend.env
            '''
            def updateCmd = rollback ? "git reset --hard ${rollbackCommit}" : "git fetch && git pull"
            try {
                sshPublisher(publishers: [sshPublisherDesc(
                    configName: server,
                    transfers: [sshTransfer(
                        sourceFiles: '.jenkins-stage/backend.env',
                        removePrefix: '.jenkins-stage',
                        remoteDirectory: 'ai-eval-stage',
                        execCommand: """
                            set -e
                            export SITE_ADDRESS='${env.SITE_ADDRESS}'
                            export HTTP_PORT='${env.HTTP_PORT}'
                            export WEB_BIND_IP='${env.WEB_BIND_IP}'
                            export LOCAL_PROJECTS_HOST_PATH='${env.LOCAL_PROJECTS_HOST_PATH}'
                            export TARGET_LOGS_HOST_PATH='${env.TARGET_LOGS_HOST_PATH}'

                            cd ${env.ECOSA_DEPLOY_PATH}
                            echo "当前目录: \$(pwd)"

                            ${updateCmd}
                            echo "当前 Git commit: \$(git rev-parse HEAD)"

                            # Move the freshly uploaded env file into place. Remote upload
                            # lands at <SSH-config remote-root>/ai-eval-stage/backend.env.
                            STAGE_FILE="\$HOME/ai-eval-stage/backend.env"
                            if [ ! -f "\$STAGE_FILE" ]; then
                                echo "ERROR: backend.env not uploaded to \$STAGE_FILE" >&2
                                exit 1
                            fi
                            install -m 600 "\$STAGE_FILE" backend/.env
                            rm -f "\$STAGE_FILE"
                            rmdir "\$HOME/ai-eval-stage" 2>/dev/null || true

                            bash ./deploy/deploy.sh
                            echo "${rollback ? '回滚部署完成' : '部署脚本执行完成'}"
                        """,
                        execInPty: true
                    )],
                    verbose: true
                )])
            } finally {
                sh 'rm -rf .jenkins-stage'
            }
        }
    }
}

timestamps {
    try {
        stage('Deploy') {
            if (isRollback) {
                echo "回滚构建 (ROLLBACK_BUILD_NUMBER=${isRollback})，跳过 Deploy"
                Utils.markStageSkippedForConditional('Deploy')
            } else {
                stageAndExecOnServers(false, null)
                echo "This is Deploy Job!"
            }
        }

        stage('Rollback') {
            if (!isRollback) {
                echo "正常部署，跳过 Rollback"
                Utils.markStageSkippedForConditional('Rollback')
            } else {
                def commitCode = readFile("${WORKSPACE}/bak/${isRollback}/commit.txt").trim()
                echo "回滚到 commit: ${commitCode}"
                stageAndExecOnServers(true, commitCode)
                echo "This is Rollback Job, ROLLBACK_BUILD_NUMBER=${isRollback}"
            }
        }

        stage('Post Actions') {
            if (!isRollback) {
                echo "Deploy Success! COMMIT CODE = ${env.GIT_COMMIT}"
                sh '''
                    BACKUP_DIR="$WORKSPACE/bak"
                    RETENTION_COUNT=200
                    BUILD_DIR="$BACKUP_DIR/$BUILD_NUMBER"
                    mkdir -p $BUILD_DIR
                    echo "$GIT_COMMIT" > $BUILD_DIR/commit.txt
                    cd $BACKUP_DIR
                    ls -t | tail -n +$((RETENTION_COUNT + 1)) | xargs -I {} rm -rf {}
                '''
                // TODO: Slack notification (reuse ecosa-ai/deploy/jenkins/slack_utils.groovy when ready).
                echo "Slack notification skipped (not configured for ${env.ECOSA_ENV_NAME})."
            } else {
                echo "Rollback Success! ROLLBACK_BUILD_NUMBER=${isRollback}"
            }
        }
    } catch (e) {
        currentBuild.result = 'FAILURE'
        throw e
    }
}
