FROM jenkins/jenkins:lts

# Jenkins runs the tests and builds inside Docker, so it needs the docker command.
COPY --from=docker:cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker:cli /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins

RUN jenkins-plugin-cli --plugins \
    configuration-as-code \
    credentials-binding \
    git \
    job-dsl \
    junit \
    pipeline-stage-view \
    workflow-aggregator

COPY jenkins.yaml /usr/share/jenkins/jenkins.yaml
ENV CASC_JENKINS_CONFIG=/usr/share/jenkins/jenkins.yaml

USER jenkins
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=5 \
  CMD ["curl", "-fsS", "-o", "/dev/null", "http://127.0.0.1:8080/login"]
