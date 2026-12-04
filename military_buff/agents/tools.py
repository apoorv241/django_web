from langchain_core.tools import tool
from urllib.parse import urlparse, parse_qs
from django.db.models import Q
from ..models import Book, Video, Game
import re


def search_by_title(model, keyword: str):
    """Search by complete phrase, then by individual keywords."""

    keyword = keyword.strip()

    if not keyword:
        return []

    print("Searching for:", keyword)

    # First search using the complete phrase
    results = list(
        model.objects.filter(
            title__icontains=keyword
        ).values()[:10]
    )

    if results:
        return results

    # Remove unnecessary words
    stop_words = {
        "the", "of", "for", "a", "an",
        "about", "battle", "videos", "video",
        "documentaries", "documentary",
        "books", "book", "games", "game",
        "find", "show", "me", "in",
        "database", "recommend"
    }

    words = [
        word for word in re.findall(r"\w+", keyword.lower())
        if word not in stop_words
    ]

    print("Extracted keywords:", words)

    if not words:
        return []

    query = Q()

    for word in words:
        query |= Q(title__icontains=word)

    return list(
        model.objects.filter(query).values()[:10]
    )


def get_youtube_id(url: str) -> str:
    """Extract the video ID from a YouTube URL."""

    if not url:
        return ""

    parsed = urlparse(url)

    if parsed.hostname in ("youtu.be", "www.youtu.be"):
        return parsed.path.strip("/")

    if parsed.hostname not in (
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "www.youtube-nocookie.com",
        "youtube-nocookie.com"
    ):
        return ""

    if "/embed/" in parsed.path:

        video_id = parsed.path.split("/embed/")[1]

        if video_id != "videoseries":
            return video_id

    if parsed.path == "/watch":
        return parse_qs(parsed.query).get("v", [""])[0]

    return ""


@tool
def search_books(keyword: str) -> list:
    """Search military history books using relevant historical keywords."""

    books = search_by_title(Book, keyword)

    results = []

    for book in books:

        book["type"] = "book"

        book["image"] = (
            book.get("image_url")
            or book.get("cover_url")
            or book.get("cover_image")
            or book.get("image")
            or ""
        )

        book["url"] = book.get("url", "")

        results.append(book)

    print("Books found:", len(results))
    print("Book results:", results)

    return results


@tool
def search_videos(keyword: str) -> list:
    """Search military history videos and documentaries using historical keywords."""

    videos = search_by_title(Video, keyword)

    results = []

    for video in videos:

        url = video["url"] or ""

        video["type"] = "video"

        video["image"] = (
            video.get("image_url")
            or video.get("thumbnail_url")
            or ""
        )

        video_id = get_youtube_id(url)

        if video_id:

            video["url"] = (
                f"https://www.youtube.com/watch?v={video_id}"
            )

            video["image"] = (
                f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
            )

        elif "/embed/videoseries?" in url:

            video["url"] = url.replace(
                "/embed/videoseries?",
                "/playlist?"
            )

        else:
            video["url"] = url

        print("Video title:", video["title"])
        print("Video URL:", video["url"])
        print("Thumbnail:", video["image"])

        results.append(video)

    print("Videos found:", len(results))

    return results


@tool
def search_games(keyword: str) -> list:
    """Search military history games using relevant historical keywords."""

    games = search_by_title(Game, keyword)

    results = []

    for game in games:

        game["type"] = "game"

        game["image"] = (
            game.get("image_url")
            or game.get("thumbnail_url")
            or game.get("cover_image")
            or game.get("image")
            or ""
        )

        game["url"] = game.get("url", "")

        results.append(game)

    print("Games found:", len(results))
    print("Game results:", results)

    return results