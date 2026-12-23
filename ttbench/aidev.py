"""Streaming access to the AIDev dataset (Li, Zhang & Hassan; CC-BY-4.0).

AIDev's large tables are many gigabytes, so everything here reads one parquet
row group at a time and only the columns asked for. Works against the Hugging
Face Hub directly (no full download) or against a local directory of the
parquet files.
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterator

import pyarrow as pa
import pyarrow.parquet as pq

AIDEV_REPO = "hao-li/AIDev"
AIDEV_REVISION = "v5"  # cutoff 2026-03-31; pinned so the frame is reproducible

_HTML_PR = re.compile(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)")
_API_PR = re.compile(r"api\.github\.com/repos/([^/]+)/([^/]+)/pulls/(\d+)")


def _open(table: str, source: str | None):
    """Return a file-like object for an AIDev table.

    ``source`` is a local directory holding ``<table>.parquet``; when it is
    None the table is streamed from the Hugging Face Hub at the pinned revision.
    """
    if source:
        return open(os.path.join(source, f"{table}.parquet"), "rb")
    from huggingface_hub import HfFileSystem  # imported lazily: optional for local use

    fs = HfFileSystem()
    return fs.open(f"datasets/{AIDEV_REPO}@{AIDEV_REVISION}/{table}.parquet", "rb", block_size=8 << 20)


def num_row_groups(table: str, source: str | None = None) -> int:
    with _open(table, source) as f:
        return pq.ParquetFile(f).metadata.num_row_groups


def iter_row_groups(table: str, columns: list[str], source: str | None = None,
                    limit: int | None = None) -> Iterator[tuple[int, int, pa.Table]]:
    """Yield ``(index, total, table)`` for each row group, reading only ``columns``."""
    with _open(table, source) as f:
        pf = pq.ParquetFile(f)
        total = pf.metadata.num_row_groups
        n = total if limit is None else min(limit, total)
        for i in range(n):
            yield i, total, pf.read_row_group(i, columns=columns)


def parse_pr_url(url: str | None) -> tuple[str, int] | None:
    """``https://github.com/o/r/pull/7`` or the API form -> ``("o/r", 7)``."""
    if not url:
        return None
    m = _HTML_PR.search(url) or _API_PR.search(url)
    if not m:
        return None
    return f"{m.group(1)}/{m.group(2)}", int(m.group(3))
