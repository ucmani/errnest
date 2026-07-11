"""Local Ollama backend — the zero-dependency default.

Talks to a local Ollama daemon over its HTTP API using ``httpx`` (a base
dependency), so no provider SDK is needed. Any connection problem degrades to
:class:`AIUnavailableError`; callers (search/surface) then fall back to plain
text matching.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

from .base import AIBackend, AIUnavailableError
from ..config import load_config


class OllamaBackend(AIBackend):
    def __init__(self) -> None:
        cfg = load_config().get("ai", {}).get("ollama", {})
        env_host = os.environ.get("OLLAMA_HOST")
        self._host = (env_host or cfg.get("host", "http://localhost:11434")).rstrip("/")
        self._embed_model = cfg.get("embed_model", "nomic-embed-text")
        self._gen_model = cfg.get("gen_model", "llama3")

    def _post(self, path: str, payload: Dict[str, Any], timeout: float = 30.0) -> Dict[str, Any]:
        try:
            import httpx
        except ImportError as exc:  # pragma: no cover - httpx is a base dep
            raise AIUnavailableError(
                "httpx package not installed. Run: pip install errnest"
            ) from exc
        try:
            resp = httpx.post(f"{self._host}{path}", json=payload, timeout=timeout)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # httpx.HTTPError, ConnectError, timeouts, JSON errors
            raise AIUnavailableError(
                f"Ollama unreachable at {self._host} ({exc.__class__.__name__}). "
                f"Is it running? Try: ollama serve"
            ) from exc

    def embed(self, text: str) -> List[float]:
        data = self._post("/api/embeddings", {"model": self._embed_model, "prompt": text})
        vector = data.get("embedding")
        if not isinstance(vector, list):
            raise AIUnavailableError("Ollama returned no embedding.")
        return [float(x) for x in vector]

    def generate(self, prompt: str) -> str:
        data = self._post(
            "/api/generate",
            {"model": self._gen_model, "prompt": prompt, "stream": False},
        )
        return str(data.get("response", ""))
