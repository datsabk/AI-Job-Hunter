"""Pilot tests for the scrollable detail popup and the open-link shortcut."""

import asyncio

from aijobhunter.config import Settings
from aijobhunter.models import Job, RawJob
from aijobhunter.store import Store
from aijobhunter.tui import app as app_mod
from aijobhunter.tui.app import build_app


def _settings(tmp_path) -> Settings:
    profile = tmp_path / "profile.yaml"
    profile.write_text("name: Test Candidate\n", encoding="utf-8")
    db = str(tmp_path / "jobs.db")
    job = Job(
        source="s",
        external_id="1",
        url="http://example/u",
        apply_link="http://example/apply",
        title="Platform Engineer",
        company="Acme",
        location="Remote",
        description="lorem ipsum dolor sit amet " * 400,  # long -> must scroll
        keyword_score=2,
        matched_keywords=["python"],
    )
    with Store(db) as s:
        s.add_raw(RawJob(source="s", external_id="1", url="http://example/u"))
        s.save_parsed(job)
        s.set_filter_result(job, kept=True)
    return Settings(db_path=db, profile_config=str(profile))


def test_detail_popup_opens_and_is_scrollable(tmp_path):
    settings = _settings(tmp_path)

    async def scenario():
        app = build_app(settings)
        async with app.run_test() as pilot:
            await pilot.press("o")
            await pilot.pause()
            assert type(app.screen).__name__ == "DetailScreen"
            box = app.screen.query_one("#detail-box")
            # A long description overflows the 80%-height dialog -> scrollable.
            assert box.max_scroll_y > 0

    asyncio.run(scenario())


def test_open_link_shortcut_opens_browser(tmp_path, monkeypatch):
    settings = _settings(tmp_path)
    opened: list[str] = []
    monkeypatch.setattr(app_mod.webbrowser, "open", lambda url: opened.append(url))

    async def scenario():
        app = build_app(settings)
        async with app.run_test() as pilot:
            await pilot.press("l")  # from the main list
            await pilot.pause()

    asyncio.run(scenario())
    assert opened == ["http://example/apply"]  # prefers apply_link
