"""Order the candidates by an outside selector (a model) instead of the keyword score.

RADAR_SELECTOR is a command: it reads the candidates as JSON on stdin and answers {"ranked": [{"id", "lane"}]}.
Unset (tests, CI, offline use) or failing, the keyword order stands, so a day is never lost to the selector.
"""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from typing import Any

from .distill import url_key
from .fetch import Item

# The night catch-up publish is killed at 600 s as a whole, so the selector must give up well before that for the
# keyword fallback to run. A real call took about 14 s.
TIMEOUT = 180


def rank(items: list[Item], day: str, limit: int, lanes: list[str], published: set[str],
         min_score: float, command: str | None = None) -> tuple[list[Item], str]:
    """(items with the selector's choices first, "model" or "rules")."""
    command = os.environ.get("RADAR_SELECTOR") if command is None else command
    if not command:
        return items, "rules"
    fresh = [item for item in items if url_key(item.url) not in published]
    request: dict[str, Any] = {"day": day, "limit": limit, "lanes": lanes, "candidates": [
        {"id": i.id, "source_id": i.source_id, "evidence": i.evidence, "published": i.published,
         "title": i.title, "summary": i.summary[:300]} for i in fresh]}
    try:
        done = subprocess.run(shlex.split(command), input=json.dumps(request), capture_output=True, text=True,
                              timeout=TIMEOUT, check=True)
        ranked = json.loads(done.stdout)["ranked"]
        by_id = {item.id: item for item in fresh}
        chosen = []
        for entry in ranked:
            item = by_id.pop(entry["id"], None)
            if item is None:
                continue
            if entry.get("lane") in lanes:
                item.lane = entry["lane"]
            # The selector judged relevance, so the keyword gates do not apply to its choices.
            item.lane_locked = True
            item.score = max(item.score, min_score)
            chosen.append(item)
        if len(chosen) < limit:
            raise ValueError("too few known candidates")
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, TypeError) as error:
        # The selector's own last words say why; without them a failed morning cannot be explained.
        said = " ".join(str(getattr(error, "stderr", "") or error).split())[-600:]
        print(f"[selector] keeping the keyword order: {type(error).__name__}: {said}")
        return items, "rules"
    taken = {id(item) for item in chosen}
    return chosen + [item for item in items if id(item) not in taken], "model"
