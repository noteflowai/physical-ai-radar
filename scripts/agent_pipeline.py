#!/usr/bin/env python3
"""Noninteractive model calls and commit-bound CI/publishing gates.

This is a local, outbound-only maintainer tool. It is never a GitHub runner.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

class PublicationAbandoned(RuntimeError):
    """A closed or externally changed proposal must not be silently adopted."""


class PublicationWaitError(TimeoutError):
    """A bounded publication wait ended without proof; the receipt says exactly why.

    code: merge-commit-workflow-missing (a required workflow never had a run for
    this commit), workflow-running-timeout (every required workflow had a run, not
    all finished), manifest-not-updated (workflows passed, public provenance still
    names another commit), public-readback-unreachable (workflows passed, the public
    URL could not be read), github-unreachable (no run list could be read at all).
    """

    def __init__(self, code: str, commit: str, waited: float, last_observed, message: str):
        super().__init__(f"{code}: {message}")
        self.code, self.commit = code, commit
        self.waited_seconds, self.last_observed = round(waited, 1), last_observed

    def receipt(self) -> dict:
        return {"error_code": self.code, "merge_commit": self.commit,
                "waited_seconds": self.waited_seconds, "last_observed": self.last_observed}


# The enclosing worker sets NOTEFLOW_WORKER_DEADLINE (absolute epoch seconds). Every
# wait below stops RECEIPT_RESERVE seconds before it, so this process, not the outer
# kill, writes the receipt. Without the variable the historical defaults apply.
WORKER_DEADLINE_ENV = "NOTEFLOW_WORKER_DEADLINE"
RECEIPT_RESERVE_ENV = "NOTEFLOW_RECEIPT_RESERVE_SECONDS"
DEFAULT_RECEIPT_RESERVE = 120
MIN_RECEIPT_RESERVE = 30
MAX_RECEIPT_RESERVE = 1200
# Floor of one capped external call: enough for gh start-up and one API round trip, so a
# wait with no budget left still observes once (05 N159-r1-01).
MIN_CALL_SECONDS = 10.0
# However many floored calls follow each other past (deadline - reserve), all of them end
# by (deadline - RECEIPT_MARGIN) and none starts after it (05 N160-01), so the receipt
# always has at least this long before the outer kill, whatever the reserve.
RECEIPT_MARGIN = MIN_RECEIPT_RESERVE - MIN_CALL_SECONDS
PROGRESS_EVERY = 60


def receipt_reserve() -> int:
    raw = os.environ.get(RECEIPT_RESERVE_ENV, "")
    reserve = int(raw) if raw.strip() else DEFAULT_RECEIPT_RESERVE
    if not MIN_RECEIPT_RESERVE <= reserve <= MAX_RECEIPT_RESERVE:
        raise ValueError(f"{RECEIPT_RESERVE_ENV} must be {MIN_RECEIPT_RESERVE}-{MAX_RECEIPT_RESERVE}")
    return reserve


def wait_budget(seconds: float) -> float:
    """Seconds a wait may use: its own limit, capped at the worker's remaining budget.

    Never negative; a wait with no budget still observes once, then reports.
    """
    raw = os.environ.get(WORKER_DEADLINE_ENV, "")
    if not raw.strip():
        return seconds
    remaining = float(raw) - time.time() - receipt_reserve()
    return max(0.0, min(seconds, remaining))


def call_timeout(default: float) -> float:
    """Timeout for ONE external call (gh, public readback): its default, capped so it
    ends by the worker deadline minus the receipt reserve (05 R159-01). Past that edge
    a call still gets up to MIN_CALL_SECONDS (N159-r1-01), but no call ends after
    (deadline - RECEIPT_MARGIN), however many follow (N160-01). A call that would start
    after that point is not started: it raises TimeoutExpired, which every wait already
    treats as a timed-out observation.
    resume/finish run outside a worker read the same variable from their environment.
    """
    raw = os.environ.get(WORKER_DEADLINE_ENV, "")
    if not raw.strip():
        return default
    deadline = float(raw)
    remaining = deadline - time.time() - receipt_reserve()
    hard = deadline - time.time() - RECEIPT_MARGIN
    if hard <= 0:
        raise subprocess.TimeoutExpired("worker-deadline", 0)
    return min(default, max(remaining, MIN_CALL_SECONDS), hard)


def progress(message: str) -> None:
    print("publication-wait: " + message, file=sys.stderr, flush=True)


REQUIRED_PR_CHECKS = {
    "noteflowai/ai-chat-for-amazon-bedrock": [
        "Release gate on PHP 7.4", "Release gate on PHP 8.3", "Official Plugin Check",
    ],
    "noteflowai/dsh-skills-anywhere": [
        "Hugging Face showcase", "GitHub Action", "Node 22 on ubuntu-latest",
        "Node 24 on ubuntu-latest", "Node 22 on macos-latest", "Node 24 on macos-latest",
        "Node 22 on windows-latest",
    ],
    "noteflowai/evalarc": [
        "test (3.11)", "test (3.12)", "test (3.13)", "site", "action", "strands-recipe",
        *[f"docker-audit ({task}, {language})" for task in
          ("durable-kv", "support-routing", "robot-evidence-review")
          for language in ("python", "javascript")],
    ],
    "noteflowai/robot-reel": [
        "verify / check", "verify / rerun", "verify / newton",
        "verify / package", "verify / container", "verify / browser",
    ],
    "noteflowai/physical-ai-radar": [
        "test (3.10)", "test (3.11)", "test (3.12)", "scripts", "pages",
    ],
}


def write_json(path: Path, value: dict | list) -> None:
    """A killed job must leave either the old receipt or the complete new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def command(args: list[str], cwd: Path | None = None, timeout: int = 120) -> str:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1",
           "PIP_NO_INPUT": "1", "CI": "1"}
    result = subprocess.run(
        args, cwd=cwd, env=env, text=True, capture_output=True, timeout=timeout,
        stdin=subprocess.DEVNULL,
    )
    if result.returncode:
        raise RuntimeError(f"{args[0]} exited {result.returncode}: {result.stderr[-6000:]}")
    return result.stdout


