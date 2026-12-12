"""NOSA's Vault: dated backups of Nova's data folder, the locked-test fingerprint that self-coding is judged
against, and a restore drill that proves a backup really comes back.

A backup is one zip with a MANIFEST.json (each file's SHA-256, what was skipped and why, the code version). SQLite
files go in through SQLite's own backup, so a busy database is copied whole. Downloads that come back by themselves
(speech models, voices, browser profiles, offline maps) and secrets stay out: the Vault may live on another PC."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import tempfile
import zipfile
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

MANIFEST = "MANIFEST.json"
LOCK_FILE = "locked_tests.json"
NAME_PREFIX = "nova-"
KEEP_BACKUPS = 14
MAX_FILE_BYTES = 200 * 1024 * 1024
# Folders Nova downloads again on its own, the Vault itself, and keys that are made fresh on another PC.
SKIPPED_FOLDERS = frozenset({"whisper", "piper", "kokoro", "hud-browser", "apps-browser", "apps", "knowledge",
                             "satellite", "obsidian-skills", "tls", "vault", "__pycache__"})
SECRET_FILES = frozenset({"phone_token.txt", "gnews_api_key"})
SQLITE_SIDE_FILES = ("-wal", "-shm", "-journal")
LOCKED_FOLDERS = ("tests",)


@dataclass
class DrillResult:
    ok: bool
    backup: Path | None
    files: int = 0
    problems: list[str] = field(default_factory=list)

    def line(self) -> str:
        if self.ok:
            return f"Restore drill passed: {self.files} files came back whole from {self.backup.name}."
        return "Restore drill failed: " + "; ".join(self.problems[:3]) + (" …" if len(self.problems) > 3 else "")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _skip_reason(relative: Path, path: Path) -> str:
    if any(part in SKIPPED_FOLDERS for part in relative.parts[:-1]):
        return "downloads again or stays on this PC"
    if relative.name in SECRET_FILES:
        return "secret"
    if relative.name.endswith(SQLITE_SIDE_FILES):
        return "part of a database copied whole"
    if path.stat().st_size > MAX_FILE_BYTES:
        return "too big"
    return ""


def _sqlite_copy(source: Path, target: Path) -> None:
    with closing(sqlite3.connect(source)) as reader, closing(sqlite3.connect(target)) as writer:
        reader.backup(writer)  # closed at once: Windows can't zip or delete a file that is still open


def code_version(repo: Path) -> str:
    try:
        done = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def back_up(data_dir: Path, vault_dir: Path, repo: Path | None = None, now: datetime | None = None,
            keep: int = KEEP_BACKUPS) -> Path:
    """Writes one dated backup into `vault_dir` and keeps the newest `keep`. Returns the zip's path."""
    vault_dir.mkdir(parents=True, exist_ok=True)
    when = (now or datetime.now()).replace(microsecond=0)
    while (vault_dir / f"{NAME_PREFIX}{when:%Y%m%d-%H%M%S}.zip").exists():
        when += timedelta(seconds=1)  # two backups in one second: names stay unique and in order
    stamp = f"{when:%Y%m%d-%H%M%S}"
    target = vault_dir / f"{NAME_PREFIX}{stamp}.zip"
    files: dict[str, str] = {}
    skipped: dict[str, str] = {}
    partial = target.with_suffix(".part")
    with tempfile.TemporaryDirectory() as scratch, zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(p for p in data_dir.rglob("*") if p.is_file()):
            relative = path.relative_to(data_dir)
            name = relative.as_posix()
            if vault_dir in path.parents:
                continue
            reason = _skip_reason(relative, path)
            if reason:
                skipped[name] = reason
                continue
            source = path
            if path.suffix in (".sqlite3", ".sqlite", ".db"):
                source = Path(scratch) / f"{len(files)}.sqlite3"
                _sqlite_copy(path, source)
            files[name] = sha256_file(source)
            archive.write(source, name)
        manifest = {"created": stamp, "files": files, "skipped": skipped,
                    "code": code_version(repo) if repo else ""}
        archive.writestr(MANIFEST, json.dumps(manifest, indent=1))
    partial.replace(target)
    prune(vault_dir, keep)
    return target


def backups(vault_dir: Path) -> list[Path]:
    """Newest first."""
    return sorted(vault_dir.glob(f"{NAME_PREFIX}*.zip"), reverse=True) if vault_dir.is_dir() else []


def prune(vault_dir: Path, keep: int = KEEP_BACKUPS) -> list[Path]:
    removed = backups(vault_dir)[max(1, keep):]
    for old in removed:
        old.unlink(missing_ok=True)
    return removed


def read_manifest(backup: Path) -> dict:
    with zipfile.ZipFile(backup) as archive:
        return json.loads(archive.read(MANIFEST))


