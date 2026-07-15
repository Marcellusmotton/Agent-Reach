#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alpha Vantage dividend watchlist gatherer.

Fetches dividend history/schedule for a personal ticker watchlist via the
Alpha Vantage DIVIDENDS endpoint, caching each symbol's response locally so
repeat runs don't burn the (rate-limited) API quota.

Setup:
    export ALPHAVANTAGE_API_KEY=your_key_here

Usage:
    python av_gather.py                 # full watchlist, cached
    python av_gather.py IBIT --force    # single symbol, bypass cache

Watchlist:
    Edit ~/.agent-reach/dividend_watchlist.txt (one ticker per line, '#'
    comments allowed). The file is created with a small example list on
    first run if it doesn't already exist.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Optional

import requests
from loguru import logger
from rich.console import Console
from rich.table import Table

API_URL = "https://www.alphavantage.co/query"
CACHE_MAX_AGE_SECONDS = 24 * 60 * 60
REQUEST_DELAY_SECONDS = 12.5  # stay under the free-tier 5 requests/minute cap

STATE_DIR = Path.home() / ".agent-reach"
CACHE_DIR = STATE_DIR / "cache" / "alphavantage"
WATCHLIST_FILE = STATE_DIR / "dividend_watchlist.txt"

DEFAULT_WATCHLIST = ["IBIT", "SCHD", "JEPI"]

console = Console()


def ensure_watchlist_file() -> None:
    """Create the watchlist file with example tickers if it doesn't exist."""
    if WATCHLIST_FILE.exists():
        return
    STATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(STATE_DIR, 0o700)
    lines = [
        "# Agent Reach dividend watchlist — one ticker per line.",
        "# Lines starting with '#' are ignored. Edit freely.",
        *DEFAULT_WATCHLIST,
    ]
    WATCHLIST_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info(f"Created example watchlist at {WATCHLIST_FILE}")


def load_watchlist() -> list[str]:
    """Read tickers from the watchlist file, skipping blanks/comments."""
    ensure_watchlist_file()
    tickers = []
    for line in WATCHLIST_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        tickers.append(line.upper())
    return tickers


def cache_path(symbol: str) -> Path:
    return CACHE_DIR / f"{symbol.upper()}.json"


def read_cache(symbol: str) -> Optional[dict]:
    path = cache_path(symbol)
    if not path.exists():
        return None
    if time.time() - path.stat().st_mtime > CACHE_MAX_AGE_SECONDS:
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def write_cache(symbol: str, data: dict) -> None:
    CACHE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(CACHE_DIR, 0o700)
    cache_path(symbol).write_text(json.dumps(data), encoding="utf-8")


def fetch_dividends(symbol: str, api_key: str) -> dict:
    """Call Alpha Vantage's DIVIDENDS endpoint for a single symbol."""
    resp = requests.get(
        API_URL,
        params={"function": "DIVIDENDS", "symbol": symbol, "apikey": api_key},
        timeout=15,
    )
    resp.raise_for_status()
    data: Any = resp.json()
    for error_key in ("Error Message", "Note", "Information"):
        if error_key in data:
            raise RuntimeError(f"{symbol}: {data[error_key]}")
    return data


def gather(symbols: list[str], api_key: str, force: bool) -> dict[str, dict]:
    results: dict[str, dict] = {}
    for i, symbol in enumerate(symbols):
        cached = None if force else read_cache(symbol)
        if cached is not None:
            logger.debug(f"{symbol}: using cached data")
            results[symbol] = cached
            continue
        if i > 0:
            time.sleep(REQUEST_DELAY_SECONDS)
        logger.info(f"{symbol}: fetching from Alpha Vantage")
        try:
            data = fetch_dividends(symbol, api_key)
        except (requests.RequestException, RuntimeError) as e:
            logger.warning(f"{symbol}: {e}")
            continue
        write_cache(symbol, data)
        results[symbol] = data
    return results


def render_table(results: dict[str, dict]) -> None:
    table = Table(title="Dividend Watchlist")
    table.add_column("Symbol")
    table.add_column("Ex-Date")
    table.add_column("Pay Date")
    table.add_column("Amount")

    for symbol, data in results.items():
        history = data.get("data") or []
        if not history:
            table.add_row(symbol, "-", "-", "-")
            continue
        latest = history[0]
        table.add_row(
            symbol,
            latest.get("ex_dividend_date", "-"),
            latest.get("payment_date", "-"),
            str(latest.get("amount", "-")),
        )

    console.print(table)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "symbol", nargs="?", help="Single ticker to gather (defaults to the full watchlist)"
    )
    parser.add_argument(
        "--force", action="store_true", help="Bypass the cache and refetch from Alpha Vantage"
    )
    args = parser.parse_args()

    api_key = os.environ.get("ALPHAVANTAGE_API_KEY")
    if not api_key:
        logger.error("ALPHAVANTAGE_API_KEY is not set. Get a free key at alphavantage.co.")
        return 1

    symbols = [args.symbol.upper()] if args.symbol else load_watchlist()
    if not symbols:
        logger.warning(f"Watchlist is empty. Edit {WATCHLIST_FILE} to add tickers.")
        return 0

    results = gather(symbols, api_key, args.force)
    render_table(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
