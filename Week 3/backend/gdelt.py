"""Fetch only GDELT discovery metadata. Publisher pages are never downloaded."""
from datetime import UTC, datetime
from time import monotonic
from threading import Lock

import httpx
from pydantic import ValidationError

from .analysis import Article

URL = "https://api.gdeltproject.org/api/v2/doc/doc"
QUERY = '("port strike" OR "dockworkers strike" OR "shipping disruption" OR "semiconductor shortage" OR "factory shutdown" OR "material shortage" OR "transport delays" OR "trade restrictions" OR "port flooding") sourcelang:english'
lock = Lock()
next_attempt = 0.0


class FeedError(Exception):
    def __init__(self, status, message, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def parse_feed(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("articles"), list):
        raise FeedError(502, "GDELT returned an unexpected article list.")
    articles = []
    for row in payload["articles"]:
        if not isinstance(row, dict):
            continue
        try:
            seen = datetime.strptime(row["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            articles.append(Article(title=row["title"], url=row["url"], source=row["domain"], observed_at=seen))
        except (KeyError, TypeError, ValueError, ValidationError):
            continue
    if payload["articles"] and not articles:
        raise FeedError(502, "GDELT returned no usable metadata.")
    return articles


def fetch():
    global next_attempt
    with lock:
        if monotonic() < next_attempt:
            raise FeedError(429, "GDELT cooldown is active. Retry later.", int(next_attempt-monotonic())+1)
        next_attempt = monotonic() + 6
        try:
            response = httpx.get(URL, params={"query": QUERY, "mode": "ArtList", "format": "json",
                                              "timespan": "7d", "maxrecords": 25, "sort": "DateDesc"},
                                 timeout=httpx.Timeout(25, connect=6))
            if response.status_code == 429:
                delay = response.headers.get("retry-after", "60")
                next_attempt = monotonic() + (min(int(delay), 86400) if delay.isdecimal() else 60)
                raise FeedError(429, "GDELT rate limit reached. Retry later.", int(next_attempt-monotonic())+1)
            response.raise_for_status()
            return parse_feed(response.json())
        except httpx.TimeoutException:
            raise FeedError(504, "GDELT timed out.") from None
        except (httpx.HTTPError, ValueError):
            raise FeedError(502, "GDELT is unavailable or returned invalid JSON.") from None
