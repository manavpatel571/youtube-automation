"""Scan YouTube, Instagram, and configurable feeds for AI/animation trends."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus

from rich.console import Console

from pipeline.anime.http_client import HttpError, request_json, request_text
from pipeline.anime.settings import AnimeSettings

console = Console()

HOOK_PATTERNS = [
    r"who wins",
    r"wait for it",
    r"you won't believe",
    r"this changes",
    r"vs\.?",
    r"power[- ]?up",
    r"what if",
]
FORMAT_KEYWORDS = {
    "battle matchup": ["vs", "versus", "battle", "fight", "who wins"],
    "power-up transformation": ["power up", "power-up", "transform", "awakening"],
    "before/after remix": ["before", "after", "remix", "redraw"],
    "speed animation": ["speedpaint", "process", "how i made"],
    "character intro": ["intro", "oc", "original character"],
}


def scan_trends(settings: AnimeSettings) -> dict[str, Any]:
    """Collect recent AI/animation signals and summarize formats, hooks, matchups."""
    items: list[dict[str, Any]] = []
    sources_used: list[str] = []
    warnings: list[str] = []

    youtube_items, youtube_source, youtube_warning = _scan_youtube(settings)
    items.extend(youtube_items)
    if youtube_source:
        sources_used.append(youtube_source)
    if youtube_warning:
        warnings.append(youtube_warning)

    instagram_items, instagram_warning = _scan_instagram(settings)
    items.extend(instagram_items)
    if instagram_items:
        sources_used.append("instagram_graph")
    if instagram_warning:
        warnings.append(instagram_warning)

    feed_items, feed_warnings = _scan_feeds(settings)
    items.extend(feed_items)
    if feed_items:
        sources_used.append("trend_feeds")
    warnings.extend(feed_warnings)

    if not items:
        items = _seed_items(settings)
        sources_used.append("seed_fallback")
        warnings.append("No live trend sources returned items; using configured seed topics.")

    analysis = analyze_items(items)
    report = {
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "sources_used": sources_used,
        "warnings": warnings,
        "item_count": len(items),
        "items": items[:40],
        "formats": analysis["formats"],
        "hooks": analysis["hooks"],
        "matchups": analysis["matchups"],
        "topics": analysis["topics"],
    }
    console.print(
        f"[green]✓ Trend scan collected {len(items)} items from {', '.join(sources_used)}[/green]"
    )
    return report


def analyze_items(items: list[dict[str, Any]]) -> dict[str, Any]:
    titles = [str(item.get("title") or item.get("caption") or "") for item in items]
    blob = " \n ".join(titles).lower()

    format_scores = []
    for name, keywords in FORMAT_KEYWORDS.items():
        score = sum(blob.count(keyword) for keyword in keywords)
        if score:
            format_scores.append({"name": name, "score": score})
    format_scores.sort(key=lambda row: row["score"], reverse=True)
    if not format_scores:
        format_scores = [{"name": "vertical battle matchup", "score": 1}]

    hooks = []
    for title in titles:
        lowered = title.lower()
        if any(re.search(pattern, lowered) for pattern in HOOK_PATTERNS) or "?" in title:
            hooks.append(title.strip())
    hooks = hooks[:8] or [titles[0] if titles else "Who wins this matchup?"]

    matchups = []
    for title in titles:
        found = re.findall(
            r"([A-Za-z0-9][\w\s'-]{1,40}?)\s+(?:vs\.?|versus)\s+([A-Za-z0-9][\w\s'-]{1,40})",
            title,
            flags=re.IGNORECASE,
        )
        for left, right in found:
            matchups.append(f"{left.strip()} vs {right.strip()}")
    matchups = list(dict.fromkeys(matchups))[:8]

    words = re.findall(r"[A-Za-z][A-Za-z0-9'-]{3,}", blob)
    stop = {
        "this", "that", "with", "from", "your", "have", "will", "shorts", "video",
        "anime", "animation", "generated", "official", "https",
    }
    common = [word for word, _ in Counter(w for w in words if w not in stop).most_common(8)]

    topics = []
    for item in items[:12]:
        title = str(item.get("title") or item.get("caption") or "").strip()
        if not title:
            continue
        topics.append(
            {
                "title": title[:140],
                "source": item.get("source", "unknown"),
                "url": item.get("url", ""),
                "score": item.get("score", 1),
            }
        )

    return {
        "formats": format_scores,
        "hooks": hooks,
        "matchups": matchups,
        "keywords": common,
        "topics": topics,
    }


def _scan_youtube(settings: AnimeSettings) -> tuple[list[dict[str, Any]], str, str]:
    if settings.youtube_api_key:
        try:
            return _youtube_data_api(settings), "youtube_data_api", ""
        except Exception as exc:  # noqa: BLE001 - degrade to public feeds
            warning = f"YouTube Data API failed ({exc}); trying public feeds."
            console.print(f"[yellow]⚠ {warning}[/yellow]")
            items = _youtube_public_feeds(settings)
            return items, "youtube_public_feeds" if items else "", warning

    items = _youtube_public_feeds(settings)
    if items:
        return items, "youtube_public_feeds", "YOUTUBE_API_KEY missing; used public feeds."
    return [], "", "YOUTUBE_API_KEY missing and public YouTube feeds returned nothing."


def _youtube_data_api(settings: AnimeSettings) -> list[dict[str, Any]]:
    published_after = (datetime.now(timezone.utc) - timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    items: list[dict[str, Any]] = []
    for query in settings.youtube_queries[:4]:
        payload = request_json(
            "GET",
            "https://www.googleapis.com/youtube/v3/search",
            params={
                "part": "snippet",
                "type": "video",
                "q": query,
                "order": "viewCount",
                "videoDuration": "short",
                "publishedAfter": published_after,
                "maxResults": 8,
                "key": settings.youtube_api_key,
            },
        )
        for entry in payload.get("items") or []:
            snippet = entry.get("snippet") or {}
            video_id = ((entry.get("id") or {}).get("videoId")) or ""
            items.append(
                {
                    "source": "youtube",
                    "title": snippet.get("title", ""),
                    "caption": snippet.get("description", ""),
                    "url": f"https://www.youtube.com/shorts/{video_id}" if video_id else "",
                    "published_at": snippet.get("publishedAt", ""),
                    "score": 3,
                    "query": query,
                }
            )
    return items


def _youtube_public_feeds(settings: AnimeSettings) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    urls = []
    for channel_id in settings.youtube_channel_ids:
        urls.append(f"https://www.youtube.com/feeds/videos.xml?channel_id={quote_plus(channel_id)}")
    for query in settings.youtube_queries[:2]:
        urls.append(
            "https://www.youtube.com/feeds/videos.xml?search_query=" + quote_plus(query)
        )
    for url in urls:
        try:
            xml_text = request_text(url, headers={"User-Agent": "youtube-automation-anime/1.0"})
            items.extend(_parse_atom(xml_text, source="youtube_rss"))
        except Exception as exc:  # noqa: BLE001
            console.print(f"[dim]  YouTube public feed skipped ({url}): {exc}[/dim]")
    return items


def _scan_instagram(settings: AnimeSettings) -> tuple[list[dict[str, Any]], str]:
    if not (settings.meta_access_token and settings.instagram_account_id):
        return [], "META_ACCESS_TOKEN / INSTAGRAM_ACCOUNT_ID missing; skipped Instagram Graph scan."

    items: list[dict[str, Any]] = []
    try:
        for hashtag in settings.instagram_hashtags[:4]:
            search = request_json(
                "GET",
                "https://graph.facebook.com/v19.0/ig_hashtag_search",
                params={
                    "user_id": settings.instagram_account_id,
                    "q": hashtag,
                    "access_token": settings.meta_access_token,
                },
            )
            data = search.get("data") or []
            if not data:
                continue
            hashtag_id = data[0].get("id")
            media = request_json(
                "GET",
                f"https://graph.facebook.com/v19.0/{hashtag_id}/recent_media",
                params={
                    "user_id": settings.instagram_account_id,
                    "fields": "id,caption,media_type,permalink,timestamp,like_count,comments_count",
                    "access_token": settings.meta_access_token,
                },
            )
            for entry in media.get("data") or []:
                caption = entry.get("caption") or f"#{hashtag}"
                items.append(
                    {
                        "source": "instagram",
                        "title": caption.split("\n", 1)[0][:140],
                        "caption": caption,
                        "url": entry.get("permalink", ""),
                        "published_at": entry.get("timestamp", ""),
                        "score": int(entry.get("like_count") or 0) + 1,
                        "hashtag": hashtag,
                    }
                )
        return items, ""
    except Exception as exc:  # noqa: BLE001
        warning = f"Instagram Graph scan failed ({exc}); continuing with other sources."
        console.print(f"[yellow]⚠ {warning}[/yellow]")
        return items, warning


def _scan_feeds(settings: AnimeSettings) -> tuple[list[dict[str, Any]], list[str]]:
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    for url in settings.trend_feeds:
        try:
            text = request_text(url, headers={"User-Agent": "youtube-automation-anime/1.0"})
            stripped = text.lstrip()
            if stripped.startswith("{") or stripped.startswith("["):
                items.extend(_parse_json_feed(json.loads(text)))
            else:
                items.extend(_parse_atom(text, source="trend_feed"))
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"Trend feed failed ({url}): {exc}")
    return items, warnings


def _parse_json_feed(payload: Any) -> list[dict[str, Any]]:
    rows = payload if isinstance(payload, list) else payload.get("items") or payload.get("data") or []
    items = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = row.get("title") or row.get("name") or row.get("caption") or ""
        if not title:
            continue
        items.append(
            {
                "source": "trend_feed",
                "title": str(title),
                "caption": str(row.get("summary") or row.get("description") or ""),
                "url": str(row.get("url") or row.get("link") or ""),
                "score": row.get("score", 2),
            }
        )
    return items


def _parse_atom(xml_text: str, source: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall("atom:entry", ns) or root.findall("entry")
    if not entries:
        entries = root.findall(".//item")
        for entry in entries:
            title = (entry.findtext("title") or "").strip()
            if title:
                items.append(
                    {
                        "source": source,
                        "title": title,
                        "caption": (entry.findtext("description") or "").strip(),
                        "url": (entry.findtext("link") or "").strip(),
                        "score": 2,
                    }
                )
        return items
    for entry in entries:
        title = (entry.findtext("atom:title", default="", namespaces=ns) or entry.findtext("title") or "").strip()
        link_el = entry.find("atom:link", ns)
        url = ""
        if link_el is not None:
            url = link_el.attrib.get("href", "")
        if title:
            items.append({"source": source, "title": title, "caption": "", "url": url, "score": 2})
    return items


def _seed_items(settings: AnimeSettings) -> list[dict[str, Any]]:
    items = []
    for seed in settings.seed_topics:
        items.append(
            {
                "source": "seed",
                "title": seed.get("title", "AI anime short"),
                "caption": seed.get("hook", ""),
                "url": "",
                "score": 1,
                "format": seed.get("format", ""),
                "hook": seed.get("hook", ""),
                "matchup": seed.get("matchup", ""),
            }
        )
    return items
