"""One NOSA job at a time, and never beside Keith's "NovaVault Local Integrity" task.

Every NOSA entry point (auto run, watch, IWT, proposal run, nightly, Reviewer, handoff, upgrade) runs inside held():
- The lock is the operating system's lock on <vault>/nosa.lock (flock on macOS and Linux, a byte-range lock on
  Windows). The OS lets go of it when the process ends, however it ends, so a crash can't leave a stale lock behind
  and nothing ever clears one by age or PID.
- Before a job starts, the integrity task must be Ready with a next run further away than the job's time limit.
  Any other answer (Running, Queued, Disabled, Unknown, a state this code doesn't know, no next run, a next run it
  can't read, no task, a failed or slow query) and the job doesn't start.
- While a job runs, a watchdog stops it when:
  - it passes its time limit: within about a second, even if a task query is still out;
  - the task starts, or its state can't be read: within POLL_SECONDS + QUERY_WAIT_SECONDS (105 s) of the change,
    since it looks every POLL_SECONDS and gives each look QUERY_WAIT_SECONDS before it counts the look as failed;
  - the watchdog itself fails.
- A stop writes why to stderr and <vault>/nosa-stopped.log, then ends the process with exit code 3. If the stop
  itself fails, the watchdog still ends the process. On Windows every program the job started is in a Job Object
  that the OS closes with the process, so they end with it, even if NOSA's process was killed instead. Before a
  job starts, NOSA starts a test Python and checks Windows put it in that Job Object; if not, the job doesn't
  start. On macOS and Linux only NOSA's
  own process ends.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO, Callable, Iterator

import nosa_policy

FILE = "nosa.lock"
HOLDER = "nosa.lock.json"
STOPPED_LOG = "nosa-stopped.log"
INTEGRITY_TASK = "NovaVault Local Integrity"
POLL_SECONDS = 60
QUERY_TIMEOUT_SECONDS = 30
# The query's own timeout plus time for Windows to end a powershell.exe that overran it.
QUERY_WAIT_SECONDS = 45
STOPPED_EXIT_CODE = 3
# Each matches or undercuts its scheduled task's ExecutionTimeLimit (scripts\nosa_*schedule.ps1).
TIME_LIMITS = {
    "auto run": timedelta(hours=4),
    "auto watch": timedelta(hours=1),
    "auto iwt": timedelta(hours=2),
    "proposal run": timedelta(hours=4),
    "nightly": timedelta(hours=3),
    "reviewer": timedelta(hours=1),
    "handoff": timedelta(hours=1),  # export, recheck, apply: run by hand, not scheduled
    # Self-upgrades (nosa_upgrade.py), not scheduled: a build the workshop starts when a request comes in, and
    # install and rollback on the main PC. A rollback is quick, so it's blocked only just before the integrity task.
    "upgrade": timedelta(hours=3),
    "upgrade install": timedelta(minutes=30),
    "upgrade rollback": timedelta(minutes=10),
}
_QUERY = ("$t = Get-ScheduledTask -TaskName '{name}' -ErrorAction SilentlyContinue; "
          "if ($t) {{ $n = ($t | Get-ScheduledTaskInfo).NextRunTime; "
          "\"$($t.State)|$(if ($n) {{ $n.ToString('s') }})\" }} else {{ 'missing|' }}")


class Busy(RuntimeError):
    pass


@dataclass(frozen=True)
class IntegrityTask:
    running: bool = False
    next_run: datetime | None = None


def integrity_task(vault: Path, run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                   windows: bool = sys.platform == "win32") -> IntegrityTask:
    """State and next run (local time) of Keith's integrity task: only Running, or Ready with a next run, pass.
    Windows' scheduled-task state names aren't translated, unlike schtasks' text. A Windows PC that doesn't run that
    task says so in policy.json."""
    if not windows or not nosa_policy.load(vault).integrity_task_expected:
        return IntegrityTask()
    unknown = f"couldn't read the state of the {INTEGRITY_TASK} task"
    try:
        shown = run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _QUERY.format(name=INTEGRITY_TASK)],
                    capture_output=True, text=True, timeout=QUERY_TIMEOUT_SECONDS,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Busy(f"{unknown} ({exc})") from exc
    state, _, next_run = shown.stdout.strip().partition("|")
    if shown.returncode != 0 or not state:
        raise Busy(unknown)
    if state == "missing":
        raise Busy(f"Windows doesn't show the {INTEGRITY_TASK} task to this account. If this PC has none, put "
                   f"\"integrity_task\": \"absent\" in {nosa_policy.FILE}")
    if state == "Running":
        return IntegrityTask(running=True)
    if state != "Ready":
        raise Busy(f"the {INTEGRITY_TASK} task is {state}, not Ready")
    try:
        return IntegrityTask(next_run=datetime.fromisoformat(next_run))
    except ValueError as exc:
        raise Busy(f"{unknown}: no next run time it could read ({next_run!r})") from exc


def holder(vault: Path) -> dict:
    try:
        held = json.loads((vault / HOLDER).read_text(encoding="utf-8"))
        return held if isinstance(held, dict) else {}
    except (OSError, ValueError):
        return {}


def _check_clear(task: IntegrityTask, now: datetime, limit: timedelta) -> None:
    if task.running:
        raise Busy(f"the {INTEGRITY_TASK} task is running")
    if task.next_run is not None and task.next_run - now < limit:
        raise Busy(f"the {INTEGRITY_TASK} task runs at {task.next_run:%Y-%m-%d %H:%M}, before this job's "
                   f"{limit} time limit would end")


def _lock(handle: BinaryIO) -> bool:
    try:
        if sys.platform == "win32":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(handle: BinaryIO) -> None:
    if sys.platform == "win32":
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _write_holder(vault: Path, mine: dict) -> None:
    draft = vault / f"{HOLDER}.{os.getpid()}"
    draft.write_text(json.dumps(mine), encoding="utf-8")
    os.replace(draft, vault / HOLDER)


_exit = os._exit  # tests swap this for a recorder; os._exit skips cleanup that could hang a stopping job
_kill_on_close_job: int | None = None


def _tell(text: str) -> None:
    # pythonw and some scheduled runs have no stderr; the stopped log is the other place the line goes.
    try:
        sys.stderr.write(text)
        sys.stderr.flush()
    except (AttributeError, OSError, ValueError):
        pass


def stop_now(vault: Path, job: str) -> Callable[[str], None]:
    """Ends this process. On Windows the Job Object from held() ends every program the job started with it."""
    def stop(reason: str) -> None:
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} stopped NOSA's {job} job: {reason}\n"
        try:
            _tell(line)
            with open(vault / STOPPED_LOG, "a", encoding="utf-8") as log:
                log.write(line)
        except OSError as exc:
            _tell(f"couldn't add that line to {vault / STOPPED_LOG}: {exc}\n")
        finally:
            _end_the_jobs_programs()
            _exit(STOPPED_EXIT_CODE)
    return stop


def _end_the_jobs_programs() -> None:
    # Closing the job's last handle at exit does this too; ending them first doesn't wait on that.
    if _kill_on_close_job is not None:
        import ctypes
        ctypes.WinDLL("kernel32").TerminateJobObject(ctypes.c_void_p(_kill_on_close_job), STOPPED_EXIT_CODE)


def _end_children_with_this_process(starts_inside: Callable[[int], bool] | None = None) -> None:
    """Puts this process in a Job Object that kills everything in it when its last handle closes. The handle is
    kept for the life of the process, so that happens exactly when the process ends, however it ends."""
    global _kill_on_close_job
    if _kill_on_close_job is not None:
        return
    starts_inside = starts_inside or _a_started_python_is_inside
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BasicLimits),
                    ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        raise Busy(f"couldn't make a Job Object for the job's programs (error {ctypes.get_last_error()})")
    limits = ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (kernel32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))  # Extended info
            and kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())):
        error = ctypes.get_last_error()
        kernel32.CloseHandle(job)
        raise Busy(f"couldn't put NOSA in a Job Object for the job's programs (error {error})")
    if not starts_inside(job):
        # NOSA is inside this job now, so closing it with kill-on-close still set would end NOSA before it says why.
        limits.BasicLimitInformation.LimitFlags = 0
        if kernel32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            kernel32.CloseHandle(job)
        raise Busy(outside_job_object_reason(sys.executable, getattr(sys, "_base_executable", sys.executable)))
    _kill_on_close_job = job


def outside_job_object_reason(python: str, base_python: str) -> str:
    reason = ("a program this job starts would run outside its Job Object, so stopping the job could leave it "
              f"running (Python: {python})")
    if "\\windowsapps\\" in f"{python}\\{base_python}".lower():
        # A Store app's python.exe is started by Windows' app activation, not as this process's child.
        reason += (". This is the Microsoft Store Python: install Python from python.org, make a venv with it, and "
                   "give that venv's python.exe to the NOSA scripts with -Python")
    return reason


def _a_started_python_is_inside(job: int) -> bool:
    """Starts Python the way a job's programs start, and asks Windows whether the process that runs the code (not
    a launcher in front of it, which py.exe and venvs put there) is in job. It is ended before this returns."""
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    probe = subprocess.Popen([sys.executable, "-I", "-c", "import os, sys; print(os.getpid(), flush=True); "
                              "sys.stdin.read()"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        pid = int(probe.stdout.readline())
        process = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not process:
            return False
        inside = wintypes.BOOL()
        try:
            return bool(kernel32.IsProcessInJob(process, job, ctypes.byref(inside))) and bool(inside)
        finally:
            kernel32.CloseHandle(process)
    except ValueError:
        return False
    finally:
        probe.kill()  # a launcher in front ends its interpreter with it
        probe.wait()
        probe.stdin.close()
        probe.stdout.close()


def _read_within(integrity: Callable[[Path], IntegrityTask], vault: Path,
                 seconds: float) -> IntegrityTask | Exception | None:
    """The task's state, or what went wrong reading it, or None if that took longer than seconds."""
    answers: list[IntegrityTask | Exception] = []

    def read() -> None:
        try:
            answers.append(integrity(vault))
        except Exception as exc:  # handed to the watchdog, which stops the job over it
            answers.append(exc)
    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    reader.join(seconds)
    return answers[0] if answers else None