def clean_terminal(text: str) -> str:
    return re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text).strip()


def call_agent(args: list[str], output: Path, cwd: Path | None = None) -> None:
    """Pin the engine that supports the installed JSON agent permission policies."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"}
    result = subprocess.run(
        ["kiro-cli", "chat", "--agent-engine", "v1", "--no-interactive", *args],
        cwd=cwd, env=env, text=True, capture_output=True,
        timeout=int(os.environ.get("REPO_AGENT_TIMEOUT", "900")),
        stdin=subprocess.DEVNULL,
    )
    text = clean_terminal(result.stdout)
    diagnostics = clean_terminal(result.stderr)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text + "\n" + diagnostics)
    output.with_suffix(output.suffix + ".stdout").write_text(text)
    if "Monthly request limit reached" in diagnostics + text:
        raise RuntimeError("Kiro monthly request limit reached; requests reset on 10/01")
    if result.returncode or re.search(
        r"failed to set model|using [\"']?default|needs upgrading|Method not found",
        diagnostics, re.I,
    ):
        raise RuntimeError(f"Agent/model selection failed: {diagnostics[-3000:]}")


def parse_object(text: str) -> dict:
    text = clean_terminal(text).removeprefix("> ").strip()
    # The v1 terminal renderer removes code fences but keeps their language label.
    if text.startswith("json\n"):
        text = text[5:].strip()
    if text.startswith("```json") and text.endswith("```"):
        text = text[7:-3].strip()
    result = json.loads(text)
    if not isinstance(result, dict):
        raise ValueError("The agent must return one JSON object")
    return result


def gh(repo: str, *args: str, timeout: int = 120) -> str:
    try:
        from .security_gate import require_safe_github_text
    except ImportError:
        from security_gate import require_safe_github_text
    require_safe_github_text(args)
    return command(["gh", *args, "--repo", repo], timeout=call_timeout(timeout))


def checks_state(checks: list[dict]) -> str:
    """An empty, unknown, cancelled, or wholly skipped set never passes."""
    if not checks:
        return "pending"
    states = []
    for check in checks:
        if check.get("__typename") == "StatusContext":
            states.append({"SUCCESS": "pass", "PENDING": "pending"}.get(
                check.get("state"), "fail"))
        elif check.get("status") != "COMPLETED":
            states.append("pending")
        else:
            states.append({
                "SUCCESS": "pass", "SKIPPED": "skip", "NEUTRAL": "skip",
            }.get(check.get("conclusion"), "fail"))
    if "fail" in states:
        return "fail"
    if "pending" in states or "pass" not in states:
        return "pending"
    return "pass"


def wait_pr(repo: str, pr: int, head: str, seconds: int = 1800) -> dict:
    deadline = time.monotonic() + wait_budget(seconds)
    while True:
        try:
            record = json.loads(gh(
                repo, "pr", "view", str(pr), "--json",
                "headRefOid,baseRefName,isCrossRepository,state,statusCheckRollup,mergeCommit,url",
            ))
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                break
            raise
        if record["headRefOid"] != head:
            raise PublicationAbandoned("PR head changed; the checked commit cannot be substituted")
        if record["baseRefName"] != "main":
            raise RuntimeError("Scheduled publishing only merges into main")
        if record.get("isCrossRepository"):
            raise PublicationAbandoned("Scheduled publishing cannot adopt a fork's proposal")
        if record["state"] not in {"OPEN", "MERGED"}:
            raise PublicationAbandoned(f"PR is {record['state']}")
        state = checks_state(record["statusCheckRollup"])
        successful = {check.get("name") or check.get("context")
                      for check in record["statusCheckRollup"]
                      if check.get("conclusion") == "SUCCESS"
                      or (check.get("__typename") == "StatusContext"
                          and check.get("state") == "SUCCESS")}
        required = set(REQUIRED_PR_CHECKS.get(repo, []))
        if state == "pass" and required.issubset(successful):
            return record
        if state == "fail":
            raise RuntimeError("CI failed or was cancelled on " + head)
        now = time.monotonic()
        if now >= deadline:
            break
        time.sleep(min(20, deadline - now))
    raise TimeoutError("CI has not passed on the expected commit")


def observed(relevant: list, workflows: list[str]) -> dict:
    return {name: (None if run is None else {"run": run["databaseId"], "status": run["status"],
                                              "conclusion": run["conclusion"]})
            for name, run in zip(workflows, relevant)}


# GitHub starts the Pages run for a push a few seconds after it and, now and then, records the
# PREVIOUS commit as that run's head sha (2026-11-12: commit 70fac6eb, run created 6 s later with
# head sha 49146063, while the site served 70fac6eb's data). A wait that only accepts a run whose
# head sha is the commit then never ends. For the Radar only, and only when every other required
# workflow has already succeeded and the commit has no Pages run of its own, the wait considers
# the newest completed, successful Pages run filed under the commit's single parent.
#
# What proves the commit is deployed is the CONTENT, not the run: (1) the commit's radar/latest.json
# differs from its parent's, so a site that serves the commit's data cannot be serving the parent's;
# and (2) public_commit later requires the published radar/latest.json to equal the commit's, byte
# for byte. The run's creation time is only an auxiliary filter and proves nothing by itself.
PAGES_WORKFLOW = "pages-build-deployment"
PAGES_PARENT_REPOS = ("noteflowai/physical-ai-radar",)
PAGES_PARENT_AFTER = 120        # seconds a normal run gets to appear before the parent's run is considered


def parent_pages_run(repo: str, commit: str) -> dict | None:
    """The completed, successful Pages run GitHub filed under the commit's parent, or None.

    Only a commit with exactly one parent qualifies, and only if its radar/latest.json differs from
    the parent's (otherwise the data served would not tell the two apart)."""
    from datetime import datetime
    info = json.loads(command(["gh", "api", f"repos/{repo}/commits/{commit}"], timeout=call_timeout(120)))
    parents = info.get("parents") or []
    if len(parents) != 1 or not re.fullmatch(r"[0-9a-f]{40}", str(parents[0].get("sha", ""))):
        return None
    parent = parents[0]["sha"]

    def when(text: str) -> datetime:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))

    committed = when(info["commit"]["committer"]["date"])
    runs = json.loads(gh(repo, "run", "list", "--branch", "main", "--limit", "60", "--json",
                         "databaseId,headSha,status,conclusion,workflowName,url,createdAt"))
    candidates = sorted((run for run in runs
                         if run.get("workflowName") == PAGES_WORKFLOW and run.get("headSha") == parent
                         and when(run["createdAt"]) >= committed),
                        key=lambda run: run["databaseId"], reverse=True)
    if not (candidates and candidates[0]["status"] == "completed" and candidates[0]["conclusion"] == "success"):
        return None
    base = f"https://raw.githubusercontent.com/{repo}/%s/radar/latest.json"
    before, after = public_bytes(base % parent), public_bytes(base % commit)
    if before == after:
        return None
    return {**candidates[0], "matched_by": "parent-head-sha",
            "parent_latest_sha256": hashlib.sha256(before).hexdigest(),
            "commit_latest_sha256": hashlib.sha256(after).hexdigest()}


