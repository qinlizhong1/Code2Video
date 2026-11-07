import json
import os
import signal
import time

import pytest

import jobs
from jobs import JobManager, MutexHeldError


@pytest.fixture
def mgr(tmp_path):
    m = JobManager(venv_py="/usr/bin/true", src_dir=str(tmp_path), state_path=tmp_path / "gui_state.json")
    yield m
    for j in list(m._jobs.values()):
        if j.status == "running":
            m.cancel(j.id)


def _drain_until(generator, pred, timeout=5.0):
    """Consume generator until pred(msg) matches, with deadline."""
    deadline = time.time() + timeout
    seen = []
    while time.time() < deadline:
        msg = next(generator)
        seen.append(msg)
        if pred(msg):
            return seen
    raise AssertionError(f"condition not met in {timeout}s, saw: {seen}")


def test_events_relay_log_and_parsed_event(mgr):
    job_id = mgr.start("test", ["/bin/sh", "-c", "echo '== Storyboard chunk 1 done: 4/55 sections'; sleep 30"], mutex=None)
    gen = mgr.events(job_id)
    seen = _drain_until(gen, lambda m: m.get("event", {}).get("type") == "chunk")
    assert {"log": "== Storyboard chunk 1 done: 4/55 sections"} in seen
    assert {"event": {"type": "chunk", "done": 4, "total": 55}} in seen


def test_mutex_rejects_second_pipeline(mgr):
    mgr.start("pipeline", ["/bin/sh", "-c", "sleep 30"], mutex="pipeline")
    with pytest.raises(MutexHeldError):
        mgr.start("pipeline", ["/bin/sh", "-c", "sleep 30"], mutex="pipeline")
    # 不同 mutex 不受影响
    mgr.start("other", ["/bin/sh", "-c", "sleep 30"], mutex="postprocess")


def test_cancel_kills_process_group(mgr):
    job_id = mgr.start("pipeline", ["/bin/sh", "-c", "sleep 300 & wait"], mutex="pipeline")
    time.sleep(0.3)
    pid = mgr.get(job_id)["pid"]
    assert mgr.cancel(job_id) is True
    time.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.killpg(pid, 0)
    assert mgr.get(job_id)["status"] == "cancelled"


def test_log_tail_replays_history(mgr):
    job_id = mgr.start("test", ["/bin/sh", "-c", "echo line1; echo '== Storyboard chunk 2 done: 8/55 sections'; sleep 30"])
    gen = mgr.events(job_id)
    _drain_until(gen, lambda m: m.get("event", {}).get("done") == 8)
    # 新订阅者通过 log_tail 能拿回历史
    tail = mgr.log_tail(job_id, n=10)
    assert "line1" in tail


def test_done_status_on_exit_zero(mgr):
    job_id = mgr.start("test", ["/bin/sh", "-c", "exit 0"])
    deadline = time.time() + 5
    while time.time() < deadline and mgr.get(job_id)["status"] == "running":
        time.sleep(0.05)
    assert mgr.get(job_id)["status"] == "done"


def test_subprocess_env_includes_venv_bin(tmp_path):
    from pathlib import Path as P

    fake_bin = tmp_path / "fakevenv" / "bin"
    fake_bin.mkdir(parents=True)
    m = JobManager(venv_py=str(fake_bin / "python"), src_dir=str(tmp_path), state_path=tmp_path / "state.json")
    try:
        job_id = m.start("test", ["/bin/sh", "-c", "echo PATH=$PATH; sleep 30"])
        gen = m.events(job_id)
        seen = _drain_until(gen, lambda x: x.get("log", "").startswith("PATH="))
        path_line = next(x["log"] for x in seen if x.get("log", "").startswith("PATH="))
        assert path_line.startswith(f"PATH={fake_bin}:")
    finally:
        for j in list(m._jobs.values()):
            if j.status == "running":
                m.cancel(j.id)


def test_recover_marks_dead_interrupted(mgr, tmp_path):
    state = {"jobs": [{"id": "j-old", "kind": "pipeline", "mutex": None, "pid": 999999, "status": "running", "started_at": 1}]}
    (tmp_path / "gui_state.json").write_text(json.dumps(state))
    mgr.recover()
    assert mgr.get("j-old")["status"] == "interrupted"
