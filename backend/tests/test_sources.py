from __future__ import annotations

import io
import urllib.error
from urllib.parse import parse_qs, urlparse

import pytest

from engine.adapters.http import HttpStatusError, get_json
from engine.adapters.reddit import USER_AGENT, FakeReddit, Post, RedditTop
from engine.adapters.youtube import FakeYouTube, Video, YouTubeSearch
from engine.workers.base import PermanentError, TransientError


class Routes:
    """fetch() stand-in: picks a reply by URL path; records the URLs and headers it saw."""

    def __init__(self, routes):
        self.routes = routes
        self.seen = []

    def __call__(self, url, headers):
        self.seen.append((url, headers))
        reply = self.routes[urlparse(url).path.rsplit("/", 1)[-1]]
        if isinstance(reply, Exception):
            raise reply
        return reply


def _videos(*rows):
    return {"items": [{"id": vid, "snippet": {"title": title, "publishedAt": "2026-11-01T00:00:00Z",
                                              "channelTitle": "Chan"},
                       "statistics": {"viewCount": str(views)}} for vid, title, views in rows]}


def test_channel_uploads_follows_the_uploads_playlist():
    fetch = Routes({
        "channels": {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]},
        "playlistItems": {"items": [{"contentDetails": {"videoId": "a"}}, {"contentDetails": {"videoId": "b"}}]},
        "videos": _videos(("a", "Every Bridge", 1000), ("b", "Every Dam", 50)),
    })
    yt = YouTubeSearch("SECRET", fetch=fetch)
    videos = yt.channel_uploads("@Seed")
    assert videos == [
        Video("a", "Every Bridge", 1000, "2026-11-01T00:00:00Z", "@Seed", "https://www.youtube.com/watch?v=a"),
        Video("b", "Every Dam", 50, "2026-11-01T00:00:00Z", "@Seed", "https://www.youtube.com/watch?v=b"),
    ]
    query = parse_qs(urlparse(fetch.seen[0][0]).query)
    assert query["forHandle"] == ["@Seed"] and query["key"] == ["SECRET"]
    assert parse_qs(urlparse(fetch.seen[1][0]).query)["playlistId"] == ["UU1"]
    assert parse_qs(urlparse(fetch.seen[2][0]).query)["id"] == ["a,b"]


def test_search_returns_videos_with_views():
    fetch = Routes({
        "search": {"items": [{"id": {"videoId": "z"}}, {"id": {"channelId": "skip"}}]},
        "videos": _videos(("z", "Written in blood", 77)),
    })
    videos = YouTubeSearch("K", fetch=fetch).search("written in blood")
    assert [(v.id, v.views, v.channel) for v in videos] == [("z", 77, "Chan")]
    assert parse_qs(urlparse(fetch.seen[0][0]).query)["q"] == ["written in blood"]


def test_youtube_errors_are_mapped_without_leaking_the_key():
    quota = HttpStatusError(403, '{"error": {"errors": [{"reason": "quotaExceeded"}]}}')
    with pytest.raises(TransientError) as info:
        YouTubeSearch("SECRET", fetch=Routes({"search": quota})).search("x")
    assert "SECRET" not in str(info.value)
    with pytest.raises(PermanentError) as info:
        YouTubeSearch("SECRET", fetch=Routes({"search": HttpStatusError(400, "keyInvalid SECRET")})).search("x")
    assert "SECRET" not in str(info.value)
    with pytest.raises(TransientError):
        YouTubeSearch("K", fetch=Routes({"search": HttpStatusError(503, "")})).search("x")
    with pytest.raises(PermanentError, match="YOUTUBE_API_KEY"):
        YouTubeSearch(None).search("x")
    with pytest.raises(PermanentError, match="no channel"):
        YouTubeSearch("K", fetch=Routes({"channels": {"items": []}})).channel_uploads("@ghost")


