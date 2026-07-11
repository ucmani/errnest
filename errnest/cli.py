"""``errnest`` command-line interface.

Exposes the error/fix knowledge base (``capture`` / ``resolve`` / ``search`` /
``show``), configuration (``config set`` / ``config show``), a ``doctor``
provider health check, and the interactive ``dashboard`` TUI. devnest mounts
this whole app under ``devnest errors``.
"""

from __future__ import annotations

import os
import sys
from typing import Optional

import typer
from rich.console import Console

from . import config as cfg
from .ai import get_backend, get_embed_backend
from .client import ErnestClient

app = typer.Typer(help="Local-first error/fix memory.", no_args_is_help=True)
config_app = typer.Typer(help="View and change errnest configuration.", no_args_is_help=True)
app.add_typer(config_app, name="config")
console = Console()


# --------------------------------------------------------------- KB commands ---

def _read_stdin() -> str:
    if not sys.stdin.isatty():
        return sys.stdin.read()
    console.print("[dim]Paste the error output, then press Ctrl-D:[/dim]")
    return sys.stdin.read()


@app.command("capture")
def capture(
    command: Optional[str] = typer.Option(None, "--command", "-c", help="The failing command."),
    exit_code: Optional[int] = typer.Option(None, "--exit-code", help="Exit code of the failing command."),
) -> None:
    """Capture a failing command + its error output (read from stdin) as unresolved."""
    if command is None:
        command = typer.prompt("Failing command")
    error_text = _read_stdin().strip()
    if not error_text:
        console.print("[yellow]No error text provided; nothing captured.[/yellow]")
        raise typer.Exit(code=1)
    error_id = ErnestClient().record(command, error_text, exit_code=exit_code)
    console.print(
        f"[green]Captured as error #{error_id}[/green] (unresolved). "
        f"When fixed: [cyan]errnest resolve {error_id} \"...\"[/cyan]."
    )


@app.command("resolve")
def resolve(
    error_id: int = typer.Argument(..., help="Error id to resolve."),
    fix: str = typer.Argument(..., help="How you fixed it."),
) -> None:
    """Record the fix for a captured error and mark it resolved."""
    if ErnestClient().resolve(error_id, fix):
        console.print(f"[green]Error #{error_id} marked resolved.[/green]")
    else:
        console.print(f"[red]No error #{error_id}.[/red]")
        raise typer.Exit(code=1)


@app.command("dismiss")
def dismiss(error_id: int = typer.Argument(..., help="Error id to mark won't-fix.")) -> None:
    """Mark an error as won't-fix (excluded from future auto-surfacing)."""
    if ErnestClient().dismiss(error_id):
        console.print(f"[yellow]Error #{error_id} marked won't-fix.[/yellow]")
    else:
        console.print(f"[red]No error #{error_id}.[/red]")
        raise typer.Exit(code=1)


@app.command("search")
def search(query: str = typer.Argument(..., help="What went wrong (natural language).")) -> None:
    """Return the most similar past errors + fixes."""
    matches = ErnestClient().search(query, top_k=3)
    if not matches:
        console.print("[yellow]No matching past errors.[/yellow]")
        return
    for m in matches:
        status = "[green]resolved[/green]" if m.resolved else "[yellow]unresolved[/yellow]"
        console.print(f"\n[bold]#{m.id}[/bold]  [dim]{m.score:.0%} match[/dim]  {status}  [dim]{m.date}[/dim]")
        console.print(f"  [dim]cmd:[/dim] {m.failing_command or '?'}")
        console.print(f"  [dim]err:[/dim] {m.error[:200]}")
        if m.fix:
            console.print(f"  [green]fix:[/green] {m.fix}")


@app.command("show")
def show(error_id: int = typer.Argument(..., help="Error id.")) -> None:
    """Show full detail for one error."""
    row = ErnestClient()._store.get(error_id)  # noqa: SLF001 - CLI is store-adjacent
    if row is None:
        console.print(f"[red]No error #{error_id}.[/red]")
        raise typer.Exit(code=1)
    console.print(f"[bold cyan]Error #{row['id']}[/bold cyan]")
    console.print(f"  timestamp:  {row['timestamp']}")
    console.print(f"  cwd:        {row['cwd']}")
    console.print(f"  command:    {row['failing_command'] or '-'}")
    console.print(f"  exit code:  {row['exit_code'] if row['exit_code'] is not None else '-'}")
    console.print(f"  git commit: {row['git_commit'] or '-'}")
    console.print(f"  status:     {row['status']}")
    console.print("\n[bold]Error (redacted):[/bold]")
    console.print((row["error_text_redacted"] or "").strip() or "[dim](none)[/dim]")
    if row["status"] == "resolved" and (row["fix_text"] or "").strip():
        console.print("\n[bold green]Fix:[/bold green]")
        console.print(row["fix_text"])
    if row["ai_explanation"]:
        console.print("\n[bold]AI explanation:[/bold]")
        console.print(row["ai_explanation"])


