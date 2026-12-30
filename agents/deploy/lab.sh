#!/bin/sh
# Turns an Ubuntu server into the lab: all agents, the AI model, every scanner and
# SonarQube. Everything runs on the server, so the laptop needs only PuTTY.
#
#   sudo git clone <address of the repository> /opt/lab
#   sudo sh /opt/lab/agents/deploy/lab.sh
#
# Nothing is open to the internet. The pages are reached through an SSH tunnel.
# Running this again goes on where it stopped.
set -eu

code="$(cd "$(dirname "$0")/../.." && pwd)"
agents="$code/agents"
examples=/opt/examples
model=qwen3.5:2b
port=8200 # 8100 is already used by the page with the saved runs
export HOME=/root DEBIAN_FRONTEND=noninteractive GIT_TERMINAL_PROMPT=0

# The scanners run as other users in their containers, and write reports here.
umask 000

if [ "$(id -u)" != 0 ]; then
    echo "Run this with sudo"
    exit 1
fi
memory=$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
if [ "$memory" -lt 7000 ]; then
    echo "STOP: this needs 8 GB of memory (t3.large), and better 16 GB (t3.xlarge)"
    exit 1
fi
if [ "$memory" -lt 12000 ] && [ -x /usr/local/bin/k3s-killall.sh ]; then
    echo "Stopping Kubernetes, because this server has too little memory for both"
    /usr/local/bin/k3s-killall.sh >/dev/null 2>&1 || true
fi

echo "1/6 Installing programs..."
apt-get update -q
apt-get install -y -q git curl zstd python3-venv
command -v docker >/dev/null 2>&1 || apt-get install -y -q docker.io

echo "2/6 Installing the AI model..."
if ! command -v ollama >/dev/null 2>&1; then
    curl -fsSL https://ollama.com/install.sh -o /root/install-ollama.sh
    OLLAMA_VERSION=0.40.26 sh /root/install-ollama.sh
fi
# While the server is still starting up, the installer does not start the service.
systemctl daemon-reload
systemctl enable --quiet ollama
systemctl start ollama
tries=0
until ollama list >/dev/null 2>&1; do
    tries=$((tries + 1))
    if [ "$tries" -gt 30 ]; then
        echo "STOP: Ollama did not start. Look at: sudo journalctl -u ollama -n 30"
        exit 1
    fi
    sleep 2
done
ollama pull "$model" >/dev/null 2>&1 || {
    echo "STOP: the model $model could not be downloaded"
    exit 1
}

echo "3/6 Installing and testing the agents..."
cd "$agents"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet -r requirements-dev.txt
# A fix is a commit, and a commit needs a name. Use the one of the developer.
git config user.name "$(git log -1 --format=%an)"
git config user.email "$(git log -1 --format=%ae)"
git show-ref --verify --quiet refs/heads/main || git branch main origin/main
.venv/bin/python -m pytest -q -p no:cacheprovider

echo "4/6 Making the examples and scanning them..."
.venv/bin/python -m app examples "$examples"

echo "5/6 Checking the code with SonarQube..."
.venv/bin/python -m app sonar "$examples"
.venv/bin/python -m app sonar

echo "6/6 Starting the page of the agents..."
cat >/etc/systemd/system/agents-lab.service <<UNIT
[Unit]
Description=Agentic DevSecOps lab
After=docker.service ollama.service

[Service]
WorkingDirectory=$agents
Environment=HOME=/root GIT_TERMINAL_PROMPT=0
UMask=0000
ExecStart=$agents/.venv/bin/python -m app web --code $examples --port $port
Restart=on-failure

[Install]
WantedBy=multi-user.target
UNIT
chmod 644 /etc/systemd/system/agents-lab.service
systemctl daemon-reload
systemctl enable --quiet agents-lab
systemctl restart agents-lab
tries=0
until curl -fs -o /dev/null "http://127.0.0.1:$port/"; do
    tries=$((tries + 1))
    if [ "$tries" -gt 30 ]; then
        echo "STOP: the page did not start. Look at: sudo journalctl -u agents-lab -n 30"
        exit 1
    fi
    sleep 2
done

if [ -f "$agents/deploy/extra_users.sh" ]; then
    sh "$agents/deploy/extra_users.sh" || echo "The extra users were not added"
fi

cat <<END

LAB READY. Make two PuTTY tunnels: $port to localhost:$port, and 9000 to localhost:9000.

  Security agents   http://localhost:$port
  SonarQube         http://localhost:9000   (its name and password are shown above)
END

sh "$agents/deploy/jenkins.sh" || echo "Jenkins did not start"
# SonarQube comes back by itself after a stop and start of the server.
docker update --restart unless-stopped itsm-sonarqube >/dev/null || true
sh "$agents/deploy/public.sh" || echo "The public pages were not opened"
