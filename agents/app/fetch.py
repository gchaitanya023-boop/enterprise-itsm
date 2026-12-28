"""Gets the newest scanner reports out of Jenkins. Nobody has to copy them by hand."""

import shutil
import tempfile
from pathlib import Path

from app.findings import read_reports
from app.verify import VerifyError, docker

JENKINS = "itsm-jenkins-jenkins-1"
BUILDS = "/var/jenkins_home/jobs/enterprise-itsm/builds"
# A build that is still running has no reports yet, so take the newest that has them.
FIND = f"""cd {BUILDS} && for build in $(ls | grep -E '^[0-9]+$' | sort -rn); do
if [ -d $build/archive/reports ]; then echo $build; exit 0; fi
done; exit 1"""


def fetch(reports: Path) -> str:
    """Replaces the reports in the folder "latest". Gives the number of the build."""
    try:
        build = docker("exec", JENKINS, "sh", "-c", FIND).strip()
    except VerifyError as problem:
        raise VerifyError(
            f"No reports from Jenkins. Is it running?\n{problem}"
        ) from problem
    if not build.isdigit():
        raise VerifyError("Jenkins has no finished build with reports")
    with tempfile.TemporaryDirectory() as folder:
        new = Path(folder)
        docker("cp", f"{JENKINS}:{BUILDS}/{build}/archive/reports/.", str(new))
        read_reports(new)  # stops here if they are broken, and keeps the old ones
        latest = reports / "latest"
        latest.mkdir(parents=True, exist_ok=True)
        for old in latest.glob("*.json"):
            old.unlink()
        for path in new.glob("*.json"):
            shutil.copy2(path, latest)  # keeps the real age of the report
    return build
