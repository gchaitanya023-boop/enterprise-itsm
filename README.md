# Enterprise ITSM

All commands are PowerShell, run from the project folder.

## 1. Install (skip anything you already have)

    winget install --id Git.Git -e
    winget install --id Python.Python.3.13 -e
    winget install --id OpenJS.NodeJS.LTS -e
    winget install --id Microsoft.VisualStudioCode -e
    winget install --id Docker.DockerDesktop -e
    wsl --install

`wsl --install` needs an Administrator window. Restart, open Docker Desktop once, then check:

    powershell -ExecutionPolicy Bypass -File scripts\check-tools.ps1

PostgreSQL runs inside Docker, so there is nothing else to install.

## 2. Database

    Copy-Item .env.example .env
    notepad .env          # set POSTGRES_PASSWORD, then save
    Add-Content .env "`nJWT_SECRET=$(py -3.13 -c 'import secrets; print(secrets.token_hex(32))')"
    docker compose up -d --wait

Run the `Add-Content` line only once. It adds a random key that signs login tokens.

## 3. Backend (terminal 1)

    cd backend
    py -3.13 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
    .\.venv\Scripts\python.exe -m alembic upgrade head
    .\.venv\Scripts\python.exe -m pytest
    .\.venv\Scripts\python.exe -m app.create_admin
    .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload

`alembic upgrade head` creates or updates the tables. After every `git pull`, repeat it and the `pip install` line.
The tests need the database running. They use a separate database, `itsm_test`.

`app.create_admin` asks for an email, name and password, and creates your first administrator.

Open http://127.0.0.1:8000/docs

## 4. Frontend (terminal 2)

    cd frontend
    npm.cmd ci
    npm.cmd test
    npm.cmd run dev

Open http://localhost:5173 and sign in with the administrator from step 3. **System status** should say the API and database are connected.

## 5. Run the whole app in Docker

Steps 3 and 4 are for development. For a demonstration, this builds and starts everything:

    docker compose --profile app up -d --build --wait

Open http://localhost:3000. The database is the same one, so your users and incidents are there too.

Stop it with `docker compose --profile app down`. Never add `-v`, which deletes the database.

Optional example users and incidents, for demonstrations only:

    docker compose --profile app exec backend python -m app.demo

## 6. Jenkins

Jenkins tests and builds every push to GitHub. On a laptop with 8 GB of memory, stop the app first:

    docker compose --profile app down
    docker compose -f jenkins/docker-compose.yml --env-file .env up -d --build

It needs two more lines in `.env`:

- `JENKINS_ADMIN_PASSWORD`: a password that you choose
- `GITHUB_TOKEN`: a fine-grained token with read-only access to the contents of this repository only

Open http://localhost:8090 and sign in as `admin`. Jenkins looks for new commits every 5 minutes.
Stop it with `docker compose -f jenkins/docker-compose.yml --env-file .env down`.

## Working with Git

Start each piece of work on its own branch, push it, merge the pull request on GitHub, and then:

    git switch main
    git pull
    git switch -c feature/<next-piece>

## Progress

- [x] Plan and project skeleton
- [x] Login, users, roles, departments and audit log
- [x] Incidents, SLA timers, escalation and dashboard
- [x] Docker images
- [ ] Jenkins, security scans, Kubernetes and Terraform
- [ ] Service requests, knowledge base and notifications, if time allows it now
