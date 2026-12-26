import json
import sys

import pytest

from app import __main__ as program

HOLE = {"VulnerabilityID": "GHSA-1", "PkgName": "lib", "Severity": "HIGH"}
REPORT = {
    "ArtifactName": "old:1",
    "ArtifactType": "container_image",
    "Results": [{"Target": "alpine", "Class": "os-pkgs", "Vulnerabilities": [HOLE]}],
}


@pytest.mark.parametrize(
    ("command", "options", "status", "said"),
    [
        ("triage", [], 0, "[SOON] lib"),
        ("investigate", ["--code", "CODE", "--no-ai"], 0, "web/Dockerfile, line 1"),
        ("fix", ["--code", "CODE"], 0, "no safe automatic fix"),
        ("verify", ["--code", "CODE"], 2, "STOP"),
    ],
)
def test_every_command_starts(
    tmp_path, monkeypatch, capsys, command, options, status, said
):
    (tmp_path / "web").mkdir()
    (tmp_path / "web/Dockerfile").write_text("FROM old:1\n")
    (tmp_path / "trivy-a.json").write_text(json.dumps(REPORT))
    options = [str(tmp_path) if word == "CODE" else word for word in options]
    monkeypatch.setattr(program, "HERE", tmp_path)
    monkeypatch.setattr(sys, "argv", ["app", command, str(tmp_path), *options])
    assert program.main() == status
    assert said in capsys.readouterr().out


def test_the_page_with_buttons_is_never_open_to_others(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["app", "web", "--host", "0.0.0.0"])
    assert program.main() == 2
    assert "STOP" in capsys.readouterr().out
