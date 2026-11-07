import json
import multiprocessing
import os
from pathlib import Path

import pytest

from viraltr_scout.coordination import (
    Busy, Conflict, CoordinationError, MAX_TASK_BYTES, TaskStore, file_lock,
)


def _claim_worker(root, start, results):
    start.wait(10)
    try:
        TaskStore(Path(root)).claim("SYS-900", actor="Atlas", expected_revision=0)
        results.put("claimed")
    except (Conflict, Busy):
        results.put("rejected")


def _exit_with_lock(path, ready):
    with file_lock(Path(path)):
        ready.set()
        os._exit(0)


def _new(tmp_path, owner="Atlas"):
    store = TaskStore(tmp_path / "coordination")
    task = store.create("SYS-900", title="Synthetic task", owner=owner,
                        criteria=["Expected synthetic result"])
    return store, task


def test_claim_report_and_peer_review(tmp_path):
    store, task = _new(tmp_path)
    claimed = store.claim(task["id"], actor="Atlas", expected_revision=0)
    result = store.finish(task["id"], actor="Atlas", expected_revision=1,
                          execution_id=claimed["execution_id"], summary="Tests passed")
    assert result["status"] == "REVIEW_REQUIRED"
    assert result["revision"] == 2
    assert "Tests passed" in (store.root / result["report_path"]).read_text(encoding="utf-8")
    with pytest.raises(Conflict):
        store.request_changes(task["id"], actor="Atlas", expected_revision=2, reason="self review")
    retry = store.request_changes(task["id"], actor="Vega", expected_revision=2, reason="Add a boundary test")
    assert retry["status"] == "TODO" and retry["revision"] == 3
    assert "execution_id" not in retry


def test_duplicate_claim_stale_revision_and_wrong_execution(tmp_path):
    store, _ = _new(tmp_path)
    with pytest.raises(Conflict):
        store.claim("SYS-900", actor="Vega", expected_revision=0)
    task = store.claim("SYS-900", actor="Atlas", expected_revision=0)
    with pytest.raises(Conflict):
        store.claim("SYS-900", actor="Atlas", expected_revision=0)
    with pytest.raises(Conflict):
        store.finish("SYS-900", actor="Atlas", expected_revision=1,
                     execution_id="wrong", summary="No")
    assert store.read("SYS-900") == task
    assert list((store.root / "reports").glob("*")) == [] if (store.root / "reports").exists() else True


def test_four_processes_only_one_claim(tmp_path):
    store, _ = _new(tmp_path)
    ctx = multiprocessing.get_context("spawn")
    start, results = ctx.Event(), ctx.Queue()
    workers = [ctx.Process(target=_claim_worker, args=(str(store.root), start, results)) for _ in range(4)]
    for worker in workers:
        worker.start()
    start.set()
    outcomes = [results.get(timeout=20) for _ in workers]
    for worker in workers:
        worker.join(20)
        assert worker.exitcode == 0
    results.close()
    assert outcomes.count("claimed") == 1
    assert store.read("SYS-900")["revision"] == 1


def test_os_lock_is_released_on_process_exit(tmp_path):
    ctx = multiprocessing.get_context("spawn")
    ready = ctx.Event()
    lock_path = tmp_path / "coordination.lock"
    worker = ctx.Process(target=_exit_with_lock, args=(str(lock_path), ready))
    worker.start()
    assert ready.wait(20)
    worker.join(20)
    assert worker.exitcode == 0
    with file_lock(lock_path, timeout=1):
        pass
    assert lock_path.stat().st_size == 1


def test_failed_atomic_replace_preserves_original(tmp_path, monkeypatch):
    store, _ = _new(tmp_path)
    original = (store.root / "tasks/SYS-900.json").read_bytes()

    def fail(*args):
        raise OSError("simulated storage failure")

    monkeypatch.setattr("viraltr_scout.coordination.os.replace", fail)
    with pytest.raises(OSError):
        store.claim("SYS-900", actor="Atlas", expected_revision=0)
    assert (store.root / "tasks/SYS-900.json").read_bytes() == original
    assert len(list((store.root / "tasks").glob("*.pending"))) == 1
    assert store.messages()[-1]["phase"] == "FAILED"


def test_legacy_read_does_not_rewrite_task(tmp_path):
    store, task = _new(tmp_path)
    task.pop("revision")
    task["created_at"] = "2026-11-07"
    path = store.root / "tasks/SYS-900.json"
    path.write_text(json.dumps(task), encoding="utf-8-sig")
    before = path.read_bytes()
    assert store.read("SYS-900")["created_at"] == "2026-11-07"
    assert path.read_bytes() == before


@pytest.mark.parametrize("value", ["../SYS-900", "SYS-900/other", "SYS-900.json", "", "sys-900"])
def test_invalid_id_cannot_escape_root(tmp_path, value):
    with pytest.raises(CoordinationError):
        TaskStore(tmp_path).read(value)


@pytest.mark.parametrize("contents", [
    '{"id":"SYS-900","id":"SYS-901"}',
    '{"x": NaN}',
    "{invalid}",
    '[]',
])
def test_invalid_json_is_rejected(tmp_path, contents):
    directory = tmp_path / "tasks"
    directory.mkdir()
    (directory / "SYS-900.json").write_text(contents, encoding="utf-8")
    with pytest.raises(CoordinationError):
        TaskStore(tmp_path).read("SYS-900")


