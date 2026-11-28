"""pdf-excerpt: the pages of a PDF that are cited, kept as a PDF of their own."""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata

from booktools import cli
from booktools.cli import Refusal
from booktools.pages import count, excerpt_name, parse_pages, read_pdfinfo, record, within

PROGRAMS = ("pdfinfo", "pdfseparate", "pdfunite")


def main(argv=None):
    """Run the command; return its exit code."""
    return cli.run(
        "pdf-excerpt",
        _parser(),
        _run,
        sys.argv[1:] if argv is None else argv,
        interrupted="interrupted; nothing written",
    )


def _parser():
    parser = argparse.ArgumentParser(
        prog="pdf-excerpt",
        description=(
            "Write the pages of a PDF that are cited as a PDF of their own, NAME.pdf, copied as"
            " they are, and print a record of where they came from for the book's index."
        ),
    )
    parser.add_argument(
        "source", metavar="SOURCE.pdf", help="the PDF to take pages from; it is never changed"
    )
    parser.add_argument(
        "--pages", required=True, metavar="RANGES",
        help="PDF page numbers, counted from 1: 7, 603-616, or 3-5,603-616 (in that order)",
    )
    parser.add_argument(
        "--name", required=True, metavar="NAME", help="the excerpt's file name, without .pdf"
    )
    parser.add_argument(
        "--into", default=".", metavar="DIR",
        help="the folder to write it into (default: the current folder)",
    )
    parser.add_argument(
        "--note", metavar="TEXT",
        help="a line for the record, such as the printed page numbers",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="say what would be written, and write nothing"
    )
    parser.add_argument(
        "--tmp", metavar="DIR", help="the folder for scratch work (default: the system's)"
    )
    parser.add_argument(
        "--timeout", type=float, default=120, metavar="SECONDS",
        help="the most each of poppler's programs may take (default: 120)",
    )
    return parser


def _run(args):
    ranges = parse_pages(args.pages)
    name = excerpt_name(args.name)
    _need_poppler()
    source = args.source
    _need_pdf(source)
    if os.path.isfile(args.into):
        raise Refusal(f"--into {args.into} is a file, not a folder")
    if not os.path.isdir(args.into):
        raise Refusal(f"--into {args.into}: there is no such folder")
    there = _in_use(name, os.listdir(args.into))
    if there:
        raise Refusal(
            f"{there} is already in {args.into}: give another --name"
            " (pdf-excerpt never writes over a file)"
        )
    try:
        info = _call(["pdfinfo", source], args.timeout)
    except subprocess.TimeoutExpired:
        print(
            f"pdf-excerpt: pdfinfo did not finish with {source} within {args.timeout:g} seconds;"
            " nothing written",
            file=sys.stderr,
        )
        return 1
    if info.returncode != 0:
        complaint = info.stderr.strip().splitlines() or [f"it exited with {info.returncode}"]
        raise Refusal(f"pdfinfo cannot read {source}: {complaint[0]}")
    pages, title = read_pdfinfo(info.stdout)
    if pages is None:
        raise Refusal(f"pdfinfo gave no page count for {source}")
    within(ranges, pages, args.pages)
    target = os.path.join(args.into, name + ".pdf")
    partial = target + ".partial"
    if not args.dry_run:
        try:
            _write(args, ranges, source, partial, target)
        except Failed as failure:
            print(
                f"pdf-excerpt: could not write {name}.pdf: {failure}; nothing written",
                file=sys.stderr,
            )
            return 1
    lines = record(
        name, args.into, ranges, os.path.basename(source), os.path.getsize(source),
        _sha256(source), pages, title, args.note, args.dry_run,
    )
    for line in lines:
        print(line)
    return 0


def _write(args, ranges, source, partial, target):
    """Write the excerpt: the pages apart in scratch, then joined into `partial`, which is
    checked and only then given its name. Raises Failed, leaving nothing, if it cannot."""
    try:
        with tempfile.TemporaryDirectory(dir=args.tmp) as scratch:
            singles = []
            for number, (first, last) in enumerate(ranges, 1):
                folder = os.path.join(scratch, f"r{number}")
                os.mkdir(folder)
                pattern = os.path.join(folder, "page-%d.pdf")
                _step(["pdfseparate", "-f", str(first), "-l", str(last), source, pattern], args)
                singles += [pattern.replace("%d", str(page)) for page in range(first, last + 1)]
            _step(["pdfunite", *singles, partial], args)
        written, _ = read_pdfinfo(_step(["pdfinfo", partial], args).stdout)
        if written != count(ranges):
            raise Failed(f"the file pdfunite wrote has {written} pages, not {count(ranges)}")
        os.replace(partial, target)
    finally:
        if os.path.exists(partial):
            cli.remove(
                "pdf-excerpt", partial, "the part-written file", os.path.basename(partial)
            )


class Failed(Exception):
    """One of poppler's programs did not do its part: the reason, in a phrase."""


def _step(command, args):
    """Run one of poppler's programs as a step of the writing; Failed if it fails."""
    try:
        done = _call(command, args.timeout)
    except subprocess.TimeoutExpired:
        raise Failed(f"{command[0]} did not finish within {args.timeout:g} seconds") from None
    if done.returncode != 0:
        complaint = done.stderr.strip().splitlines() or [f"it exited with {done.returncode}"]
        raise Failed(f"{command[0]} failed: {complaint[0]}")
    return done


def _need_poppler():
    missing = [program for program in PROGRAMS if shutil.which(program) is None]
    if len(missing) == 1:
        raise Refusal(f"{missing[0]} is not installed", "Install it with: brew install poppler")
    if missing:
        names = ", ".join(missing[:-1]) + " and " + missing[-1]
        raise Refusal(f"{names} are not installed", "Install them with: brew install poppler")


def _need_pdf(source):
    if os.path.isdir(source):
        raise Refusal(f"{source} is a folder, not a PDF")
    if not os.path.exists(source):
        raise Refusal(f"{source}: there is no such file")
    with open(source, "rb") as file:
        if file.read(5) != b"%PDF-":
            raise Refusal(f"{source} is not a PDF: it does not begin %PDF-")


def _in_use(name, names):
    """The first of `names` that is `name` or begins `name.`, compared as a Mac's disk
    compares names: whatever the capitals, and whatever the form of accented letters."""

    def same(text):
        return unicodedata.normalize("NFC", text).casefold()

    wanted = same(name)
    for there in sorted(names):
        if same(there) == wanted or same(there).startswith(wanted + "."):
            return there
    return None


def _call(command, timeout):
    """Run one of poppler's programs, its arguments as a list, never through a shell."""
    return subprocess.run(
        command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout
    )


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()
