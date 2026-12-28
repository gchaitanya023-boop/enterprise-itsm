import csv
import json
import os
import re
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app import gate

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
HOLE = {
    "VulnerabilityID": "CVE-2026-1",
    "PkgName": "openssl",
    "InstalledVersion": "3.1",
    "FixedVersion": "3.2",
    "Severity": "CRITICAL",
}
LEAK = {"RuleID": "key", "File": "/src/a.py", "StartLine": 3, "Secret": "hunter2"}
SETTING = {
    "check_id": "CKV_DOCKER_3",
    "check_name": "Create a user",
    "file_path": "/demo-job/Dockerfile",
    "file_line_range": [1, 6],
}


def trivy(*holes):
    return {
        "SchemaVersion": 2,
        "CreatedAt": NOW.isoformat(),
        "ArtifactName": "image",
        "ArtifactType": "container_image",
        "Results": [{"Target": "os", "Class": "os-pkgs", "Vulnerabilities": holes}],
    }


def checkov(*failed):
    return {
        "summary": {"passed": 5, "failed": len(failed)},
        "results": {"failed_checks": list(failed)},
    }


class Lab:
    """A folder with one good report from every scanner."""

    def __init__(self, folder):
        self.reports = folder / "reports"
        self.reports.mkdir()
        self.exceptions = folder / "exceptions.json"
        self.exceptions.write_text("[]")
        self.policy = folder / "policy"
        shutil.copytree(gate.POLICY, self.policy)
        self.put("gitleaks", [])
        self.put("checkov", checkov())
        part = {"name": "openssl", "version": "3.1", "purl": "pkg:apk/openssl@3.1"}
        for name in ("libraries", "backend-image", "frontend-image"):
            self.put(f"trivy-{name}", trivy())
            sbom = {"bomFormat": "CycloneDX", "components": [part]}
            self.put(f"sbom-{name}", sbom)

    def put(self, name, report, age=0):
        path = self.reports / f"{name}.json"
        path.write_text(report if isinstance(report, str) else json.dumps(report))
        time = (NOW - timedelta(hours=age)).timestamp()
        os.utime(path, (time, time))

    def accept(self, **changes):
        exception = {
            "issue": "CVE-2026-1",
            "where": "openssl",
            "reason": "Not reachable",
            "owner": "asha",
            "approved_by": "security-lead",
            "approved_on": "2026-12-20",
            "expires": "2027-01-10",
        }
        self.exceptions.write_text(json.dumps([exception | changes]))

    def run(self):
        return gate.run([self.reports], self.policy, self.exceptions, NOW)


@pytest.fixture
def lab(tmp_path):
    return Lab(tmp_path)


def test_clean_reports_are_allowed(lab):
    answer, risks = lab.run()
    assert (answer["result"], risks) == ("ALLOW", [])


@pytest.mark.parametrize(
    ("name", "report", "rule"),
    [
        ("gitleaks", [LEAK], "SEC-01"),
        ("trivy-backend-image", trivy(HOLE), "SEC-02"),
        ("checkov", checkov(SETTING), "SEC-03"),
    ],
)
def test_a_serious_problem_is_denied(lab, name, report, rule):
    lab.put(name, report)
    answer, risks = lab.run()
    assert (answer["result"], risks[0].rule) == ("DENY", rule)


def test_a_high_hole_is_open_but_does_not_stop_the_release(lab):
    lab.put("trivy-libraries", trivy(HOLE | {"Severity": "HIGH"}))
    answer, _ = lab.run()
    assert (answer["result"], answer["open"]) == ("ALLOW", 1)


NAMES = json.loads((gate.POLICY / "policy.json").read_text())["required_reports"]


@pytest.mark.parametrize("name", NAMES)
def test_a_missing_report_is_an_error_and_not_a_clean_scan(lab, name):
    (lab.reports / name).unlink()
    answer, _ = lab.run()
    assert answer["result"] == "SCAN ERROR"
    assert f"{name} is missing" in answer["scan_errors"][0]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("text", ["", "{}", "null", '{"half":'])
def test_a_broken_report_is_an_error(lab, name, text):
    lab.put(name.removesuffix(".json"), text)
    assert lab.run()[0]["result"] == "SCAN ERROR"