def test_reddit_top_parses_posts_and_sends_user_agent():
    payload = {"data": {"children": [{"data": {"title": "TIL buses", "permalink": "/r/til/comments/1/x/",
                                                "score": 900, "num_comments": 40}}]}}
    fetch = Routes({"top.json": payload})
    posts = RedditTop(fetch=fetch).top("todayilearned")
    assert posts == [Post("TIL buses", "https://www.reddit.com/r/til/comments/1/x/", 900, 40, "todayilearned")]
    url, headers = fetch.seen[0]
    assert urlparse(url).path == "/r/todayilearned/top.json"
    assert parse_qs(urlparse(url).query) == {"t": ["week"], "limit": ["25"]}
    assert headers["User-Agent"] == USER_AGENT == "video-engine/0.1"
    with pytest.raises(TransientError):
        RedditTop(fetch=Routes({"top.json": HttpStatusError(429, "")})).top("x")
    with pytest.raises(PermanentError):
        RedditTop(fetch=Routes({"top.json": HttpStatusError(404, "")})).top("x")


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_get_json_maps_transport_errors():
    assert get_json("https://x/y", opener=lambda req, timeout: FakeResponse(b'{"a": 1}')) == {"a": 1}

    def http_error(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, io.BytesIO(b"missing"))

    with pytest.raises(HttpStatusError) as info:
        get_json("https://x/y?key=SECRET", opener=http_error)
    assert info.value.status == 404 and info.value.body == "missing"
    assert "SECRET" not in str(info.value)

    def offline(req, timeout):
        raise urllib.error.URLError("no route")

    with pytest.raises(TransientError):
        get_json("https://x/y", opener=offline)
    with pytest.raises(TransientError):
        get_json("https://x/y", opener=lambda req, timeout: FakeResponse(b"<html>"))


def test_fakes_fail_on_request():
    yt = FakeYouTube(uploads={"@a": []}, results={"k": []}, fail={"@b"})
    assert yt.channel_uploads("@a") == [] and yt.search("k") == []
    with pytest.raises(TransientError):
        yt.channel_uploads("@b")
    reddit = FakeReddit(posts={"x": []}, fail={"y"})
    assert reddit.top("x") == []
    with pytest.raises(TransientError):
        reddit.top("y")


def test_malformed_youtube_response_is_a_permanent_error():
    fetch = Routes({"channels": {"items": [{"contentDetails": {}}]}})
    with pytest.raises(PermanentError, match="malformed response") as info:
        YouTubeSearch("SECRET", fetch=fetch).channel_uploads("@x")
    assert "SECRET" not in str(info.value)
    with pytest.raises(PermanentError, match="malformed response"):
        YouTubeSearch("K", fetch=Routes({"search": ["not", "a", "dict"]})).search("x")
    bad_views = Routes({"search": {"items": [{"id": {"videoId": "z"}}]},
                        "videos": {"items": [{"id": "z", "snippet": {"title": "t"},
                                              "statistics": {"viewCount": "many"}}]}})
    with pytest.raises(PermanentError, match="malformed response"):
        YouTubeSearch("K", fetch=bad_views).search("x")


def test_malformed_reddit_response_is_a_permanent_error():
    null_score = {"data": {"children": [{"data": {"title": "t", "permalink": "/p", "score": None}}]}}
    with pytest.raises(PermanentError, match="malformed response"):
        RedditTop(fetch=Routes({"top.json": null_score})).top("x")
    with pytest.raises(PermanentError, match="malformed response"):
        RedditTop(fetch=Routes({"top.json": {"data": None}})).top("x")
    with pytest.raises(PermanentError, match="malformed response"):
        RedditTop(fetch=Routes({"top.json": {"data": {"children": [None]}}})).top("x")


def test_get_json_maps_truncated_responses_to_transient():
    import http.client

    def truncated(req, timeout):
        raise http.client.IncompleteRead(b"")

    with pytest.raises(TransientError):
        get_json("https://x/y", opener=truncated)
