# Enterprise ITSM (milestone M1: skeleton)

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

## 5. Share through GitHub (Developer 1, once)

Create an empty private repository on GitHub, then:

    git init -b main
    git add .
    git status            # .env must NOT be listed
    git commit -m "chore: project skeleton"
    git remote add origin <your repository URL>
    git push -u origin main

Developer 2 runs `git clone <URL>` and follows steps 1 to 4.

## Progress

- [x] M0 plan
- [ ] M1 skeleton (done when it runs on both laptops)
- [ ] M2 login, users, roles, audit (adds Alembic migrations)
- [ ] M3 to M10, as in the Phase 1 plan
