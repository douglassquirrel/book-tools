"""pdf-excerpt's pure parts: the page ranges asked for, pdfinfo's report, the record."""

import re

from booktools.cli import Refusal

ADVICE = "give PDF page numbers, as 603-616 or 3-5,603-616"
RANGE = re.compile(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?")


def parse_pages(text):
    """The ranges `--pages` names, as (first, last) pairs in the order given."""
    ranges = []
    for part in text.split(","):
        found = RANGE.fullmatch(part)
        if not found:
            raise Refusal(f"--pages {text!r} is not a list of pages; {ADVICE}")
        first, last = int(found.group(1)), int(found.group(2) or found.group(1))
        if first == 0:
            raise Refusal(f"--pages {text!r}: pages are counted from 1")
        if last < first:
            raise Refusal(
                f"--pages {text!r}: the range {first}-{last} runs backwards;"
                f" for those pages give {last}-{first}"
            )
        for before, after in ranges:
            if first <= after and before <= last:
                raise Refusal(f"--pages {text!r}: page {max(first, before)} is named twice")
        ranges.append((first, last))
    return ranges


def shown(ranges):
    """The ranges as the record gives them: `3-5, 603-616`, a single page as `7`."""
    return ", ".join(str(first) if first == last else f"{first}-{last}" for first, last in ranges)


def count(ranges):
    """How many pages the ranges name."""
    return sum(last - first + 1 for first, last in ranges)


def within(ranges, pages, text):
    """Refuse ranges that name a page past the last of a source of `pages` pages."""
    highest = max(last for _, last in ranges)
    if highest > pages:
        has = f"{pages} page" + ("" if pages == 1 else "s")
        raise Refusal(f"--pages {text!r}: page {highest} is past the end: the source has {has}")


def read_pdfinfo(report):
    """(pages, title) from what `pdfinfo` printed: None for either it does not give."""
    fields = {}
    for line in report.splitlines():
        key, colon, value = line.partition(":")
        if colon and key not in fields:
            fields[key] = value.strip()
    pages = fields.get("Pages", "")
    return (int(pages) if pages.isdigit() else None), (fields.get("Title") or None)


def record(name, into, ranges, source, size, digest, pages, title, note=None, dry_run=False):
    """The lines printed for the book's index, about the excerpt `name`.pdf."""
    taken = count(ranges)
    lines = [
        f"{'would write' if dry_run else 'wrote'} {name}.pdf: {taken} page"
        f"{'' if taken == 1 else 's'}, into {into}",
        f"  from: {source}",
        f"  size: {size} bytes",
        f"  sha-256: {digest}",
        f"  pages in the source: {pages}",
        f"  title: {title or 'none'}",
        f"  pages taken: {shown(ranges)}",
    ]
    if note is not None:
        lines.append(f"  note: {note}")
    return lines


def excerpt_name(name):
    """The excerpt's name without `.pdf`, refusing one that is not a plain file name."""
    given = name
    if name.lower().endswith(".pdf"):
        name = name[: -len(".pdf")]
    if not name:
        raise Refusal("--name is empty: give the excerpt's file name, without .pdf")
    if "/" in name:
        raise Refusal(f"--name {given!r} is a path: give a file name, and the folder with --into")
    if name.startswith("."):
        raise Refusal(
            f"--name {given!r} starts with a dot, which would hide the file: give another"
        )
    return name
