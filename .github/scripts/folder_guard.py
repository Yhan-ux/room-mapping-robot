"""Folder guard: fail when a group-limited member changes files outside their group's folders.

Run by .github/workflows/folder-guard.yml. Reads .github/folder-guard.json from the BASE branch
(pull_request_target), lists the changed files through the GitHub API, and never runs code from the PR.

Environment:
  EVENT       pull_request_target | push
  REPO        owner/name
  AUTHOR      PR author (pull_request_target) or pusher (push)
  PR_NUMBER   pull_request_target only
  BEFORE, AFTER   push only: the commit range
  GUARD_FILES     local testing: newline-separated file list instead of the API (no comment, no issue)
"""
import json
import os
import pathlib
import subprocess
import sys

CONFIG = pathlib.Path(__file__).resolve().parents[1] / "folder-guard.json"


def gh(*args, stdin=None):
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True, input=stdin).stdout


def changed_files(event, repo):
    if os.environ.get("GUARD_FILES") is not None:
        return [f for f in os.environ["GUARD_FILES"].splitlines() if f.strip()]
    if event == "pull_request_target":
        out = gh("api", "--paginate", f"repos/{repo}/pulls/{os.environ['PR_NUMBER']}/files",
                 "--jq", ".[] | .filename, (.previous_filename // empty)")
    else:
        before, after = os.environ["BEFORE"], os.environ["AFTER"]
        if set(before) == {"0"}:
            print("New branch push: nothing to compare.")
            return []
        out = gh("api", f"repos/{repo}/compare/{before}...{after}", "--jq", ".files[] | .filename, (.previous_filename // empty)")
    return [line for line in out.splitlines() if line.strip()]


def main():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    event, repo = os.environ["EVENT"], os.environ.get("REPO", "")
    author = os.environ["AUTHOR"]
    if event == "push" and os.environ.get("GUARD_FILES") is None:
        # A merged PR: judge its author (its PR already ran the guard), not whoever clicked merge.
        pr_author = gh("api", f"repos/{repo}/commits/{os.environ['AFTER']}/pulls", "--jq", ".[0].user.login // empty").strip()
        if pr_author:
            print(f"Push of a merged PR by {pr_author} (pushed by {author}).")
            author = pr_author

    group, allowed = None, None
    for name, g in cfg["groups"].items():
        if author.lower() in (m.lower() for m in g["members"]):
            group, allowed = name, g["allowed"]
            break
    if group is None:
        print(f"{author} is not limited by the folder guard.")
        return 0

    files = changed_files(event, repo)
    outside = sorted({f for f in files if not any(f.startswith(p) for p in allowed)})
    if not outside:
        print(f"OK: {author} ({group}) changed only {', '.join(allowed)} ({len(files)} files).")
        return 0

    listing = "\n".join(f"- `{f}`" for f in outside)
    allowed_txt = ", ".join(f"`{p}`" for p in allowed)
    print(f"FAIL: {author} ({group}) may change only {allowed_txt}. Outside:\n{listing}")
    if os.environ.get("GUARD_FILES") is not None:
        return 1

    if event == "pull_request_target":
        body = (f"**Folder guard:** @{author} is in {group} and may change only {allowed_txt}.\n\n"
                f"This PR also changes:\n{listing}\n\n"
                "Remove those changes from this branch (`git checkout origin/main -- <file>`, commit, push). "
                "If one of them really needs to change, open an issue and a maintainer will make it. "
                "See CONTRIBUTING.md, *Who may change what*.")
        gh("pr", "comment", os.environ["PR_NUMBER"], "--repo", repo, "--body-file", "-", stdin=body)
    else:
        body = (f"@{author} ({group}) pushed directly to `main` and changed files outside {allowed_txt}:\n\n{listing}\n\n"
                f"Commits: {os.environ['BEFORE'][:7]}...{os.environ['AFTER'][:7]}. "
                "Please check the change and revert it if needed. Changes to `main` should arrive by pull request.")
        gh("issue", "create", "--repo", repo, "--title", f"Folder guard: {author} pushed outside {group}'s folder",
           "--assignee", cfg["notify"], "--body-file", "-", stdin=body)
    return 1


if __name__ == "__main__":
    sys.exit(main())
