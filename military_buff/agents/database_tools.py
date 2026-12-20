"""Hybrid PostgreSQL retrieval for the existing Military Bud AI agents."""

import logging
from collections import defaultdict
from time import perf_counter
from urllib.parse import parse_qs, urlparse

from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db.models import Q
from langchain_core.tools import tool
from pgvector.django import CosineDistance

from ..models import Book, Game, Video
from .embedding_service import (
    AUTHOR_FIELDS,
    DESCRIPTION_FIELDS,
    EMBEDDING_MODEL,
    TEXT_FIELDS,
    TITLE_FIELDS,
    clean_text,
    embed_texts,
    embedding_dimensions,
    field_map,
    text_fields,
)

logger = logging.getLogger(__name__)
CANDIDATE_LIMIT = 20
RESULT_LIMIT = 5
RRF_K = 60
# Initial relevance heuristic; tune on your own evaluated questions.
MAX_COSINE_DISTANCE = 0.70
AUTHOR_PAGE_SIZE = 50

GAME_TEXT_FIELDS = (
    "about_the_game", "about_game", "game_description", "game_review",
    "genre", "historical_setting", "developer", "publisher",
)
URL_FIELDS = (
    "buy_url", "website_url", "url", "video_url", "youtube_url",
    "embed_url", "link", "purchase_url", "watch_url", "game_url",
)
IMAGE_FIELDS = (
    "photo_url", "image_url", "thumbnail_url", "cover_url",
    "cover_image", "poster_url", "thumbnail", "image",
)


def log(event, **fields):
    """Show retrieval evidence in Docker/Gunicorn stdout, not raw vectors."""
    print(
        f"[RAG:{event}] " + " ".join(f"{key}={value}" for key, value in fields.items()),
        flush=True,
    )


def first_value(record, fields):
    for field in fields:
        value = clean_text(getattr(record, field, None))
        if value:
            return value
    return ""


def first_link(record, fields):
    """Preserve URL strings from the database without text normalization."""
    for field in fields:
        value = getattr(record, field, None)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def get_youtube_id(url: str) -> str:
    """Extract an ID from recognized YouTube links."""
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        host = parsed.hostname
    except ValueError:
        return ""
    if host in ("youtu.be", "www.youtu.be"):
        return parsed.path.strip("/").split("/")[0]
    if host not in (
        "youtube.com", "www.youtube.com", "m.youtube.com",
        "www.youtube-nocookie.com", "youtube-nocookie.com",
    ):
        return ""
    if parsed.path == "/watch":
        return parse_qs(parsed.query).get("v", [""])[0]
    parts = parsed.path.strip("/").split("/")
    if len(parts) >= 2 and parts[0] in ("embed", "shorts", "live"):
        return parts[1] if parts[1] != "videoseries" else ""
    return ""


def resource_payload(record):
    """Return only useful database fields, never the stored embedding."""
    descriptions = (
        GAME_TEXT_FIELDS + DESCRIPTION_FIELDS if isinstance(record, Game)
        else DESCRIPTION_FIELDS
    )
    # The stored URL for a video is preferred over other metadata.
    url_fields = ("url", "video_url", "embed_url") + URL_FIELDS if isinstance(record, Video) else URL_FIELDS
    url = first_link(record, url_fields)
    image = first_link(record, IMAGE_FIELDS)

    if isinstance(record, Video):
        video_id = get_youtube_id(url)
        if video_id:
            url = f"https://www.youtube.com/watch?v={video_id}"
            if not image:
                image = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
        else:
            try:
                parsed = urlparse(url)
                if parsed.hostname in (
                    "youtube.com", "www.youtube.com", "m.youtube.com",
                    "www.youtube-nocookie.com", "youtube-nocookie.com",
                ) and parsed.path == "/embed/videoseries":
                    url = "https://www.youtube.com/playlist?" + parsed.query
            except ValueError:
                pass

    result = {
        "id": record.pk,
        "type": record._meta.model_name,
        "title": first_value(record, TITLE_FIELDS),
        "description": first_value(record, descriptions)[:2000],
        "url": url,
        "image": image,
    }
    author = first_value(record, AUTHOR_FIELDS)
    if author:
        result["author"] = author
    return result


