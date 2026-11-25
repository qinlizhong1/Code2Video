"""Subprocess job lifecycle for GUI pipeline tasks.

Jobs run detached process groups so cancellation kills the whole tree
(manim renders spawn children). Log lines go into a per-job ring buffer and
are fanned out to SSE subscribers together with parsed progress events.
"""

import json
import os
import queue
import signal
import subprocess
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from progress import parse_line

RING_SIZE = 2000


class MutexHeldError(Exception):
    pass


class _Job:
    def __init__(self, job_id, kind, mutex, proc):
        self.id = job_id
        self.kind = kind
        self.mutex = mutex
        self.proc = proc
        self.pid = proc.pid if proc else None
        self.status = "running"
        self.started_at = time.time()
        self.cancelled = False
        self.buf = deque(maxlen=RING_SIZE)
        self.subs = []
        self.lock = threading.Lock()

    def snapshot(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "mutex": self.mutex,
            "pid": self.pid,
            "status": self.status,
            "started_at": self.started_at,
        }


class JobManager:
    def __init__(self, venv_py: str, src_dir: str, state_path: Path):
        self.venv_py = venv_py
        self.src_dir = src_dir
        self.state_path = Path(state_path)
        self._jobs = {}
        self._mutexes = {}
        self._global = threading.Lock()

    # -- lifecycle ---------------------------------------------------------

    def start(self, kind: str, cmd: list, mutex: str | None = None) -> str:
        with self._global:
            if mutex and mutex in self._mutexes:
                raise MutexHeldError(f"another '{mutex}' job is running")
            env = dict(os.environ)
            venv_bin = str(Path(self.venv_py).parent)
            if venv_bin not in env.get("PATH", ""):
                env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
            proc = subprocess.Popen(
                cmd,
                cwd=self.src_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
                env=env,
            )
            job_id = uuid.uuid4().hex[:12]
            job = _Job(job_id, kind, mutex, proc)
            self._jobs[job_id] = job
            if mutex:
                self._mutexes[mutex] = job_id
        self._save_state()
        threading.Thread(target=self._read, args=(job,), daemon=True).start()
        return job_id

    def _read(self, job: _Job):
        try:
            for line in job.proc.stdout:
                line = line.rstrip("\n")
                with job.lock:
                    job.buf.append(line)
                    subs = list(job.subs)
                event = parse_line(line)
                msgs = [{"log": line}]
                if event:
                    msgs.append({"event": event})
                with job.lock:
                    for q in list(job.subs):
                        for m in msgs:
                            try:
                                q.put_nowait(m)
                            except queue.Full:
                                # 订阅者已死/阻塞,丢弃该订阅防止无界积压
                                if q in job.subs:
                                    job.subs.remove(q)
            rc = job.proc.wait()
        except Exception:
            rc = -1
        with job.lock:
            job.status = "cancelled" if job.cancelled else ("done" if rc == 0 else "failed")
        with self._global:
            if job.mutex and self._mutexes.get(job.mutex) == job.id:
                del self._mutexes[job.mutex]
        self._save_state()

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if not job or job.status != "running" or not job.pid:
            return False
        job.cancelled = True
        try:
            os.killpg(os.getpgid(job.pid), signal.SIGKILL)
            return True
        except ProcessLookupError:
            return False

    def remove(self, job_id: str) -> str:
        """删除已结束任务的记录;'ok' / 'running'(拒删) / 'missing'。"""
        with self._global:
            job = self._jobs.get(job_id)
            if not job:
                return "missing"
            if job.status == "running":
                return "running"
            del self._jobs[job_id]
        self._save_state()
        return "ok"

    # -- queries -----------------------------------------------------------

    def get(self, job_id: str) -> dict:
        job = self._jobs.get(job_id)
        return job.snapshot() if job else None

    def list(self) -> list:
        return [j.snapshot() for j in self._jobs.values()]

    def log_tail(self, job_id: str, n: int = 500) -> list:
        job = self._jobs.get(job_id)
        if not job:
            return []
        with job.lock:
            return list(job.buf)[-n:]

    def events(self, job_id: str):
        """Generator: replay buffered lines, then stream new ones.

        Yields {"log": line} for every line and {"event": {...}} additionally
        for lines parse_line recognizes.
        """
        job = self._jobs.get(job_id)
        if not job:
            return
        q = queue.Queue(maxsize=500)
        with job.lock:
            replay = list(job.buf)
            job.subs.append(q)
        try:
            for line in replay:
                yield {"log": line}
                event = parse_line(line)
                if event:
                    yield {"event": event}
            while True:
                yield q.get()
        finally:
            with job.lock:
                if q in job.subs:
                    job.subs.remove(q)

    # -- persistence -------------------------------------------------------

    def _save_state(self):
        with self._global:
            data = {"jobs": [j.snapshot() for j in self._jobs.values()]}
        self.state_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def recover(self):
        """On startup: mark jobs whose PID is gone as interrupted."""
        if not self.state_path.exists():
            return
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return
        for entry in data.get("jobs", []):
            if entry.get("status") != "running":
                continue
            job = _Job(entry["id"], entry.get("kind"), entry.get("mutex"), None)
            job.pid = entry.get("pid")
            job.started_at = entry.get("started_at", time.time())
            alive = False
            if job.pid:
                try:
                    os.kill(job.pid, 0)
                    alive = True
                except ProcessLookupError:
                    alive = False
                except PermissionError:
                    alive = True
            job.status = "running" if alive else "interrupted"
            self._jobs[job.id] = job
            if alive and job.mutex:
                self._mutexes[job.mutex] = job.id
        self._save_state()
