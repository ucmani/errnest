# errnest — usage manual

errnest is a local-first error/fix memory. You capture a command that failed
and the error it produced; later, when something similar fails again, errnest
surfaces the fix you used last time — matched semantically (via embeddings)
when an AI backend is available, or by plain text overlap when it isn't.

This manual covers installation, every environment variable and config key,
all CLI commands, and worked examples for each supported AI provider.

---

## 1. Install

```bash
pip install errnest                 # core only — local Ollama backend, no extra SDKs
pip install errnest[openai]         # + OpenAI / OpenAI-compatible servers
pip install errnest[anthropic]      # + Anthropic (generation only)
pip install errnest[gemini]         # + Google Gemini
pip install errnest[all-providers]  # every provider SDK
```

No provider is required to install errnest — with nothing configured it talks
to a local Ollama daemon, and if Ollama isn't running either, errnest still
works: search falls back to plain-text matching instead of embeddings.

Verify the install:

```bash
errnest --help
errnest doctor
```

---

## 2. Environment variables

Set these **before** running errnest, as needed:

| Variable | Purpose | Default | Required? |
|---|---|---|---|
| `ERRNEST_CONFIG` | Path to the config file | `~/.errnest/config.toml` | No |
| `ERRNEST_DB` | Path to the SQLite error store | `~/.errnest/errors.db` | No |
| `ERRNEST_SIM_THRESHOLD` | Cosine-similarity cutoff (0–1) for `surface()` to consider a match confident enough to show | `0.7` | No |
| `OLLAMA_HOST` | Ollama daemon URL | `http://localhost:11434` | No (only if Ollama runs elsewhere) |
| One of `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` (or a custom name) | API key for the active provider | — | **Yes**, if you set `[ai] provider` to `openai`, `anthropic`, or `gemini` |

The API key variable's *name* is configurable — see `api_key_env` below. You
never hardcode a key in the config file; only the env var name that holds it.

**Quick examples:**

```bash
# Point errnest at a project-scoped store/config (e.g. in CI or per-repo):
export ERRNEST_DB=/tmp/ci-errors.db
export ERRNEST_CONFIG=/tmp/ci-errnest.toml

# Ollama running on another host:
export OLLAMA_HOST=http://192.168.1.20:11434

# Using Anthropic for generation:
export ANTHROPIC_API_KEY=sk-ant-...

# Using OpenAI:
export OPENAI_API_KEY=sk-...

# Using Gemini:
export GEMINI_API_KEY=AIza...

# Loosen/tighten what counts as "the same error" when auto-surfacing:
export ERRNEST_SIM_THRESHOLD=0.6   # more matches, some noisier
```

---

## 3. Configuration file

Location: `~/.errnest/config.toml` (or `$ERRNEST_CONFIG`). It's optional —
omit it entirely and errnest runs on the defaults (Ollama, localhost).

Only write the keys you want to override; everything else falls back to
defaults.

### Full reference with defaults

