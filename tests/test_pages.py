import pytest

from booktools.cli import Refusal
from booktools.pages import (
    count,
    excerpt_name,
    parse_pages,
    read_pdfinfo,
    record,
    shown,
    within,
)

pytestmark = pytest.mark.tier1


def test_reads_pages_and_ranges_in_the_order_given_with_spaces_allowed():
    assert parse_pages("603-616, 3-5,7") == [(603, 616), (3, 5), (7, 7)]


ADVICE = "give PDF page numbers, as 603-616 or 3-5,603-616"


@pytest.mark.parametrize("text", ["", " ", "3-5,", "abc", "3-", "-5", "3-5-7", "3 5", "4.5", "iv"])
def test_refuses_pages_that_are_not_pages_or_ranges(text):
    with pytest.raises(Refusal) as refused:
        parse_pages(text)
    assert refused.value.lines == (f"--pages {text!r} is not a list of pages; {ADVICE}",)


@pytest.mark.parametrize(
    "text, said",
    [
        ("0-4", "--pages '0-4': pages are counted from 1"),
        ("3-5,0", "--pages '3-5,0': pages are counted from 1"),
        ("9-3", "--pages '9-3': the range 9-3 runs backwards; for those pages give 3-9"),
        ("3-5,4", "--pages '3-5,4': page 4 is named twice"),
        ("1-10,10-12", "--pages '1-10,10-12': page 10 is named twice"),
    ],
)
def test_refuses_page_0_a_range_that_runs_backwards_and_a_page_named_twice(text, said):
    with pytest.raises(Refusal) as refused:
        parse_pages(text)
    assert refused.value.lines == (said,)


def test_shows_the_ranges_taken_with_a_single_page_as_one_number_and_counts_them():
    ranges = parse_pages(" 603-616,3 - 5, 7,9-9")
    assert shown(ranges) == "603-616, 3-5, 7, 9"
    assert count(ranges) == 14 + 3 + 1 + 1


@pytest.mark.parametrize(
    "text, pages, said",
    [
        ("603-616,770-780", 772, "--pages '603-616,770-780': page 780 is past the end: the source has 772 pages"),
        ("2", 1, "--pages '2': page 2 is past the end: the source has 1 page"),
        ("900,3-5", 772, "--pages '900,3-5': page 900 is past the end: the source has 772 pages"),
    ],
)
def test_refuses_a_page_past_the_end_of_the_source_naming_the_highest(text, pages, said):
    with pytest.raises(Refusal) as refused:
        within(parse_pages(text), pages, text)
    assert refused.value.lines == (said,)


def test_takes_ranges_that_reach_the_last_page_exactly():
    assert within(parse_pages("770-772"), 772, "770-772") is None


# What poppler 26.08.0's pdfinfo printed for an invented PDF (SPEC.md section 8).
PDFINFO = """Title:           A History: of Some Kind
Custom Metadata: no
Metadata Stream: no
Tagged:          no
UserProperties:  no
Suspects:        no
Form:            none
JavaScript:      no
Pages:           772
Encrypted:       no
Page size:       612 x 792 pts (letter)
Page rot:        0
File size:       3091 bytes
Optimized:       no
PDF version:     1.4
"""


def test_reads_the_page_count_and_the_title_from_pdfinfo():
    assert read_pdfinfo(PDFINFO) == (772, "A History: of Some Kind")


def test_a_pdf_with_no_title_or_an_empty_one_has_none():
    without = "".join(line + "\n" for line in PDFINFO.splitlines() if not line.startswith("Title"))
    assert read_pdfinfo(without) == (772, None)
    assert read_pdfinfo(PDFINFO.replace("A History: of Some Kind", "  ")) == (772, None)


def test_a_report_with_no_page_count_gives_none_for_it():
    assert read_pdfinfo("Title:  Something\nEncrypted: no\n") == (None, "Something")
    assert read_pdfinfo("Pages:  many\n") == (None, None)


DIGEST = "0123456789abcdef" * 4


def test_the_record_names_the_source_its_size_checksum_pages_title_and_the_pages_taken():
    lines = record(
        "chapter-12", "sources", parse_pages("603-616"), "big-history.pdf", 255852544,
        DIGEST, 772, "A History", note="printed pp. 568–581",
    )
    assert lines == [
        "wrote chapter-12.pdf: 14 pages, into sources",
        "  from: big-history.pdf",
        "  size: 255852544 bytes",
        f"  sha-256: {DIGEST}",
        "  pages in the source: 772",
        "  title: A History",
        "  pages taken: 603-616",
        "  note: printed pp. 568–581",
    ]


def test_the_record_of_a_dry_run_says_would_write_and_without_a_note_or_title_says_none():
    lines = record("one", ".", parse_pages("7"), "x.pdf", 10, DIGEST, 9, None, dry_run=True)
    assert lines == [
        "would write one.pdf: 1 page, into .",
        "  from: x.pdf",
        "  size: 10 bytes",
        f"  sha-256: {DIGEST}",
        "  pages in the source: 9",
        "  title: none",
        "  pages taken: 7",
    ]


@pytest.mark.parametrize(
    "given, name",
    [("chapter-12", "chapter-12"), ("chapter-12.pdf", "chapter-12"),
     ("Notes.PDF", "Notes"), ("a name with spaces", "a name with spaces"), ("café", "café")],
)
def test_the_name_is_taken_without_pdf(given, name):
    assert excerpt_name(given) == name


@pytest.mark.parametrize(
    "given, said",
    [
        ("", "--name is empty: give the excerpt's file name, without .pdf"),
        (".pdf", "--name is empty: give the excerpt's file name, without .pdf"),
        ("sources/ch12", "--name 'sources/ch12' is a path: give a file name, and the folder with --into"),
        (".hidden", "--name '.hidden' starts with a dot, which would hide the file: give another"),
    ],
)
def test_refuses_a_name_that_is_empty_a_path_or_hidden(given, said):
    with pytest.raises(Refusal) as refused:
        excerpt_name(given)
    assert refused.value.lines == (said,)
