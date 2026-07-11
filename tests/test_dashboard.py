"""Tests for the `errnest dashboard` Textual TUI.

Embeddings are mocked (deterministic fixed vectors) so these never need a
running Ollama — same convention as test_ai_backends.py. Each test wraps its
async body in ``asyncio.run`` rather than pulling in pytest-asyncio, since
that's the only dependency it would add.
"""

from __future__ import annotations

import asyncio
from unittest import mock

import pytest

from errnest import dashboard as dashboard_module
from errnest.dashboard import ErrnestDashboard, compute_clusters, kmeans
from errnest.store import STATUS_OPEN, STATUS_RESOLVED, STATUS_WONT_FIX, Store


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("ERRNEST_DB", str(tmp_path / "errors.db"))
    monkeypatch.setenv("ERRNEST_CONFIG", str(tmp_path / "config.toml"))
    # Deterministic, no-network embeddings: hash the text into a small vector.
    def fake_embed(text: str):
        h = sum(text.encode())
        return [(h % (i + 7)) / 10.0 for i in range(8)]

    fake_backend = mock.Mock()
    fake_backend.embed.side_effect = fake_embed
    monkeypatch.setattr("errnest.store.get_embed_backend", lambda: fake_backend)
    return Store()


def seed(store, n=4):
    ids = []
    samples = [
        ("docker compose up", "bind for 0.0.0.0:5432 failed: port already in use", 1),
        ("pytest tests/", "ModuleNotFoundError: No module named 'httpx'", 1),
        ("npm run build", "network error while fetching docker image", 1),
        ("./deploy.sh", "permission denied: /var/run/docker.sock", 126),
    ]
    for i in range(n):
        cmd, err, code = samples[i % len(samples)]
        ids.append(store.add_error(cmd, err, exit_code=code))
    return ids


# --------------------------------------------------------------- data load ---

def test_loads_real_data_and_focuses_list(store):
    seed(store, 4)

    async def body():
        app = ErrnestDashboard(store=store)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            assert app.focused is not None and app.focused.id == "error-list"
            assert len(app._all_errors) == 4
            assert app._selected_id == app._all_errors[0].id

    run(body())


def test_empty_db_shows_onboarding(store):
    async def body():
        app = ErrnestDashboard(store=store)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            assert len(app.query(".onboarding")) == 1

    run(body())


# ------------------------------------------------------------------ filters ---

def test_tab_filtering_by_status(store):
    ids = seed(store, 4)
    store.set_fix(ids[0], "fixed it")
    store.dismiss(ids[1])

    async def body():
        app = ErrnestDashboard(store=store)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            app.action_tab_unresolved()
            await pilot.pause(0.1)
            assert all(e.status == STATUS_OPEN for e in app._visible)
            app.action_tab_resolved()
            await pilot.pause(0.1)
            assert all(e.status == STATUS_RESOLVED for e in app._visible)
            app.action_tab_all()
            await pilot.pause(0.1)
            assert len(app._visible) == 4

    run(body())


def test_tag_chip_click_filters(store):
    seed(store, 4)

    async def body():
        app = ErrnestDashboard(store=store)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            chips = app.query_one("FilterChips")
            docker_chip = next(c for c in chips.query("_Chip") if c.tag_name == "docker")
            await pilot.click(docker_chip)
            await pilot.pause(0.1)
            assert app._visible and all("docker" in dashboard_module.derive_tags(e) for e in app._visible)
            all_chip = next(c for c in chips.query("_Chip") if c.tag_name == "all")
            await pilot.click(all_chip)
            await pilot.pause(0.1)
            assert len(app._visible) == 4

    run(body())


# ---------------------------------------------------------------- mutations ---

def test_resolve_dismiss_copy_actions(store):
    ids = seed(store, 2)

    async def body():
        app = ErrnestDashboard(store=store)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            app._selected_id = ids[0]

            app.action_mark_resolved()
            await pilot.pause(0.1)
            assert store.get(ids[0])["status"] == STATUS_RESOLVED

            # Resolving again is a no-op (guarded), doesn't clear resolved_at.
            resolved_at = store.get(ids[0])["resolved_at"]
            app.action_mark_resolved()
            await pilot.pause(0.1)
            assert store.get(ids[0])["resolved_at"] == resolved_at

            app._selected_id = ids[1]
            app.action_dismiss()
            await pilot.pause(0.1)
            assert store.get(ids[1])["status"] == STATUS_WONT_FIX

    run(body())


# ------------------------------------------------------------------- search ---

def test_search_filters_when_embeddings_offline(store, monkeypatch):
    seed(store, 4)

    async def body():
        app = ErrnestDashboard(store=store)
        monkeypatch.setattr(app, "_embed_offline", True)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            app._embed_offline = True  # reload_data's probe would flip this back; pin it
            app._search_query = "docker"
            await app._apply_filters()
            assert app._visible
            assert all(
                "docker" in (e.error or "").lower() or "docker" in (e.failing_command or "").lower()
                for e in app._visible
            )

    run(body())


# ------------------------------------------------------------ similar errors ---

def test_similar_errors_excludes_self(store):
    ids = seed(store, 4)

    async def body():
        app = ErrnestDashboard(store=store)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            app._selected_id = ids[0]
            await app._show_selected()
            await pilot.pause(0.1)
            rows = list(app.query_one("#detail-similar").query("_SimilarRow"))
            assert all(r.match_id != ids[0] for r in rows)

    run(body())


def test_similar_errors_hidden_when_offline(store):
    ids = seed(store, 4)

    async def body():
        app = ErrnestDashboard(store=store)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            app._embed_offline = True
            app._selected_id = ids[0]
            await app._show_selected()
            await pilot.pause(0.1)
            assert app.query_one("#similar-label").display is False
            assert app.query_one("#detail-similar").display is False

    run(body())


# --------------------------------------------------------------- patterns ---

def test_patterns_gate_below_20(store):
    seed(store, 5)

    async def body():
        app = ErrnestDashboard(store=store)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            app.action_tab_patterns()
            await pilot.pause(0.1)
            assert app._patterns_cache is None

    run(body())


def test_patterns_computed_once_and_cached(store):
    seed(store, 24)

    async def body():
        app = ErrnestDashboard(store=store)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause(0.1)
            with mock.patch(
                "errnest.dashboard.compute_clusters", side_effect=compute_clusters
            ) as spy:
                app.action_tab_patterns()
                await pilot.pause(0.1)
                app.action_tab_all()
                await pilot.pause(0.1)
                app.action_tab_patterns()
                await pilot.pause(0.1)
                assert spy.call_count == 1
            assert app._patterns_cache is not None
            assert sum(c.count for c in app._patterns_cache) == 24

    run(body())


def test_kmeans_separates_distinct_clusters():
    vectors = (
        [[1.0, 0.0, 0.0]] * 3
        + [[0.0, 1.0, 0.0]] * 3
        + [[0.0, 0.0, 1.0]] * 3
    )
    assignments = kmeans(vectors, k=3)
    assert assignments[0:3] == [assignments[0]] * 3
    assert assignments[3:6] == [assignments[3]] * 3
    assert assignments[6:9] == [assignments[6]] * 3
    assert len(set(assignments)) == 3