def wait_publication(repo: str, commit: str, workflows: list[str],
                     seconds: int = 2400) -> list[dict]:
    budget = wait_budget(seconds)
    started = time.monotonic()
    deadline, next_progress, last = started + budget, started, {}
    next_parent_check = started + PAGES_PARENT_AFTER
    while True:
        try:
            runs = json.loads(gh(
                repo, "run", "list", "--branch", "main", "--commit", commit,
                "--limit", "60", "--json",
                "databaseId,headSha,status,conclusion,workflowName,url",
            ))
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                break       # the last observation stands; report it below
            raise
        latest = {}
        for run in sorted(runs, key=lambda x: x["databaseId"], reverse=True):
            if run["headSha"] == commit:
                latest.setdefault(run["workflowName"], run)
        relevant = [latest.get(name) for name in workflows]
        others = [r for name, r in zip(workflows, relevant) if name != PAGES_WORKFLOW]
        now = time.monotonic()
        if (repo in PAGES_PARENT_REPOS and PAGES_WORKFLOW in workflows and now >= next_parent_check
                and relevant[workflows.index(PAGES_WORKFLOW)] is None
                and others and all(r and r["status"] == "completed" and r["conclusion"] == "success"
                                   for r in others)):
            next_parent_check = now + PROGRESS_EVERY
            try:
                found = parent_pages_run(repo, commit)
            except (RuntimeError, ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired):
                found = None            # not provable: keep waiting, and report the original gap
            if found:
                relevant[workflows.index(PAGES_WORKFLOW)] = found
        last = observed(relevant, workflows)
        if any(r and r["status"] == "completed" and r["conclusion"] != "success"
               for r in relevant):
            raise RuntimeError("A required main/deployment workflow failed")
        if all(r and r["status"] == "completed" and r["conclusion"] == "success"
               for r in relevant):
            return relevant
        now = time.monotonic()
        if now >= next_progress:
            states = " ".join(f"{name}={'missing' if v is None else v['status']}"
                              for name, v in last.items())
            progress(f"commit={commit} waited={now - started:.0f}s/{budget:.0f}s {states}")
            next_progress = now + PROGRESS_EVERY
        if now >= deadline:
            break
        time.sleep(min(20, max(0.0, deadline - now)))
    waited = time.monotonic() - started
    if not last:   # every gh call timed out at the edge: nothing was observed
        raise PublicationWaitError("github-unreachable", commit, waited, {},
                                   f"run list for {commit} could not be read before the deadline")
    missing = [name for name, value in last.items() if value is None]
    if missing:
        raise PublicationWaitError("merge-commit-workflow-missing", commit, waited, last,
                                   f"no run of {', '.join(missing)} appeared for {commit}")
    raise PublicationWaitError("workflow-running-timeout", commit, waited, last,
                               f"required workflows did not finish on {commit}")