def test_bounds_and_duplicate_create(tmp_path):
    store, _ = _new(tmp_path)
    with pytest.raises(Conflict):
        store.create("SYS-900", title="Duplicate", owner="Vega", criteria=["No"])
    task = store.claim("SYS-900", actor="Atlas", expected_revision=0)
    with pytest.raises(CoordinationError):
        store.finish("SYS-900", actor="Atlas", expected_revision=1,
                     execution_id=task["execution_id"], summary="a" * 9000)
    assert store.read("SYS-900")["status"] == "IN_PROGRESS"
    (store.root / "tasks/SYS-900.json").write_bytes(b" " * (MAX_TASK_BYTES + 1))
    with pytest.raises(CoordinationError):
        store.read("SYS-900")


def test_block_resume_uses_a_new_execution(tmp_path):
    store, _ = _new(tmp_path)
    first = store.claim("SYS-900", actor="Atlas", expected_revision=0)
    blocked = store.finish("SYS-900", actor="Atlas", expected_revision=1,
                           execution_id=first["execution_id"], summary="Missing input", blocked=True)
    second = store.claim("SYS-900", actor="Atlas", expected_revision=blocked["revision"])
    assert first["execution_id"] != second["execution_id"]
    with pytest.raises(Conflict):
        store.finish("SYS-900", actor="Atlas", expected_revision=second["revision"],
                     execution_id=first["execution_id"], summary="Old attempt")


def test_symlink_escape_is_rejected_when_supported(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "coordination"
    root.mkdir()
    try:
        (root / "tasks").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Symlinks need privileges on this Windows installation")
    with pytest.raises(CoordinationError):
        TaskStore(root).read("SYS-900")


def test_each_mutation_has_intent_and_completion_messages(tmp_path):
    store, _ = _new(tmp_path)
    claimed = store.claim("SYS-900", actor="Atlas", expected_revision=0)
    store.finish("SYS-900", actor="Atlas", expected_revision=1,
                 execution_id=claimed["execution_id"], summary="Synthetic test passed")
    messages = store.messages(10)
    assert [m["phase"] for m in messages] == ["INTENT", "COMMITTED"] * 3
    for i in range(0, 6, 2):
        assert messages[i]["operation_id"] == messages[i + 1]["operation_id"]
    assert messages[-1]["event"] == "REVIEW_REQUIRED"


def test_peer_messages_preserve_other_agent_entries(tmp_path):
    store, _ = _new(tmp_path)
    first = store.post_message("SYS-900", actor="Vega", event="REVIEW", summary="Please add a test")
    second = store.post_message("SYS-900", actor="Atlas", event="TEST", summary="Boundary test passed")
    assert [m["id"] for m in store.messages(2)] == [first["id"], second["id"]]


def test_full_message_budget_blocks_mutation_without_changing_task(tmp_path, monkeypatch):
    store, _ = _new(tmp_path)
    path = store.root / "tasks/SYS-900.json"
    before = path.read_bytes()
    monkeypatch.setattr("viraltr_scout.coordination.MAX_MESSAGES_BYTES", 1)
    with pytest.raises(CoordinationError, match="budget"):
        store.claim("SYS-900", actor="Atlas", expected_revision=0)
    assert path.read_bytes() == before


def test_partial_message_is_not_silently_ignored(tmp_path):
    store, _ = _new(tmp_path)
    journal = next((store.root / "messages").glob("*.jsonl"))
    with journal.open("ab") as f:
        f.write(b'{"incomplete":')
    with pytest.raises(CoordinationError, match="Incomplete"):
        store.messages()


def test_adopt_manual_task_only_once_and_only_as_owner(tmp_path):
    store, task = _new(tmp_path)
    task["status"] = "IN_PROGRESS"
    (store.root / "tasks/SYS-900.json").write_text(json.dumps(task), encoding="utf-8")
    with pytest.raises(Conflict):
        store.adopt("SYS-900", actor="Vega", expected_revision=0)
    adopted = store.adopt("SYS-900", actor="Atlas", expected_revision=0)
    assert adopted["execution_id"] and adopted["revision"] == 1
    with pytest.raises(Conflict):
        store.adopt("SYS-900", actor="Atlas", expected_revision=1)


def test_scheduled_queue_requires_opt_in_actor_and_todo(tmp_path):
    store, _ = _new(tmp_path)
    assert store.ready("Atlas") == []
    store.create("SYS-901", title="Review", owner="Atlas", criteria=["Read only"],
                 automation_kind="local_review")
    store.create("SYS-902", title="Vega test", owner="Vega", criteria=["Test"],
                 automation_kind="local_test")
    assert [t["id"] for t in store.ready("Atlas")] == ["SYS-901"]
    store.claim("SYS-901", actor="Atlas", expected_revision=0)
    assert store.ready("Atlas") == []
    assert [t["id"] for t in store.ready("Vega")] == ["SYS-902"]


def test_arbitrary_automation_commands_are_rejected(tmp_path):
    store, task = _new(tmp_path)
    task["automation"] = {"enabled": True, "kind": "shell", "command": "anything"}
    (store.root / "tasks/SYS-900.json").write_text(json.dumps(task), encoding="utf-8")
    with pytest.raises(CoordinationError, match="Automation"):
        store.ready("Atlas")


def test_actor_cannot_take_second_task_while_busy(tmp_path):
    store, _ = _new(tmp_path)
    store.create("SYS-901", title="Second job", owner="Atlas", criteria=["Review"],
                 automation_kind="local_review")
    store.claim("SYS-900", actor="Atlas", expected_revision=0)
    assert store.ready("Atlas") == []
    with pytest.raises(Conflict, match="active task"):
        store.claim("SYS-901", actor="Atlas", expected_revision=0)
    assert store.read("SYS-901")["status"] == "TODO"


def test_null_automation_is_not_a_ready_task(tmp_path):
    store, task = _new(tmp_path)
    task["automation"] = None
    (store.root / "tasks/SYS-900.json").write_text(json.dumps(task), encoding="utf-8")
    assert store.ready("Atlas") == []
