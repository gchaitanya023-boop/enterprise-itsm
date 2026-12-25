import json

import pytest

from app.findings import ReportError, read_reports

TRIVY = {
    "Results": [
        {
            "Target": "scan/frontend.tar (alpine 3.23)",
            "Vulnerabilities": [
                {
                    "VulnerabilityID": "CVE-2026-0001",
                    "PkgName": "libxml2",
                    "InstalledVersion": "1.0",
                    "FixedVersion": "1.1",
                    "Severity": "CRITICAL",
                    "Title": "Memory problem",
                }
            ],
        },
        {"Target": "nothing wrong here"},
    ]
}
GITLEAKS = [
    {
        "RuleID": "github-pat",
        "Description": "GitHub token",
        "File": "notes.txt",
        "StartLine": 4,
        "Secret": "do-not-copy-me",
        "Match": "token=do-not-copy-me",
    }
]
CHECKOV = {
    "check_type": "dockerfile",
    "results": {
        "failed_checks": [
            {
                "check_id": "CKV_DOCKER_3",
                "check_name": "Create a user",
                "severity": None,
                "file_path": "/backend/Dockerfile",
                "file_line_range": [1, 9],
            }
        ]
    },
}


def save(folder, name, report):
    (folder / name).write_text(json.dumps(report), encoding="utf-8")


def test_all_three_scanners_give_the_same_kind_of_finding(tmp_path):
    save(tmp_path, "trivy-frontend-image.json", TRIVY)
    save(tmp_path, "gitleaks.json", GITLEAKS)
    save(tmp_path, "checkov.json", CHECKOV)
    names, findings = read_reports(tmp_path)
    assert len(names) == 3
    hole, leak, setting = findings
    assert (hole.package, hole.fixed, hole.severity) == ("libxml2", "1.1", "CRITICAL")
    assert (leak.target, leak.line) == ("notes.txt", 4)
    assert (setting.target, setting.line) == ("backend/Dockerfile", 1)
    assert setting.severity == "UNKNOWN"


def test_a_leaked_secret_is_never_copied(tmp_path):
    save(tmp_path, "gitleaks.json", GITLEAKS)
    assert "do-not-copy-me" not in repr(read_reports(tmp_path))


def test_clean_reports_give_no_findings(tmp_path):
    save(tmp_path, "trivy-libraries.json", {"SchemaVersion": 2})
    save(tmp_path, "gitleaks.json", [])
    save(tmp_path, "checkov.json", {"passed": 0, "failed": 0})
    assert read_reports(tmp_path)[1] == []


def test_checkov_can_give_a_list_of_reports(tmp_path):
    save(tmp_path, "checkov.json", [CHECKOV, CHECKOV])
    assert len(read_reports(tmp_path)[1]) == 2


@pytest.mark.parametrize(
    "text", ["not json", "[1]", '{"Results": [{"Vulnerabilities": [{}]}]}']
)
def test_a_broken_report_stops_everything(tmp_path, text):
    (tmp_path / "trivy-libraries.json").write_text(text, encoding="utf-8")
    with pytest.raises(ReportError, match="trivy-libraries.json"):
        read_reports(tmp_path)


def test_an_empty_folder_is_not_good_news(tmp_path):
    with pytest.raises(ReportError, match="no scanner reports"):
        read_reports(tmp_path)
