from pathlib import Path

from viraltr_scout.studio.auto_cli import run_auto


def test_auto_worker_handles_empty_local_queue_without_sync(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = run_auto(
        repo="owner/repo",
        db_path=tmp_path / "viraltr.sqlite3",
        work_dir=tmp_path / "studio",
        inbox_dir=tmp_path / "inbox",
        max_jobs=3,
        max_productions=3,
        do_sync=False,
        do_produce=False,
    )

    assert result["processed"] == []
    assert result["processing_errors"] == []
    assert result["queue_remaining"] == 0
