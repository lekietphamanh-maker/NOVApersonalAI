"""One NOSA job at a time, never beside Keith's integrity task, and no stale lock after a crash."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import nosa_lock
from nosa_lock import IntegrityTask

NOW = datetime(2026, 12, 14, 4, 0)
REPO = Path(__file__).resolve().parents[1]


def idle(vault: Path) -> IntegrityTask:
    return IntegrityTask(next_run=NOW + timedelta(hours=22, minutes=30))


def never_stop(reason: str) -> None:
    raise AssertionError(f"the watchdog stopped a job it shouldn't have: {reason}")


class LockTests(unittest.TestCase):
    def setUp(self) -> None:
        self.vault = Path(tempfile.mkdtemp())

    def hold(self, job: str = "nightly", integrity=idle, **kwargs):  # noqa: ANN001, ANN201
        return nosa_lock.held(self.vault, job, NOW, integrity, stop=kwargs.pop("stop", never_stop), **kwargs)

    def test_a_second_job_is_refused_while_the_first_holds_the_lock_and_gets_it_after(self) -> None:
        with self.hold("nightly"):
            self.assertEqual("nightly", nosa_lock.holder(self.vault)["job"])
            with self.assertRaises(nosa_lock.Busy) as refused:
                with self.hold("auto watch"):
                    self.fail("two NOSA jobs ran at once")
            self.assertIn("nightly job has been running since 2026-12-14T04:00:00", str(refused.exception))
        self.assertEqual({}, nosa_lock.holder(self.vault))
        with self.hold("auto watch"):
            pass

    def test_the_lock_is_let_go_when_the_job_fails(self) -> None:
        with self.assertRaises(ValueError):
            with self.hold("auto run"):
                raise ValueError("a judge crashed")
        with self.hold("auto run"):
            pass

    def test_a_crashed_job_leaves_no_lock_behind(self) -> None:
        holding = ("import sys, time; from pathlib import Path; import nosa_lock; "
                   "lock = nosa_lock.held(Path(sys.argv[1]), 'auto run', integrity=lambda v: nosa_lock.IntegrityTask()); "
                   "lock.__enter__(); print('held', flush=True); time.sleep(120)")
        child = subprocess.Popen([sys.executable, "-c", holding, str(self.vault)], cwd=REPO, stdout=subprocess.PIPE,
                                 text=True)
        try:
            self.assertEqual("held", child.stdout.readline().strip())
            with self.assertRaises(nosa_lock.Busy) as refused:
                with self.hold("nightly"):
                    self.fail("ran beside a live job")
            self.assertIn("auto run job", str(refused.exception))
        finally:
            child.kill()
            child.wait(30)
            child.stdout.close()
        with self.hold("nightly"):
            self.assertEqual("nightly", nosa_lock.holder(self.vault)["job"])

    def test_a_stopped_job_ends_its_process_and_says_why(self) -> None:
        stopping = ("import sys; from pathlib import Path; import nosa_lock; "
                    "nosa_lock.stop_now(Path(sys.argv[1]), 'nightly')('a test reason'); print('still running')")
        ended = subprocess.run([sys.executable, "-c", stopping, str(self.vault)], cwd=REPO, capture_output=True,
                               text=True, timeout=180)
        self.assertEqual(3, ended.returncode)
        self.assertNotIn("still running", ended.stdout)
        self.assertIn("stopped NOSA's nightly job: a test reason", ended.stderr)
        self.assertIn("a test reason", (self.vault / nosa_lock.STOPPED_LOG).read_text(encoding="utf-8"))

    def test_a_stop_ends_the_process_even_when_it_cant_write_the_log_or_has_no_stderr(self) -> None:
        stopping = ("import sys; from pathlib import Path; import nosa_lock; {before}"
                    "nosa_lock.stop_now(Path(sys.argv[1]), 'nightly')('a test reason'); print('still running')")
        (self.vault / nosa_lock.STOPPED_LOG).mkdir()
        no_log = subprocess.run([sys.executable, "-c", stopping.format(before=""), str(self.vault)], cwd=REPO,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual((3, ""), (no_log.returncode, no_log.stdout))
        self.assertIn("couldn't add that line to", no_log.stderr)

        (self.vault / nosa_lock.STOPPED_LOG).rmdir()
        no_stderr = subprocess.run([sys.executable, "-c", stopping.format(before="sys.stderr = None; "),
                                    str(self.vault)], cwd=REPO, capture_output=True, text=True, timeout=60)
        self.assertEqual((3, ""), (no_stderr.returncode, no_stderr.stdout))
        self.assertIn("a test reason", (self.vault / nosa_lock.STOPPED_LOG).read_text(encoding="utf-8"))

    def test_an_old_holder_note_without_a_live_process_doesnt_block(self) -> None:
        (self.vault / nosa_lock.HOLDER).write_text(json.dumps({"job": "auto run", "pid": 1, "at": "2026-12-13T03:30:00"}),
                                                   encoding="utf-8")
        with self.hold("nightly"):
            self.assertEqual("nightly", nosa_lock.holder(self.vault)["job"])


class IntegrityTaskTests(unittest.TestCase):
    def setUp(self) -> None:
        self.vault = Path(tempfile.mkdtemp())

    def refused(self, integrity) -> str:  # noqa: ANN001
        with self.assertRaises(nosa_lock.Busy) as refused:
            with nosa_lock.held(self.vault, "nightly", NOW, integrity, stop=never_stop):
                self.fail("ran beside the integrity task")
        return str(refused.exception)

    def test_nothing_starts_while_the_task_runs_or_its_state_is_unknown(self) -> None:
        self.assertIn("NovaVault Local Integrity task is running", self.refused(lambda v: IntegrityTask(running=True)))

        def unknown(vault: Path) -> IntegrityTask:
            raise nosa_lock.Busy("couldn't read the state of the NovaVault Local Integrity task")
        self.assertIn("couldn't read", self.refused(unknown))

    def test_a_job_starts_only_if_it_would_end_before_the_task_runs(self) -> None:
        soon = IntegrityTask(next_run=NOW + nosa_lock.TIME_LIMITS["nightly"] - timedelta(minutes=1))
        self.assertIn("runs at 2026-12-14 06:59, before this job's 3:00:00 time limit", self.refused(lambda v: soon))
        missed = IntegrityTask(next_run=NOW - timedelta(minutes=5))
        self.refused(lambda v: missed)
        later = IntegrityTask(next_run=NOW + nosa_lock.TIME_LIMITS["nightly"] + timedelta(minutes=1))
        with nosa_lock.held(self.vault, "nightly", NOW, lambda v: later, stop=never_stop):
            pass

    def test_the_watchdog_stops_a_job_when_the_task_starts(self) -> None:
        states = iter([IntegrityTask(), IntegrityTask(), IntegrityTask(running=True)])
        stopped: list[str] = []
        done = threading.Event()

        def stop(reason: str) -> None:
            stopped.append(reason)
            done.set()
        with nosa_lock.held(self.vault, "nightly", NOW, lambda v: next(states), stop=stop, poll_seconds=0.01):
            self.assertTrue(done.wait(10))
        self.assertEqual(["the NovaVault Local Integrity task started"], stopped)

    def test_the_watchdog_stops_a_job_past_its_time_limit_or_when_the_task_state_is_lost(self) -> None:
        stopped: list[str] = []
        done = threading.Event()

        def stop(reason: str) -> None:
            stopped.append(reason)
            done.set()
        with nosa_lock.held(self.vault, "nightly", NOW, lambda v: IntegrityTask(), limit=timedelta(seconds=0.05),
                            stop=stop, poll_seconds=10):
            self.assertTrue(done.wait(10))
        self.assertIn("passed its 0:00:00.050000 time limit", stopped[0])

        states = iter([IntegrityTask()])

        def lost(vault: Path) -> IntegrityTask:
            state = next(states, None)
            if state is None:
                raise nosa_lock.Busy("couldn't read the state of the NovaVault Local Integrity task")
            return state
        done.clear()
        with nosa_lock.held(self.vault, "nightly", NOW, lost, stop=stop, poll_seconds=0.01):
            self.assertTrue(done.wait(10))
        self.assertIn("couldn't read", stopped[1])

    def test_a_job_that_finished_while_the_watchdog_looked_is_not_stopped(self) -> None:
        job_ended, looking, looked = threading.Event(), threading.Event(), threading.Event()
        calls = iter(range(2))

        def task_starts_as_the_job_ends(vault: Path) -> IntegrityTask:
            if next(calls, 1) == 0:
                return IntegrityTask()
            looking.set()
            job_ended.wait(10)
            looked.set()
            return IntegrityTask(running=True)
        with nosa_lock.held(self.vault, "nightly", NOW, task_starts_as_the_job_ends, stop=never_stop,
                            poll_seconds=0.01):
            self.assertTrue(looking.wait(10))
        job_ended.set()
        self.assertTrue(looked.wait(10))
        threading.Event().wait(0.1)


class WatchdogTests(unittest.TestCase):
    """Real time with small numbers: each bound is POLL_SECONDS and QUERY_WAIT_SECONDS scaled down."""
    POLL, QUERY_WAIT, SLACK = 0.2, 0.5, 1.5

    def setUp(self) -> None:
        self.vault = Path(tempfile.mkdtemp())
        self.stopped: list[tuple[float, str]] = []
        self.done = threading.Event()
        self.release = threading.Event()
        self.addCleanup(self.release.set)

    def stop(self, reason: str) -> None:
        self.stopped.append((time.monotonic(), reason))
        self.done.set()

    def watch(self, integrity, limit: timedelta = timedelta(hours=1), query_wait: float | None = None) -> float:  # noqa: ANN001
        with nosa_lock.held(self.vault, "nightly", NOW, integrity, limit=limit, stop=self.stop,
                            poll_seconds=self.POLL, query_wait_seconds=query_wait or self.QUERY_WAIT):
            entered = time.monotonic()
            self.assertTrue(self.done.wait(30), "the watchdog never stopped the job")
        return entered

    def after_the_first_look(self, then):  # noqa: ANN001, ANN201
        calls = iter(range(1_000))

        def integrity(vault: Path) -> IntegrityTask:
            return idle(vault) if next(calls) == 0 else then()
        return integrity

    def test_a_task_start_is_caught_within_one_poll_and_one_query_wait_even_when_queries_are_slow(self) -> None:
        started: list[float] = []

        def task_starts_right_after_a_slow_look() -> IntegrityTask:
            time.sleep(self.QUERY_WAIT * 0.8)
            if started:
                return IntegrityTask(running=True)
            started.append(time.monotonic())
            return idle(self.vault)
        self.watch(self.after_the_first_look(task_starts_right_after_a_slow_look))
        when, reason = self.stopped[0]
        self.assertEqual("the NovaVault Local Integrity task started", reason)
        self.assertLess(when - started[0], self.POLL + self.QUERY_WAIT + self.SLACK)

    def test_a_query_that_never_answers_stops_the_job_after_the_query_wait(self) -> None:
        entered = self.watch(self.after_the_first_look(lambda: self.release.wait(60) and IntegrityTask()))
        when, reason = self.stopped[0]
        self.assertEqual("the state of the NovaVault Local Integrity task took over 0.5 s to read", reason)
        self.assertLess(when - entered, self.POLL + self.QUERY_WAIT + self.SLACK)

    def test_the_time_limit_holds_while_a_query_hangs(self) -> None:
        limit = timedelta(seconds=1)
        entered = self.watch(self.after_the_first_look(lambda: self.release.wait(60) and IntegrityTask()),
                             limit=limit, query_wait=60)
        when, reason = self.stopped[0]
        self.assertEqual("it passed its 0:00:01 time limit", reason)
        self.assertLess(when - entered, limit.total_seconds() + self.SLACK)

    def test_an_unexpected_watchdog_error_stops_the_job_instead_of_ending_the_watchdog(self) -> None:
        def broken() -> IntegrityTask:
            raise KeyError("State")
        self.watch(self.after_the_first_look(broken))
        self.assertIn("the watchdog failed reading the NovaVault Local Integrity task: KeyError('State')",
                      self.stopped[0][1])

    def test_a_watchdog_that_fails_outside_the_query_still_stops_the_job(self) -> None:
        class Unprintable(Exception):
            def __repr__(self) -> str:
                raise ValueError("can't describe this error")

        def broken() -> IntegrityTask:
            raise Unprintable()
        self.watch(self.after_the_first_look(broken))
        self.assertEqual("the watchdog failed: ValueError(\"can't describe this error\")", self.stopped[0][1])

    def test_a_stop_that_fails_still_ends_the_process(self) -> None:
        exits: list[int] = []
        ended = threading.Event()

        def failing_stop(reason: str) -> None:
            raise RuntimeError("couldn't write anywhere")

        def recorded_exit(code: int) -> None:
            exits.append(code)
            ended.set()
        told = io.StringIO()
        with mock.patch.object(nosa_lock, "_exit", recorded_exit), contextlib.redirect_stderr(told):
            with nosa_lock.held(self.vault, "nightly", NOW, lambda v: IntegrityTask(), limit=timedelta(seconds=0.05),
                                stop=failing_stop, poll_seconds=self.POLL):
                self.assertTrue(ended.wait(30))
        self.assertEqual([3], exits)
        self.assertIn("couldn't stop NOSA's job cleanly (RuntimeError(\"couldn't write anywhere\"))", told.getvalue())
        self.assertIn("The reason was: it passed its 0:00:00.050000 time limit", told.getvalue())


@unittest.skipUnless(sys.platform == "win32", "Job Objects are Windows-only")
class JobObjectTests(unittest.TestCase):
    """A real child holds the lock with the default stop and starts a grandchild; the grandchild must end with it."""
    SYNCHRONIZE, PROCESS_TERMINATE, WAIT_OBJECT_0 = 0x00100000, 0x0001, 0

    def setUp(self) -> None:
        import ctypes
        from ctypes import wintypes
        self.vault = Path(tempfile.mkdtemp())
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel32.OpenProcess.restype = wintypes.HANDLE
        self.kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self.kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self.kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    HOLDING = ("import subprocess, sys, time; from datetime import timedelta; from pathlib import Path; "
               "import nosa_lock\n"
               "try:\n"
               "    lock = nosa_lock.held(Path(sys.argv[1]), 'auto run', integrity=lambda v: nosa_lock.IntegrityTask(), "
               "limit=timedelta(seconds=float(sys.argv[2]))); lock.__enter__()\n"
               "except nosa_lock.Busy as exc:\n"
               "    print('refused', exc, flush=True); sys.exit(4)\n"
               "grandchild = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
               "print(grandchild.pid, flush=True); time.sleep(600)")

    def test_the_jobs_programs_end_when_it_is_stopped_or_killed(self) -> None:
        self.assert_no_program_outlives_the_job(sys.executable)

    def test_a_venv_launcher_in_front_ends_the_programs_too_or_the_job_never_starts(self) -> None:
        # Scripts\python.exe in a venv starts the real interpreter in a Job Object of its own; KEI2ND runs this way.
        import venv
        folder = Path(tempfile.mkdtemp()) / "venv"
        venv.create(folder, with_pip=False)
        self.assert_no_program_outlives_the_job(str(folder / "Scripts" / "python.exe"))

    def assert_no_program_outlives_the_job(self, python: str) -> None:
        for how, limit in (("stopped", "5"), ("killed", "600")):
            with self.subTest(how):
                vault = self.vault / Path(python).parent.name / how
                child = subprocess.Popen([python, "-c", self.HOLDING, str(vault), limit], cwd=REPO,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    said = child.stdout.readline()
                    if said.startswith("refused"):
                        self.assertIn("would run outside its Job Object", said)
                        self.assertEqual(4, child.wait(60))
                        continue
                    grandchild = self.kernel32.OpenProcess(self.SYNCHRONIZE | self.PROCESS_TERMINATE, False,
                                                           int(said))
                    self.assertTrue(grandchild, "couldn't open the grandchild")
                    if how == "killed":
                        child.kill()
                    child.wait(60)
                    ended = self.kernel32.WaitForSingleObject(grandchild, 15_000) == self.WAIT_OBJECT_0
                    if not ended:
                        self.kernel32.TerminateProcess(grandchild, 1)
                    self.kernel32.CloseHandle(grandchild)
                    self.assertTrue(ended, f"the grandchild outlived a {how} job")
                    if how == "stopped":
                        self.assertEqual(3, child.returncode)
                        self.assertIn("passed its 0:00:05 time limit", child.stderr.read())
                finally:
                    child.kill()
                    child.wait(30)
                    child.stdout.close()
                    child.stderr.close()

    def test_the_job_doesnt_start_when_a_started_program_would_be_outside_its_job_object(self) -> None:
        refusing = ("import nosa_lock\n"
                    "try:\n"
                    "    nosa_lock._end_children_with_this_process(lambda job: False)\n"
                    "except nosa_lock.Busy as exc:\n"
                    "    print(exc)")
        said = subprocess.run([sys.executable, "-c", refusing], cwd=REPO, capture_output=True, text=True, timeout=60)
        self.assertIn("a program this job starts would run outside its Job Object", said.stdout)

    def test_a_python_started_from_inside_the_job_is_in_it(self) -> None:
        checking = ("import nosa_lock\n"
                    "nosa_lock._end_children_with_this_process()\n"
                    "print(nosa_lock._a_started_python_is_inside(nosa_lock._kill_on_close_job))")
        said = subprocess.run([sys.executable, "-c", checking], cwd=REPO, capture_output=True, text=True, timeout=60)
        self.assertEqual("True", said.stdout.strip(), said.stderr)


@unittest.skipUnless(sys.platform == "win32", "the schedule scripts are Windows PowerShell")
class SchedulePythonTests(unittest.TestCase):
    """scripts\\nosa_python.ps1 refuses, at scheduling time, a Python whose started programs NOSA can't contain."""

    def resolve(self, python: str) -> subprocess.CompletedProcess:
        script = f". '{REPO / 'scripts' / 'nosa_python.ps1'}'; Resolve-NosaPython '{REPO}' '{python}'"
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                              capture_output=True, text=True, timeout=120)

    def test_a_python_that_passes_the_job_object_check_is_used(self) -> None:
        done = self.resolve(sys.executable)
        self.assertEqual(0, done.returncode, done.stdout + done.stderr)
        self.assertEqual(str(Path(sys.executable).resolve()).lower(), done.stdout.strip().lower())

    def test_a_python_that_fails_it_is_refused_with_the_reason(self) -> None:
        # Stands in for the Store Python: `-m pytest --version` works, NOSA's `-c` check refuses. (Only %1 is
        # read: cmd can't compare the quoted check code in %2.)
        refusing = Path(tempfile.mkdtemp()) / "python.cmd"
        refusing.write_bytes(b'@echo off\r\nif "%1"=="-m" exit /b 0\r\n'
                             b'echo nosa_lock.Busy: a stand-in refusal 1>&2\r\nexit /b 1\r\n')
        done = self.resolve(str(refusing))
        self.assertNotEqual(0, done.returncode)
        self.assertIn("NOSA can't run with", done.stdout + done.stderr)
        self.assertIn("a stand-in refusal", done.stdout + done.stderr)


