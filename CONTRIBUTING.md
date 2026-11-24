# How we work: branches and pull requests (all groups)

Three groups, twelve people, one repository, eleven days. To keep `main` working, **every change goes through a pull
request (PR)**. A PR is a request to merge your branch into `main`. Someone else reads it first, so mistakes are caught
before they reach the other groups.

After this page, read your group's PR guide for the details that only apply to you:
[group 1](group1-drive/PR_GUIDE.md) · [group 2](group2-lidar/PR_GUIDE.md) · [group 3](group3-power-node/PR_GUIDE.md).

## The rules (short version)

1. **Never push to `main`.** Work on a branch, open a PR, get one approval, then merge.
2. **Stay in your folder.** Group 1 changes `group1-drive/`, group 2 `group2-lidar/`, group 3 `group3-power-node/`.
   Group 3's PRs are checked automatically (see [Who may change what](#who-may-change-what)). Shared files are changed by
   the maintainers (group 2); anyone else asks for a change in an issue.
3. **One topic per PR.** "Encoder counting with PCNT" is one PR. "Encoders, PID and the README" is three.
4. **Show it works.** Every PR says how it was tested and pastes the evidence (serial log, measured values, photo, plot).
5. **The CAN/MQTT contract does not change in a PR from one group.** See [Changing the interface contract](#changing-the-interface-contract).
6. **No secrets, no build output.** Wi-Fi passwords, tokens, `build/`, `Debug/` never get committed.

## One-time setup

You need Git (see [`docs/SETUP.md`](docs/SETUP.md)) and access to the repository.

```
git config --global user.name  "Your Name"
git config --global user.email "you@example.com"
git clone https://github.com/Yhan-ux/room-mapping-robot.git
cd room-mapping-robot
```

- The e-mail is stored in every commit. To keep your real address private, use your GitHub *noreply* address:
  GitHub → Settings → Emails → tick **Keep my email addresses private**, and copy the `...@users.noreply.github.com` address shown there.
- The first `git push` opens a browser window to sign in to GitHub (Git Credential Manager). Sign in once; it remembers you.
- If Git on Windows says **"detected dubious ownership"** (common on a D: drive formatted as exFAT), run the
  `git config --global --add safe.directory ...` line it prints.
- Optional: the GitHub CLI (`gh`) lets you open PRs from the terminal. Run `gh auth login` once.

## The everyday workflow, step by step

### 1. Start from an up-to-date `main`

```
git switch main
git pull
```

### 2. Make a branch for one task

Name it `<group>/<what>`, lowercase, words joined by dashes:

| Prefix | Who | Example |
|---|---|---|
| `g1/` | group 1 | `g1/encoder-pcnt`, `g1/wheel-pid`, `g1/odom-frame` |
| `g2/` | group 2 | `g2/can-normal-mode`, `g2/scan-burst`, `g2/xcorr-turn` |
| `g3/` | group 3 | `g3/mqtt-last-will`, `g3/stop-path`, `g3/dashboard-map` |
| `shared/` | maintainers, for shared files | `shared/robot-can-fix` |
| `docs/` | maintainers, shared documentation | `docs/setup-mosquitto` |

```
git switch -c g1/encoder-pcnt
```

### 3. Work, and commit in small steps

```
git status                         # what changed?
git diff                           # the exact changes
git add group1-drive/drive_esp32/main/encoder.c group1-drive/drive_esp32/main/encoder.h
git commit -m "G1: count both encoders with PCNT in x4 quadrature"
```

- **Add files by name**, not `git add .`. That keeps logs, build folders and stray files out. Check `git status` before each commit.
- Commit message: start with your group (`G1:`, `G2:`, `G3:`, `Shared:`, `Docs:`), then say what the commit does in the
  imperative ("add", "fix", "measure"). Add a second paragraph when the *why* is not obvious:
  ```
  G1: stop the wheels 250 ms after the last DRIVE_CMD

  DRV-6 allows 300 ms including braking. Braking takes ~30 ms at 200 mm/s,
  so the timeout fires at 250 ms (2.5 missed frames).
  ```

### 4. Push the branch

```
git push -u origin g1/encoder-pcnt          # first push of this branch
git push                                    # later pushes
```

### 5. Open the pull request

- **On the website:** after a push, GitHub shows a yellow bar *"g1/encoder-pcnt had recent pushes"* → **Compare & pull
  request**. Or go to *Pull requests → New pull request*, base `main`, compare your branch.
- **From the terminal:** `gh pr create --base main --fill`, then `gh pr edit --add-reviewer <username>`.

The description starts from our template ([`.github/pull_request_template.md`](.github/pull_request_template.md)). Fill in
every section: what and why, requirement IDs (DRV-3, LID-4, PWR-9 ...), how you tested it with the evidence, and the
checklist. A PR that is not ready yet can be opened as a **Draft** to show progress and get early comments.

**Title:** same style as a commit message, e.g. `G1: encoder counting with PCNT (DRV-2)`.

Ask for a review from a member of your group (see your group's PR guide for who reviews what).

### 6. Review

**If you are the author:**
- Answer every comment. Fix the code on the same branch, commit, and `git push`: the PR updates by itself.
- Do not merge your own PR without an approval.

**If you are the reviewer** (*Files changed* tab → comment on lines → *Review changes* → Approve or Request changes):
- [ ] Does the PR do one thing, and does the description match the diff?
- [ ] Is the test evidence there, and does it show the requirement passing (numbers, not "it works")?
- [ ] No build output, logs, secrets or personal files in *Files changed*?
- [ ] Frames and topics exactly as the contract says (IDs, byte order, units, rates)?
- [ ] Could you explain this code at the demo? If not, ask the author to explain it in the PR. The oral questions are per student.
- [ ] Docs, the group's status and spec-sheet rows updated if the PR changes what is done?
- [ ] The *Folder guard* check is green?

### 7. Merge, then clean up

When approved and the checks are green: **Squash and merge** (one tidy commit on `main`), then **Delete branch**. Then locally:

```
git switch main
git pull
git branch -d g1/encoder-pcnt
```

## Keeping your branch up to date

If `main` moved on while you worked (another PR was merged), bring those changes into your branch:

```
git switch g1/encoder-pcnt
git fetch origin
git merge origin/main
```

If Git reports a **conflict**, it marks the clashing lines in the file:

```
<<<<<<< HEAD
your version
=======
the version on main
>>>>>>> origin/main
```

Edit the file to the correct final text, delete the three marker lines, then:

```
git add <the file>
git commit                 # accept the proposed message
git push
```

Not sure what the right result is? Stop and ask the person who wrote the other change. Never "fix" a conflict by
deleting someone else's work. **Generated files** (CubeMX `.ioc` and the code it generates, `sdkconfig`) should not be
merged by hand: take one side, then regenerate (group 2's PR guide explains this for CubeMX).

## Who may change what

| Path | Who changes it | Needs approval from |
|---|---|---|
| `group1-drive/**`, `.claude/skills/drive-odometry/` | group 1 | one member of group 1 |
| `group2-lidar/**`, `.claude/skills/lidar-*` | group 2 | one member of group 2 |
| `group3-power-node/**`, `.claude/skills/power-node-dashboard/` | group 3 | one member of group 3 |
| `.claude/skills/robot-contract/**` (incl. `robot_can.h`) | maintainers, after a contract proposal | one member of **each** group |
| `.claude/skills/robot-dsp`, `robot-cao`, `robot-deliverables`, `esp32-idf` | maintainers | one member of each group affected |
| `README.md`, `CONTRIBUTING.md`, `CLAUDE.md`, `.gitignore`, `docs/**`, `tools/**` | maintainers | one member of another group |
| `.github/**` (PR template, folder guard, CODEOWNERS) | maintainers only | the repository owner |

The **maintainers** are group 2 (`Yhan-ux`, `RoiNieva`). If you are in another group and something outside your folder
needs to change (a typo in a shared guide, a `.gitignore` line, a contract proposal), open an **Issue** describing it and a
maintainer makes the change. Each group keeps its status at the top of its own README, so you never need to edit the root
README for that.

### The Folder guard check

Group 3's members (`W4H-0324`, `ceed-jay`, `KenEspera`) may change only `group3-power-node/` and
`.claude/skills/power-node-dashboard/`. A GitHub Actions check, **Folder guard**, enforces this on every pull request:

- A PR by one of them that touches any other file shows a red ✗ *Folder guard* check and a comment listing the files.
  Remove those changes from the branch (`git checkout origin/main -- <file>`, commit, push) and the check turns green.
  **Do not merge a PR whose Folder guard check failed.**
- A direct push to `main` that changes files outside their folder opens an issue assigned to the repository owner.

The list of who is limited to which folders is `.github/folder-guard.json`. The check always runs the version on `main`,
so a PR cannot switch it off by editing it. (GitHub's free plan cannot block a merge by itself; with GitHub Pro the owner can
make the check and the `CODEOWNERS` reviews required.)

## Changing the interface contract

Spec Section 4: *"A change is agreed by all three groups and announced to the class before it is used."*
It is also graded ("Keeps the contract"). So:

1. Open a GitHub **Issue** titled `Contract proposal: ...` with the exact change (frame, bytes, units, rate) and why.
2. Get agreement from all three groups in the issue (a 👍 from each group's lead is enough) and announce it in class.
3. Only then a maintainer opens a `shared/` PR that changes `robot_can.h`, `robot_can.py` and the contract skill together,
   with one reviewer from each group. Each group then copies the new `robot_can.h` into its own firmware in its own PR.

A group **may** add MQTT topics under its own name (for example `robot/lidar/debug`) without asking.

## What never goes into the repository

- **Secrets:** Wi-Fi SSID and password, broker passwords, GitHub tokens. Put them in `sdkconfig` through `idf.py menuconfig`
  (the `sdkconfig` file is ignored), or in a `secrets.h` / `.env` file that is listed in `.gitignore`. Commit a
  `secrets.example.h` with dummy values instead.
- **Build output:** ESP-IDF `build/`, `managed_components/`; CubeIDE `Debug/`, `Release/`; Python `__pycache__/`, `.venv/`.
  `.gitignore` already covers these. If `git status` shows them, do not add them.
- **Huge files:** GitHub refuses files over 100 MB and warns above 50 MB. Put demo videos in the class drive and link them.
- Downloaded copies of course PDFs that are already in `docs/`.

## Fixing common mistakes

| Problem | Fix |
|---|---|
| Committed to `main` by accident (not pushed yet) | Commit or `git stash` any other open changes first. Then `git switch -c g1/my-work` (the commit stays on the new branch), `git switch main` and `git reset --hard origin/main` |
| Added a file you did not mean to (not pushed yet) | `git restore --staged <file>` before committing; after committing: `git reset --soft HEAD~1`, then re-add the right files |
| Pushed a password | Change the password **now** (it is exposed even if you delete the commit), then remove it in a new PR |
| `git push` rejected: "fetch first" | Someone pushed to your branch. `git pull`, then `git push` |
| `git pull` on `main` complains about local changes | `git stash`, `git pull`, `git stash pop` |
| Lost in a merge | `git merge --abort` puts things back as they were before the merge |

When unsure, stop and ask before running anything with `reset --hard` or `push --force`. Those discard work.

## Using Claude Code for git

Claude Code (open at the repository root) knows this workflow from `CLAUDE.md`. You can say *"make a branch for the
encoder work"*, *"commit only the encoder files"* or *"open a PR with our template and test evidence from this log"*.
Read what it proposes before you approve it. You are the one who answers for it at the demo.