def public_bytes(url: str) -> bytes:
    request = urllib.request.Request(url, headers={
        "User-Agent": "NoteFlowAI-Maintainer/1.0", "Cache-Control": "no-cache",
    })
    with urllib.request.urlopen(request, timeout=call_timeout(45)) as response:
        body = response.read(8_000_001)
        if len(body) > 8_000_000 or response.status != 200:
            raise ValueError("Unexpected public response")
        content_type = response.headers.get("Content-Type", "")
        if "html" in content_type and b"<title" not in body.lower():
            raise ValueError("The public page has no title")
        return body


def read_public(url: str) -> dict:
    body = public_bytes(url)
    return {"url": url, "status": 200, "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest()}


def without_card_tags(repo: str, url: str, body: bytes) -> bytes:
    """The five share tags Hugging Face adds at the end of a static Space's head (from the Space card).

    Only this exact block, naming this Space's own thumbnail, with attribute text that cannot leave the attribute, is
    taken out; anything else still differs from the build manifest.
    """
    name = repo.split("/")[-1]
    owner = urllib.parse.urlsplit(url).hostname.removesuffix(f"-{name}.static.hf.space")
    image = re.escape(f"https://huggingface.co/spaces/{owner}/{name}/resolve/main/thumbnail.png").encode()
    text = rb'content="[^"<>]*">'
    return re.sub(rb'<meta property="og:title" ' + text + rb'<meta property="og:description" ' + text
                  + rb'<meta property="og:image" content="' + image
                  + rb'"><meta name="twitter:card" content="summary_large_image">'
                  + rb'<meta name="twitter:image" content="' + image + rb'">(?=</head>)', b"", body, count=1)


def public_commit(repo: str, commit: str, url: str, build_commits: tuple | list = ()) -> dict:
    """Bind public content to the checked commit using existing build provenance.

    build_commits: other commits the Pages build record may carry for this commit. Only the Radar
    reads it, and only when the Pages run was matched by its parent's head sha (see
    parent_pages_run); the published data must still equal the commit's own data."""
    root = url.rstrip("/") + "/"
    if ".hf.space" in url or repo == "noteflowai/evalarc":
        name = "space-manifest.json" if repo.endswith("/robot-reel") else "manifest.json"
        manifest = json.loads(public_bytes(root + name))
        source = manifest.get("source", {})
        actual = manifest.get("source_commit", source.get("commit"))
        dirty = manifest.get("source_dirty", source.get("dirty"))
        if actual != commit or dirty is not False:
            raise ValueError("Public build provenance differs from the checked commit")
        body = public_bytes(root + "index.html")
        if ".hf.space" in url:
            # Only the platform's exact non-executable creator metadata may differ.
            body = re.sub(
                rb'(?<=<head>)<script>window\.huggingface=\{variables:'
                rb'\{"SPACE_CREATOR_USER_ID":"[0-9a-f]{24}"\}\};</script>',
                b"", body, count=1,
            )
            body = without_card_tags(repo, url, body)
        expected = manifest["files"]["index.html"]
        if isinstance(expected, dict):
            expected = expected["sha256"]
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError("Public homepage differs from its committed build manifest")
        return {"commit": commit, "manifest": root + name, "homepage_sha256": expected}
    if repo == "noteflowai/robot-reel":
        expected = public_bytes(f"https://raw.githubusercontent.com/{repo}/{commit}/docs/index.html")
        actual = public_bytes(root + "index.html")
        if actual != expected:
            raise ValueError("Public Robot Reel homepage differs from the checked commit")
        return {"commit": commit, "path": "docs/index.html",
                "homepage_sha256": hashlib.sha256(actual).hexdigest()}
    if repo == "noteflowai/physical-ai-radar":
        build = json.loads(command(["gh", "api", f"repos/{repo}/pages/builds/latest"],
                                   timeout=call_timeout(120)))
        if build.get("commit") not in {commit, *build_commits} or build.get("status") != "built":
            raise ValueError("The Pages build does not identify the checked Radar commit")
        expected = public_bytes(f"https://raw.githubusercontent.com/{repo}/{commit}/radar/latest.json")
        actual = public_bytes(root + "radar/latest.json")
        if actual != expected:
            raise ValueError("Public Radar data differs from the checked commit")
        proof = {"commit": commit, "pages_build": "built",
                 "data_sha256": hashlib.sha256(actual).hexdigest()}
        if build.get("commit") != commit:
            proof["pages_build_recorded_commit"] = build.get("commit")
        return proof
    raise ValueError("No publication provenance contract is configured for this repository")


def verify_deployment(repo: str, commit: str, workflows: list[str], urls: list[str]) -> tuple:
    for attempt in range(2):
        try:
            runs = wait_publication(repo, commit, workflows)
            break
        except RuntimeError:
            if attempt:
                raise
            failed = json.loads(gh(repo, "run", "list", "--commit", commit, "--limit", "30",
                                   "--json", "databaseId,workflowName,conclusion"))
            newest = {}
            for run in failed:
                newest.setdefault(run["workflowName"], run)
            for name in workflows:
                run = newest.get(name)
                if run and run["conclusion"] in {"failure", "timed_out", "cancelled"}:
                    gh(repo, "run", "rerun", str(run["databaseId"]), "--failed")
            time.sleep(20)
    pages = []
    build_commits = [run["headSha"] for run in runs if run and run.get("matched_by") == "parent-head-sha"]
    for url in urls:
        started = time.monotonic()
        deadline = started + wait_budget(180)
        while True:
            try:
                page = read_public(url)
                page["commit_proof"] = (public_commit(repo, commit, url, build_commits) if build_commits
                                        else public_commit(repo, commit, url))
                pages.append(page)
                break
            except (ValueError, OSError, subprocess.TimeoutExpired) as error:
                now = time.monotonic()
                if now >= deadline:
                    # A provenance mismatch is a stale publication; anything else means the
                    # public side could not be read at all (05 N159-02).
                    code = "manifest-not-updated" if isinstance(error, ValueError) \
                        else "public-readback-unreachable"
                    raise PublicationWaitError(
                        code, commit, now - started,
                        {"url": url, "error": str(error)[:300], "workflows": observed(runs, workflows)},
                        f"{url} does not show {commit}") from error
                time.sleep(min(10, max(0.0, deadline - now)))
    return runs, pages


def finish_commit(repo: str, commit: str, workflows: list[str],
                  urls: list[str], output: Path) -> dict:
    """Verify a deterministic daily publisher's main commit, including retries."""
    if not workflows or not urls:
        raise ValueError("Publication requires deployment gates and public URLs")
    pending = {"repo": repo, "commit": commit, "workflow_names": workflows,
               "urls": urls, "status": "pending"}
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, pending)
    try:
        runs, pages = verify_deployment(repo, commit, workflows, urls)
    except Exception as error:
        detail = error.receipt() if isinstance(error, PublicationWaitError) else {}
        write_json(output, {**pending, "status": "retry-needed", "error": str(error), **detail})
        raise
    receipt = {**pending, "status": "published", "workflows": runs,
               "public_readback": pages}
    write_json(output, receipt)
    return receipt


