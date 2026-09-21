"""Tests for the LinkedIn adapter's Chrome-attach (CDP) launch path.

Browser automation itself can't be unit-tested without a real browser, so these
cover the pure URL resolution and the CDP acquisition wiring with a fake
Playwright — in particular that cleanup DISCONNECTS (does not kill) the user's
externally-launched Chrome.
"""

from urllib.parse import parse_qs, urlsplit

from aijobhunter.sources.linkedin import (
    LinkedInSource,
    _augment_url,
    _expand_urls,
    _paginate_url,
    _resolve_cdp_url,
)


# ---- _augment_url (time + remote filters) ----

def _qs(url):
    return parse_qs(urlsplit(url).query)


def test_augment_url_adds_time_and_remote_filters():
    url = "https://www.linkedin.com/jobs/search/?keywords=platform%20engineer"
    out = _augment_url(url, date_posted_days=2, remote=True)
    qs = _qs(out)
    assert qs["f_TPR"] == ["r172800"]  # 2 days * 86400 seconds
    assert qs["f_WT"] == ["2"]  # remote work type
    assert qs["keywords"] == ["platform engineer"]  # existing params preserved


def test_augment_url_preserves_existing_filters():
    # If the URL already sets f_WT / f_TPR, we don't override the author's intent.
    url = "https://www.linkedin.com/jobs/search/?keywords=sre&f_WT=3&f_TPR=r86400"
    out = _augment_url(url, date_posted_days=2, remote=True)
    qs = _qs(out)
    assert qs["f_WT"] == ["3"]
    assert qs["f_TPR"] == ["r86400"]


def test_augment_url_remote_disabled_skips_wt():
    url = "https://www.linkedin.com/jobs/search/?keywords=sre"
    out = _augment_url(url, date_posted_days=2, remote=False)
    qs = _qs(out)
    assert "f_WT" not in qs
    assert qs["f_TPR"] == ["r172800"]


def test_augment_url_no_time_filter_when_days_falsy():
    url = "https://www.linkedin.com/jobs/search/?keywords=sre"
    out = _augment_url(url, date_posted_days=0, remote=True)
    qs = _qs(out)
    assert "f_TPR" not in qs
    assert qs["f_WT"] == ["2"]


# ---- _paginate_url ----

def test_paginate_url_sets_start_offset():
    url = "https://www.linkedin.com/jobs/search/?keywords=sre&f_WT=2"
    assert _qs(_paginate_url(url, 0))["start"] == ["0"]
    assert _qs(_paginate_url(url, 1))["start"] == ["25"]
    assert _qs(_paginate_url(url, 2))["start"] == ["50"]


def test_paginate_url_replaces_existing_start():
    url = "https://www.linkedin.com/jobs/search/?keywords=sre&start=99"
    qs = _qs(_paginate_url(url, 1))
    assert qs["start"] == ["25"]  # only one, replaced


# ---- _expand_urls (augment + paginate) ----

def test_expand_urls_produces_page_variants():
    urls = ["https://www.linkedin.com/jobs/search/?keywords=sre"]
    out = _expand_urls(urls, {"date_posted_days": 2, "remote": True, "max_pages": 3})
    assert len(out) == 3
    starts = [_qs(u)["start"][0] for u in out]
    assert starts == ["0", "25", "50"]
    for u in out:
        assert _qs(u)["f_TPR"] == ["r172800"]
        assert _qs(u)["f_WT"] == ["2"]


def test_expand_urls_defaults():
    out = _expand_urls(["https://www.linkedin.com/jobs/search/?keywords=sre"], {})
    assert len(out) == 3  # default max_pages=3
    assert _qs(out[0])["f_TPR"] == ["r172800"]  # default 2 days
    assert _qs(out[0])["f_WT"] == ["2"]  # default remote=True


def test_expand_urls_multiple_bases():
    urls = [
        "https://www.linkedin.com/jobs/search/?keywords=a",
        "https://www.linkedin.com/jobs/search/?keywords=b",
    ]
    out = _expand_urls(urls, {"max_pages": 2})
    assert len(out) == 4  # 2 bases * 2 pages


# ---- _resolve_cdp_url ----

def test_resolve_cdp_url_explicit():
    assert _resolve_cdp_url({"cdp_url": "http://localhost:9999"}) == "http://localhost:9999"


def test_resolve_cdp_url_connect_flag_default_port():
    assert _resolve_cdp_url({"connect_cdp": True}) == "http://localhost:9222"


def test_resolve_cdp_url_connect_flag_custom_port():
    assert _resolve_cdp_url({"connect_cdp": True, "cdp_port": 9333}) == "http://localhost:9333"


def test_resolve_cdp_url_none_when_unset():
    assert _resolve_cdp_url({"use_real_chrome": True}) is None
    assert _resolve_cdp_url({}) is None


# ---- CDP acquisition wiring (fake Playwright) ----

class _FakePage:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class _FakeContext:
    def __init__(self, pages=None):
        self._pages = list(pages or [])

    @property
    def pages(self):
        return self._pages

    def new_page(self):
        page = _FakePage()
        self._pages.append(page)
        return page


class _FakeBrowser:
    def __init__(self, contexts):
        self.contexts = contexts
        self.closed = False

    def close(self):
        self.closed = True


class _FakeChromium:
    def __init__(self, browser):
        self._browser = browser
        self.cdp_url = None

    def connect_over_cdp(self, url):
        self.cdp_url = url
        return self._browser


class _FakePW:
    def __init__(self, browser):
        self.chromium = _FakeChromium(browser)


def test_launch_page_cdp_attaches_to_existing_context():
    ctx = _FakeContext()
    browser = _FakeBrowser([ctx])
    pw = _FakePW(browser)

    page, cleanup = LinkedInSource()._launch_page(pw, {"connect_cdp": True, "cdp_port": 9333})

    assert pw.chromium.cdp_url == "http://localhost:9333"
    assert isinstance(page, _FakePage)
    assert page in ctx.pages  # created inside the user's existing context


def test_launch_page_cdp_cleanup_disconnects_not_kills():
    ctx = _FakeContext()
    browser = _FakeBrowser([ctx])
    pw = _FakePW(browser)

    page, cleanup = LinkedInSource()._launch_page(pw, {"connect_cdp": True})
    cleanup()

    # Our page is closed and we disconnect the browser handle, but because Chrome
    # was launched externally, browser.close() only detaches — it does not quit
    # the user's Chrome. We assert we called it (disconnect), not context.close().
    assert page.closed is True
    assert browser.closed is True
