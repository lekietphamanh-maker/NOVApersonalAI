"""NOSA's license gate: what auto mode may take from someone else's code.

- MIT, Apache-2.0, BSD-2/3-Clause, ISC, 0BSD and the Unlicense: code may be copied. The change must credit the source
  (a line naming its URL in each file that uses it), and NOSA itself adds the license text to licenses/ when the
  change goes in (self-coding can't write there).
- Anything else (GPL, AGPL, no license at all, unknown): ideas only. The change may not contain the source's code:
  any COPY_WINDOW lines in a row matching the source (spacing ignored) fails the gate.

The source is fetched at one pinned commit into a scratch folder, never into a checkout, and only read.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

COPY_ALLOWED = {"MIT", "APACHE-2.0", "BSD-2-CLAUSE", "BSD-3-CLAUSE", "ISC", "0BSD", "UNLICENSE"}
COPY_WINDOW = 6
MIN_LINE_CHARS = 12  # shorter lines ("return x", "}") match by accident
SOURCE_SUFFIXES = {".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".css", ".html", ".go", ".rs", ".java", ".c", ".cpp", ".h"}
LICENSE_NAMES = ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING", "LICENCE", "UNLICENSE")


@dataclass(frozen=True)
class Source:
    url: str  # https://github.com/owner/repo
    commit: str
    spdx: str  # as GitHub reports it ("MIT", "GPL-3.0", "NOASSERTION", "" when none)

    @property
    def may_copy(self) -> bool:
        return self.spdx.upper() in COPY_ALLOWED

    @property
    def name(self) -> str:
        """owner-repo, safe as a file name whatever the URL holds (a Windows path, "..", odd characters)."""
        parts = [part for part in re.split(r"[/\\]+", self.url) if part.strip(".")]
        return re.sub(r"[^\w.-]+", "-", "-".join(parts[-2:])).strip("-.") or "source"

    def license_file(self) -> str:
        return f"licenses/{self.name}-{self.spdx}.txt"

    def rule(self) -> str:
        if self.may_copy:
            return f"{self.spdx}: code may be copied, with a line crediting {self.url} in each file that uses it"
        return f"{self.spdx or 'no license'}: ideas only, write Nova's own code; copying its code is refused"


def _normal(line: str) -> str:
    return re.sub(r"\s+", " ", line).strip()


def code_lines(text: str) -> list[str]:
    return [line for line in map(_normal, text.splitlines()) if len(line) >= MIN_LINE_CHARS]


def source_windows(source_folder: Path) -> set[tuple[str, ...]]:
    windows: set[tuple[str, ...]] = set()
    for path in source_folder.rglob("*"):
        if path.suffix not in SOURCE_SUFFIXES or ".git" in path.parts or not path.is_file():
            continue
        try:
            lines = code_lines(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        windows.update(tuple(lines[i:i + COPY_WINDOW]) for i in range(len(lines) - COPY_WINDOW + 1))
    return windows


def copied_from(added_text: str, windows: set[tuple[str, ...]]) -> list[str]:
    """The first line of each run of COPY_WINDOW added lines that matches the source."""
    lines = code_lines(added_text)
    return [lines[i] for i in range(len(lines) - COPY_WINDOW + 1) if tuple(lines[i:i + COPY_WINDOW]) in windows]


def files_missing_credit(added_by_file: dict[str, str], source: Source, windows: set[tuple[str, ...]]) -> list[str]:
    """Files whose added code matches the source but that never name its URL."""
    return [name for name, added in added_by_file.items()
            if copied_from(added, windows) and source.url.rstrip("/") not in added]


def added_by_file(diff: str) -> dict[str, str]:
    files: dict[str, list[str]] = {}
    current = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else ""
        elif line.startswith("+") and current:
            files.setdefault(current, []).append(line[1:])
    return {name: "\n".join(lines) for name, lines in files.items()}


def judge_against(diff: str, source: Source, source_folder: Path) -> tuple[bool, str]:
    windows = source_windows(source_folder)
    added = added_by_file(diff)
    if not source.may_copy:
        copied = [line for text in added.values() for line in copied_from(text, windows)]
        if copied:
            return False, f"copies code from {source.url} ({source.rule()}): {copied[0][:80]}"
        return True, f"no code copied from {source.url} ({source.spdx or 'no license'}, ideas only)"
    missing = files_missing_credit(added, source, windows)
    if missing:
        return False, f"copies {source.spdx} code from {source.url} without crediting it in {', '.join(missing[:3])}"
    return True, f"{source.spdx} code from {source.url} is credited; NOSA adds {source.license_file()} when it goes in"


def license_judge(source: Source, source_folder: Path):  # noqa: ANN201 - a nosa_judges.Judge
    import subprocess

    def judge(folder: Path, changed: list[str]) -> tuple[bool, str]:
        if any(name.startswith("licenses/") for name in changed):
            return False, "self-coding may not write licenses/ (NOSA adds the license itself)"
        diff = subprocess.run(["git", "-C", str(folder), "diff", "--cached"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace").stdout
        return judge_against(diff, source, source_folder)
    return judge


def license_text(source_folder: Path) -> str:
    for name in LICENSE_NAMES:
        path = source_folder / name
        if path.is_file():
            return path.read_text(encoding="utf-8", errors="replace")
    return ""


def record_license(checkout: Path, source: Source, source_folder: Path) -> Path | None:
    """Writes the source's license into licenses/ (NOSA's step, after the judges). None when nothing was copied."""
    if not source.may_copy:
        return None
    text = license_text(source_folder)
    target = checkout / source.license_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"Source: {source.url} at {source.commit}\n\n{text}", encoding="utf-8")
    return target