def vector_candidates(model, query):
    """Embed the user's query and rank rows by pgvector cosine distance."""
    dimensions = embedding_dimensions(model)
    eligible = model.objects.filter(embedding__isnull=False)
    if not eligible.exists():
        log("VECTOR_SKIPPED", table=model.__name__, reason="no_stored_embeddings")
        return []

    started = perf_counter()
    try:
        query_vector = embed_texts([query], dimensions)[0]
    except Exception as error:
        # A temporarily unavailable embedding API should not prevent keyword search.
        # Do not log the request body, API credentials, or raw vector.
        log("VECTOR_ERROR", table=model.__name__, error_type=type(error).__name__)
        return []
    log("QUERY_EMBEDDING", table=model.__name__, model=EMBEDDING_MODEL,
        dimensions=len(query_vector), latency_ms=round((perf_counter() - started) * 1000))

    qs = (
        eligible.annotate(distance=CosineDistance("embedding", query_vector))
        .order_by("distance", "pk")
        .values_list("pk", "distance")[:CANDIDATE_LIMIT]
    )
    # SQL placeholders are logged, but their values (including the vector) are not.
    sql, _ = qs.query.sql_with_params()
    log("VECTOR_SQL", table=model.__name__, sql=sql)

    started = perf_counter()
    raw = [(pk, float(distance)) for pk, distance in qs if distance is not None]
    matched = [(pk, distance) for pk, distance in raw if distance <= MAX_COSINE_DISTANCE]
    log("VECTOR_SEARCH", table=model.__name__, candidates=len(raw),
        accepted=len(matched), top_distances=[(pk, round(d, 4)) for pk, d in raw[:5]],
        latency_ms=round((perf_counter() - started) * 1000))
    return matched


def keyword_candidates(model, query):
    """Search titles, author text, and descriptions using PostgreSQL full-text search."""
    candidates = tuple(dict.fromkeys(
        TEXT_FIELDS + (GAME_TEXT_FIELDS if model is Game else ())
    ))
    fields = text_fields(model, candidates)
    if not fields:
        return []

    titles = [field for field in fields if field in TITLE_FIELDS]
    others = [field for field in fields if field not in TITLE_FIELDS]
    vector = None
    if titles:
        vector = SearchVector(*titles, config="english", weight="A")
    if others:
        other_vector = SearchVector(*others, config="english", weight="B")
        vector = other_vector if vector is None else vector + other_vector

    search_query = SearchQuery(query, config="english", search_type="plain")
    started = perf_counter()
    qs = (
        model.objects.annotate(search_document=vector)
        .filter(search_document=search_query)
        .annotate(keyword_rank=SearchRank(vector, search_query))
        .order_by("-keyword_rank", "pk")
        .values_list("pk", "keyword_rank")[:CANDIDATE_LIMIT]
    )
    results = [(pk, float(rank)) for pk, rank in qs]
    log("FULL_TEXT_SEARCH", table=model.__name__, candidates=len(results),
        top_ranks=[(pk, round(rank, 4)) for pk, rank in results[:5]],
        latency_ms=round((perf_counter() - started) * 1000))
    return results


def reciprocal_rank_fusion(*ranked_lists):
    """Combine ranks without comparing incompatible cosine and keyword scores."""
    scores = defaultdict(float)
    for rows in ranked_lists:
        for rank, (pk, _) in enumerate(rows, start=1):
            scores[pk] += 1 / (RRF_K + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], str(item[0])))


