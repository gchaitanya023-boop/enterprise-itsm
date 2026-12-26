from app.findings import Finding
from app.threats import Threats
from app.triage import Priority, triage


def hole(rule, severity="HIGH", package="openssl"):
    return Finding("trivy", rule, rule, severity, "frontend", package=package)


def test_a_hole_in_use_by_attackers_beats_a_worse_severity():
    threats = Threats(attacked={"CVE-1"}, chance={"CVE-1": 0.9, "CVE-2": 0.001})
    first, second = triage(
        [hole("CVE-2", "CRITICAL", "a"), hole("CVE-1", "MEDIUM", "b")], threats
    )
    assert first.findings[0].rule == "CVE-1"
    assert "KEV" in first.reason
    assert first.priority == second.priority == Priority.NOW


def test_a_likely_attack_makes_a_hole_urgent():
    unlikely, likely = Threats(chance={"CVE-1": 0.09}), Threats(chance={"CVE-1": 0.1})
    assert triage([hole("CVE-1")], unlikely)[0].priority == Priority.SOON
    assert triage([hole("CVE-1")], likely)[0].priority == Priority.NOW


def test_holes_in_one_package_become_one_problem():
    findings = [hole("CVE-1"), hole("CVE-2", "CRITICAL"), hole("CVE-3", package="zlib")]
    openssl, zlib = triage(findings, Threats())
    assert (len(openssl.findings), openssl.severity) == (2, "CRITICAL")
    assert len(zlib.findings) == 1


def test_a_leaked_secret_is_always_urgent():
    leak = Finding("gitleaks", "github-pat", "Token", "CRITICAL", "a.txt", line=4)
    assert triage([leak], Threats())[0].priority == Priority.NOW


def test_an_unsafe_setting_comes_before_a_low_risk():
    setting = Finding("checkov", "CKV_1", "No user", "UNKNOWN", "Dockerfile", line=1)
    first, second = triage([hole("CVE-1", "LOW"), setting], Threats())
    assert first.findings == (setting,)
    assert second.priority == Priority.LATER


def test_missing_data_is_not_called_unlikely():
    assert triage([hole("CVE-1")], Threats())[0].reason == "High severity"
    known = triage([hole("CVE-1")], Threats(chance={"CVE-1": 0.01}))
    assert "unlikely" in known[0].reason


def test_the_hole_that_decided_the_priority_is_named():
    threats = Threats(attacked={"CVE-2"}, chance={"CVE-1": 0.9, "CVE-2": 0.05})
    problem = triage([hole("CVE-1", "CRITICAL"), hole("CVE-2")], threats)[0]
    assert problem.main.rule == "CVE-2"
    assert "KEV" in problem.reason
