from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote, urlencode

from engine.adapters.http import Fetch, HttpStatusError, get_json
from engine.workers.base import PermanentError, TransientError

MALFORMED = (KeyError, TypeError, ValueError, AttributeError, IndexError)
USER_AGENT = "video-engine/0.1"


@dataclass(frozen=True)
class Post:
    title: str
    url: str
    score: int
    comments: int
    subreddit: str


class RedditTop:
    """Public top.json listings; no login."""

    def __init__(self, fetch: Fetch = get_json) -> None:
        self.fetch = fetch

    def top(self, subreddit: str, period: str = "week", limit: int = 25) -> list[Post]:
        url = f"https://www.reddit.com/r/{quote(subreddit)}/top.json?" + urlencode({"t": period, "limit": limit})
        try:
            data = self.fetch(url, {"User-Agent": USER_AGENT})
        except HttpStatusError as exc:
            message = f"reddit r/{subreddit}: HTTP {exc.status}"
            if exc.status == 429 or exc.status >= 500:
                raise TransientError(message) from None
            raise PermanentError(message) from None
        posts = []
        try:
            for child in data.get("data", {}).get("children", []):
                item = child.get("data", {})
                posts.append(Post(
                    title=item.get("title", ""),
                    url="https://www.reddit.com" + item.get("permalink", ""),
                    score=int(item.get("score", 0)),
                    comments=int(item.get("num_comments", 0)),
                    subreddit=subreddit,
                ))
        except MALFORMED:
            raise PermanentError(f"reddit r/{subreddit}: malformed response") from None
        return posts


class FakeReddit:
    def __init__(self, posts: dict[str, list[Post]] | None = None, fail: set[str] | None = None) -> None:
        self.posts = posts or {}
        self.fail = fail or set()

    def top(self, subreddit: str, period: str = "week", limit: int = 25) -> list[Post]:
        if subreddit in self.fail:
            raise TransientError(f"reddit r/{subreddit}: fake failure")
        return list(self.posts.get(subreddit, []))[:limit]
