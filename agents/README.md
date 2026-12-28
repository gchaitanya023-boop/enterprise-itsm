# Security agents

The AI part of this project: it finds what to fix first in the reports from the
Jenkins security scans. It has its own folder and its own libraries, and it never
touches the ITSM database.

## What works now

1. **Triage** (fixed rules, no AI, so the order can always be explained)
   - Reads Trivy, Gitleaks and Checkov reports. Leaked secrets are never copied.
   - Adds live threat data: the CISA list of holes attackers are using (KEV), and
     the EPSS chance of an attack in the next 30 days.
2. **Investigator**
   - Finds the line of code each problem comes from, and groups problems by cause.
     This is a search, not a guess. If it finds nothing, it says so.
   - A small AI model on this computer (Ollama) explains the most urgent case. An
     answer that names a CVE or version we did not give it is thrown away.
3. **Remediation agent**
   - Makes a short list of safe fixes, for example from `approved_images.json`. The
     AI only recommends one of them. It never writes code itself.
   - Shows the exact change and waits. Only typing `APPROVE` makes it, on a new
     branch. It never touches main and never sends anything to GitHub.
   - Keeps every decision in `data/decisions.jsonl`, also the rejected ones.
4. **Validation agent**
   - Builds the fixed image, scans it again with Trivy, and compares both reports:
     what is gone, what is left, and what is new. The scanner decides, not the AI.

LangGraph joins the four agents into one workflow:

    triage -> investigate -> remediate -> a person answers -> apply -> validate

At the question, the run is saved in `data/runs.sqlite`. It can be answered later,
even after a restart. No path goes around the person.

## Run it (PowerShell, in this folder)

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
    .\.venv\Scripts\python.exe -m pytest -q
    .\.venv\Scripts\python.exe -m app web

Then open http://localhost:8100. **Get the newest from Jenkins** fetches the reports,
if Jenkins is running. **Send this fix to GitHub** uploads the branch of an approved and
proven fix, and gives the address of the pull request page. A person merges it. The page works on this computer only, because it has
no sign-in. The same workflow without a page:

    .\.venv\Scripts\python.exe -m app run reports\latest

Or one agent at a time:

    .\.venv\Scripts\python.exe -m app triage reports\latest
    .\.venv\Scripts\python.exe -m app investigate reports\latest
    .\.venv\Scripts\python.exe -m app fix reports\latest
    .\.venv\Scripts\python.exe -m app verify reports\latest

Add `--no-ai` to `investigate` to skip the explanation, or `--code <folder>` to look at other code.
The AI needs `ollama pull qwen3.5:2b` once. `verify` needs Docker instead.

`reports` holds the scanner reports. It is not saved to Git.

## The release gate

`python -m app.gate reports/latest` decides if a release may go out. It uses the reports
and `policy/policy.json`, and **never the AI**. Jenkins runs it in every build.

| Answer | Meaning |
|---|---|
| ALLOW | Every scan worked, and nothing breaks the policy |
| DENY | A secret, a critical hole or an unsafe setting is left |
| SCAN ERROR | A report is missing, old or broken. This is not the same as "nothing found" |

It also writes `risk-register.csv`: each problem once, with the component in the SBOM,
the reports that prove it, the decision and the owner. An accepted risk goes into
`policy/exceptions.json` through a pull request, with an owner, an approver and an end
date of at most 30 days. A secret can never be accepted.

## One example of every problem

`python -m app examples <new folder>` copies the project to its own branch and folder,
and **plants problems there on purpose**. Then it runs the real scanners on it.
`python -m app sonar <that folder>` adds what SonarQube finds.

| Reports | Found by | Safe fix |
|---|---|---|
| `1-password-leak` | Gitleaks, SonarQube | Read the value from the environment |
| `2-unsafe-setting` | Checkov | Do not start as root |
| `3-known-hole` | Trivy | The approved image, with updates |
| `4-weak-hash` | Bandit | SHA-256 in place of MD5 |
| `5-sql-injection` | Bandit | Give the value apart from the query |
| `6-old-library` | Trivy | The lowest version without known holes |
| `7-unsafe-connection` | SonarQube | Check the certificate |
| `8-code-quality` | SonarQube | Write the comparison directly |
| `9-real-code-quality` | SonarQube | Write down what the button does |

Number 9 is not planted: SonarQube found it in the real application.

The AI explains each one, and recommends a fix where there is a choice. After the
approval, the same scanner checks again. Never merge the branch `demo/examples`.
Other problems that SonarQube finds are explained, and a person has to solve them.

`python -m app sonar` without a folder checks the real project. SonarQube needs about
3 GB of memory: `python -m app sonar --stop` gives it back, and keeps the results.

## Show it on another computer

1. Finish some runs on the web page, then run `python -m app keep`. It copies the
   newest run of each outcome to `saved`, which becomes part of the image.
2. Build and push the images, with your own Docker Hub name:

       docker build -t NAME/devsecops-backend:demo ..\backend
       docker build -t NAME/devsecops-frontend:demo ..\frontend
       docker build -t NAME/devsecops-agents:demo .
       docker push NAME/devsecops-backend:demo    # and the other two

3. On an empty Ubuntu server:

       sudo apt update && sudo apt install -y docker.io docker-compose-v2
       sudo docker run --rm NAME/devsecops-agents:demo cat deploy/setup.sh > setup.sh
       sudo sh setup.sh NAME

The page on that server only shows saved results. It has no way to change anything.

The sample application can also run on Kubernetes (K3s) on that server, if it has 4 GB
of memory. `deploy/kubernetes` holds the files, and Checkov scans them in Jenkins:

       sudo docker run --rm NAME/devsecops-agents:demo tar -c deploy | tar -x
       sudo sh deploy/kubernetes.sh

Terraform can create that server and set up everything on it. In AWS CloudShell, in the
folder `deploy/terraform`: `sh tf.sh init`, `sh tf.sh plan`, and then `sh tf.sh apply`.

## Everything on the server

`deploy/lab.sh` puts all agents, the AI model, the scanners and SonarQube on the server.
The laptop then needs only PuTTY. Here the fixes are live, and not saved runs:

    sudo git clone <address of the repository> /opt/lab
    sudo sh /opt/lab/agents/deploy/lab.sh

Terraform does this by itself, with the branch that is used in CloudShell. For that, the
repository must be public while the server is being made.

Threat data: CISA KEV catalog, and EPSS by FIRST (https://www.first.org/epss).
