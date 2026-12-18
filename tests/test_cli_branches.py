from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import uproot
import yaml

from fasthep_cli.app import app
from fasthep_cli.testing import strip_ansi
from tests._helpers import runner

SKIM_OUTPUT = "build/skim/artifacts/files/skim/sample/0_0.root"


def _workflow(
    path: Path,
    *,
    files: list[str],
    tree: str,
    variables: list[dict[str, str]],
    write: dict[str, Any] | None = None,
) -> Path:
    stage: dict[str, Any] = {
        "id": "Define",
        "op": "hep.define",
        "params": {"variables": variables},
    }
    if write is not None:
        stage["write"] = [{"kind": "root_tree", **write}]
    document = {
        "version": "1.0",
        "use": {"profiles": ["registry", "fasthep_carpenter:registry"]},
        "data": {"datasets": [{"name": "sample", "files": files, "nevents": 3}]},
        "sources": {"events": {"kind": "root_tree", "tree": tree}},
        "analysis": {"stages": [stage]},
    }
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture
def stages(tmp_path: Path) -> dict[str, Path]:
    nano = tmp_path / "nano.root"
    with uproot.recreate(nano) as fout:
        fout["Events"] = {
            name: np.arange(300, dtype="float64") for name in ("pt", "eta", "phi")
        }
    return {
        "nano": nano,
        "skim": _workflow(
            tmp_path / "skim.yaml",
            files=[str(nano)],
            tree="Events",
            variables=[{"name": "pt2", "expr": "pt * 2"}],
            write={"path": "skim.root", "keep": ["pt", "pt2", "eta"]},
        ),
        "analysis": _workflow(
            tmp_path / "analysis.yaml",
            files=[SKIM_OUTPUT],
            tree="events",
            variables=[{"name": "a", "expr": "pt2 + label"}],
        ),
        "training": _workflow(
            tmp_path / "training.yaml",
            files=[SKIM_OUTPUT],
            tree="events",
            variables=[{"name": "c", "expr": "pt * 3"}],
        ),
        "elsewhere": _workflow(
            tmp_path / "elsewhere.yaml",
            files=["other/place.root"],
            tree="events",
            variables=[{"name": "d", "expr": "pt"}],
        ),
    }


def test_branches_prints_one_table_per_finding_class(stages: dict[str, Path]) -> None:
    result = runner.invoke(
        app,
        [
            "branches",
            str(stages["skim"]),
            str(stages["analysis"]),
            str(stages["training"]),
        ],
    )

    output = strip_ansi(result.output)
    assert result.exit_code == 1, output
    assert "missing (1)" in output
    assert "unused (1)" in output
    assert "derived (1)" in output
    assert "passed_through (2)" in output
    assert "Unused branches take" in output


def test_json_output_parses_and_has_all_kinds(stages: dict[str, Path]) -> None:
    result = runner.invoke(
        app,
        [
            "branches",
            str(stages["skim"]),
            str(stages["analysis"]),
            str(stages["training"]),
            "--json",
        ],
    )

    data = json.loads(result.output)
    assert {f["kind"] for f in data["findings"]} == {
        "missing",
        "unused",
        "passed_through",
        "derived",
    }
    assert data["unused_compressed_bytes"] > 0


def test_sets_option_lists_branches(stages: dict[str, Path]) -> None:
    result = runner.invoke(
        app, ["branches", str(stages["skim"]), str(stages["training"]), "--sets"]
    )

    output = strip_ansi(result.output)
    assert result.exit_code == 0, output
    assert "Branch sets: " in output
    assert "pt2" in output


def test_file_option_is_passed_through(stages: dict[str, Path], tmp_path: Path) -> None:
    other = tmp_path / "other.root"
    with uproot.recreate(other) as fout:
        fout["Events"] = {"pt": np.arange(3.0), "eta": np.arange(3.0)}

    result = runner.invoke(
        app,
        [
            "branches",
            str(stages["skim"]),
            str(stages["training"]),
            "--file",
            str(other),
            "--json",
        ],
    )

    assert json.loads(result.output)["input_file"] == str(other)


def test_unmatched_handoff_exits_nonzero_with_message(stages: dict[str, Path]) -> None:
    result = runner.invoke(
        app, ["branches", str(stages["skim"]), str(stages["elsewhere"])]
    )

    assert result.exit_code == 2
    assert "no writer" in result.output
    assert "elsewhere.yaml" in result.output


def test_needs_a_producer_and_a_consumer(stages: dict[str, Path]) -> None:
    result = runner.invoke(app, ["branches", str(stages["skim"])])

    assert result.exit_code != 0


def test_unreadable_input_file_exits_2_with_message(
    stages: dict[str, Path], tmp_path: Path
) -> None:
    result = runner.invoke(
        app,
        [
            "branches",
            str(stages["skim"]),
            str(stages["analysis"]),
            "--file",
            str(tmp_path / "gone.root"),
        ],
    )

    assert result.exit_code == 2
    assert "gone.root" in result.output
    assert "--file" in result.output
