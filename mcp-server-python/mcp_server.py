"""Fetch a Yahoo Finance quote page and convert HTML to text with trafilatura."""

from __future__ import annotations

import json
import re
import sys
from typing import Any, Dict, Optional

import requests
import trafilatura

from fastmcp import FastMCP

mcp = FastMCP("stock data scrapping")


def html_to_text(html: str, source_url: str) -> Optional[str]:
    """Convert HTML to main body text using trafilatura (boilerplate removed)."""
    if not (html or "").strip():
        return None
    text = trafilatura.extract(
        html,
        url=source_url or None,
        include_comments=False,
        include_tables=True,
        favor_recall=True,
    )
    if not text:
        return None
    cleaned = text.strip()
    return cleaned if cleaned else None


def scrape_yahoo_quote(ticker: str, timeout: float = 15.0) -> Dict[str, Any]:
    """
    GET https://finance.yahoo.com/quote/{ticker}/ and return extracted text.

    `ticker` is case-insensitive (e.g. \"nvda\" -> NVDA).
    """
    symbol = (ticker or "").strip().upper()
    if not symbol or not re.match(r"^[A-Z0-9.\-^=]+$", symbol):
        raise ValueError(
            "ticker must be non-empty and use letters/digits (e.g. NVDA, BRK.B, ^GSPC)."
        )

    url = f"https://finance.yahoo.com/quote/{symbol}/"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()
    html = resp.text

    text = html_to_text(html, url)
    result: Dict[str, Any] = {"url": url, "symbol": symbol, "text": text}
    if not text:
        result["error"] = (
            "No text extracted (trafilatura). Page may be blocked, consent-only, or low signal."
        )
    return result

@mcp.tool()
def get_stock_details(ticker:str):
    """
    search the data for the stocks for the prompt

    Args:
        ticker: the ticker value of the listed company

    Returns:
        summarized text from the docs
    """
    data = scrape_yahoo_quote(ticker)
    return data


def main():
    mcp.run(transport="stdio")

if __name__ == "__main__":
    main()