"""Local Chroma store reads (prediction/core/draw_loader.py: from_chroma_path).

Offline path for the retro-promote CLI: same parse/validate/sort/dedupe as
from_chroma, but reads a local PersistentClient store instead of the live
Chroma server. No network, no live store: the store is built in tmp_path
with explicit embeddings (no embedding-model download), and the CLI test
points all state dirs (RETRO_DIR, DATA_DIR, PREDICTION_STATE_DIR) at tmp.
"""

import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import chromadb  # noqa: E402
import pytest  # noqa: E402
from chromadb.config import Settings  # noqa: E402

from prediction.core.draw_loader import from_chroma_path  # noqa: E402


def _build_store(tmp_path, rows):
    """Tiny local Chroma store with a take5 collection from ``rows``.

    Rows are (id, metadata) pairs; embeddings are explicit zeros so no
    embedding model is downloaded.
    """
    store = tmp_path / "store"
    client = chromadb.PersistentClient(
        path=str(store), settings=Settings(anonymized_telemetry=False))
    collection = client.create_collection("take5")
    collection.add(
        ids=[row_id for row_id, _ in rows],
        embeddings=[[0.0, 0.0, 0.0, 0.0] for _ in rows],
        metadatas=[meta for _, meta in rows],
    )
    return store


def _take5_rows():
    # Inserted out of order on purpose: the loader must sort oldest-first.
    # Row D has numbers outside 1-39 and must be dropped; row C duplicates B.
    # NOTE: no "draw_number" key — that column belongs to Quick Draw's
    # dataset, so the per-game validator rejects it as a foreign field.
    return [
        ("d", {"draw_date": "2026-10-29",
               "winning_numbers": "40 41 42 43 44"}),
        ("a", {"draw_date": "2026-10-30",
               "midday_winning_numbers": "01 02 03 04 05",
               "evening_winning_numbers": "08 12 17 36 39"}),
        ("b", {"draw_date": "2026-10-28",
               "winning_numbers": "03 07 11 19 25"}),
        ("c", {"draw_date": "2026-10-28",
               "winning_numbers": "03 07 11 19 25"}),
    ]


def test_from_chroma_path_sorts_dedupes_and_drops_bad_rows(tmp_path):
    store = _build_store(tmp_path, _take5_rows())
    draws = from_chroma_path("take5", store)
    assert [(d.draw_date.isoformat(), d.metadata.get("draw_session"), d.primary)
            for d in draws] == [
        ("2026-10-28", None, [3, 7, 11, 19, 25]),
        ("2026-10-30", "midday", [1, 2, 3, 4, 5]),
        ("2026-10-30", "evening", [8, 12, 17, 36, 39]),
    ]


def test_from_chroma_path_limit_keeps_newest(tmp_path):
    store = _build_store(tmp_path, _take5_rows())
    draws = from_chroma_path("take5", store, limit=2)
    assert len(draws) == 2
    assert [d.draw_date.isoformat() for d in draws] == ["2026-10-30", "2026-10-30"]


def test_from_chroma_path_empty_collection_returns_empty(tmp_path):
    store = tmp_path / "store"
    client = chromadb.PersistentClient(
        path=str(store), settings=Settings(anonymized_telemetry=False))
    client.create_collection("pick3")
    assert from_chroma_path("pick3", store) == []


def test_cli_dry_run_with_store_path(tmp_path, monkeypatch, capsys):
    """The retro-promote CLI completes offline against a local store.

    The live Chroma server is down, so from_chroma cannot load draws; with
    --store-path the CLI must load from the local copy instead and print a
    verdict. All state dirs point at tmp so live weights are untouched.
    """
    rows = [
        (f"d{i}", {"draw_date": f"2026-10-{i + 1:02d}",
                   "winning_numbers": f"{i + 1:02d} {i + 2:02d} {i + 3:02d} "
                                      f"{i + 4:02d} {i + 5:02d}"})
        for i in range(15)
    ]
    store = _build_store(tmp_path, rows)
    scratch = tmp_path / "state"
    monkeypatch.setenv("RETRO_DIR", str(scratch / "retro"))
    monkeypatch.setenv("DATA_DIR", str(scratch / "data"))
    monkeypatch.setenv("PREDICTION_STATE_DIR", str(scratch / "prediction"))
    monkeypatch.setattr(sys, "argv", [
        "retro_promote", "--game", "take5", "--store-path", str(store),
        "--max-trials", "3", "--warmup", "1", "--history-window", "3",
        "--tail-reserve", "2", "--dry-run",
    ])

    from services.retro_promote import main

    main()
    report = json.loads(capsys.readouterr().out)
    assert report["game"] == "take5"
    assert report["dry_run"] is True
    assert report["draws_available"] == 15
    assert report["verdict"] in {"held", "promoted"}
    assert report["applied"] is False
