# Changelog

All notable changes to this project are documented in this file.

## [0.2.0] - 2026-07-12

### Added
- **Two-tier automatic error surfacing:**
  - **Tier 1 — `errnest shell-init zsh|bash`**: a fully automatic shell hook (native `preexec`/`TRAPZERR` on zsh; a `bash-preexec`-aware or DEBUG-trap fallback on bash) that captures every failed command and surfaces a past fix, with no AI call and a <200ms budget so it never adds noticeable latency to your prompt.
  - **Tier 2 — `errnest run <command>`**: wraps a command, tees its stderr (your terminal still sees everything, unchanged), and on failure stores the full redacted error with an embedding for real semantic search — higher quality than Tier 1's command-name-only matching.
- **`errnest explain <id>`** — generates an AI explanation of an error. Runs in a detached background process, so the command returns immediately; the result lands in `ai_explanation` whenever generation finishes. `--regenerate` to force a fresh one.
- **`errnest edit <id>`** — edit an error's fix text in `$EDITOR` (like `git commit -e`), with the error shown as commented-out context. A much better experience than passing a long fix as a CLI argument.
- **`errnest reopen <id>`** — revert a resolved or won't-fix error back to open; keeps the existing fix text.
- **`[capture]` config section** — policy controls for the Tier 1 hook: `auto_capture` (on/off), `min_exit_code`, `ignore_commands` (prefix match), `ignore_patterns` (regex), `surface_threshold`, `quiet`.
- **Dashboard**: `u` reopen keybinding; `e` explain keybinding with a persistent in-panel "Asking the model…" indicator (not just a toast that vanishes before generation finishes); copy-fix now uses a native clipboard tool.
- `ai.ollama` config gains `embed_timeout` / `gen_timeout` (generation defaults to a generous 180s, since its callers all run detached/backgrounded and there's no UX cost to waiting).
- New `Store` methods backing the above: `auto_capture_tier1`, `similar_to`, `list_with_embeddings`, `reopen`, `set_ai_explanation`.

### Fixed
- Dashboard startup/reload no longer blocks on a slow or unreachable AI backend — reachability probes run in the background (header shows "checking…" instead of freezing the whole UI for up to the configured timeout).
- Dashboard's background AI calls now run on true daemon threads instead of `asyncio.to_thread`'s default executor. Previously, a slow/hanging Ollama call could silently block the entire process from exiting on `q`/Ctrl-C — Python's `concurrent.futures` joins its non-daemon worker threads at interpreter exit, so `q` would appear to do nothing until the request finished or timed out.
- `errnest config set` now writes real TOML types (booleans, ints) instead of always writing strings. Previously `config set capture.auto_capture false` silently did nothing, because the *string* `"false"` is truthy in Python.
- Dashboard's copy-fix action now actually copies to the clipboard, via a native OS tool (`pbcopy` / `xclip` / `wl-copy` / `clip`), falling back to Textual's OSC 52 escape sequence only if none is found. The OSC-52-only approach silently failed on terminals that don't support it — notably macOS's default Terminal.app.
- `OllamaBackend` errors now distinguish a genuine timeout ("didn't respond within Ns") from a connection failure ("is it running?") — the two were previously reported identically, which made a slow-but-reachable model look "unreachable."

## [0.1.0] - 2026-07-11

Initial release.

### Added
- SQLite-backed error/fix knowledge base (`capture`, `resolve`, `dismiss`, `search`, `show`).
- Provider-agnostic AI layer (`errnest.ai`) — Ollama, OpenAI, OpenAI-compatible, Anthropic, Gemini — selected via `~/.errnest/config.toml`, with lazy SDK imports and graceful `AIUnavailableError` degradation.
- Semantic search with an offline text-overlap fallback when no embed backend is reachable.
- `errnest doctor` provider/model health check; `errnest config show`/`config set`.
- `errnest dashboard` — an interactive Textual TUI: filterable/searchable error list, detail view with semantically-similar-errors, resolve/dismiss/copy-fix actions, and a k-means pattern-clustering tab.
- Redaction of secrets and normalization of volatile tokens before anything is stored.