IDENTITY_KEYS = ("feature", "feature_id")


def feature_identity(item: dict) -> dict:
    """The feature identity a saved receipt already carries (empty for legacy and non-feature receipts)."""
    return {key: item[key] for key in IDENTITY_KEYS if key in item}


def finish(repo: str, pr: int, head: str, workflows: list[str],
           urls: list[str], output: Path, identity: dict | None = None) -> dict:
    """A successful receipt means PR checks, merge, main deployment, and readback.

    ``identity`` ({"feature", "feature_id"}) is written into the FIRST pending record and every record
    after it, so an interruption anywhere after that write leaves a receipt that names its task. Without
    it (resume of a legacy receipt, improvement and update publishers) the records are as before."""
    identity = dict(identity or {})
    if set(identity) - set(IDENTITY_KEYS) or (identity and set(identity) != set(IDENTITY_KEYS)):
        raise ValueError("A feature identity names exactly feature and feature_id")
    package_release = (repo == "noteflowai/ai-chat-for-amazon-bedrock"
                       and workflows == ["Quality gate"] and not urls)
    if not workflows or (not urls and not package_release):
        raise ValueError("A publication requires named deployment gates and public readback URLs")
    pending = {"repo": repo, "pr": pr, "head": head, "workflow_names": workflows,
               "urls": urls, "status": "pending", **identity}
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, pending)
    try:
        record = wait_pr(repo, pr, head)
        if record["state"] != "MERGED":
            gh(repo, "pr", "merge", str(pr), "--merge", "--match-head-commit", head)
            deadline = time.monotonic() + wait_budget(120)
            while True:
                record = json.loads(gh(repo, "pr", "view", str(pr), "--json", "mergeCommit,url"))
                if record.get("mergeCommit"):
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError("GitHub has not exposed the completed merge commit")
                time.sleep(5)
        commit = record["mergeCommit"]["oid"]
        runs, pages = verify_deployment(repo, commit, workflows, urls)
    except Exception as error:
        status = "abandoned" if isinstance(error, PublicationAbandoned) else "retry-needed"
        detail = error.receipt() if isinstance(error, PublicationWaitError) else {}
        write_json(output, {**pending, "status": status, "error": str(error), **detail})
        raise
    receipt = {"repo": repo, "pr": pr, "head": head, "merge_commit": commit,
               "url": record["url"], "workflows": runs, "public_readback": pages,
               "status": "source-verified" if package_release else "published", **identity}
    write_json(output, receipt)
    return receipt


