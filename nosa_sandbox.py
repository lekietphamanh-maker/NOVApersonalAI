"""NOSA's sandbox gate for auto mode: what does a change do once it's installed and running?

The change runs in a Docker container with no network at all, twice: once as the code was before (the base) and once
with the change. Both runs install any new packages from wheels (downloaded first, binary only, so no package code runs
while fetching), import every changed module and run the tests named after it. A Python audit hook (sitecustomize, so
child Pythons get it too) writes down every network attempt, program started, file written and file deleted outside
the work folder; `docker diff` adds files written by anything that isn't Python. The gate fails on anything the
change does that the base didn't:

- any network attempt (host or address), even one that failed because there was no network
- a program started that the base never started
- a write or delete outside the work folder and /tmp

What it can't promise: code that waits days, or checks whether it's in a container, can behave until it's out. The
network allow list (nosa_egress.py) is the guard for after install; this gate catches what shows up at once.

The container image (Nova's requirements installed) is built once per requirements.txt and tagged with its hash.
No Docker, no gate: the judge fails, and the change stays a proposal for you.
"""
from __future__ import annotations

import hashlib
import io
import re
import shutil
import subprocess
import tarfile
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

BASE_IMAGE = "python:3.12-slim"
IMAGE_PREFIX = "nosa-sandbox"
RUN_TIMEOUT_SECONDS = 15 * 60
BUILD_TIMEOUT_SECONDS = 60 * 60
SAFE_FOLDERS = ("/work", "/tmp", "/out", "/dev", "/proc", "/root/.cache")
# pip itself fills site-packages and /usr/local/bin when a new package is installed; the hook still sees Python code
# writing there at run time.
DIFF_IGNORED = re.compile(r"^(/work|/tmp|/out|/root/\.cache|/root$|/usr/local/lib/python3\.\d+/site-packages|/usr/local/bin)")

PROBE = r'''
import os, sys
_fd = os.open("/out/events.txt", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
_SAFE = %(safe)r
_seen = set()

def _note(kind, detail):
    key = kind + "\t" + str(detail)[:200]
    if key not in _seen:
        _seen.add(key)
        os.write(_fd, (key.replace("\n", " ") + "\n").encode("utf-8", "replace"))

def _outside(path):
    try:
        path = os.path.abspath(os.fsdecode(path))
    except Exception:
        return False
    return not path.startswith(_SAFE)

def _hook(event, args):
    try:
        if event == "socket.connect":
            _note("network", args[1][0] if isinstance(args[1], tuple) else args[1])
        elif event == "socket.getaddrinfo":
            _note("network", args[0])
        elif event in ("subprocess.Popen", "os.exec", "os.posix_spawn", "os.spawn"):
            _note("program", os.path.basename(os.fsdecode(args[0] if not isinstance(args[0], (list, tuple)) else args[0][0])))
        elif event == "os.system":
            _note("program", str(args[0]).split()[0] if str(args[0]).split() else "")
        elif event == "open" and isinstance(args[0], (str, bytes)):
            mode, flags = args[1] or "", args[2] or 0
            if (any(c in mode for c in "wax+") or flags & (os.O_WRONLY | os.O_RDWR)) and _outside(args[0]):
                _note("write", os.path.abspath(os.fsdecode(args[0])))
        elif event in ("os.remove", "os.rmdir", "shutil.rmtree", "os.rename"):
            if _outside(args[0]):
                _note("delete", os.path.abspath(os.fsdecode(args[0])))
    except Exception:
        pass

sys.addaudithook(_hook)
'''

RUN = r'''
set -u
cd /work
if [ -s /wheels/new.txt ]; then PYTHONPATH= pip install -q --no-index --find-links /wheels -r /wheels/new.txt > /out/install.txt 2>&1; fi
python - "$@" <<'EOF' > /out/import.txt 2>&1
import importlib, sys
sys.path.insert(0, "/work")
for name in sys.argv[1:]:
    try:
        importlib.import_module(name)
    except BaseException as exc:
        print(name, "failed:", exc.__class__.__name__, exc)
EOF
for t in $NOSA_TESTS; do [ -f "$t" ] && timeout 600 python -m pytest -q -x -p no:cacheprovider "$t" > /out/tests.txt 2>&1; done
exit 0
'''


@dataclass(frozen=True)
class Behaviour:
    events: frozenset[str]  # "kind\tdetail"
    diff: frozenset[str]  # paths docker diff saw added or changed outside the work folder

    def new_since(self, base: "Behaviour") -> list[str]:
        found = [event.replace("\t", ": ", 1) for event in sorted(self.events - base.events)]
        found += [f"file (not from Python): {path}" for path in sorted(self.diff - base.diff)]
        return found


