# -*- coding: utf-8 -*-
"""Tests for av_gather.py — dividend watchlist cache/parsing logic (no network)."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import av_gather  # noqa: E402


def test_load_watchlist_creates_example_file(tmp_path, monkeypatch):
    monkeypatch.setattr(av_gather, "STATE_DIR", tmp_path)
    monkeypatch.setattr(av_gather, "WATCHLIST_FILE", tmp_path / "dividend_watchlist.txt")

    tickers = av_gather.load_watchlist()

    assert tickers == av_gather.DEFAULT_WATCHLIST
    assert (tmp_path / "dividend_watchlist.txt").exists()


def test_load_watchlist_skips_blanks_and_comments(tmp_path, monkeypatch):
    watchlist_file = tmp_path / "dividend_watchlist.txt"
    watchlist_file.write_text("# comment\n\nibit\nschd\n", encoding="utf-8")
    monkeypatch.setattr(av_gather, "WATCHLIST_FILE", watchlist_file)

    tickers = av_gather.load_watchlist()

    assert tickers == ["IBIT", "SCHD"]


def test_cache_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(av_gather, "CACHE_DIR", tmp_path / "cache")

    assert av_gather.read_cache("IBIT") is None
    av_gather.write_cache("IBIT", {"data": [{"amount": "0.1"}]})
    cached = av_gather.read_cache("IBIT")

    assert cached == {"data": [{"amount": "0.1"}]}


def test_cache_expires_after_max_age(tmp_path, monkeypatch):
    monkeypatch.setattr(av_gather, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(av_gather, "CACHE_MAX_AGE_SECONDS", 0)

    av_gather.write_cache("IBIT", {"data": []})
    time.sleep(0.01)

    assert av_gather.read_cache("IBIT") is None


def test_fetch_dividends_raises_on_rate_limit_note(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"Note": "Thank you for using Alpha Vantage! Our standard API rate limit is..."}

    monkeypatch.setattr(av_gather.requests, "get", lambda *a, **k: FakeResponse())

    try:
        av_gather.fetch_dividends("IBIT", "fake-key")
        assert False, "expected RuntimeError"
    except RuntimeError as e:
        assert "IBIT" in str(e)
