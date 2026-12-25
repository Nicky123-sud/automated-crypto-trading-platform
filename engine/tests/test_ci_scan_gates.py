"""S2-11: the CI scan gates fail on findings and never pass a missing or malformed report."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / ".github" / "scripts"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, _SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


zap_gate = _load("zap_gate")
trivy_count = _load("trivy_count")


def _write(tmp_path: Path, data: object) -> str:
    path = tmp_path / "report.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def _zap(*riskcodes: str) -> dict[str, object]:
    alerts = [{"name": f"alert {i}", "riskcode": code} for i, code in enumerate(riskcodes)]
    return {"site": [{"@name": "http://localhost:3000", "alerts": alerts}]}


def test_zap_passes_without_a_high_alert(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert zap_gate.main(_write(tmp_path, _zap("0", "1", "2", "2"))) == 0
    assert "High 0" in capsys.readouterr().out


def test_zap_fails_on_a_high_alert(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert zap_gate.main(_write(tmp_path, _zap("1", "3"))) == 1
    assert "HIGH: alert 1" in capsys.readouterr().out


def test_zap_fails_on_an_unknown_risk_level(tmp_path: Path) -> None:
    assert zap_gate.main(_write(tmp_path, _zap("9"))) == 1


@pytest.mark.parametrize("data", [[], {"no": "site"}, {"site": "x"}])
def test_zap_refuses_a_report_that_is_not_zap(tmp_path: Path, data: object) -> None:
    with pytest.raises(ValueError, match="not a ZAP JSON report"):
        zap_gate.main(_write(tmp_path, data))


@pytest.mark.parametrize(
    "sites",
    [[], [{}], [{"@name": "http://localhost:3000"}], [{"alerts": []}], ["x"]],
)
def test_zap_refuses_a_report_that_scanned_nothing(tmp_path: Path, sites: object) -> None:
    with pytest.raises(ValueError, match="no scanned site"):
        zap_gate.main(_write(tmp_path, {"site": sites}))


def test_zap_refuses_a_missing_report(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        zap_gate.main(str(tmp_path / "missing.json"))


def test_trivy_counts_every_vulnerability(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report = {
        "ArtifactName": "img",
        "Results": [
            {
                "Target": "a",
                "Vulnerabilities": [{"VulnerabilityID": "CVE-1"}, {"VulnerabilityID": "CVE-2"}],
            },
            {"Target": "b", "Vulnerabilities": None},
            {"Target": "c"},
        ],
    }
    assert trivy_count.main(_write(tmp_path, report)) == 0
    assert capsys.readouterr().out.strip() == "2"


def test_trivy_clean_report_counts_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    report = {"ArtifactName": "img", "Results": [{"Target": "img (debian 13)"}]}
    trivy_count.main(_write(tmp_path, report))
    assert capsys.readouterr().out.strip() == "0"


@pytest.mark.parametrize("data", [[], {}, {"ArtifactName": "img"}, {"Results": "x"}])
def test_trivy_refuses_a_malformed_report(tmp_path: Path, data: object) -> None:
    with pytest.raises(ValueError, match="unexpected Trivy report shape"):
        trivy_count.main(_write(tmp_path, data))


@pytest.mark.parametrize(
    "data",
    [
        {"ArtifactName": "img", "Results": []},
        {"ArtifactName": "img", "Results": [{}]},
        {"Results": [{"Target": "img (debian 13)"}]},
    ],
)
def test_trivy_refuses_a_report_that_scanned_nothing(tmp_path: Path, data: object) -> None:
    with pytest.raises(ValueError, match="names no image or scanned nothing"):
        trivy_count.main(_write(tmp_path, data))


def test_trivy_table_lists_each_finding(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    report = {
        "ArtifactName": "img",
        "Results": [
            {
                "Target": "img (debian 13)",
                "Vulnerabilities": [
                    {
                        "PkgName": "libfoo",
                        "InstalledVersion": "1.0",
                        "FixedVersion": "1.1",
                        "Severity": "HIGH",
                        "VulnerabilityID": "CVE-2026-1",
                    }
                ],
            }
        ],
    }
    trivy_count.main(_write(tmp_path, report), "--table")
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("| Target |")
    assert out[2] == "| img (debian 13) | libfoo | 1.0 | 1.1 | HIGH | CVE-2026-1 |"