```toml
[ai]
provider = "ollama"          # ollama | openai | openai-compatible | anthropic | gemini
embed_fallback = "ollama"    # used for embeddings when `provider` can't embed (anthropic)

[ai.ollama]
host = "http://localhost:11434"
embed_model = "nomic-embed-text"
gen_model = "llama3"
embed_timeout = 30           # seconds
gen_timeout = 180            # seconds — generous by default: `explain`/`run`
                              # generate in the background, so a slow local
                              # model isn't a UX problem the way a short
                              # timeout would make it look "unreachable"

[ai.openai]
api_key_env = "OPENAI_API_KEY"
embed_model = "text-embedding-3-small"
gen_model = "gpt-4o-mini"

[ai.openai-compatible]
api_key_env = "OPENAI_API_KEY"   # set to "none" if the server needs no auth
base_url = "http://localhost:8000/v1"
embed_model = "text-embedding-3-small"
gen_model = "gpt-4o-mini"

[ai.anthropic]
api_key_env = "ANTHROPIC_API_KEY"
gen_model = "claude-haiku-4-5"
# No embed_model — Anthropic has no embeddings API.
# Embeddings route through [ai] embed_fallback instead (default: ollama).

[ai.gemini]
api_key_env = "GEMINI_API_KEY"
embed_model = "models/text-embedding-004"
gen_model = "gemini-1.5-flash"

[capture]
# Policy for the Tier 1 shell hook (`errnest shell-init`) — never applies to
# `errnest run`, which is an explicit, deliberate invocation.
auto_capture = true          # false disables the hook entirely
min_exit_code = 1            # ignore exit codes below this (0 = success)
surface_threshold = 1        # min resolved matches needed to show a fix box;
                              # 0 = always show something, even "no past fixes"
quiet = false                # true = capture silently, never print a box
ignore_commands = [          # prefix match — "git status" also excludes
  "cd", "ls", "cat", "echo", "man", "git log",  # "git status --short"
  "git status", "git diff", "clear", "exit",
]

[capture.ignore_patterns]
patterns = ["^vim ", "^nano ", "^less "]   # regex, matched against the command
```

### Editing config

Prefer the CLI over hand-editing — it validates the key path and writes
minimal diffs:

```bash
errnest config set ai.provider anthropic
errnest config set ai.anthropic.gen_model claude-opus-4-8
errnest config set ai.openai-compatible.base_url http://localhost:11434/v1
errnest config set capture.auto_capture false     # coerced to a real bool
errnest config set capture.min_exit_code 2         # coerced to a real int
errnest config show     # print the effective (merged) config, secrets masked
```

Values are coerced to the right TOML type automatically — `"true"`/`"false"`
become real booleans, numeric strings become ints/floats, everything else
stays a string. This matters: a config value that's supposed to be a boolean
but ends up stored as the *string* `"false"` would be truthy in Python and
silently fail to do anything.

List-valued keys (`capture.ignore_commands`, `capture.ignore_patterns.patterns`)
can't be set via `config set` (it only writes scalars) — edit
`~/.errnest/config.toml` directly for those.

`config show` never prints a raw API key — it shows the env var name and
whether it's currently set, e.g. `"ANTHROPIC_API_KEY (set)"`.

---

## 4. Choosing a provider — setup per backend

### Ollama (default, zero setup)

```bash
ollama serve                      # if not already running
ollama pull nomic-embed-text
ollama pull llama3
# no config or env vars needed — this is the default
errnest doctor
```

### OpenAI

```bash
pip install errnest[openai]
export OPENAI_API_KEY=sk-...
errnest config set ai.provider openai
errnest doctor
```

### OpenAI-compatible server (e.g. a local vLLM / LM Studio endpoint)

```bash
pip install errnest[openai]
errnest config set ai.provider openai-compatible
errnest config set ai.openai-compatible.base_url http://localhost:8000/v1
errnest config set ai.openai-compatible.api_key_env none   # if no auth needed
errnest doctor
```

### Anthropic (generation only — needs an embed fallback)

```bash
pip install errnest[anthropic]
export ANTHROPIC_API_KEY=sk-ant-...
errnest config set ai.provider anthropic
# embed_fallback defaults to "ollama" — make sure Ollama is running,
# or point the fallback elsewhere:
errnest config set ai.embed_fallback openai   # requires OPENAI_API_KEY too
errnest doctor
```

### Gemini

```bash
pip install errnest[gemini]
export GEMINI_API_KEY=AIza...
errnest config set ai.provider gemini
errnest doctor
```

---

## 5. `errnest doctor` — health check

Run this after any config change. It reports the active provider, the embed
fallback (if applicable), whether the API key env var is set, and whether the
generation/embedding models are actually reachable:

```text
$ errnest doctor
errnest doctor
├── provider: anthropic ✓
├── embed fallback: ollama ✓ (reachable)
├── ANTHROPIC_API_KEY: set ✓
├── gen_model: claude-haiku-4-5 ✓ (reachable)
└── embed_model: nomic-embed-text via ollama ✓
```

