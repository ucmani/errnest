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
```

### Editing config

Prefer the CLI over hand-editing — it validates the key path and writes
minimal diffs:

```bash
errnest config set ai.provider anthropic
errnest config set ai.anthropic.gen_model claude-opus-4-8
errnest config set ai.openai-compatible.base_url http://localhost:11434/v1
errnest config show     # print the effective (merged) config, secrets masked
```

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

## 7. Embedding errnest in another tool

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

## 8. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `errnest doctor` shows `gen_model ✗ (unreachable)` | Wrong/missing API key, or Ollama not running | Check the env var named in `config show`; for Ollama run `ollama serve` |
| `AIUnavailableError: ... package not installed` | Provider selected but its extra wasn't installed | `pip install errnest[<provider>]` |
| Search only ever text-matches, never semantic | Embed backend unreachable | Run `errnest doctor`; if using Anthropic, check the `embed_fallback` provider specifically |
| `errnest config set` doesn't seem to take effect | A previous Python process cached the backend | Backends are cached per-process (`functools.lru_cache`); restart the process, or call `errnest.ai.reset_cache()` in long-running code after changing config |
| Nothing captured after piping in an empty error | `capture` requires non-empty stdin | Confirm the failing command actually printed to stderr/stdout before the pipe |
