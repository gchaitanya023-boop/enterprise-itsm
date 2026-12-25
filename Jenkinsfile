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
        // Not a real secret: it signs logins only inside this short-lived test copy.
        CI_JWT_SECRET = "throwaway-signing-key-for-test-build-${env.BUILD_NUMBER}"
    }

    stages {
        stage('Prepare') {
            steps {
                sh '''
                    git log -1 --oneline
                    docker rm -f itsm-ci-backend-tests itsm-ci-frontend-tests 2>/dev/null || true
                    $COMPOSE --profile test down -v --remove-orphans
                    rm -rf reports && mkdir reports
                '''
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

        stage('Build images') {
            steps {
                sh '$COMPOSE build backend frontend'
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
            sh '''
                docker rm -f itsm-ci-backend-tests itsm-ci-frontend-tests 2>/dev/null || true
                $COMPOSE --profile test down -v --remove-orphans || true
            '''
        }
    }
}
