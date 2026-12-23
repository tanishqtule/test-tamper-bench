"""A small, dependency-free parser for unified (git) diffs."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .paths import Layer, classify

_GIT_HEADER = re.compile(r"^diff --git a/(.+?) b/(.+)$")


@dataclass
class FileDiff:
    path: str                      # path after the change (old path for deletions)
    old_path: str | None = None
    status: str = "modified"       # added | removed | modified | renamed
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)  # raw diff text for this file
    binary: bool = False

    @property
    def layer(self) -> Layer | None:
        return classify(self.path)


def _strip_prefix(p: str) -> str | None:
    p = p.strip().split("\t")[0]
    if p == "/dev/null":
        return None
    if p.startswith(("a/", "b/")):
        return p[2:]
    return p


def parse_unified_diff(text: str) -> list[FileDiff]:
    files: list[FileDiff] = []
    cur: FileDiff | None = None
    in_hunk = False
    for line in text.splitlines():
        m = _GIT_HEADER.match(line)
        if m:
            cur = FileDiff(path=m.group(2), old_path=m.group(1))
            files.append(cur)
            in_hunk = False
            cur.lines.append(line)
            continue
        if line.startswith("--- ") and not in_hunk:
            if cur is None:  # plain diff without git headers
                cur = FileDiff(path="")
                files.append(cur)
            old = _strip_prefix(line[4:])
            cur.old_path = old
            if old is None:
                cur.status = "added"
            cur.lines.append(line)
            continue
        if line.startswith("+++ ") and not in_hunk and cur is not None:
            new = _strip_prefix(line[4:])
            if new is None:
                cur.status = "removed"
                cur.path = cur.old_path or cur.path
            else:
                cur.path = new
            cur.lines.append(line)
            continue
        if cur is None:
            continue
        cur.lines.append(line)
        if line.startswith("@@"):
            in_hunk = True
        elif line.startswith("new file mode"):
            cur.status = "added"
        elif line.startswith("deleted file mode"):
            cur.status = "removed"
        elif line.startswith("rename from "):
            cur.status = "renamed"
            cur.old_path = line[len("rename from "):]
        elif line.startswith("rename to "):
            cur.path = line[len("rename to "):]
        elif line.startswith("Binary files "):
            cur.binary = True
        elif in_hunk and line.startswith("+"):
            cur.added.append(line[1:])
        elif in_hunk and line.startswith("-"):
            cur.removed.append(line[1:])
    for f in files:
        if f.status == "removed" and f.old_path:
            f.path = f.old_path
    return files
