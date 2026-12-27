#!/bin/sh
# Runs the sample application on Kubernetes (K3s), on the presentation server.
# Run setup.sh first. Running this again updates the images and keeps the data.
#
#   sudo sh deploy/kubernetes.sh
set -eu

files="$(cd "$(dirname "$0")" && pwd)/kubernetes"
settings=/opt/devsecops/.env

if [ "$(id -u)" != 0 ]; then
    echo "Run this with sudo"
    exit 1
fi
if [ ! -f "$settings" ]; then
    echo "STOP: run setup.sh first"
    exit 1
fi
if [ "$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)" -lt 3500 ]; then
    echo "STOP: this needs a server with 4 GB of memory, such as t3.medium"
    exit 1
fi

if ! command -v k3s >/dev/null 2>&1; then
    echo "Installing K3s, a small Kubernetes..."
    # Traefik would open ports 80 and 443. We only use the SSH tunnel.
    curl -sfL https://get.k3s.io -o /tmp/install-k3s.sh
    INSTALL_K3S_EXEC="--disable traefik" sh /tmp/install-k3s.sh
fi

echo "Waiting for the cluster..."
tries=0
until k3s kubectl get nodes 2>/dev/null | grep -q ' Ready'; do
    tries=$((tries + 1))
    if [ "$tries" -gt 60 ]; then
        echo "STOP: the cluster did not start. Look at: sudo journalctl -u k3s -n 30"
        exit 1
    fi
    sleep 3
done

kubectl() {
    k3s kubectl --namespace itsm "$@"
}

k3s kubectl apply -f "$files/1-base.yaml"

# Passwords are made here and live only in the cluster, never in a file on GitHub.
if ! kubectl get secret app-secrets >/dev/null 2>&1; then
    umask 077
    secrets=$(mktemp)
    {
        echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)"
        echo "JWT_SECRET=$(openssl rand -hex 32)"
    } >"$secrets"
    kubectl create secret generic app-secrets --from-env-file="$secrets"
    rm -f "$secrets"
fi

echo "Starting the database..."
kubectl rollout status statefulset/db --timeout=300s

echo "Preparing the tables..."
kubectl delete job migrate --ignore-not-found
kubectl apply -f "$files/2-migrate.yaml"
kubectl wait --for=condition=complete job/migrate --timeout=300s

echo "Starting the application..."
kubectl apply -f "$files/3-app.yaml"
kubectl rollout restart deployment/backend deployment/frontend
kubectl rollout status deployment/backend --timeout=300s
kubectl rollout status deployment/frontend --timeout=300s

password=$(sed -n 's/^DEMO_PASSWORD=//p' "$settings")
if [ -z "$(kubectl get namespace itsm -o 'jsonpath={.metadata.annotations.demo-data}')" ]; then
    echo "Adding the example data..."
    kubectl exec -i deployment/backend -- python - <<PYTHON
from sqlalchemy.orm import Session

from app.create_admin import create_admin
from app.database.session import engine
from app.demo import add_demo_data

with Session(engine) as db:
    create_admin(db, "admin@example.com", "Demo Admin", "$password")
    add_demo_data(db, "$password")
PYTHON
    kubectl annotate namespace itsm demo-data=added
fi

kubectl get pods
cat <<END

READY. Make a PuTTY tunnel: 8080 to localhost:30080.

  The app on Kubernetes   http://localhost:8080
  Administrator           admin@example.com
  Password                the same as for the other page
END