# --------------------------------------------------------------- dashboard ---

@app.command("dashboard")
def dashboard() -> None:
    """Interactive TUI over the error/fix store (search, filters, patterns)."""
    from .dashboard import ErrnestDashboard

    ErrnestDashboard().run()


# ------------------------------------------------------------------- config ---

@config_app.command("set")
def config_set(
    key: str = typer.Argument(..., help="Dotted key, e.g. ai.provider"),
    value: str = typer.Argument(..., help="New value, e.g. anthropic"),
) -> None:
    """Set a single config value and persist it to ~/.errnest/config.toml."""
    try:
        cfg.set_value(key, value)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from None
    console.print(f"[green]Set[/green] {key} = {value}  [dim]({cfg.config_path()})[/dim]")


@config_app.command("show")
def config_show() -> None:
    """Print the effective config with API-key-bearing values masked."""
    import json

    console.print_json(json.dumps(cfg.masked_config()))


# ------------------------------------------------------------------- doctor ---

def _reachable_backend(backend) -> bool:
    """Best-effort reachability probe that never raises."""
    try:
        backend.embed("ping")
        return True
    except NotImplementedError:
        # Provider can't embed (Anthropic); try generation instead.
        try:
            backend.generate("ping")
            return True
        except Exception:  # noqa: BLE001
            return False
    except Exception:  # noqa: BLE001
        return False


def _mark(ok: bool) -> str:
    return "[green]✓[/green]" if ok else "[red]✗[/red]"


@app.command("doctor")
def doctor() -> None:
    """Check the configured AI provider, models, and credentials."""
    ai = cfg.load_config().get("ai", {})
    provider = str(ai.get("provider", "ollama")).lower()
    section = ai.get(provider, {}) if isinstance(ai.get(provider), dict) else {}

    console.print("[bold]errnest doctor[/bold]")

    known = {"ollama", "openai", "openai-compatible", "anthropic", "gemini"}
    console.print(f"├── provider: {provider} {_mark(provider in known)}")

    # Embed fallback (only meaningful when the provider can't embed itself)
    if provider == "anthropic":
        fallback = str(ai.get("embed_fallback", "ollama"))
        try:
            reachable = _reachable_backend(get_embed_backend())
        except Exception:  # noqa: BLE001
            reachable = False
        state = "reachable" if reachable else "unreachable"
        console.print(f"├── embed fallback: {fallback} {_mark(reachable)} ({state})")

    # API key env var (skip for ollama, which needs none)
    key_env = section.get("api_key_env")
    if key_env and str(key_env).lower() != "none":
        is_set = bool(os.environ.get(key_env))
        console.print(f"├── {key_env}: {'set' if is_set else 'missing'} {_mark(is_set)}")

    # Generation model reachability
    gen_model = section.get("gen_model", "?")
    try:
        gen_ok = _reachable_backend(get_backend())
    except Exception:  # noqa: BLE001
        gen_ok = False
    gen_state = "reachable" if gen_ok else "unreachable"
    console.print(f"├── gen_model: {gen_model} {_mark(gen_ok)} ({gen_state})")

    # Embedding model reachability (routes through embed_fallback if needed)
    embed_provider = "ollama" if provider == "anthropic" else provider
    embed_section = ai.get(embed_provider, {}) if isinstance(ai.get(embed_provider), dict) else {}
    embed_model = embed_section.get("embed_model", "?")
    try:
        embed_ok = _reachable_backend(get_embed_backend())
    except Exception:  # noqa: BLE001
        embed_ok = False
    console.print(f"└── embed_model: {embed_model} via {embed_provider} {_mark(embed_ok)}")


def main() -> None:  # console_scripts entry point
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
