# Security agents

The AI part of this project: it finds what to fix first in the reports from the
Jenkins security scans. It has its own folder and its own libraries, and it never
touches the ITSM database.

## What works now

- Reads Trivy, Gitleaks and Checkov reports. Leaked secrets are never copied.
- Adds live threat data: the CISA list of holes attackers are using (KEV), and the
  EPSS chance of an attack in the next 30 days.
- Groups problems that one fix would probably solve, and ranks them with fixed rules.

There is no AI in this step yet, on purpose: the order can always be explained.

## Run it (PowerShell, in this folder)

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m pytest -q
    .\.venv\Scripts\python.exe -m app reports\latest

`reports` holds the scanner reports. It is not saved to Git.

Threat data: CISA KEV catalog, and EPSS by FIRST (https://www.first.org/epss).