def _reason_to_stop(vault: Path, limit: timedelta, integrity: Callable[[Path], IntegrityTask], deadline: float,
                    query_wait_seconds: float) -> str:
    over_limit = f"it passed its {limit} time limit"
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return over_limit
    read = _read_within(integrity, vault, min(query_wait_seconds, remaining))
    if read is None:
        if time.monotonic() >= deadline:
            return over_limit
        return f"the state of the {INTEGRITY_TASK} task took over {query_wait_seconds:g} s to read"
    if isinstance(read, Busy):
        return str(read)
    if isinstance(read, Exception):
        return f"the watchdog failed reading the {INTEGRITY_TASK} task: {read!r}"
    return f"the {INTEGRITY_TASK} task started" if read.running else ""


def _watch(vault: Path, limit: timedelta, integrity: Callable[[Path], IntegrityTask], stop: Callable[[str], None],
           poll_seconds: float, query_wait_seconds: float, finished: threading.Event, guard: threading.Lock) -> None:
    deadline = time.monotonic() + limit.total_seconds()
    reason = ""
    try:
        while not reason and not finished.wait(max(0.0, min(poll_seconds, deadline - time.monotonic()))):
            reason = _reason_to_stop(vault, limit, integrity, deadline, query_wait_seconds)
    except Exception as exc:  # the watchdog must never end quietly while the job runs on
        reason = f"the watchdog failed: {exc!r}"
    if not reason:
        return
    with guard:
        if finished.is_set():
            return
        try:
            stop(reason)
        except BaseException as exc:
            _tell(f"couldn't stop NOSA's job cleanly ({exc!r}); ending the process. The reason was: {reason}\n")
            _exit(STOPPED_EXIT_CODE)


