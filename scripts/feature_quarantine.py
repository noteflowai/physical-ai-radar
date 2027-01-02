"""Thin terminal-worktree adapter; archive policy belongs to the private runtime."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess


def configured():
    return bool(os.environ.get("NOTEFLOW_FEATURE_QUARANTINE"))


def terminal_quarantine(root: Path | None, service_state: Path, task: dict, *, preserve_index=False):
    entry = os.environ.get("NOTEFLOW_FEATURE_QUARANTINE")
    if not entry:
        return None  # Standalone product compatibility; production sets the pinned entry.
    path = Path(entry)
    if (root is None or not path.is_absolute() or path.resolve() != path
            or not path.is_file() or path.stat().st_uid != os.getuid()
            or path.stat().st_mode & 0o022 or not os.access(path, os.X_OK)):
        raise ValueError("Terminal quarantine entrypoint is unavailable")
    try:
        fd = int(os.environ["FEATURE_LOCK_FD"])
        os.fstat(fd)
    except (KeyError, ValueError, OSError) as error:
        raise ValueError("Terminal quarantine requires the original inherited lease") from error
    arguments = [str(path), "--root", str(root), "--service-state", str(service_state),
                 "--task-id", task["id"], "--repository", task["repo"], "--lock-fd", str(fd)]
    # A task retired mid-implementation (main moved on) leaves its changes staged;
    # without the flag the owner holds them and the task blocks every later night.
    if preserve_index or staged(root):
        arguments.append("--preserve-index")
    response = subprocess.run(
        arguments,
        capture_output=True, text=True, timeout=180, pass_fds=(fd,))
    if len(response.stdout.encode()) > 1_000_000:
        raise ValueError("Terminal quarantine response exceeds its bound")
    value = json.loads(response.stdout)
    if (not isinstance(value, dict) or value.get("schema_version") != 1
            or value.get("scope") != "terminal-feature-quarantine"
            or value.get("repository") != task["repo"] or value.get("task_id") != task["id"]
            or response.returncode or value.get("state") not in {"clean", "quarantined"}):
        raise ValueError("Terminal quarantine held; retain the original task and worktree")
    return value


def staged(root: Path) -> bool:
    """True when the clone's index differs from HEAD."""
    if not (root / ".git").is_dir():
        return False
    return subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=root,
                          capture_output=True, timeout=60).returncode == 1


def before_new_task(root: Path, service_state: Path, repository: str):
    """Recover only a terminal orphan matching the clone's exact feature branch."""
    if not configured() or not root.exists():
        return
    result = subprocess.run(["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
                            cwd=root, capture_output=True, check=True)
    if not result.stdout:
        return
    branch = subprocess.run(["git", "symbolic-ref", "--short", "HEAD"], cwd=root,
                            capture_output=True, text=True, check=True).stdout.strip()
    prefix = "automation/feature-"
    if not branch.startswith(prefix):
        raise ValueError("Dirty clone has no terminal feature identity; reconcile before checkout")
    # Avoid directory traversal, and do not guess task IDs from correction suffixes.
    task_id = branch[len(prefix):]
    if not task_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for c in task_id):
        raise ValueError("Dirty clone has an invalid feature identity")
    state = service_state / "tasks" / repository.split("/")[1] / task_id
    if not (state / "terminal.json").is_file():
        raise ValueError("Dirty clone belongs to nonterminal work; reconcile before checkout")
    terminal_quarantine(root, service_state, {"id": task_id, "repo": repository})


def archive_terminal_active(root: Path | None, service_state: Path, task: dict):
    """Archive the original pointer after its quarantine and day result succeed."""
    if not configured():
        (service_state / "tasks" / task["repo"].split("/")[1] / "active.json").unlink(missing_ok=True)
        return None
    path = Path(os.environ["NOTEFLOW_FEATURE_QUARANTINE"])
    if (root is None or not path.is_absolute() or path.resolve() != path
            or not path.is_file() or path.stat().st_uid != os.getuid()
            or path.stat().st_mode & 0o022 or not os.access(path, os.X_OK)):
        raise ValueError("Terminal active archive entrypoint is unavailable")
    descriptor = os.environ.get("FEATURE_LOCK_FD", "")
    if not descriptor.isdecimal():
        raise ValueError("Terminal active archive requires the original inherited lease")
    fd = int(descriptor)
    os.fstat(fd)
    response = subprocess.run(
        [str(path), "--root", str(root), "--service-state", str(service_state),
         "--task-id", task["id"], "--repository", task["repo"], "--lock-fd", str(fd),
         "--archive-active"], capture_output=True, text=True, timeout=180, pass_fds=(fd,))
    if len(response.stdout.encode()) > 1_000_000:
        raise ValueError("Terminal active archive response exceeds its bound")
    value = json.loads(response.stdout)
    if (response.returncode or not isinstance(value, dict) or value.get("schema_version") != 1
            or value.get("scope") != "terminal-feature-quarantine"
            or value.get("repository") != task["repo"] or value.get("task_id") != task["id"]
            or value.get("state") != "active-archived"):
        # Only the owner's short protocol codes reach logs, never arbitrary subprocess text.
        reason = value.get("reason") if isinstance(value, dict) else None
        if not isinstance(reason, str) or not re.fullmatch(r"quarantine-[a-z-]{1,80}", reason):
            reason = "unclassified"
        raise ValueError(f"Terminal active archive held; retain the original task (reason={reason})")
    return value