def test_an_old_report_is_an_error(lab):
    lab.put("gitleaks", [], age=25)
    assert "too old" in lab.run()[0]["scan_errors"][0]
    lab.put("gitleaks", [])
    # A copied file looks new, but Trivy writes the real time inside.
    old = (NOW - timedelta(days=3)).isoformat()
    lab.put("trivy-libraries", trivy() | {"CreatedAt": old})
    assert "too old" in lab.run()[0]["scan_errors"][0]


def test_an_error_is_shown_even_when_there_are_findings(lab):
    lab.put("trivy-libraries", trivy(HOLE))
    (lab.reports / "gitleaks.json").unlink()
    answer, _ = lab.run()
    assert (answer["result"], answer["blocked"]) == ("SCAN ERROR", 1)


def test_a_good_exception_is_accepted(lab):
    lab.put("trivy-libraries", trivy(HOLE))
    lab.accept()
    answer, (risk,) = lab.run()
    assert (answer["result"], answer["accepted"]) == ("ALLOW", 1)
    assert (risk.owner, risk.expires) == ("asha", "2027-01-10")


@pytest.mark.parametrize(
    "changes",
    [
        {"expires": "2026-12-27"},
        {"expires": "2027-12-20"},
        {"expires": ""},
        {"owner": ""},
        {"approved_by": "asha"},
        {"owner": "security-lead"},
        {"approved_on": "2026-12-29"},
        {"issue": "*"},
        {"where": "other"},
    ],
)
def test_a_bad_exception_does_not_count(lab, changes):
    lab.put("trivy-libraries", trivy(HOLE))
    lab.accept(**changes)
    assert lab.run()[0]["result"] == "DENY"


def test_a_secret_never_gets_an_exception_and_is_never_shown(lab, capsys):
    lab.put("gitleaks", [LEAK])
    lab.accept(issue="key", where="a.py")
    answer, risks = lab.run()
    gate.show(answer, risks)
    gate.save(lab.reports, answer, risks)
    assert answer["result"] == "DENY"
    saved = (lab.reports / "risk-register.csv").read_text(encoding="utf-8-sig")
    assert "a.py:3" in saved
    everything = saved + (lab.reports / "gate.json").read_text()
    assert "hunter2" not in everything + capsys.readouterr().out


@pytest.mark.parametrize(
    "changes",
    [
        {"blocked_severities": []},
        {"blocked_scanners": ["checkov"]},
        {"required_reports": ["gitleaks.json"]},
        {"max_age_hours": 9999},
        {"exception_max_days": 9999},
    ],
)
def test_the_policy_cannot_be_made_weaker(lab, changes):
    path = lab.policy / "policy.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | changes))
    assert lab.run()[0]["result"] == "SCAN ERROR"


def test_the_same_hole_in_two_images_is_one_risk_from_the_sbom(lab):
    lab.put("trivy-backend-image", trivy(HOLE))
    lab.put("trivy-frontend-image", trivy(HOLE) | {"ArtifactName": "other"})
    answer, risks = lab.run()
    assert (answer["findings"], answer["risks"]) == (2, 1)
    gate.save(lab.reports, answer, risks)
    with (lab.reports / "risk-register.csv").open(encoding="utf-8-sig") as file:
        (row,) = csv.DictReader(file)
    assert row["Found in"] == "image; other"
    assert row["Evidence"] == "trivy-backend-image.json; trivy-frontend-image.json"
    assert row["Component in SBOM"] == "pkg:apk/openssl@3.1"


def test_the_examples_in_the_policy_folder(lab):
    lab.put("checkov", checkov(SETTING))
    for name, result in [("exceptions", "ALLOW"), ("expired", "DENY")]:
        lab.exceptions = gate.POLICY / f"example-{name}.json"
        assert lab.run()[0]["result"] == result
    assert json.loads((gate.POLICY / "exceptions.json").read_text()) == []


def test_the_gate_uses_no_ai_and_nothing_that_must_be_installed():
    code = Path(gate.__file__).read_text()
    assert re.findall(r"from app\.(\w+)", code) == ["findings"]