def reconcile_superseded(item: dict) -> dict | None:
    """A newer verified main deployment can retire an interrupted older receipt."""
    repo = item["repo"]
    commit = item.get("commit")
    if "pr" in item:
        record = json.loads(gh(repo, "pr", "view", str(item["pr"]),
                               "--json", "state,mergeCommit"))
        if record["state"] != "MERGED" or not record.get("mergeCommit"):
            return None
        commit = record["mergeCommit"]["oid"]
    current = json.loads(command(["gh", "api", f"repos/{repo}/git/ref/heads/main"]))["object"]["sha"]
    if not commit or current == commit:
        return None
    comparison = json.loads(command(["gh", "api", f"repos/{repo}/compare/{commit}...{current}"]))
    if comparison.get("status") != "ahead":
        return None
    runs, pages = verify_deployment(repo, current, item["workflow_names"], item["urls"])
    return {**item, "status": "superseded", "superseding_commit": current,
            "workflows": runs, "public_readback": pages}


def retry_pr_checks(item: dict, file: Path, error: Exception) -> bool:
    """Retry an old failed PR once; do not let it poison unrelated scheduled jobs."""
    if "pr" not in item or "CI failed or was cancelled" not in str(error):
        return False
    current = json.loads(file.read_text())
    if item.get("resume_pr_rerun_attempted"):
        write_json(file, {**current, "status": "abandoned",
                          "error": "Recorded PR checks still failed after one automatic rerun: " + str(error)})
        return True
    runs = json.loads(gh(item["repo"], "run", "list", "--commit", item["head"], "--limit", "30",
                        "--json", "databaseId,status,conclusion"))
    failed = [r for r in runs if r["status"] == "completed"
              and r["conclusion"] in {"failure", "cancelled", "timed_out"}]
    if not failed:
        write_json(file, {**current, "status": "abandoned",
                          "error": "No rerunnable workflow owns the failed PR checks: " + str(error)})
        return True
    for run in failed[:3]:
        gh(item["repo"], "run", "rerun", str(run["databaseId"]), "--failed")
    write_json(file, {**current, "resume_pr_rerun_attempted": True,
                      "status": "retry-needed"})
    return False


