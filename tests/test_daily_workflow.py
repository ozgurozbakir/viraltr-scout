"""Daily Scout must keep its database and Studio feed even when a later step fails (run 42621533548)."""
from pathlib import Path


def test_daily_workflow_keeps_database_and_feed_when_a_step_fails():
    text = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "daily.yml").read_text(encoding="utf-8")
    assert "actions/cache/restore@" in text and "actions/cache/save@" in text
    assert "uses: actions/cache@" not in text  # combined action saves only after a fully green job
    save = text.split("name: Save scout database", 1)[1].split("- name:", 1)[0]
    upload = text.split("name: Upload Studio queue", 1)[1].split("- name:", 1)[0]
    for step in (save, upload):
        assert "!cancelled()" in step
    assert "github.run_attempt" in save
