"""The server's work folder, and the files it wrote there.

A client starts the server in a folder of its own choosing: Claude Code in
the project, Claude Desktop somewhere the user never picked. So the folder
paths are read against is a setting -- ``infragram-azure mcp --workdir PATH``, or
``INFRAGRAM_WORKDIR`` -- and the folder the server started in only when
neither is given. A relative path is read against it; an absolute path is
taken as it is; every answer names files by their absolute paths, so the
user can find them whatever the client shows.

The server also remembers what it wrote: a record in the user's cache
(``INFRAGRAM_CACHE``, see iso3d/cache.py), one per work folder, maps each path
to the SHA-256 of what was written there. It is kept out of the work folder,
as exports/written.py keeps its own, so a project the server works in gains
no folder of the server's that could be committed with it. A file still exactly
as the server left it is the server's to replace, so fixing a diagram that
failed is sending it again, never ``force``. A file someone else wrote, or one
of the server's that was edited since, still needs ``force``.
"""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Iterable
from pathlib import Path


def ledger(root: Path) -> Path:
    """Where the record of what the server wrote in work folder *root* lives:
    the user's cache, one file per folder, named by the folder's path."""
    import hashlib

    from ..iso3d.cache import cache_root

    key = os.path.normcase(str(root.resolve()))
    return (
        cache_root()
        / "mcp-written"
        / f"{hashlib.sha256(key.encode('utf-8')).hexdigest()[:32]}.json"
    )


_chosen: Path | None = None
_lock = threading.Lock()


def set_workdir(path: str | os.PathLike[str] | None) -> Path:
    """Use *path* as the work folder (made when missing); None goes back to
    ``INFRAGRAM_WORKDIR`` or the start folder. Answers the folder in use."""
    global _chosen
    if path is None:
        _chosen = None
    else:
        folder = Path(path).expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        _chosen = folder
    return workdir()


def workdir() -> Path:
    """The folder relative paths are read against: ``--workdir``, then
    ``INFRAGRAM_WORKDIR``, then the folder the server started in."""
    if _chosen is not None:
        return _chosen
    named = os.environ.get("INFRAGRAM_WORKDIR", "").strip()
    if named:
        folder = Path(named).expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        return folder
    return Path.cwd().resolve()


def resolve(path: str | os.PathLike[str]) -> Path:
    """*path* as an absolute path: taken as it is when absolute, else read
    against the work folder."""
    given = Path(path).expanduser()
    return (given if given.is_absolute() else workdir() / given).resolve()


def _key(path: Path, root: Path) -> str:
    path = path.resolve()
    if path.is_relative_to(root):
        return path.relative_to(root).as_posix()
    return os.path.normcase(str(path))


def _load(root: Path) -> dict[str, str]:
    try:
        data = json.loads(ledger(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    files = data.get("files") if isinstance(data, dict) else None
    return {str(k): str(v) for k, v in files.items()} if isinstance(files, dict) else {}


def untouched(path: Path) -> bool:
    """Whether *path* is exactly what this server last wrote there."""
    from ..exports.written import digest

    root = workdir()
    recorded = _load(root).get(_key(path, root))
    if not recorded or not path.exists():
        return False
    try:
        return digest(path) == recorded
    except OSError:
        return False


def replaceable(paths: Iterable[Path]) -> bool:
    """Whether every one of *paths* that exists is the server's own, untouched."""
    return all(untouched(path) for path in paths if path.exists())


def remember(paths: Iterable[Path]) -> None:
    """Record what was just written. Best effort: a record that cannot be
    written only means the next replacement asks for ``force``."""
    from ..exports.written import digest

    root = workdir()
    with _lock:
        files = _load(root)
        for path in paths:
            try:
                if path.exists():
                    files[_key(path, root)] = digest(path)
            except OSError:
                continue
        # A path whose file is gone is dropped, so the record stays the folder's.
        files = {
            key: value
            for key, value in sorted(files.items())
            if (Path(key) if Path(key).is_absolute() else root / key).exists()
        }
        try:
            record = ledger(root)
            record.parent.mkdir(parents=True, exist_ok=True)
            staging = record.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
            staging.write_text(
                json.dumps({"version": 1, "files": files}, indent=1) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            os.replace(staging, record)
        except OSError:
            pass