A red `✗` on `gen_model`/`embed_model` means the request was attempted and
failed (bad key, model not found, network down) — `errnest search`/`capture`
will degrade accordingly (offline text matching) rather than error out.

---

## 6. CLI usage — the error/fix workflow

### Capture a failure

Pipe the error output in, or paste it interactively:

```bash
# From a failing command:
npm run build 2>&1 | errnest capture -c "npm run build"

# Interactively:
errnest capture -c "docker compose up"
# Paste the error output, then press Ctrl-D
```

This prints the new error's id, e.g. `Captured as error #7 (unresolved).`

### Resolve it

Once you've fixed it, record how:

```bash
errnest resolve 7 "bumped the healthcheck timeout to 60s in docker-compose.yml"
```

For anything longer than a one-liner, `errnest edit 7` opens the fix in
`$EDITOR` instead (see [§7](#7-automatic-error-surfacing--ai-explanations)).

### Changed your mind?

```bash
errnest dismiss 7    # won't-fix — excluded from future auto-surfacing
errnest reopen 7     # revert resolved/won't-fix back to open; keeps the fix text
```

### Search past errors

```bash
errnest search "connection refused on startup"
```

```text
#7  92% match  resolved  2026-07-11
  cmd: docker compose up
  err: Error response from daemon: driver failed programming external connectivity...
  fix: bumped the healthcheck timeout to 60s in docker-compose.yml
```

### Show full detail

```bash
errnest show 7
```

---

## 7. Automatic error surfacing & AI explanations

### Tier 1 — the shell hook (fast, no AI call)

```bash
eval "$(errnest shell-init zsh)"    # add this line to ~/.zshrc
eval "$(errnest shell-init bash)"   # or ~/.bashrc
```

Every failed command now gets captured automatically, and if it matches a
past *resolved* error's command string exactly, a fix box prints — no
`errnest capture` needed. It's deliberately cheap: no embedding, no AI call,
a <200ms budget, because it runs on **every** failed command. Matching is by
exact command string, not semantic similarity — that's Tier 2's job.

zsh uses its native `preexec`/`TRAPZERR` hooks (exact). bash has no
equivalent, so it uses [bash-preexec](https://github.com/rcaloras/bash-preexec)
if `~/.bash-preexec.sh` is present, else a `trap ... DEBUG` approximation that
can occasionally misattribute the command inside pipelines/compound commands.

Tune what gets captured via `[capture]` in `~/.errnest/config.toml` — see
[§3](#3-configuration-file). After changing `ignore_commands` or
`min_exit_code`, re-run `eval "$(errnest shell-init ...)"` (or restart your
shell) to bake the new values into the hook's fast-path check — the
authoritative check (`errnest _auto_capture`, called internally) always reads
config fresh regardless, so correctness never depends on re-sourcing, only
the shell-level fast-path does.

To disable the hook without removing the `eval` line: `errnest config set
capture.auto_capture false`.

### Tier 2 — `errnest run` (full detail, real semantic search)

```bash
errnest run docker compose up
errnest run pytest tests/
errnest run pip install -r requirements.txt
```

Wraps the command: stdout passes through unchanged, stderr is teed (your
terminal sees it exactly as normal, while errnest also captures it). On
failure, the full redacted stderr is stored with an embedding and searched
semantically against your history — this is the "real deal" compared to Tier
1's exact-command matching.

```text
── errnest captured error (exit 1) ─────────────────────
Stored as #12  (errnest resolve 12 "..." to add a fix)

AI explanation generating in the background — check `errnest show 12` shortly.

Similar past errors:
● 94% — Port 5432 already in use (docker compose up, 2d ago)
  Fix: docker stop $(docker ps -q --filter publish=5432)
─────────────────────────────────────────────────────────
```

Flags starting with `-`/`--` in the wrapped command reach the wrapped command
itself, not errnest (`errnest run pip install -r requirements.txt` passes
`-r` through to `pip`). `--explain`/`--no-explain` (before the wrapped
command) controls whether an AI explanation is generated — on by default.

### AI explanations

```bash
errnest explain 12               # generate (or print a cached) explanation
errnest explain 12 --regenerate  # force a fresh one
```

Generation always runs in a **detached background process** — the command
returns in well under a second regardless of how long the model takes.
Check back with `errnest show 12`, `errnest explain 12` again (prints the
cached result), or the dashboard. The same applies to `errnest run`'s
automatic explanation and the dashboard's `e` keybinding — nothing in errnest
blocks your terminal waiting on a slow local model.

If explanation generation keeps failing, the failure reason (timeout,
connection refused, missing model, ...) is now surfaced directly — in the
dashboard via a notification, or check `errnest doctor` for the underlying
provider/model status.

---

## 8. Embedding errnest in another tool

```python
from errnest import ErnestClient

client = ErnestClient()

# Automatic "have I seen this before?" check — never raises, returns None
# if there's no confident, resolved match:
fix = client.surface(stderr_text)
if fix:
    print(f"Past fix: {fix}")

# Browse recent errors for a specific project directory:
matches = client.search("build failed", cwd="/path/to/project", top_k=3)
for m in matches:
    print(m.date, m.error[:80], "->", m.fix)

# Record programmatically:
error_id = client.record("pytest", "AssertionError: ...", cwd="/path/to/project")
client.resolve(error_id, "fixed the fixture ordering in conftest.py")
```

`ErnestClient(db_path=..., threshold=0.8)` lets you point at a specific store
and tighten/loosen the match threshold per-instance, overriding
`ERRNEST_DB` / `ERRNEST_SIM_THRESHOLD`.

Every provider-facing call inside errnest is defensive: `surface()` and
`search()` never raise — a down provider or missing SDK just means fewer or
no matches, not a crash in your host tool.

---

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `errnest doctor` shows `gen_model ✗ (unreachable)` | Wrong/missing API key, or Ollama not running | Check the env var named in `config show`; for Ollama run `ollama serve` |
| `AIUnavailableError: ... package not installed` | Provider selected but its extra wasn't installed | `pip install errnest[<provider>]` |
| Search only ever text-matches, never semantic | Embed backend unreachable | Run `errnest doctor`; if using Anthropic, check the `embed_fallback` provider specifically |
| `errnest config set` doesn't seem to take effect | A previous Python process cached the backend | Backends are cached per-process (`functools.lru_cache`); restart the process, or call `errnest.ai.reset_cache()` in long-running code after changing config |
| Nothing captured after piping in an empty error | `capture` requires non-empty stdin | Confirm the failing command actually printed to stderr/stdout before the pipe |
| `errnest explain` / `errnest run` say the backend is "unreachable" but `doctor` says it's fine | `doctor` sends a trivial "ping" prompt; a real explanation prompt against a slow local model can take much longer | Check `[ai.ollama] gen_timeout` (default 180s) is high enough for your model; the dashboard now shows the actual failure reason (timeout vs. connection refused) instead of a generic message |
| Tier 1 shell hook isn't firing for a command you expect it to | `min_exit_code`, `ignore_commands`, or `ignore_patterns` filtered it, or the shell script is stale | Check `[capture]` in config; re-run `eval "$(errnest shell-init <shell>)"` after changing those keys |
| Dashboard's copy-fix (`c`) doesn't seem to copy anything | Your terminal doesn't support OSC 52 and no native clipboard tool (`pbcopy`/`xclip`/`wl-copy`/`clip`) was found | Install one for your platform; errnest tries it before falling back to OSC 52 |
| Pressing `q` in the dashboard used to hang, needing Ctrl-C | Fixed as of 0.2.0 — background AI calls now run on daemon threads, which never block process exit | Upgrade; if it still happens, check for stray `errnest` processes competing for the same local model (`ps aux \| grep errnest`) |
