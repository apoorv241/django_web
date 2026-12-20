#!/usr/bin/env python3
"""Backfill pgvector embeddings for existing Django Book, Video and Game rows.

Run from the Django project or inside its web container:
    python scripts/backfill_embeddings.py --status
    python scripts/backfill_embeddings.py --model all
This reuses military_buff.agents.embedding_service so the vector model and
dimensions remain compatible with the existing RAG retrieval implementation.
"""

import argparse
import ast
import os
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def find_settings_module():
    """Read Django's settings module from manage.py without executing it."""
    manage = ROOT / "manage.py"
    if manage.is_file():
        tree = ast.parse(manage.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "setdefault"
                and len(node.args) >= 2
                and isinstance(node.args[0], ast.Constant)
                and node.args[0].value == "DJANGO_SETTINGS_MODULE"
                and isinstance(node.args[1], ast.Constant)
                and isinstance(node.args[1].value, str)
            ):
                return node.args[1].value
    raise RuntimeError(
        "Could not detect Django settings. Supply --settings your_project.settings "
        "or set DJANGO_SETTINGS_MODULE."
    )


def configure_django(settings_module):
    os.chdir(ROOT)
    if settings_module:
        os.environ["DJANGO_SETTINGS_MODULE"] = settings_module
    elif not os.environ.get("DJANGO_SETTINGS_MODULE"):
        os.environ["DJANGO_SETTINGS_MODULE"] = find_settings_module()

    import django
    django.setup()


def game_document_text(record, service):
    """Add game-specific fields missing from the earlier Book/Video allowlist."""
    extra_fields = (
        "about_the_game", "about_game", "game_description", "game_review",
        "genre", "historical_setting", "developer", "publisher",
    )
    # Retain title and author fields, add relevant foreign-key names, then
    # prioritize game descriptions before general descriptions/reviews.
    model = type(record)
    candidates = tuple(dict.fromkeys(service.TEXT_FIELDS + extra_fields))
    fields = service.text_fields(model, candidates)
    title_fields = set(service.TITLE_FIELDS + service.AUTHOR_FIELDS)
    identity, metadata, descriptions = [], [], []
    for name in fields:
        value = service.clean_text(getattr(record, name, None))
        if value and name in title_fields:
            identity.append(f"{name.replace('_', ' ').title()}: {value}")
    for name in service.related_fields(model):
        value = getattr(record, name, None)
        if value is not None:
            label = service.clean_text(getattr(value, "name", None) or str(value))
            if label:
                metadata.append(f"{name.replace('_', ' ').title()}: {label}")
    ordered_desc = tuple(dict.fromkeys(extra_fields + service.DESCRIPTION_FIELDS))
    for name in ordered_desc:
        if name in fields and name not in title_fields:
            value = service.clean_text(getattr(record, name, None))
            if value:
                descriptions.append(f"{name.replace('_', ' ').title()}: {value}")
    if not identity and not descriptions:
        return ""
    return service.bounded_text("\n".join(
        ["Resource type: Game"] + identity + metadata + descriptions
    ))