def hybrid_search(model, keyword: str):
    query = keyword.strip()
    if not query:
        return []

    started = perf_counter()
    log("HYBRID_START", table=model.__name__, query_chars=len(query))
    vectors = vector_candidates(model, query)
    keywords = keyword_candidates(model, query)
    vector_distances = dict(vectors)
    keyword_ranks = dict(keywords)
    ranked = reciprocal_rank_fusion(vectors, keywords)[:RESULT_LIMIT]

    rows = model.objects.in_bulk([pk for pk, _ in ranked])
    results = []
    for pk, score in ranked:
        if pk not in rows:
            continue
        result = resource_payload(rows[pk])
        result["retrieval"] = {
            "sources": [
                mode for mode, present in (
                    ("pgvector_cosine", pk in vector_distances),
                    ("postgres_full_text", pk in keyword_ranks),
                ) if present
            ],
            "cosine_distance": round(vector_distances[pk], 4) if pk in vector_distances else None,
            "rrf_score": round(score, 6),
        }
        results.append(result)

    log("HYBRID_COMPLETE", table=model.__name__,
        final_ids=[item["id"] for item in results],
        final_vector_ids=[item["id"] for item in results
                          if "pgvector_cosine" in item["retrieval"]["sources"]],
        latency_ms=round((perf_counter() - started) * 1000))
    return results


def search_by_title(model, keyword: str):
    """Compatibility helper: now searches title, description and vector meaning."""
    return hybrid_search(model, keyword)


@tool
def search_books(keyword: str) -> list:
    """Search this website's database for up to five relevant books using hybrid semantic and full-text search. Use author lookup for all books by an author."""
    return hybrid_search(Book, keyword)


@tool
def search_videos(keyword: str) -> list:
    """Search this website's database for up to five relevant historical videos or documentaries using hybrid semantic and full-text search."""
    return hybrid_search(Video, keyword)


@tool
def search_games(keyword: str) -> list:
    """Search this website's database for up to five relevant games using hybrid semantic and full-text search."""
    return hybrid_search(Game, keyword)


@tool
def list_books_by_author(author: str, page: int = 1) -> dict:
    """List books from the website database by author, 50 per page. Follow next_page. If no author field exists, matches are text mentions, not confirmed authorship."""
    author = clean_text(author)
    if not author or page < 1:
        return {"error": "Author and a positive page number are required."}

    explicit = text_fields(Book, AUTHOR_FIELDS)
    model_fields = field_map(Book)
    for name in AUTHOR_FIELDS:
        field = model_fields.get(name)
        if field is not None and field.many_to_one:
            for label in ("name", "full_name"):
                if label in text_fields(field.related_model, (label,)):
                    explicit.append(f"{name}__{label}")
                    break

    fields = explicit or text_fields(Book, TITLE_FIELDS + DESCRIPTION_FIELDS)
    if not fields:
        return {"error": "No supported author or book text fields."}
    criteria = Q()
    for field in fields:
        criteria |= Q(**{f"{field}__icontains": author})

    qs = Book.objects.filter(criteria).distinct().order_by("pk")
    total = qs.count()
    offset = (page - 1) * AUTHOR_PAGE_SIZE
    results = []
    for row in qs[offset:offset + AUTHOR_PAGE_SIZE]:
        item = resource_payload(row)
        if not explicit:
            for field in fields:
                value = clean_text(getattr(row, field, ""))
                at = value.lower().find(author.lower())
                if at >= 0:
                    item["author_mention_evidence"] = value[max(0, at - 100):at + len(author) + 150]
                    break
        results.append(item)
    mode = "author_field_match" if explicit else "text_mention_only"
    log("AUTHOR_LOOKUP", mode=mode, total=total, page=page, result_ids=[item["id"] for item in results])
    return {
        "match_mode": mode,
        "matched_records": total,
        "books": results,
        "next_page": page + 1 if offset + AUTHOR_PAGE_SIZE < total else None,
        "note": "Text mentions are not proof of authorship." if not explicit else "Matched author fields.",
    }
