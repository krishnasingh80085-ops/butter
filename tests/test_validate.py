from pathlib import Path

from butter.db import Store
from butter.execute import save_action
from butter.models import Action
from butter.validate import post_change_validation


HTML = (
    "<!doctype html><html><head><title>Acme Pricing</title>"
    '<link rel="canonical" href="https://acme.com/pricing">'
    "</head><body><a href=\"/about\">About</a></body></html>"
)


def test_validate_verifies_diff_and_returns_verdict(tmp_path: Path):
    page = tmp_path / "pricing.html"
    page.write_text(HTML, encoding="utf-8")
    action = Action(id="act_1", title="pricing refresh",
                    recommendation_id="rec_x",
                    diff={"operation": "write", "path": str(page), "content": HTML})
    with Store(tmp_path / "v.db") as store:
        save_action(store, "acme", action)
        result = post_change_validation(store, action, cwd=tmp_path)

    assert result["diff_verified"] is True
    assert result["verdict"] == "pass"
    assert any(c["name"] == "title" and c["ok"] for c in result["checks"])
    assert any(c["name"] == "canonical" and c["ok"] for c in result["checks"])
    assert any(c["name"] == "links" and c["ok"] for c in result["checks"])


def test_validate_fails_when_diff_does_not_land(tmp_path: Path):
    page = tmp_path / "pricing.html"
    page.write_text("<html><body>old</body></html>", encoding="utf-8")
    action = Action(id="act_1", title="t",
                    diff={"operation": "write", "path": str(page),
                          "content": "<html><body>new</body></html>"})
    with Store(tmp_path / "v2.db") as store:
        result = post_change_validation(store, action, cwd=tmp_path)

    assert result["diff_verified"] is False
    assert result["verdict"] == "fail"


def test_validate_inconclusive_when_target_missing(tmp_path: Path):
    action = Action(id="act_1", title="t",
                    diff={"operation": "write", "path": str(tmp_path / "nope.html"),
                          "content": "x"})
    with Store(tmp_path / "v3.db") as store:
        result = post_change_validation(store, action, cwd=tmp_path)

    assert result["diff_verified"] is False
    assert result["verdict"] == "inconclusive"
