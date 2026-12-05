import json
import os
from pathlib import Path

import pytest

from butter import cli
from butter.db import Store
from butter.execute import (
    ExecutionError,
    action_from_recommendation,
    approve,
    execute_run,
    rollback,
    save_action,
)
from butter.models import Action, Recommendation


def _rec() -> Recommendation:
    return Recommendation(
        id="rec_content_visibility", kind="content",
        title="Absent", problem="not mentioned",
        evidence=[{"visibility": 0.0}],
        proposed_change="add content", expected_outcome="be mentioned",
        confidence=0.9, difficulty="medium",
    )


def test_action_from_recommendation_builds_diff():
    action = action_from_recommendation(_rec())
    assert action.status == "proposed"
    assert action.recommendation_id == "rec_content_visibility"
    assert action.diff.get("path")
    assert action.diff.get("content")


def test_proposed_action_refuses_to_run(tmp_path: Path):
    action = Action(id="a1", title="t",
                    diff={"operation": "write", "path": "out/x.txt", "content": "hello"})
    with Store(tmp_path / "t.db") as store:
        with pytest.raises(ExecutionError) as e:
            execute_run(store, action, dry_run=False, cwd=tmp_path)
        assert "not approved" in str(e.value)


def test_dry_run_does_not_write(tmp_path: Path):
    action = Action(id="a1", title="t",
                    diff={"operation": "write", "path": "out/x.txt", "content": "hello"})
    action.status = "approved"
    with Store(tmp_path / "t.db") as store:
        result = execute_run(store, action, dry_run=True, cwd=tmp_path)
    assert result["status"] == "dry_run"
    assert not (tmp_path / "out" / "x.txt").exists()


def test_approve_then_apply_then_rollback(tmp_path: Path):
    action = Action(id="a1", title="t",
                    diff={"operation": "write", "path": "out/x.txt", "content": "hello world"})
    with Store(tmp_path / "t.db") as store:
        save_action(store, "proj", action)
        approve(store, action, "tester", "proj")
        assert action.status == "approved"
        assert action.approved_by == "tester"

        result = execute_run(store, action, dry_run=False, cwd=tmp_path)
        assert result["status"] == "applied"
        assert result["verified"] is True
        assert (tmp_path / "out" / "x.txt").read_text() == "hello world"

        rb = rollback(store, action, cwd=tmp_path)
        assert rb["status"] == "rolled_back"
        assert not (tmp_path / "out" / "x.txt").exists()


def test_rollback_restores_previous(tmp_path: Path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "x.txt").write_text("old", encoding="utf-8")
    action = Action(id="a1", title="t",
                    diff={"operation": "write", "path": "out/x.txt", "content": "new"})
    with Store(tmp_path / "t.db") as store:
        save_action(store, "proj", action)
        approve(store, action, "tester", "proj")
        execute_run(store, action, dry_run=False, cwd=tmp_path)
        assert (tmp_path / "out" / "x.txt").read_text() == "new"
        rollback(store, action, cwd=tmp_path)
        assert (tmp_path / "out" / "x.txt").read_text() == "old"


@pytest.fixture
def workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BUTTER_CONFIG", str(tmp_path / "butter.json"))
    monkeypatch.setenv("BUTTER_DB", str(tmp_path / "butter.db"))
    return tmp_path


def test_run_without_approval_exits_1(workdir: Path, capsys):
    assert cli.main(["init", "Acme", "--domain", "acme.com"]) == 0
    with Store(Path(os.environ["BUTTER_DB"])) as store:
        store.execute(
            "INSERT INTO actions(id,project_id,title,diff_json,status) "
            "VALUES(?,?,?,?,?)",
            ("act_x", "acme", "test",
             json.dumps({"operation": "write", "path": "out/x.txt", "content": "hi"}),
             "proposed"),
        )
    assert cli.main(["execute", "run", "act_x"]) == 1
    assert "not approved" in capsys.readouterr().err
