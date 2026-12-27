"""Distinguish retryable work, exhausted budgets and verified delivery."""
import json
import re
from datetime import date, timedelta
from pathlib import Path

DEFERRED_EXIT = 20
# Unfinished work that a later run continues. Not a failure, and not terminal: it is run again.
IN_PROGRESS_EXIT = 21
STUCK_NIGHTS = 3
TERMINAL_BATCH = {"complete", "complete-with-deferrals"}


def stuck_nights(state_root: Path, day: str, repo: str) -> int:
    """Count this unfinished night plus the unbroken run of unfinished nights recorded before it."""
    nights = 1
    earlier = sorted((path for path in Path(state_root).iterdir()
                      if re.fullmatch(r"\d{4}-\d{2}-\d{2}", path.name) and path.name < day), reverse=True)
    for folder in earlier:
        try:
            results = json.loads((folder / "results.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue  # That night wrote no results, so it says nothing either way.
        except (OSError, ValueError):
            return max(nights, STUCK_NIGHTS)  # Unreadable history must not hide a failure.
        status = next((item.get("status") for item in results if item.get("repo") == repo), None)
        if status is None:
            continue
        if status != "retry-needed":
            break
        nights += 1
    return nights


def outcome_exit(results: list[dict], *, plan_only: bool = False) -> int:
    successes = {"published", "planned", "no-change"} if plan_only else {"published", "no-change"}
    successes.add("externally-finalized")  # Transaction closure; no delivery acceptance credit.
    statuses = {item.get("status") for item in results}
    # A retry without a night count is treated as stuck, so only counted work is tolerated.
    waiting = [item for item in results if item.get("status") == "retry-needed"
               and item.get("stuck_nights", STUCK_NIGHTS) < STUCK_NIGHTS]
    stuck = any(item.get("status") == "retry-needed" for item in results if item not in waiting)
    if stuck or statuses - successes - {"deferred", "retry-needed"}:
        return 1
    if waiting:
        return IN_PROGRESS_EXIT
    return DEFERRED_EXIT if "deferred" in statuses else 0


def deferral_details(task: dict, day: str) -> dict:
    phase = task.get("phase", "unknown")
    planning, implementation = task.get("planning_attempts", 0), task.get("attempts", 0)
    count = (planning if phase == "plan" else implementation if phase == "implement"
             else task.get("phase_attempts", {}).get(phase, 0))
    return {
        "failed_phase": phase, "planning_attempts": planning,
        "implementation_attempts": implementation, "phase_attempts": count,
        "last_feedback": task.get("feedback"),
        "retry_after": (date.fromisoformat(day) + timedelta(days=1)).isoformat(),
    }
