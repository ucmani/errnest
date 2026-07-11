# errnest

Local-first, provider-agnostic **error/fix memory**. Capture the errors you hit
and how you fixed them; errnest surfaces the past fix the next time a failure
looks the same — semantically, via embeddings, with an offline text-match
fallback.

## Install

```bash
pip install errnest                 # core (local Ollama backend)
pip install errnest[openai]         # + OpenAI / OpenAI-compatible
pip install errnest[anthropic]      # + Anthropic (generation)
pip install errnest[gemini]         # + Google Gemini
pip install errnest[all-providers]  # everything
```

## Use

```bash
some-failing-command 2>&1 | errnest capture -c "some-failing-command"
errnest resolve 1 "bumped the timeout in config.yaml"
errnest search "connection refused on startup"
errnest doctor          # check provider + models + credentials
errnest config show     # effective config, secrets masked
errnest config set ai.provider anthropic
```

## AI backends

The rest of errnest only calls `embed()` / `generate()` — it never references a
provider directly. The active provider comes from `[ai] provider` in
`~/.errnest/config.toml`:

```toml
[ai]
provider = "ollama"        # ollama | openai | openai-compatible | anthropic | gemini
embed_fallback = "ollama"  # used when the provider can't embed (e.g. anthropic)

[ai.ollama]
host = "http://localhost:11434"
embed_model = "nomic-embed-text"
gen_model = "llama3"

[ai.anthropic]
api_key_env = "ANTHROPIC_API_KEY"
gen_model = "claude-haiku-4-5"
```

Provider SDKs are imported lazily; a provider that is unreachable or missing its
SDK degrades to a clear `AIUnavailableError`, and search falls back to text
matching.

## Embedding in other tools

```python
from errnest import ErnestClient

client = ErnestClient()
fix = client.surface(stderr_text)      # -> str | None
recent = client.search(project, cwd=project_path, top_k=3)  # -> list[Match]
```
