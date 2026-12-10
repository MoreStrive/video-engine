from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlencode

from engine.adapters.http import Fetch, HttpStatusError, get_json
from engine.workers.base import PermanentError, TransientError

MALFORMED = (KeyError, TypeError, ValueError, AttributeError, IndexError)
API = "https://www.googleapis.com/youtube/v3/"


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    views: int
    published_at: str
    channel: str
    url: str


class YouTubeSearch:
    """Read-only YouTube Data API v3 with an API key (no OAuth)."""

    def __init__(self, api_key: str | None, fetch: Fetch = get_json) -> None:
        self.api_key = api_key
        self.fetch = fetch

    def _get(self, endpoint: str, **params) -> dict:
        if not self.api_key:
            raise PermanentError("YOUTUBE_API_KEY is not set (add it to .env)")
        url = API + endpoint + "?" + urlencode({**params, "key": self.api_key})
        try:
            return self.fetch(url, {})
        except HttpStatusError as exc:
            message = f"youtube {endpoint}: HTTP {exc.status}"
            if (exc.status == 403 and "quotaExceeded" in exc.body) or exc.status == 429 or exc.status >= 500:
                raise TransientError(message) from None
            raise PermanentError(message) from None

    def channel_uploads(self, handle: str, limit: int = 50) -> list[Video]:
        data = self._get("channels", part="contentDetails", forHandle=handle)
        try:
            items = data.get("items") or []
            if not items:
                raise PermanentError(f"youtube: no channel for handle {handle}")
            playlist = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        except MALFORMED:
            raise PermanentError("youtube channels: malformed response") from None
        listing = self._get("playlistItems", part="contentDetails", playlistId=playlist, maxResults=min(limit, 50))
        try:
            ids = [item["contentDetails"]["videoId"] for item in listing.get("items", [])]
        except MALFORMED:
            raise PermanentError("youtube playlistItems: malformed response") from None
        return self._videos(ids, channel=handle)

    def search(self, keyword: str, limit: int = 25) -> list[Video]:
        data = self._get("search", part="snippet", type="video", q=keyword, maxResults=min(limit, 50),
                         order="relevance", relevanceLanguage="en", regionCode="US")
        try:
            ids = [item["id"]["videoId"] for item in data.get("items", []) if item.get("id", {}).get("videoId")]
        except MALFORMED:
            raise PermanentError("youtube search: malformed response") from None
        return self._videos(ids, channel="")

    def _videos(self, ids: list[str], channel: str) -> list[Video]:
        if not ids:
            return []
        data = self._get("videos", part="snippet,statistics", id=",".join(ids))
        try:
            return self._parse_videos(data, channel)
        except MALFORMED:
            raise PermanentError("youtube videos: malformed response") from None

    @staticmethod
    def _parse_videos(data: dict, channel: str) -> list[Video]:
        return [
            Video(
                id=item["id"],
                title=item["snippet"]["title"],
                views=int(item.get("statistics", {}).get("viewCount", 0)),
                published_at=item["snippet"].get("publishedAt", ""),
                channel=channel or item["snippet"].get("channelTitle", ""),
                url=f"https://www.youtube.com/watch?v={item['id']}",
            )
            for item in data.get("items", [])
        ]


class FakeYouTube:
    def __init__(self, uploads: dict[str, list[Video]] | None = None,
                 results: dict[str, list[Video]] | None = None, fail: set[str] | None = None) -> None:
        self.uploads = uploads or {}
        self.results = results or {}
        self.fail = fail or set()

    def channel_uploads(self, handle: str, limit: int = 50) -> list[Video]:
        if handle in self.fail:
            raise TransientError(f"youtube channels: fake failure for {handle}")
        return list(self.uploads.get(handle, []))[:limit]

    def search(self, keyword: str, limit: int = 25) -> list[Video]:
        if keyword in self.fail:
            raise TransientError(f"youtube search: fake failure for {keyword}")
        return list(self.results.get(keyword, []))[:limit]