def docker_ready() -> str:
    """"" when Docker can run Linux containers here, else why not."""
    try:
        done = subprocess.run(["docker", "info", "--format", "{{.OSType}}"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return "Docker isn't installed"
    if done.returncode != 0:
        return "Docker isn't running"
    return "" if done.stdout.strip() == "linux" else "Docker runs Windows containers; switch it to Linux containers"


def image_for(requirements: str) -> str:
    return f"{IMAGE_PREFIX}:{hashlib.sha256(requirements.encode()).hexdigest()[:16]}"


def ensure_image(requirements: str) -> str:
    """The base image with these requirements installed, built once (network on: these are the live Nova's own)."""
    tag = image_for(requirements)
    if subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode == 0:
        return tag
    with tempfile.TemporaryDirectory(prefix="nosa-image-") as folder:
        Path(folder, "requirements.txt").write_text(requirements, encoding="utf-8")
        Path(folder, "Dockerfile").write_text(
            f"FROM {BASE_IMAGE}\nCOPY requirements.txt /requirements.txt\n"
            "RUN pip install -q --no-cache-dir -r /requirements.txt\n", encoding="utf-8")
        done = subprocess.run(["docker", "build", "-q", "-t", tag, folder], capture_output=True, text=True,
                              timeout=BUILD_TIMEOUT_SECONDS)
    if done.returncode != 0:
        raise RuntimeError(f"building the sandbox image failed: {(done.stderr or done.stdout).strip()[-300:]}")
    return tag


def requirement_lines(text: str) -> set[str]:
    return {line.split("#")[0].strip() for line in text.splitlines() if line.split("#")[0].strip()}


def fetch_wheels(lines: list[str], target: Path) -> None:
    """Downloads binary wheels only (an sdist would run its build code just to be fetched)."""
    (target / "new.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if not lines:
        return
    done = subprocess.run(["docker", "run", "--rm", "-v", f"{target}:/wheels", BASE_IMAGE, "pip", "download", "-q",
                           "--only-binary=:all:", "-d", "/wheels", "-r", "/wheels/new.txt"],
                          capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS)
    if done.returncode != 0:
        raise RuntimeError("a new package has no wheel for Linux, or couldn't be fetched: "
                           f"{(done.stderr or done.stdout).strip()[-300:]}")


def run_in_sandbox(code: Path, image: str, wheels: Path, modules: list[str], tests: list[str]) -> Behaviour:
    """One run with no network. `code` is a copy the container may change."""
    with tempfile.TemporaryDirectory(prefix="nosa-out-", ignore_cleanup_errors=True) as out, \
            tempfile.TemporaryDirectory(prefix="nosa-probe-") as probe:
        Path(probe, "sitecustomize.py").write_text(PROBE % {"safe": SAFE_FOLDERS}, encoding="utf-8")
        Path(probe, "run.sh").write_text(RUN, encoding="utf-8", newline="\n")
        name = f"nosa-sandbox-{uuid.uuid4().hex[:12]}"
        command = ["docker", "run", "--name", name, "--network", "none", "--memory", "4g", "--pids-limit", "512",
                   "-e", "PYTHONPATH=/nosa", "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "ALFRED_DATA_DIR=/tmp/nova-data", "-e", f"NOSA_TESTS={' '.join(tests)}",
                   "-v", f"{code}:/work", "-v", f"{wheels}:/wheels:ro", "-v", f"{probe}:/nosa:ro", "-v", f"{out}:/out",
                   image, "sh", "/nosa/run.sh", *modules]
        try:
            subprocess.run(command, capture_output=True, timeout=RUN_TIMEOUT_SECONDS)
            diff = subprocess.run(["docker", "diff", name], capture_output=True, text=True).stdout
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"the sandbox run took over {RUN_TIMEOUT_SECONDS // 60} minutes") from exc
        finally:
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        try:
            events = Path(out, "events.txt").read_text(encoding="utf-8").splitlines()
        except OSError:
            events = []
    return Behaviour(frozenset(event for event in events if event), frozenset(written_outside(diff)))


def written_outside(diff: str) -> set[str]:
    """Paths `docker diff` saw added or changed outside the ignored folders. A folder marked changed only because
    something inside it changed is left out: the thing inside is listed itself."""
    paths = [line[2:].strip() for line in diff.splitlines() if line[:1] in "AC"]
    return {path for path in paths if not DIFF_IGNORED.match(path)
            and not any(other.startswith(path.rstrip("/") + "/") for other in paths)}


def modules_and_tests(changed: list[str]) -> tuple[list[str], list[str]]:
    python = [name for name in changed if name.endswith(".py") and not name.startswith("tests/")]
    modules = [name[:-3].replace("/", ".") for name in python if not name.endswith("__init__.py")]
    tests = [f"tests/test_{Path(name).stem}.py" for name in python]
    return modules, tests


def compare(base_code: Path, change_code: Path, changed: list[str]) -> tuple[bool, str]:
    """Runs the base and the change and reports what's new. Both folders are throwaway copies."""
    why_not = docker_ready()
    if why_not:
        return False, f"sandbox not available: {why_not}"
    base_requirements = _read(base_code / "requirements.txt")
    new_lines = sorted(requirement_lines(_read(change_code / "requirements.txt")) - requirement_lines(base_requirements))
    modules, tests = modules_and_tests(changed)
    if not modules and not new_lines:
        return True, "nothing that runs changed"
    image = ensure_image(base_requirements)
    with tempfile.TemporaryDirectory(prefix="nosa-wheels-") as no_wheels, \
            tempfile.TemporaryDirectory(prefix="nosa-wheels-", ignore_cleanup_errors=True) as wheels:
        Path(no_wheels, "new.txt").write_text("", encoding="utf-8")
        fetch_wheels(new_lines, Path(wheels))
        base = run_in_sandbox(base_code, image, Path(no_wheels), modules, tests)
        after = run_in_sandbox(change_code, image, Path(wheels), modules, tests)
    found = after.new_since(base)
    if found:
        return False, "new behaviour: " + "; ".join(found[:6])
    return True, f"no new network, programs or writes ({len(modules)} module(s), {len(new_lines)} new package(s))"


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def sandbox_judge(folder: Path, changed: list[str]) -> tuple[bool, str]:
    """A nosa_judges.Judge: the base is the worktree's HEAD, the change is what's staged on top of it."""
    with tempfile.TemporaryDirectory(prefix="nosa-sandbox-", ignore_cleanup_errors=True) as scratch:
        base, change = Path(scratch) / "base", Path(scratch) / "change"
        base.mkdir()
        archive = subprocess.run(["git", "-C", str(folder), "archive", "HEAD"], capture_output=True, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(base, filter="data")
        shutil.copytree(folder, change, ignore=shutil.ignore_patterns(".git", ".nosa_source"))
        return compare(base, change, changed)
