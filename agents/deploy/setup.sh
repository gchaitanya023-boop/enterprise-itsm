#!/bin/sh
# Turns an empty Ubuntu server into the presentation server.
#
#   sudo sh setup.sh <Docker Hub name>
#
# Nothing is open to the internet: both pages can be reached only through an SSH
# tunnel. Running this again updates the images and keeps the data.
set -eu

hub="${1:?Give your Docker Hub name: sudo sh setup.sh NAME}"
folder=/opt/devsecops

if [ "$(id -u)" != 0 ]; then
    echo "Run this with sudo"
    exit 1
fi

if ! docker compose version >/dev/null 2>&1; then
    echo "Installing Docker..."
    apt-get update -q
    apt-get install -y -q docker.io docker-compose-v2
fi

# A small server gets extra memory on its disk, so that it does not stop halfway.
if [ "$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)" -lt 3000 ] &&
    [ ! -f /swapfile ]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile >/dev/null
    swapon /swapfile
fi

umask 077 # only root can read the files with passwords
mkdir -p "$folder"
cd "$folder"

# Every server gets its own passwords. They are never the ones from the laptop.
if [ ! -f .env ]; then
    {
        echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)"
        echo "JWT_SECRET=$(openssl rand -hex 32)"
        echo "DEMO_PASSWORD=demo-$(openssl rand -hex 5)"
    } >.env
fi
# Kept in the file too, so that "docker compose" commands work here by hand.
sed -i '/^HUB=/d' .env
echo "HUB=$hub" >>.env

cat >docker-compose.yml <<'YAML'
name: devsecops
services:
  db:
    image: postgres:17-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: itsm
      POSTGRES_DB: itsm
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?}
    volumes: ["pgdata:/var/lib/postgresql/data"]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U itsm -d itsm"]
      interval: 5s
      retries: 10

  backend:
    image: ${HUB:?}/devsecops-backend:demo
    restart: unless-stopped
    command:
      - sh
      - -c
      - >-
        python -m alembic upgrade head &&
        exec uvicorn app.main:app --host 0.0.0.0 --port 8000
        --proxy-headers --forwarded-allow-ips '*'
    environment:
      POSTGRES_USER: itsm
      POSTGRES_DB: itsm
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?}
      DB_HOST: db
      DB_PORT: 5432
      JWT_SECRET: ${JWT_SECRET:?}
    depends_on:
      db:
        condition: service_healthy
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]

  frontend:
    image: ${HUB:?}/devsecops-frontend:demo
    restart: unless-stopped
    ports: ["127.0.0.1:3000:8080"]
    depends_on:
      backend:
        condition: service_healthy
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]

  agents:
    image: ${HUB:?}/devsecops-agents:demo
    restart: unless-stopped
    ports: ["127.0.0.1:8100:8100"]
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]

volumes:
  pgdata:
YAML

echo "Downloading and starting the project..."
docker compose pull --quiet
docker compose up -d --wait --wait-timeout 300

password=$(sed -n 's/^DEMO_PASSWORD=//p' .env)
if [ ! -f .filled ]; then
    echo "Adding the example data..."
    docker compose exec -T backend python - <<PYTHON
from sqlalchemy.orm import Session

from app.create_admin import create_admin
from app.database.session import engine
from app.demo import add_demo_data

with Session(engine) as db:
    create_admin(db, "admin@example.com", "Demo Admin", "$password")
    add_demo_data(db, "$password")
PYTHON
    touch .filled
fi

cat <<END

READY. Make two PuTTY tunnels: 3000 to localhost:3000, and 8100 to localhost:8100.

  Security agents   http://localhost:8100
  ITSM app          http://localhost:3000

  Administrator     admin@example.com
  Password          $password   (the same for all example users)
END
