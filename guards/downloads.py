"""Verified downloads: a pinned SHA-256 for files that never change, a safe unzip for every archive, and a
Windows signature check for installers whose address always serves the newest version (no fixed hash)."""
from __future__ import annotations

import hashlib
import subprocess
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Callable

MAX_UNPACKED_BYTES = 2_000_000_000  # no program bundle Nova fetches is near this; a zip bomb is


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def check_sha256(path: Path, expected: str, label: str) -> None:
    """Raises OSError (and deletes the file) when it isn't the file Nova pinned."""
    if sha256_of(path) != expected.lower():
        path.unlink(missing_ok=True)
        raise OSError(f"the {label} download isn't the file Nova expects (its checksum differs); nothing was installed")


def _unsafe_member(name: str) -> bool:
    posix, windows = PurePosixPath(name), PureWindowsPath(name)
    return (posix.is_absolute() or windows.is_absolute() or bool(windows.drive)
            or ".." in posix.parts or ".." in windows.parts)


def safe_unzip(archive: Path, destination: Path, max_bytes: int = MAX_UNPACKED_BYTES) -> None:
    """Unzips only members that stay inside destination, and refuses archives that unpack bigger than max_bytes."""
    with zipfile.ZipFile(archive) as bundle:
        members = bundle.infolist()
        bad = next((member.filename for member in members if _unsafe_member(member.filename)), None)
        if bad is not None:
            raise OSError(f"the archive has a file that would land outside its folder ({bad[:80]}); nothing was unpacked")
        if sum(member.file_size for member in members) > max_bytes:
            raise OSError("the archive unpacks far bigger than it should; nothing was unpacked")
        bundle.extractall(destination)


def signed_by(path: Path, publisher: str, run: Callable[..., Any] = subprocess.run) -> bool:
    """Windows: the file carries a valid Authenticode signature whose signer names publisher."""
    script = ("$s = Get-AuthenticodeSignature -LiteralPath $args[0]; "
              "if ($s.Status -eq 'Valid') { $s.SignerCertificate.Subject } else { 'INVALID' }")
    try:
        result = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script, str(path)],
                     capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return False
    subject = (result.stdout or "").strip()
    return result.returncode == 0 and subject != "INVALID" and publisher.lower() in subject.lower()