def process_table(model, args, service):
    from django.db import transaction

    label = model.__name__
    manager = model.objects.using(args.database)
    dimensions = service.embedding_dimensions(model)
    total = manager.count()
    missing = manager.filter(embedding__isnull=True).count()
    print(
        f"[EMBEDDING_STATUS] table={label} total={total} "
        f"embedded={total-missing} missing={missing} "
        f"model={service.EMBEDDING_MODEL} dimensions={dimensions}",
        flush=True,
    )
    if args.status:
        return

    fields = service.text_fields(model)
    if label == "Game":
        fields = service.text_fields(
            model, tuple(dict.fromkeys(service.TEXT_FIELDS + (
                "about_the_game", "about_game", "game_description",
                "game_review", "genre", "historical_setting", "developer",
                "publisher",
            )))
        )
    if not fields:
        raise RuntimeError(f"No supported semantic fields found on {label}.")

    print(f"[EMBEDDING_FIELDS] table={label} fields={fields} "
          f"relations={service.related_fields(model)}", flush=True)

    base = manager.order_by("pk")
    if not args.force:
        base = base.filter(embedding__isnull=True)
    relations = service.related_fields(model)
    if relations:
        base = base.select_related(*relations)

    last_pk = None
    inspected = updated = skipped = 0
    started = perf_counter()

    while args.limit is None or inspected < args.limit:
        batch_size = args.batch_size
        if args.limit is not None:
            batch_size = min(batch_size, args.limit - inspected)
        page = base if last_pk is None else base.filter(pk__gt=last_pk)
        records = list(page[:batch_size])
        if not records:
            break

        last_pk = records[-1].pk
        inspected += len(records)
        valid_records, texts = [], []

        for row in records:
            text = (
                game_document_text(row, service)
                if label == "Game" else service.document_text(row)
            )
            if not text:
                skipped += 1
                print(f"[EMBEDDING_SKIP] table={label} id={row.pk} reason=no_text",
                      flush=True)
                continue
            valid_records.append(row)
            texts.append(text)

        if not valid_records:
            continue

        vectors = service.embed_texts(texts, dimensions)
        if len(vectors) != len(valid_records):
            raise RuntimeError("Embedding response count does not match batch.")

        for row, vector in zip(valid_records, vectors):
            row.embedding = vector

        # Another backfill may have completed a row while the API call ran.
        # Recheck under a row lock to preserve existing vectors by default.
        with transaction.atomic(using=args.database):
            if not args.force:
                pending = set(
                    manager.filter(
                        pk__in=[row.pk for row in valid_records],
                        embedding__isnull=True,
                    ).select_for_update().values_list("pk", flat=True)
                )
                valid_records = [row for row in valid_records if row.pk in pending]
            if valid_records:
                count = manager.bulk_update(
                    valid_records, ["embedding"], batch_size=args.batch_size
                )
            else:
                count = 0

        updated += count
        print(
            f"[EMBEDDING_WRITE] table={label} batch={count} "
            f"updated={updated} dimensions={dimensions} "
            f"ids={[row.pk for row in valid_records]}",
            flush=True,
        )

    remaining = manager.filter(embedding__isnull=True).count()
    print(
        f"[EMBEDDING_COMPLETE] table={label} inspected={inspected} "
        f"updated={updated} skipped={skipped} missing={remaining} "
        f"seconds={perf_counter()-started:.2f}", flush=True,
    )


def main(default_model="all", argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=("all", "book", "video", "game"),
                        default=default_model)
    parser.add_argument("--batch-size", type=int, default=25,
                        help="Rows per embedding API request (1–40).")
    parser.add_argument("--limit", type=int,
                        help="Maximum records to inspect per selected table.")
    parser.add_argument("--status", action="store_true",
                        help="Read-only counts; no OpenAI requests.")
    parser.add_argument("--force", action="store_true",
                        help="Regenerate existing vectors as well; incurs API cost.")
    parser.add_argument("--settings", help="Optional Django settings module.")
    parser.add_argument("--database", default="default",
                        help="Django database alias. Default: default.")
    args = parser.parse_args(argv)
    if not 1 <= args.batch_size <= 40:
        parser.error("--batch-size must be between 1 and 40.")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive.")
    if args.status and args.force:
        parser.error("--status and --force cannot be combined.")

    try:
        configure_django(args.settings)
        from django.db import connections
        from military_buff.agents import embedding_service as service
        from military_buff.models import Book, Video, Game

        connection = connections[args.database]
        if connection.vendor != "postgresql":
            raise RuntimeError("The selected database is not PostgreSQL.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            db_name = cursor.fetchone()[0]
            cursor.execute("SELECT extversion FROM pg_extension WHERE extname = %s",
                           ["vector"])
            extension = cursor.fetchone()
        if not extension:
            raise RuntimeError(
                "pgvector is not enabled in this database. Apply the VectorExtension migration."
            )
        print(f"[EMBEDDING_DATABASE] database={db_name} pgvector={extension[0]} "
              f"mode={'status' if args.status else 'force' if args.force else 'missing-only'}",
              flush=True)

        selected = {"all": (Book, Video, Game), "book": (Book,),
                    "video": (Video,), "game": (Game,)}[args.model]
        # Check configured vector widths before any potentially billable API call.
        for model in selected:
            service.embedding_dimensions(model)
        for model in selected:
            process_table(model, args, service)
        return 0

    except KeyboardInterrupt:
        print("\nInterrupted. Committed batches remain saved. "
              "Rerun without --force to resume.", file=sys.stderr, flush=True)
        return 130
    except Exception as exc:
        print(f"[EMBEDDING_ERROR] {exc}", file=sys.stderr, flush=True)
        print("Previously committed batches remain saved. "
              "After fixing the issue, rerun without --force to resume.",
              file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