class OutsideJobObjectReasonTests(unittest.TestCase):
    def test_the_microsoft_store_python_is_named_with_the_way_out(self) -> None:
        store = (r"C:\Users\k\AppData\Local\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0"
                 r"\python.exe")
        reason = nosa_lock.outside_job_object_reason(r"C:\NosaTest\venv\Scripts\python.exe", store)
        self.assertIn("would run outside its Job Object", reason)
        self.assertIn("Microsoft Store Python: install Python from python.org", reason)

    def test_any_other_python_gets_the_plain_reason(self) -> None:
        plain = r"C:\Users\k\AppData\Local\Programs\Python\Python313\python.exe"
        self.assertNotIn("Store", nosa_lock.outside_job_object_reason(plain, plain))


class ReadTaskTests(unittest.TestCase):
    def setUp(self) -> None:
        self.vault = Path(tempfile.mkdtemp())

    def read(self, stdout: str, returncode: int = 0) -> IntegrityTask:
        def run(*args, **kwargs) -> subprocess.CompletedProcess:  # noqa: ANN002, ANN003
            return subprocess.CompletedProcess(args, returncode, stdout, "")
        return nosa_lock.integrity_task(self.vault, run, windows=True)

    def test_state_and_next_run_are_read(self) -> None:
        self.assertEqual(IntegrityTask(False, datetime(2026, 12, 15, 2, 30)), self.read("Ready|2026-12-15T02:30:00\n"))
        self.assertEqual(IntegrityTask(True, None), self.read("Running|"))

    def test_any_state_but_running_or_ready_with_a_next_run_blocks_the_job(self) -> None:
        cases = {"Ready|": "no next run time it could read ('')",
                 "Ready|   \n": "no next run time it could read ('')",
                 "Queued|2026-12-15T02:30:00": "task is Queued, not Ready",
                 "Disabled|2026-12-15T02:30:00": "task is Disabled, not Ready",
                 "Unknown|": "task is Unknown, not Ready",
                 "Paused|2026-12-15T02:30:00": "task is Paused, not Ready",
                 "ready|2026-12-15T02:30:00": "task is ready, not Ready"}
        for stdout, why in cases.items():
            with self.subTest(stdout), self.assertRaises(nosa_lock.Busy) as refused:
                self.read(stdout)
            self.assertIn(why, str(refused.exception))

    def test_a_task_windows_doesnt_show_or_a_failed_read_blocks_the_job(self) -> None:
        for stdout, code in (("missing|", 0), ("", 0), ("Ready|", 1), ("Ready|tomorrow", 0)):
            with self.assertRaises(nosa_lock.Busy, msg=stdout):
                self.read(stdout, code)

        def broken(*args, **kwargs) -> subprocess.CompletedProcess:  # noqa: ANN002, ANN003
            raise OSError("powershell.exe not found")
        with self.assertRaises(nosa_lock.Busy):
            nosa_lock.integrity_task(self.vault, broken, windows=True)

    def test_a_pc_without_the_task_says_so_in_the_policy_and_other_systems_skip_the_check(self) -> None:
        def unused(*args, **kwargs) -> subprocess.CompletedProcess:  # noqa: ANN002, ANN003
            raise AssertionError("asked Windows when it shouldn't have")
        self.assertEqual(IntegrityTask(), nosa_lock.integrity_task(self.vault, unused, windows=False))
        (self.vault / "auto").mkdir()
        (self.vault / "auto" / "policy.json").write_text(json.dumps({"integrity_task": "absent"}), encoding="utf-8")
        self.assertEqual(IntegrityTask(), nosa_lock.integrity_task(self.vault, unused, windows=True))


if __name__ == "__main__":
    unittest.main()
