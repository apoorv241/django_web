"""Shared document and query embedding functions for Book and Video."""

from functools import lru_cache
import re

from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.utils.html import strip_tags
from openai import OpenAI

EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_DIMENSIONS = 1536
# Bound each input conservatively by UTF-8 byte length, below the model's
# token limit even for unusual text. Long transcripts should be chunked later.
MAX_TEXT_BYTES = 7000

TITLE_FIELDS = ("name", "title", "book_title", "video_title")
AUTHOR_FIELDS = ("author", "author_name", "authors", "writer")
DESCRIPTION_FIELDS = (
    "about_the_book", "about_the_video", "about_the_documentary",
    "about_book", "about_video", "about", "description",
    "book_description", "video_description", "summary", "overview",
    "review", "book_review", "video_review", "synopsis",
    "historical_context", "subject", "keywords",
)
TEXT_FIELDS = TITLE_FIELDS + AUTHOR_FIELDS + DESCRIPTION_FIELDS
RELATED_FIELDS = ("region", "timeperiod", "time_period", "author")


def field_map(model):
    return {field.name: field for field in model._meta.concrete_fields}


def text_fields(model, candidates=TEXT_FIELDS):
    """Pick only explicitly allowed local text fields present in the model."""
    fields = field_map(model)
    return [
        name for name in candidates
        if name in fields
        and isinstance(fields[name], (models.CharField, models.TextField))
        and not isinstance(fields[name], models.URLField)
    ]


def related_fields(model):
    fields = field_map(model)
    return [
        name for name in RELATED_FIELDS
        if name in fields
        and (fields[name].many_to_one or fields[name].one_to_one)
    ]


def embedding_dimensions(model):
    """Use the actual Django VectorField width, never silently change it."""
    try:
        field = model._meta.get_field("embedding")
    except FieldDoesNotExist as exc:
        raise ValueError(
            f"{model.__name__} has no embedding field. "
            "Add VectorField(dimensions=1536, null=True, blank=True) and migrate."
        ) from exc
    if not hasattr(field, "dimensions"):
        raise ValueError(f"{model.__name__}.embedding is not a vector field.")
    dimensions = field.dimensions or DEFAULT_DIMENSIONS
    if not 1 <= dimensions <= DEFAULT_DIMENSIONS:
        raise ValueError(
            f"{model.__name__}.embedding has {dimensions} dimensions; "
            f"{EMBEDDING_MODEL} supports at most {DEFAULT_DIMENSIONS}. "
            "Choose a compatible schema/model before generating embeddings."
        )
    return dimensions


def clean_text(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", strip_tags(str(value))).strip()


def bounded_text(text):
    return text.encode("utf-8")[:MAX_TEXT_BYTES].decode("utf-8", errors="ignore")


def document_text(record):
    """Include selected metadata and descriptions, never IDs or URL fields."""
    model = type(record)
    fields = text_fields(model)
    if not fields:
        raise ValueError(f"No known semantic text fields found on {model.__name__}.")

    # Put title and author first, then relational metadata, then descriptions.
    identity_fields = set(TITLE_FIELDS + AUTHOR_FIELDS)
    identity = [
        f"{name.replace('_', ' ').title()}: {clean_text(getattr(record, name))}"
        for name in fields if name in identity_fields
        and clean_text(getattr(record, name))
    ]
    descriptions = [
        f"{name.replace('_', ' ').title()}: {clean_text(getattr(record, name))}"
        for name in fields if name not in identity_fields
        and clean_text(getattr(record, name))
    ]
    if not identity and not descriptions:
        return ""
    metadata = []
    for name in related_fields(model):
        value = getattr(record, name, None)
        if value is None:
            continue
        label = clean_text(getattr(value, "name", None) or str(value))
        if label:
            metadata.append(f"{name.replace('_', ' ').title()}: {label}")
    return bounded_text("\n".join(
        [f"Resource type: {model.__name__}"] + identity + metadata + descriptions
    ))


@lru_cache(maxsize=1)
def get_client():
    # Reads OPENAI_API_KEY from the process environment.
    return OpenAI(timeout=30.0, max_retries=2)


def embed_texts(texts, dimensions=DEFAULT_DIMENSIONS):
    """Return one vector per input, ordered by the API response indices."""
    inputs = [bounded_text(text.strip()) for text in texts]
    if not inputs or any(not text for text in inputs):
        raise ValueError("Embedding input must contain nonempty text.")
    response = get_client().embeddings.create(
        model=EMBEDDING_MODEL,
        dimensions=dimensions,
        input=inputs,
    )
    ordered = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in ordered] != list(range(len(inputs))):
        raise RuntimeError("Embedding API returned unexpected response indices.")
    vectors = [item.embedding for item in ordered]
    if any(len(vector) != dimensions for vector in vectors):
        raise RuntimeError("Embedding API returned an unexpected vector dimension.")
    return vectors
