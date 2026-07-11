# Changelog

All notable changes to this project are documented in this file.

## [0.1.0] - 2026-07-11

Initial release.

### Added
- SQLite-backed error/fix knowledge base (`capture`, `resolve`, `dismiss`, `search`, `show`).
- Provider-agnostic AI layer (`errnest.ai`) — Ollama, OpenAI, OpenAI-compatible, Anthropic, Gemini — selected via `~/.errnest/config.toml`, with lazy SDK imports and graceful `AIUnavailableError` degradation.
- Semantic search with an offline text-overlap fallback when no embed backend is reachable.
- `errnest doctor` provider/model health check; `errnest config show`/`config set`.
- `errnest dashboard` — an interactive Textual TUI: filterable/searchable error list, detail view with semantically-similar-errors, resolve/dismiss/copy-fix actions, and a k-means pattern-clustering tab.
- Redaction of secrets and normalization of volatile tokens before anything is stored.