@contextmanager
def held(vault: Path, job: str, now: datetime | None = None,
         integrity: Callable[[Path], IntegrityTask] = integrity_task, limit: timedelta | None = None,
         stop: Callable[[str], None] | None = None, poll_seconds: float = POLL_SECONDS,
         query_wait_seconds: float = QUERY_WAIT_SECONDS) -> Iterator[None]:
    limit = limit or TIME_LIMITS[job]
    now = now or datetime.now()
    _check_clear(integrity(vault), now, limit)
    if stop is None and sys.platform == "win32":
        _end_children_with_this_process()
    vault.mkdir(parents=True, exist_ok=True)
    handle = open(vault / FILE, "a+b")
    if not _lock(handle):
        handle.close()
        taken = holder(vault)
        raise Busy(f"NOSA's {taken.get('job', 'other')} job has been running since {taken.get('at', '?')}")
    finished, guard = threading.Event(), threading.Lock()
    try:
        _write_holder(vault, {"job": job, "pid": os.getpid(), "at": now.isoformat(timespec="seconds")})
        threading.Thread(target=_watch, daemon=True, args=(vault, limit, integrity, stop or stop_now(vault, job),
                                                           poll_seconds, query_wait_seconds, finished, guard)).start()
        yield
    finally:
        with guard:
            finished.set()
        (vault / HOLDER).unlink(missing_ok=True)
        _unlock(handle)
        handle.close()
