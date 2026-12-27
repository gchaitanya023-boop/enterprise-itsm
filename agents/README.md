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

Threat data: CISA KEV catalog, and EPSS by FIRST (https://www.first.org/epss).
