# seekr-hatchery

[![PyPI](https://img.shields.io/pypi/v/seekr-hatchery)](https://pypi.org/project/seekr-hatchery/)
[![Python](https://img.shields.io/badge/python-3.12%2B-blue)](https://pypi.org/project/seekr-hatchery/)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/Seekr-Technologies/seekr-hatchery/badge)](https://securityscorecards.dev/viewer/?uri=github.com/Seekr-Technologies/seekr-hatchery)
<!-- TODO: switch to dynamic badges once PyPI classifiers propagate and GitHub license detection stabilises:
[![Python](https://img.shields.io/pypi/pyversions/seekr-hatchery)](https://pypi.org/project/seekr-hatchery/)
[![License](https://img.shields.io/github/license/Seekr-Technologies/seekr-hatchery)](LICENSE)
-->

Task orchestration CLI for AI coding agents. Each task gets an isolated git worktree and its own agent session, sandboxed by default inside Docker.

**Sandboxing** *(on by default)* — each task runs in full isolation:
- 🐳 **Docker sandbox**: the agent runs inside a container with carefully scoped filesystem access — read-only repo, write-access only to its own worktree
- 🌿 **Isolated worktree**: each task gets its own prefixed git branch and worktree (`hatchery/<name>` by default), so parallel work never conflicts

**Task management** — structured workflow with persistent records:
- 📋 **Plan-first workflow**: plan → approval → implement → commit; enforced by task files the agent must follow
- 🔄 **Resumable sessions**: interrupted sessions pick up exactly where they left off via preserved session state
- 📄 **Task files as records**: each task file becomes a permanent ADR in the repo after completion

<!-- Regenerate SVGs: ./docs/resources/render-svg.sh -->
<p align="center">
<img src="docs/resources/demo-codex.svg" alt="Codex demo" width="680">
</p>

## Installation

```bash
uv tool install seekr-hatchery
```

To upgrade to the latest release:

```bash
uv tool upgrade seekr-hatchery
```

> **Note:** Do not pin a version on install (e.g. `==0.3.0`) — uv stores the constraint and will refuse to upgrade past it.

Requires Python 3.12+ and at least one agent:
- **OpenAI Codex**: `npm install -g @openai/codex` — `codex` on `$PATH`, `OPENAI_API_KEY`

## Quick start

```bash
# Start a new task
hatchery new add-auth

# Start a new task using OpenAI Codex
hatchery new add-auth --agent codex

# Start a free-form chat (name optional)
hatchery chat api-research

# Rename an existing chat
hatchery rename api-research auth-options

# Promote the chat to a task, preserving its conversation
hatchery promote auth-options add-auth

# Resume an interrupted session
hatchery resume add-auth

# Mark complete and remove the worktree
hatchery done add-auth

# See all tasks for this repo
hatchery list
```

## How it works

`hatchery new <name>` creates a git worktree on a prefixed branch (`hatchery/<name>` by default), drops a task file there for you to fill in, commits it, then launches an agent session pointed at that worktree. The agent runs inside a Docker sandbox by default — a starter Dockerfile is created automatically on first use. The agent plans, implements, commits, and marks the task complete — all inside the isolated branch. When you're satisfied, `hatchery done <name>` cleans up the worktree and leaves the branch ready to merge.

For exploratory work, `hatchery chat [name]` starts a free-form session in the current repository without a worktree or task file. Unnamed chats receive the next available `chat-N` name. After exiting the agent, use `hatchery rename <chat> <new-name>` to give the chat a clearer name, or `hatchery promote <chat> [task-name]` to create task scaffolding while preserving the conversation and sandbox state. A task name is required when promoting an auto-generated `chat-N`; a custom chat name is reused when the task name is omitted.

## Task workflow

When the agent starts a new task it is given a task file at `.hatchery/tasks/YYYY-MM-DD-<name>.md`. The expected workflow:

1. **Plan first** — at the beginning of a task, read the task file, inspect the repository, ask relevant questions, and propose a numbered plan. Repeat this for materially different or new work, not routine adjustments or bounded follow-ups.
2. **Execute the approved plan** — record the plan, implement it step by step, keep the task file current, and group related work into coherent commits.
3. **Discuss material changes** — discuss blockers or discoveries that materially affect the agreed scope or approach; handle routine implementation decisions independently.
4. **Complete the record** — mark the task complete and convert its file into a concise ADR containing the outcome and rationale rather than the working plan.

## Commands

| Command | Description |
|---|---|
| `new <name>` | Create worktree + branch, open task file, launch agent |
| `chat [name]` | Start a named or automatically numbered free-form chat |
| `rename <chat> <new-name>` | Rename a stopped chat without promoting it |
| `promote <chat> [task-name]` | Convert a stopped chat into a task while preserving its conversation |
| `resume <name>` | Reattach to the existing session exactly where it left off |
| `done <name>` | Remove worktree, retain branch, mark task complete |
| `archive <name>` | Remove worktree while retaining the branch and resumable session |
| `delete <name>` | Remove worktree, delete branch, erase all metadata |
| `list` | List chats and tasks with type and worktree-isolation status |
| `status <name>` | Show task metadata and the full task file |
| `self update` | Upgrade hatchery to the latest release |
| `config edit --global` | Edit the global config (`~/.hatchery/config.yaml`) in `$EDITOR` with validation |
| `config edit --local` | Edit this repo's config (`<repo>/.hatchery/config.yaml`) in `$EDITOR` with validation |
| `config edit system-prompt --global/--local` | Edit the system prompt for the selected scope |
| `config reset system-prompt --global/--local` | Replace the selected system prompt with the packaged default |
| `sandbox edit` | Edit the shared sandbox runtime config (`docker.yaml`) in `$EDITOR` with validation |
| `sandbox edit --local` | Edit the uncommitted user overlay (`docker.local.yaml`) |
| `sandbox harness edit --agent <name>` | Edit an agent's harness `Dockerfile.<agent>` in `$EDITOR` |
| `sandbox harness update --agent <name>` | Bump the agent harness pin to its latest release, rebuild to verify, and commit |
| `sandbox shell` | Build the sandbox image and drop into an interactive shell |
| `logs` | View or follow the hatchery log file (`~/.hatchery/hatchery.log`) |

`sandbox edit` and `sandbox harness edit/update` accept `--task <name>` to target a live task's build copy (its worktree, else the repo root), and `--commit/--no-commit` to control the auto-commit of the edited file (default from repo/global config; committed only when tracked). Without `--task`, they resolve the nearest `.hatchery/` from the current directory up to the repo root. `sandbox edit --local` instead edits the main checkout's uncommitted overlay and cannot be combined with `--task` or `--commit`.

All `new` / `resume` commands accept:
- `--no-docker` — skip the container even if a Dockerfile is present
- `--no-worktree` — reuse the current directory instead of creating a new worktree

`new` also accepts:
- `--from <ref>` — fork from a specific branch or commit (default: `HEAD`)
- `--branch <branch>` — use an explicit primary-repository branch instead of the configured prefix. Included repositories still use the configured prefix.
- `--editor / --no-editor` — force editor or prompt mode for the task objective. By default, hatchery prompts in the terminal; set `open_editor: true` in `~/.hatchery/config.yaml` to default to `$EDITOR`. If the editor is opened and the file is unchanged on close, the task is cancelled.
- `--commit / --no-commit` — control whether hatchery auto-commits its scaffolding (task file, Docker configuration). Default: from a repo-local `.hatchery/config.yaml` (`auto_commit: true/false`) if present, else the global config (`auto_commit: true`). Use `--no-commit` to keep all hatchery files out of the tracked repo — task records and Docker files stay at `<repo>/.hatchery/` but are hidden from git via `.git/info/exclude` instead of being committed. Set `auto_commit: false` in `~/.hatchery/config.yaml` to make no-commit the default everywhere, or in a repo's `.hatchery/config.yaml` to make it the default for just that repo.
- `--agent <name>` — choose the AI agent (auto-detected from installed agents)

`promote` resolves current repository/global configuration when creating the task and supports `--from`, `--branch`, `--no-worktree`, `--editor/--no-editor`, and `--commit/--no-commit`, matching the corresponding `new` behavior. Promotion must be run after exiting the chat because an active agent process cannot safely switch into a newly created worktree.

The chosen agent is stored in task metadata and re-used automatically on `resume`.

### System prompt configuration

Task agents receive a configurable shared workflow prompt, mode-specific task-record framing, and Hatchery's dynamically generated sandbox context. The framing preserves the distinct commit and no-commit instructions. The global workflow prompt is stored at `~/.hatchery/system-prompt.md` and is created from Hatchery's packaged default on first use:

```bash
hatchery config edit system-prompt --global
```

A repository can provide `<repo>/.hatchery/system-prompt.md` as a complete local override. Editing a missing local prompt starts it with the effective global content:

```bash
hatchery config edit system-prompt --local
```

The local prompt takes precedence when present; prompts are not concatenated. To overwrite either scope with the default shipped by the currently installed Hatchery version, run `hatchery config reset system-prompt --global` or `--local`.

The general YAML configuration follows the same explicit scope convention: `hatchery config edit --global` or `hatchery config edit --local`. The older `hatchery config edit global/local` forms remain accepted for compatibility. Sandbox-specific files remain under `hatchery sandbox` because they use repository/task scope rather than global/local scope.

### Branch prefix configuration

Task branches use `hatchery/` by default. Set `branch_prefix` in the global config to change it everywhere:

```yaml
# ~/.hatchery/config.yaml
branch_prefix: "agents/"
```

A repository can override the global value:

```yaml
# <repo>/.hatchery/config.yaml
branch_prefix: "team/tasks/"
```

The prefix is concatenated with the task name exactly as configured and does not need to end in `/`: for example, `agent-` creates `agent-my-task`, while `agents` creates `agentsmy-task`. Set it to an empty string (`branch_prefix: ""`) to use the task name directly. The resulting name must be a valid relative Git branch name. Repo-local configuration takes precedence over global configuration. Hatchery stores the selected prefix in task metadata so included-repository branches can still be resumed or deleted after configuration changes.

## Docker sandbox

By default, `new` and `resume` build a Docker image from the selected agent's `.hatchery/Dockerfile.<agent>` and run the agent inside it. On first `new`, if no matching Dockerfile exists, a starter is created for the selected agent and opened for editing. The sandbox launch banner shows the active worktree and Hatchery directory relative to the displayed repository; the Hatchery directory contains the Dockerfile and `docker.yaml` used for the session. Showing both paths makes it clear when a `--no-commit` worktree is using repository-level sandbox configuration. Configuration-validation and image-build errors also print the exact `docker.yaml` or `Dockerfile.<agent>` path involved.

The container receives:

- Full repo mounted read-only (for context)
- `.git/objects` and `.git/logs` read-write (so commits work)
- The task branch's `.git/refs/heads/<namespace>/` directory read-write (branch ref updates)
- The task worktree read-write (the only place edits land)
- `~/.codex` and a per-task auth config — Codex only
- `~/.gitconfig` read-only (commit identity)

A `.hatchery/docker.yaml` config file is also created alongside the Dockerfile.

### Custom mounts (`docker.yaml`)

`.hatchery/docker.yaml` controls extra host→container bind-mounts injected on every launch. The file is pre-populated with commented examples — uncomment what you need:

```yaml
schema_version: 1
mounts:
  # - "~/.kube:/home/hatchery/.kube:ro"
  # - "~/.aws:/home/hatchery/.aws:ro"
  # - "~/.config/gcloud:/home/hatchery/.config/gcloud:ro"
  # - "~/.oci:/home/hatchery/.oci:ro"
```

Mount format: `"host_path:container_path[:mode]"` — identical to Docker's own `-v` syntax.

- `~` is expanded to your home directory.
- `mode` defaults to `ro` (read-only) if omitted.
- Invalid entries are a hard error. Paths that do not exist on the host are silently skipped.

The file is tracked in git so every developer on the project gets the same mount configuration. Changes take effect on the next `new` or `resume`.

For machine- or user-specific settings, run:

```bash
hatchery sandbox edit --local
```

This creates `.hatchery/docker.local.yaml` in the main checkout and adds it to the repository-local `.git/info/exclude`, so it remains uncommitted and applies to sandbox shells and every task worktree. The local file accepts the same options as `docker.yaml`: mappings merge recursively, lists such as `mounts` and `environment` append to shared values, and local scalar values override shared values. Within `environment`, later local entries for the same variable take precedence.

Paths in the `include` section may be absolute, relative to the repository root, or home-relative with `~`. The same home expansion applies to quoted `--include`, `--include-rw`, and `--include-ro` CLI values rather than relying on shell expansion.

### Symlinked directories

A symlink stores a *path*, and that path only means the same thing inside the container when the mount's destination equals its source. Hatchery mirrors repo paths host→container precisely so that holds for your worktree. It does not hold under `$HOME`: the container's is `/home/hatchery`. So if you keep your agent config in a dotfiles repo — `~/.codex/skills/my-skill` symlinked to `~/.dotfiles/codex/skills/my-skill` — the link dangles in the sandbox and the skill is invisible to the agent, even though `skills/` itself is mounted.

The fix is one rule: **mount the link's target at whatever path the link resolves to as seen from inside the container.** The directory stays bound whole and nothing is mounted at the link's own path, so the link stays a link. Both relative and absolute links work, which matters because tools like GNU stow create relative links by default.

Agent config directories (`~/.codex/skills`, `memories`, `prompts`) do this always. For the worktree and your own `mounts:` entries it is opt-in, since it costs a walk of the tree per launch: set `follow_symlinks: true` in `.hatchery/docker.yaml`.

Three things worth knowing:

- **A mount whose own source is a symlink needs none of this.** `-v` resolves the source path, so a symlinked `~/.codex/AGENTS.md` — or a symlinked `skills/` directory — already lands on the target's inode. Only links *inside* a mounted directory survive to dangle.
- Your dotfiles paths become visible inside the sandbox at their real host paths, since that is where an absolute link expects them.
- Links are followed at any depth (pruning `.git`, `node_modules` and similar), so a real skill directory containing a symlinked `references/` works too.

### Persistent cache volumes (`docker.yaml`)

For package-manager caches (uv, pip, npm, …) a host bind-mount routes every cache read/write through virtiofs on macOS, which is slow for many-small-files patterns. Use a named docker/podman volume instead — it lives inside the container engine's storage, persists across `--rm` containers, and is shared by every sandbox that mounts it:

```yaml
volumes:
  - name: uv-cache
    path: /home/hatchery/.cache/uv
```

The volume is auto-created on first launch as `hatchery-<name>` and re-used afterwards. A bare name like `uv-cache` is shared across tasks and repos; suffix it (e.g. `uv-cache-myrepo`) to scope a cache to one repo. To free disk space later: `docker volume rm hatchery-uv-cache` (or `podman volume rm`).

### Clipboard image paste

Press **Ctrl-V** in the agent's TUI to attach an image from your host clipboard to the next prompt. Works on macOS, and on Linux with `wl-paste` or `xclip` installed — terminal-agnostic. Enabled by default; set `clipboard_images: false` in `.hatchery/docker.yaml` to disable.

### Sandbox sidecars

Hatchery uses host-side services to expose selected capabilities without
placing host credentials in the sandbox. See the sidecar documentation:

- [API credential proxy](docs/sidecars/api-proxy.md)
- [Kubernetes RBAC proxy](docs/sidecars/kubernetes.md)
- [OCI Object Storage credential proxy](docs/sidecars/oci.md)
- [S3 credential proxy](docs/sidecars/s3.md) — includes per-object authorization for bulk deletion.

### The container's `~/.codex`

The sandbox gets its own `~/.codex`, backed by a per-task volume rather
than your real one. On first launch hatchery seeds it with a
`config.toml` derived from your host config: settings like `model`,
`model_reasoning_effort`, MCP servers and TUI preferences carry over,
while every `base_url` and `experimental_bearer_token` is replaced with a
placeholder and the per-task proxy token. The agent's working directory
is marked trusted so codex doesn't prompt on startup.

Codex owns the file from then on — it can save a default model or a TUI
preference and those survive `resume`. Two consequences worth knowing:

- The sandbox never writes back to your host `~/.codex/config.toml`.
- Host config edits are picked up by *new* tasks, not by tasks that
  already exist.

`config.toml` is deliberately not a bind mount. Codex saves it
atomically — write a tmp file, then `rename()` over the target — and a
rename onto a single-file bind mount fails with `EBUSY` because the
target is a kernel mount point. That is what produced `failed to persist
config at ~/.codex/config.toml`.

`AGENTS.md`, `memories/`, `skills/` and `prompts/` *are* bind-mounted RW,
so those cross task boundaries and stay in sync with the host;
`model-catalog.json` is mounted read-only. The three directories resolve
symlinked entries — see [Symlinked
directories](#symlinked-directories).

### The container's `~/.pi/agent`

Hatchery bind-mounts your entire host `~/.pi/agent` read-write. Instructions
such as `AGENTS.md` and `APPEND_SYSTEM.md`, extensions, skills, profiles,
missions, npm packages, caches, and other user files are available without an
allowlist. New files in this directory are shared immediately, and sandbox
changes persist on the host. Pi's mount uses recursive symlink following:
directory targets are scanned for further dependency links too, with cycle
protection and without scanning paths hidden by the per-task overlays. Symlink
aliases that would re-expose overlaid host files or directories are not mounted.
This is generic mount behavior, not an extensions/skills allowlist. Newly added external
symlinks may require container recreation.

Five paths are overlaid with task-local state:

- `auth.json` and `models.json`: task-local files containing generated proxy
  configuration, never the host originals.
- `models-store.json`: a task-local, proxy-routed model catalog, never the host original.
- `bin/`: a per-task volume for Linux-compatible binaries.
- `sessions/`: a per-task volume so sandbox sessions remain separate from host
  sessions and persist across resume.

Before every launch, Hatchery sanitizes host `models.json` into a read-only
per-task copy. The wrapper merges custom model definitions and provider options
with proxy URLs and credentials into the task-local `models.json`. Host model
changes take effect on the next launch or resume. A read-only per-launch snapshot
of the host catalog is mounted as `hatchery-host-models-store.json`; the wrapper
writes its proxy-routed copy into the task-local `models-store.json`.
Each model retains its own upstream path. A provider's effective model URLs must
share one origin (scheme, host, effective port); implicit and explicit default
ports are equivalent, while distinct non-default ports remain distinct. Configure
separate providers for different origins. Pi runs with `PI_OFFLINE=1` so catalog
refreshes cannot overwrite proxy routes. For mixed model paths, explicit routed
chat-model definitions also preserve routing when Pi uses bundled models instead
of the cached catalog. All three generated JSON files use
single-file bind mounts: direct writes work, but atomic replacement via
`rename()` does not.

**Trust boundary:** everything else in `~/.pi/agent` is shared RW, including
backups such as `models.bak`. Do not keep credential-bearing backups there if
they must remain inaccessible to the sandbox. Settings and npm packages are
also writable and shared across tasks; the host model catalog is isolated from
sandbox writes.

Pi's `migrate_container_state` hook runs after image build and before per-launch
configuration, mount construction, or volume preparation. Its explicit storage
upgrade pathway is **V1 → V2**:

- **V1:** the old per-task `pi-dir` volume contains `sessions/`.
- **V2:** the host agent directory is shared, with per-task `pi-sessions` and
  `pi-bin` volumes.

A missing version marker means V1. A fresh task follows the same upgrade without
copying any history. For an existing V1 task, Hatchery copies `pi-dir/sessions/`
read-only into the new sessions volume and leaves the old volume untouched.

Readable JSON state under the task directory's `pi-container-state/` records the
layout version and any `IN_PROGRESS` upgrade. The filename and lock are scoped to
the runtime and immutable task identity. Progress and completion are written
atomically and synced to disk. Completion records V2; subsequent launches do not
replay the upgrade. An unexpected destination volume without a version marker,
a corrupt marker, or an unsupported version aborts rather than guessing.

On interrupted-upgrade recovery, Hatchery stops any orphaned import helper,
discards partial output, and retries before launching Pi. Missing legacy history
during recovery aborts without deleting remaining partial data. Existing
containers retain their old mounts until recreated.

Pi owns this pathway in `agents/pi/migrations.py`; it is independent of task and
configuration schema versions. Proxy configuration/catalog files are regenerated
per launch, so their initialization does not require an additional storage upgrade.
That module documents adding the next sequential
upgrade and retiring old steps only when support for their source layout is
explicitly dropped.

### Container runtime auto-detection

Hatchery prefers **Podman** as the sandbox runtime when it is installed, falling back to Docker otherwise. Podman is rootless-native: UID 0 inside the sandbox maps to the calling user on the host — not real root. No daemon required. If you have both installed, `podman info` is checked first.

### Podman-in-Podman (DinD)

DinD enables the agent to run a nested container engine inside its Docker sandbox — useful when your tasks involve building container images, running integration tests with Docker Compose, or any workflow that itself needs a container runtime.

**To enable:**

1. Uncomment the `── Podman-in-Podman (DinD)` block in `.hatchery/Dockerfile`. This installs `podman`, `fuse-overlayfs`, and `uidmap`, and wires up a passwordless `sudo` wrapper so the `hatchery` user can invoke Podman.

2. Set `dind: true` in `.hatchery/docker.yaml`:

   ```yaml
   schema_version: 1
   dind: true
   mounts: []
   ```

3. Run `hatchery new <name>` or `resume <name>` — the image rebuild is only slow the first time after the Dockerfile change; subsequent runs hit the layer cache.

**What you can do inside the container:**

```bash
# Run as the `hatchery` user inside the sandbox
podman run --rm hello-world
podman build -t my-image .
podman compose up
```

hatchery automatically provisions `.hatchery/seccomp.json` the first time DinD is enabled. This seccomp profile allows the extra syscalls required by Podman's user-namespace networking stack.

## Session environment

Every agent session launched by `new` or `resume` receives two environment variables:

| Variable | Value |
|---|---|
| `HATCHERY_TASK` | The task name (e.g. `add-auth`) |
| `HATCHERY_REPO` | Absolute path to the repo root |

### Statusline integration

You can show the active task and its branch in your terminal statusline. Example script:

```bash
hatchery_line=""
if [ -n "$HATCHERY_TASK" ]; then
    hatchery_branch=$(git -C "$HATCHERY_REPO" --no-optional-locks \
        rev-parse --abbrev-ref HEAD 2>/dev/null)
    cyan=$(printf '\033[0;36m'); yellow=$(printf '\033[0;33m'); reset=$(printf '\033[0m')
    hatchery_line="├ ${cyan}⬡ ${HATCHERY_TASK}${reset}  ${yellow}${hatchery_branch}${reset}"
fi
```

Then output `"$top\n$hatchery_line\n$bottom"` when `$hatchery_line` is non-empty, otherwise `"$top\n$bottom"`. This renders as:

```
┌ user@host  ~/path/to/repo  (hatchery/add-auth ●)  Sonnet
├ ⬡ add-auth  hatchery/add-auth
└ [14:32:01]  [████████░░░░░░░░░░░░] 38%
```

## Storage layout

```
<repo>/
  .hatchery/
    config.yaml            # optional repo-local config overrides
    Dockerfile             # optional sandbox definition
    docker.yaml            # optional Docker config (custom mounts, etc.)
    tasks/                 # task records: <date>-<name>/task.md
    worktrees/             # active worktrees
                           # commit mode: everything above except worktrees/ is
                           #   committed; worktrees/ is gitignored via .gitignore
                           # no-commit mode: same layout, but the whole .hatchery/
                           #   directory is hidden via .git/info/exclude instead
                           #   (never committed, never edits the tracked .gitignore)

~/.hatchery/
  config.yaml              # user config (agent, editor, commits, branch prefix)
  meta.json                # DB schema version
  hatchery.log             # always-on rotating log file (5 MB × 3 backups)
  tasks/                   # all per-task state, namespaced by repository
    <repo-id>/             # stable hash of the repo path
      <task-name>/         # one directory per task
        hatchery.log        # per-task log file (during runs)
        meta.json          # task metadata
        proxy_token        # Docker session: stable API proxy UUID
        COMMIT_EDITMSG     # Docker session: git sentinel file
        ORIG_HEAD          # Docker session: git sentinel file
        git_ptr            # Docker session: container-path .git pointer
```

## Logging

Hatchery always writes logs to disk — no flags needed. The file handler captures
**INFO** level by default, so proxy requests, RBAC decisions, and session lifecycle
events are on disk even when the console is quiet.

Console output (stderr) is shown during startup (Docker build, volume creation,
proxy start) and automatically detached before the agent sandbox launches so it
doesn't corrupt the agent's TUI.

**Two-tier file logging:**

- **Global** — `~/.hatchery/hatchery.log` (rotating, 5 MB × 3 backups).
  Accumulates everything across all commands and tasks.
- **Per-task** — when a task launches, a per-task handler is added alongside
  the global one at `~/.hatchery/tasks/<repo-id>/<name>/hatchery.log`. Both files
  receive all messages during the run. The per-task file is a clean, complete
  record for that task alone — no cross-task interleaving even if two hatchery
  spawns run concurrently.

Use `--log-level DEBUG` to see verbose output on the console (pre-launch) **and**
capture DEBUG in the log file:

```
hatchery --log-level DEBUG new my-task
```

Available levels: `DEBUG`, `INFO` (default), `WARNING`, `ERROR`.

### Viewing logs

```
hatchery logs              # global log (last 50 lines)
hatchery logs my-task      # per-task log
hatchery logs -n 100       # last 100 lines
hatchery logs my-task -f   # follow a task's log (tail -f)
```

## Development

```bash
uv sync          # install deps and editable package
uv run hatchery --help

uv run ruff format .
uv run ruff check --fix .
uv run pytest tests
```

Version is derived from git tags via `uv-dynamic-versioning`. Without a matching `v*.*.*` tag it resolves to `0.0.0.dev0`.

## Contributing

### PR title format

The PR title must follow [Conventional Commits](https://www.conventionalcommits.org/). The CI validates this on every PR.

```
<type>(<optional scope>)<!>: <description>
```

Allowed types: `feat`, `fix`, `docs`, `chore`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `revert`, `no-bump`

Individual commits on your branch are **not** validated — use whatever messages work for you while developing.

### Merging

All PRs are merged via **squash commit**. The squash commit message is set to the PR title, which is the only commit that lands on `main`.

### Version bumps

On every push to `main` the CI computes the next version from the squash commit message and creates an annotated git tag. `uv-dynamic-versioning` derives the package version from that tag.

| PR title prefix | Version bump |
|---|---|
| `no-bump:` | none — skips tag and release entirely |
| `feat!:` / any type with `!` | major — `x.0.0` |
| `feat:` | minor — `0.x.0` |
| `fix:`, `perf:` | patch — `0.0.x` |
| everything else | patch — `0.0.x` |

Most merges produce a release. Types like `chore`, `docs`, `refactor` etc. result in a patch bump. Use `no-bump:` to land a commit on `main` without cutting a release (e.g. for CI tweaks or documentation-only changes that do not warrant a version increment).

### Examples

```
feat(cli): add --dry-run flag
fix: handle missing config file gracefully
chore: update ruff to 0.16
refactor(worktree): extract branch-name validation
feat!: rename `new` command to `start`
no-bump: update CI workflow variables
```

### GitHub repository settings (for maintainers)

- **Settings > General > Pull Requests**: enable "Allow squash merging", set default commit message to "Pull request title"