def restore(backup: Path, target: Path) -> list[str]:
    """Unpacks a backup into an empty `target` and checks every file against the manifest. Returns the problems
    ([] when every file came back whole). Never overwrites: a folder with files in it is refused."""
    if target.exists() and any(target.iterdir()):
        raise ValueError(f"{target} is not empty: restore into an empty folder")
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    manifest = read_manifest(backup)
    problems: list[str] = []
    with zipfile.ZipFile(backup) as archive:
        for name, expected in manifest["files"].items():
            destination = (root / name).resolve()
            if root not in destination.parents:
                problems.append(f"{name}: points outside the restore folder")
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                destination.write_bytes(archive.read(name))
            except KeyError:
                problems.append(f"{name}: missing from the backup")
                continue
            if sha256_file(destination) != expected:
                problems.append(f"{name}: changed since it was backed up")
    return problems


def _database_problems(folder: Path) -> list[str]:
    problems = []
    for database in folder.rglob("*.sqlite3"):
        try:
            with closing(sqlite3.connect(database)) as connection:
                verdict = connection.execute("PRAGMA integrity_check").fetchone()[0]
        except sqlite3.Error as exc:
            verdict = str(exc)
        if verdict != "ok":
            problems.append(f"{database.name}: {verdict}")
    return problems


def drill(data_dir: Path, vault_dir: Path, repo: Path | None = None) -> DrillResult:
    """A fresh backup, restored into a throwaway folder, every file and database checked."""
    try:
        backup = back_up(data_dir, vault_dir, repo)
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as exc:
        return DrillResult(False, None, problems=[f"backup failed: {exc}"])
    return check_backup(backup)


def check_backup(backup: Path) -> DrillResult:
    """Restores `backup` into a throwaway folder and checks every file and database (the Vault PC's nightly drill on
    the newest backup the main PC sent)."""
    with tempfile.TemporaryDirectory() as scratch:
        restored = Path(scratch) / "restored"
        try:
            problems = restore(backup, restored) + _database_problems(restored)
        except (OSError, ValueError, zipfile.BadZipFile, KeyError) as exc:
            return DrillResult(False, backup, problems=[f"restore failed: {exc}"])
        count = len(read_manifest(backup)["files"])
    return DrillResult(not problems, backup, count, problems)


def line_ending_neutral_sha256(path: Path) -> str:
    """CRLF read as LF: git on Windows can check the same commit out with either (a worktree vs the checkout it came
    from), and that must not count as a changed test. Any other byte still does."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def locked_fingerprint(repo: Path) -> dict[str, str]:
    """SHA-256 of every file under the locked folders (the tests and golden conversations self-coding is judged by)."""
    found: dict[str, str] = {}
    for folder in LOCKED_FOLDERS:
        for path in sorted((repo / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                found[path.relative_to(repo).as_posix()] = line_ending_neutral_sha256(path)
    return found


def lock_tests(repo: Path, vault_dir: Path) -> int:
    """The owner's "lock the tests as they are now". Returns how many files the lock covers."""
    vault_dir.mkdir(parents=True, exist_ok=True)
    fingerprint = locked_fingerprint(repo)
    (vault_dir / LOCK_FILE).write_text(json.dumps({"code": code_version(repo), "files": fingerprint}, indent=1),
                                       encoding="utf-8")
    return len(fingerprint)


def lock_changes(repo: Path, vault_dir: Path) -> list[str]:
    """What differs from the lock: 'changed: x', 'added: y', 'removed: z'. No lock yet reads as one problem."""
    try:
        locked = json.loads((vault_dir / LOCK_FILE).read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError):
        return ["no test lock yet"]
    now = locked_fingerprint(repo)
    return ([f"changed: {name}" for name in sorted(locked) if name in now and now[name] != locked[name]]
            + [f"added: {name}" for name in sorted(now.keys() - locked.keys())]
            + [f"removed: {name}" for name in sorted(locked.keys() - now.keys())])


def main(argv: list[str] | None = None) -> int:
    """For the spare laptop and self-coding: `python nosa_vault.py lock|check <repo> <vault>` and
    `python nosa_vault.py backup|drill <data> <vault>`. Exit 1 when a check or the drill finds a problem."""
    import argparse
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("job", choices=("backup", "drill", "lock", "check"))
    parser.add_argument("source", type=Path, help="Nova's data folder (backup, drill) or the code checkout (lock, check)")
    parser.add_argument("vault", type=Path)
    options = parser.parse_args(argv)
    if options.job == "backup":
        print(back_up(options.source, options.vault))
        return 0
    if options.job == "drill":
        result = drill(options.source, options.vault)
        print(result.line())
        return 0 if result.ok else 1
    if options.job == "lock":
        print(f"Locked {lock_tests(options.source, options.vault)} test files.")
        return 0
    changes = lock_changes(options.source, options.vault)
    print("\n".join(changes) or "The tests match the lock.")
    return 1 if changes else 0


if __name__ == "__main__":
    raise SystemExit(main())
