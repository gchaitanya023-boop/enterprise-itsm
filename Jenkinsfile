// What Jenkins does after every push. It stops at the first stage that fails.
pipeline {
    agent any

    options {
        disableConcurrentBuilds()
        timeout(time: 45, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    // Look for new commits every 5 minutes. GitHub cannot call a laptop directly.
    triggers {
        pollSCM('H/5 * * * *')
    }

    environment {
        COMPOSE = 'docker compose -f docker-compose.ci.yml'
        // Exact versions, because a scanner can be attacked too: in March 2026,
        // hacked copies of Trivy were published under the tag "latest".
        GITLEAKS = 'zricethezav/gitleaks:v8.30.1'
        CHECKOV = 'bridgecrew/checkov:3.2.510'
        TRIVY = 'aquasec/trivy:0.76.2'
        PYTHON = 'python:3.13-slim'

        // Not a real secret: it signs logins only inside this short-lived test copy.
        CI_JWT_SECRET = "throwaway-signing-key-for-test-build-${env.BUILD_NUMBER}"
    }

    stages {
        stage('Prepare') {
            steps {
                sh '''
                    git log -1 --oneline
                    docker rm -f itsm-ci-backend-tests itsm-ci-frontend-tests itsm-ci-agents-tests 2>/dev/null || true
                    $COMPOSE --profile test down -v --remove-orphans
                    rm -rf reports && mkdir reports
                '''
            }
        }

        // The scanners only collect. A scan turns red when the scanner itself fails.
        // What was found is judged later, in the stage "Release gate".
        stage('Secrets: Gitleaks') {
            steps {
                catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                    sh '''
                        sh scripts/ci/scan.sh gitleaks . -- $GITLEAKS git /src --redact --verbose --exit-code 0 --log-opts=HEAD \
                            --report-format json --report-path /tmp/reports/gitleaks.json
                    '''
                }
            }
        }

        stage('Settings: Checkov') {
            steps {
                catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                    sh '''
                        sh scripts/ci/scan.sh checkov . -- $CHECKOV --directory /src --compact --quiet --soft-fail \
                            --framework dockerfile kubernetes terraform \
                            --output cli --output json --output-file-path console,/tmp/reports/checkov.json
                    '''
                }
            }
        }

        stage('Backend tests') {
            steps {
                sh '$COMPOSE build backend-tests'
                sh '$COMPOSE run --name itsm-ci-backend-tests backend-tests'
            }
            post {
                always {
                    sh 'docker cp itsm-ci-backend-tests:/tmp/reports/. reports/ || true'
                    junit allowEmptyResults: true, testResults: 'reports/backend.xml'
                }
            }
        }

        stage('Frontend tests') {
            steps {
                sh '$COMPOSE build frontend-tests'
                sh '$COMPOSE run --name itsm-ci-frontend-tests frontend-tests'
            }
            post {
                always {
                    sh 'docker cp itsm-ci-frontend-tests:/tmp/reports/. reports/ || true'
                    junit allowEmptyResults: true, testResults: 'reports/frontend.xml'
                }
            }
        }

        stage('Agents tests') {
            steps {
                sh '$COMPOSE build agents-tests'
                sh '$COMPOSE run --name itsm-ci-agents-tests agents-tests'
            }
            post {
                always {
                    sh 'docker cp itsm-ci-agents-tests:/tmp/reports/. reports/ || true'
                    junit allowEmptyResults: true, testResults: 'reports/agents.xml'
                }
            }
        }

        stage('Build images') {
            steps {
                sh '$COMPOSE build backend frontend'
            }
        }

        stage('Security holes: Trivy') {
            steps {
                catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                    sh '''
                        rm -rf scan && mkdir -p scan/libraries/backend scan/libraries/frontend scan/libraries/agents
                        cp backend/requirements.txt scan/libraries/backend/
                        cp frontend/package.json frontend/package-lock.json scan/libraries/frontend/
                        cp agents/requirements.txt scan/libraries/agents/
                        cp scripts/ci/trivy.sh scan/
                        docker save itsm-backend:ci -o scan/backend.tar
                        docker save itsm-frontend:ci -o scan/frontend.tar
                        sh scripts/ci/scan.sh trivy scan \
                            --entrypoint sh --volume itsm-ci-trivy-cache:/root/.cache/trivy \
                            -- $TRIVY /src/trivy.sh
                    '''
                }
            }
            post {
                always {
                    sh 'rm -rf scan'
                }
            }
        }

        // Fixed rules and the written policy decide here, never the AI. A missing, old
        // or broken report stops the release too.
        stage('Release gate') {
            steps {
                catchError(buildResult: 'FAILURE', stageResult: 'FAILURE') {
                    sh '''
                        sh scripts/ci/scan.sh gate . --network none --workdir /src/agents \
                            -- $PYTHON python -m app.gate /src/reports --out /tmp/reports
                    '''
                }
            }
        }

        // Start the finished images and ask for a page through all three parts:
        // nginx, then the API, then the database.
        stage('Smoke test') {
            steps {
                sh '$COMPOSE up -d --wait backend frontend'
                sh '$COMPOSE exec -T frontend wget -q -O - http://127.0.0.1:8080/api/v1/health/ready'
            }
            post {
                failure {
                    sh '$COMPOSE logs --tail 50 || true'
                }
            }
        }
    }

    post {
        always {
            archiveArtifacts artifacts: 'reports/*', allowEmptyArchive: true
            sh '''
                docker rm -f itsm-ci-backend-tests itsm-ci-frontend-tests itsm-ci-agents-tests 2>/dev/null || true
                $COMPOSE --profile test down -v --remove-orphans || true
            '''
        }
    }
}