def main() -> None:
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="action", required=True)
    call = subs.add_parser("call")
    call.add_argument("--output", required=True, type=Path)
    call.add_argument("args", nargs=argparse.REMAINDER)
    final = subs.add_parser("finish")
    final.add_argument("--repo", required=True)
    final.add_argument("--pr", required=True, type=int)
    final.add_argument("--head", required=True)
    final.add_argument("--workflow", action="append", default=[])
    final.add_argument("--url", action="append", default=[])
    final.add_argument("--output", required=True, type=Path)
    published = subs.add_parser("verify-commit")
    published.add_argument("--repo", required=True)
    published.add_argument("--commit", required=True)
    published.add_argument("--workflow", action="append", default=[])
    published.add_argument("--url", action="append", default=[])
    published.add_argument("--output", required=True, type=Path)
    resume = subs.add_parser("resume")
    resume.add_argument("--directory", required=True, type=Path)
    args = parser.parse_args()
    if args.action == "call":
        rest = args.args[1:] if args.args[:1] == ["--"] else args.args
        call_agent(rest, args.output)
        print(args.output.read_text()[-4000:])
    elif args.action == "finish":
        print(json.dumps(finish(args.repo, args.pr, args.head, args.workflow,
                                args.url, args.output), indent=2))
    elif args.action == "verify-commit":
        print(json.dumps(finish_commit(args.repo, args.commit, args.workflow,
                                       args.url, args.output), indent=2))
    else:
        failures = []
        for file in sorted(args.directory.glob("*.json")):
            item = json.loads(file.read_text())
            if item.get("status") not in {"pending", "retry-needed"}:
                continue
            try:
                superseded = reconcile_superseded(item)
                if superseded:
                    write_json(file, superseded)
                    continue
                if "pr" in item:
                    finish(item["repo"], item["pr"], item["head"], item["workflow_names"],
                           item["urls"], file, feature_identity(item))
                else:
                    finish_commit(item["repo"], item["commit"], item["workflow_names"],
                                  item["urls"], file)
            except Exception as error:
                if not isinstance(error, PublicationAbandoned) and not retry_pr_checks(item, file, error):
                    failures.append({"file": str(file), "error": str(error)})
        if failures:
            raise RuntimeError(json.dumps(failures))


if __name__ == "__main__":
    main()
