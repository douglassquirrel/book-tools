import hashlib
import re
import subprocess
from pathlib import Path

import pytest

from booktools.pdf_excerpt import main
from tests.stubs import forbid_removal

pytestmark = pytest.mark.tier2

STANDIN = Path(__file__).resolve().parent / "standins" / "poppler"
PROGRAMS = ("pdfinfo", "pdfseparate", "pdfunite")


@pytest.fixture(scope="module", autouse=True)
def standin_never_written_over():
    """The stand-in is shared by every test here: none may change it."""
    before = STANDIN.read_bytes()
    yield
    assert STANDIN.read_bytes() == before


def fake_pdf(pages, title=None):
    """A pretend PDF of the kind the stand-in reads: a line for each page."""
    lines = ["%PDF-fake"] + ([f"title: {title}"] if title else [])
    return "".join(line + "\n" for line in lines + [f"page: {page}" for page in pages])


def numbered(count, title=None):
    return fake_pdf([f"page {k} of {count}" for k in range(1, count + 1)], title)


class Poppler:
    """A book folder, a source and stand-ins for poppler's programs on a PATH of their own."""

    def __init__(self, tmp_path, monkeypatch):
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        for program in PROGRAMS:
            (self.bin / program).symlink_to(STANDIN)
        self.scratch = tmp_path / "scratch"
        self.scratch.mkdir()
        self.into = tmp_path / "sources"
        self.into.mkdir()
        self.downloads = tmp_path / "downloads"
        self.downloads.mkdir()
        monkeypatch.setenv("PATH", str(self.bin))

    def source(self, text, name="big-history.pdf"):
        path = self.downloads / name
        path.write_text(text, encoding="utf-8")
        return path

    def switch(self, name):
        (self.bin / name).write_text("", encoding="utf-8")

    def run(self, *args, into=True):
        flags = ["--tmp", str(self.scratch)] + (["--into", str(self.into)] if into else [])
        return main([*map(str, args), *flags])

    def calls(self):
        """Each run's argument list, with this run's temporary folder shown as {tmp}."""
        folder = self.bin / "calls"
        runs = [] if not folder.exists() else sorted(folder.iterdir())
        tmp = re.compile(re.escape(str(self.scratch)) + r"/[^/]+")
        return [
            [tmp.sub("{tmp}", arg) for arg in run.read_bytes().decode("utf-8").split("\0")[:-1]]
            for run in runs
        ]

    def made(self):
        return sorted(path.name for path in self.into.iterdir())


@pytest.fixture
def poppler(tmp_path, monkeypatch):
    return Poppler(tmp_path, monkeypatch)


def test_writes_the_pages_asked_for_in_order_and_prints_the_record(poppler, capsys):
    text = numbered(10, title="An Invented History")
    source = poppler.source(text)
    assert poppler.run(source, "--pages", "7,3-5", "--name", "chapter", "--note", "printed pp. 1–4") == 0
    assert poppler.made() == ["chapter.pdf"]
    assert (poppler.into / "chapter.pdf").read_text(encoding="utf-8") == fake_pdf(
        ["page 7 of 10", "page 3 of 10", "page 4 of 10", "page 5 of 10"]
    )
    out, err = capsys.readouterr()
    assert (out.splitlines(), err) == ([
        f"wrote chapter.pdf: 4 pages, into {poppler.into}",
        "  from: big-history.pdf",
        f"  size: {len(text.encode())} bytes",
        f"  sha-256: {hashlib.sha256(text.encode()).hexdigest()}",
        "  pages in the source: 10",
        "  title: An Invented History",
        "  pages taken: 7, 3-5",
        "  note: printed pp. 1–4",
    ], "")
    partial = str(poppler.into / "chapter.pdf.partial")
    assert poppler.calls() == [
        ["pdfinfo", str(source)],
        ["pdfseparate", "-f", "7", "-l", "7", str(source), "{tmp}/r1/page-%d.pdf"],
        ["pdfseparate", "-f", "3", "-l", "5", str(source), "{tmp}/r2/page-%d.pdf"],
        ["pdfunite", "{tmp}/r1/page-7.pdf", "{tmp}/r2/page-3.pdf", "{tmp}/r2/page-4.pdf",
         "{tmp}/r2/page-5.pdf", partial],
        ["pdfinfo", partial],
    ]
    assert list(poppler.scratch.iterdir()) == []
    assert source.read_text(encoding="utf-8") == text


def test_a_dry_run_says_what_it_would_write_and_writes_nothing(poppler, capsys):
    text = numbered(10)
    source = poppler.source(text)
    assert poppler.run(source, "--pages", "3-5", "--name", "chapter", "--dry-run") == 0
    assert poppler.made() == []
    assert capsys.readouterr().out.splitlines() == [
        f"would write chapter.pdf: 3 pages, into {poppler.into}",
        "  from: big-history.pdf",
        f"  size: {len(text.encode())} bytes",
        f"  sha-256: {hashlib.sha256(text.encode()).hexdigest()}",
        "  pages in the source: 10",
        "  title: none",
        "  pages taken: 3-5",
    ]
    assert poppler.calls() == [["pdfinfo", str(source)]]
    assert list(poppler.scratch.iterdir()) == []


@pytest.mark.parametrize(
    "gone, said",
    [
        (["pdfunite"], ["pdf-excerpt: pdfunite is not installed", "  Install it with: brew install poppler"]),
        (list(PROGRAMS), [
            "pdf-excerpt: pdfinfo, pdfseparate and pdfunite are not installed",
            "  Install them with: brew install poppler",
        ]),
    ],
)
def test_refuses_to_start_without_poppler_naming_what_is_missing(poppler, capsys, gone, said):
    source = poppler.source(numbered(10))
    for program in gone:
        (poppler.bin / program).unlink()
    assert poppler.run(source, "--pages", "3", "--name", "chapter", "--dry-run") == 2
    assert capsys.readouterr().err.splitlines() == said
    assert poppler.calls() == []


@pytest.mark.parametrize("dry_run", [[], ["--dry-run"]])
@pytest.mark.parametrize(
    "make, said",
    [
        (lambda folder: folder / "gone.pdf", "{path}: there is no such file"),
        (lambda folder: (folder / "a-folder.pdf").mkdir() or folder / "a-folder.pdf",
         "{path} is a folder, not a PDF"),
        (lambda folder: (folder / "notes.pdf").write_text("Just some notes.\n") and folder / "notes.pdf",
         "{path} is not a PDF: it does not begin %PDF-"),
        (lambda folder: (folder / "empty.pdf").write_text("") or folder / "empty.pdf",
         "{path} is not a PDF: it does not begin %PDF-"),
    ],
)
def test_refuses_a_source_that_is_missing_a_folder_or_not_a_pdf(poppler, capsys, make, said, dry_run):
    path = make(poppler.downloads)
    assert poppler.run(path, "--pages", "3", "--name", "chapter", *dry_run) == 2
    assert capsys.readouterr().err.splitlines() == ["pdf-excerpt: " + said.format(path=path)]
    assert (poppler.calls(), poppler.made()) == ([], [])


def test_refuses_a_folder_to_write_into_that_is_missing_or_a_file(poppler, capsys):
    source = poppler.source(numbered(10))
    gone, a_file = poppler.downloads / "gone", poppler.downloads / "a-file"
    a_file.write_text("x")
    for into, said in [(gone, f"--into {gone}: there is no such folder"),
                       (a_file, f"--into {a_file} is a file, not a folder")]:
        assert main([str(source), "--pages", "3", "--name", "chapter", "--into", str(into)]) == 2
        assert capsys.readouterr().err.splitlines() == [f"pdf-excerpt: {said}"]
    assert poppler.calls() == []
    assert sorted(path.name for path in poppler.downloads.iterdir()) == ["a-file", "big-history.pdf"]


@pytest.mark.parametrize(
    "there, name",
    [("chapter.pdf", "chapter"), ("chapter.pdf.partial", "chapter"), ("chapter.txt", "chapter"),
     ("chapter", "chapter"), ("Chapter.PDF", "chapter"), ("café.pdf", "café")],
)
def test_refuses_a_name_already_used_in_the_folder_and_writes_over_nothing(poppler, capsys, there, name):
    source = poppler.source(numbered(10))
    (poppler.into / there).write_text("kept as it is")
    assert poppler.run(source, "--pages", "3", "--name", name) == 2
    assert capsys.readouterr().err.splitlines() == [
        f"pdf-excerpt: {there} is already in {poppler.into}: give another --name"
        " (pdf-excerpt never writes over a file)"
    ]
    assert poppler.calls() == []
    assert [path.read_text() for path in poppler.into.iterdir()] == ["kept as it is"]


def test_a_name_that_only_begins_the_same_is_no_bar(poppler):
    source = poppler.source(numbered(10))
    for there in ("chapter-2.pdf", "chapters.pdf", "chapter2"):
        (poppler.into / there).write_text("another")
    assert poppler.run(source, "--pages", "3", "--name", "chapter") == 0
    assert poppler.made() == ["chapter-2.pdf", "chapter.pdf", "chapter2", "chapters.pdf"]


@pytest.mark.parametrize("dry_run", [[], ["--dry-run"]])
@pytest.mark.parametrize(
    "switch, pages, said",
    [
        ("pdfinfo-fails", "3",
         "pdfinfo cannot read {source}: Syntax Warning: May not be a PDF file (continuing anyway)"),
        ("pdfinfo-garbage", "3", "pdfinfo gave no page count for {source}"),
        (None, "3-12", "--pages '3-12': page 12 is past the end: the source has 10 pages"),
    ],
)
def test_refuses_a_source_pdfinfo_cannot_read_or_a_page_past_its_end(poppler, capsys, switch, pages, said, dry_run):
    source = poppler.source(numbered(10))
    if switch:
        poppler.switch(switch)
    assert poppler.run(source, "--pages", pages, "--name", "chapter", *dry_run) == 2
    assert capsys.readouterr() == ("", "pdf-excerpt: " + said.format(source=source) + "\n")
    assert poppler.calls() == [["pdfinfo", str(source)]]
    assert poppler.made() == []


def test_a_pdfinfo_that_fails_without_a_word_is_still_a_plain_refusal(poppler, capsys, tmp_path):
    source = poppler.source(numbered(10))
    (poppler.bin / "pdfinfo").unlink()
    silent = tmp_path / "silent-pdfinfo"
    silent.write_text("#!/bin/sh\nexit 3\n")
    silent.chmod(0o755)
    (poppler.bin / "pdfinfo").symlink_to(silent)
    assert poppler.run(source, "--pages", "3", "--name", "chapter") == 2
    assert capsys.readouterr().err == f"pdf-excerpt: pdfinfo cannot read {source}: it exited with 3\n"


@pytest.mark.parametrize(
    "switch, said",
    [
        ("pdfseparate-fails",
         "pdfseparate failed: Syntax Error: Could not extract page(s) from damaged file ('{source}')"),
        ("pdfunite-fails", "pdfunite failed: I/O Error: Couldn't open file for writing"),
        ("pdfunite-drops-a-page", "the file pdfunite wrote has 3 pages, not 4"),
    ],
)
def test_when_poppler_fails_part_way_nothing_is_left_and_the_exit_code_is_1(poppler, capsys, switch, said):
    source = poppler.source(numbered(10))
    poppler.switch(switch)
    assert poppler.run(source, "--pages", "3-5,7", "--name", "chapter") == 1
    assert capsys.readouterr() == (
        "", f"pdf-excerpt: could not write chapter.pdf: {said.format(source=source)}; nothing written\n"
    )
    assert poppler.made() == []
    assert list(poppler.scratch.iterdir()) == []


def overrun(monkeypatch, program):
    """Make `program` run over its time, as if the clock had run out, with no waiting."""
    real = subprocess.run
    given = []

    def run(command, **options):
        given.append((command[0], options["timeout"]))
        if command[0] == program:
            raise subprocess.TimeoutExpired(command, options["timeout"])
        return real(command, **options)

    monkeypatch.setattr("booktools.pdf_excerpt.subprocess.run", run)
    return given


@pytest.mark.parametrize(
    "program, said",
    [
        ("pdfseparate", "could not write chapter.pdf: pdfseparate did not finish within 2.5 seconds; nothing written"),
        ("pdfunite", "could not write chapter.pdf: pdfunite did not finish within 2.5 seconds; nothing written"),
    ],
)
def test_a_program_that_runs_over_its_time_is_a_failure_that_leaves_nothing(poppler, capsys, monkeypatch, program, said):
    source = poppler.source(numbered(10))
    given = overrun(monkeypatch, program)
    assert poppler.run(source, "--pages", "3-5", "--name", "chapter", "--timeout", "2.5") == 1
    assert capsys.readouterr() == ("", f"pdf-excerpt: {said}\n")
    assert {seconds for _, seconds in given} == {2.5}
    assert (poppler.made(), list(poppler.scratch.iterdir())) == ([], [])


def test_a_pdfinfo_that_runs_over_its_time_on_the_source_is_a_failure(poppler, capsys, monkeypatch):
    source = poppler.source(numbered(10))
    overrun(monkeypatch, "pdfinfo")
    assert poppler.run(source, "--pages", "3-5", "--name", "chapter") == 1
    assert capsys.readouterr().err == (
        f"pdf-excerpt: pdfinfo did not finish with {source} within 120 seconds; nothing written\n"
    )
    assert poppler.made() == []


def interrupt_after(monkeypatch, program):
    """Let `program` do its work, then stop the run as Ctrl-C would."""
    real = subprocess.run

    def run(command, **options):
        done = real(command, **options)
        if command[0] == program:
            raise KeyboardInterrupt
        return done

    monkeypatch.setattr("booktools.pdf_excerpt.subprocess.run", run)


def test_interrupted_it_leaves_no_part_written_file_and_exits_130(poppler, capsys, monkeypatch):
    source = poppler.source(numbered(10))
    interrupt_after(monkeypatch, "pdfunite")
    assert poppler.run(source, "--pages", "3-5", "--name", "chapter") == 130
    assert capsys.readouterr() == ("", "pdf-excerpt: interrupted; nothing written\n")
    assert (poppler.made(), list(poppler.scratch.iterdir())) == ([], [])


def test_a_part_written_file_the_system_will_not_remove_is_one_line(poppler, capsys, monkeypatch):
    source = poppler.source(numbered(10))
    poppler.switch("pdfunite-drops-a-page")
    forbid_removal(monkeypatch, ".partial")
    assert poppler.run(source, "--pages", "3-5,7", "--name", "chapter") == 1
    assert capsys.readouterr().err.splitlines() == [
        "pdf-excerpt: could not remove the part-written file chapter.pdf.partial:"
        " Operation not permitted; remove it by hand",
        "pdf-excerpt: could not write chapter.pdf: the file pdfunite wrote has 3 pages, not 4;"
        " nothing written",
    ]
    assert poppler.made() == ["chapter.pdf.partial"]


AWKWARD = "it's \"a\" $HOME `date` \\ <script>\nné"  # no slash: it is in file names
NOTE = AWKWARD + " </script>"


def test_paths_names_and_notes_reach_poppler_and_the_record_exactly_as_given(poppler, capsys):
    folder = poppler.downloads / f"a folder {AWKWARD}"
    folder.mkdir()
    source = folder / f"{AWKWARD}.pdf"
    title = AWKWARD.replace("\n", " ")  # pdfinfo gives a title on one line
    source.write_text(numbered(10, title=title))
    name = f"chapter {AWKWARD}"
    assert poppler.run(source, "--pages", "3-4", "--name", name, "--note", NOTE) == 0
    assert poppler.made() == [f"{name}.pdf"]
    assert (poppler.into / f"{name}.pdf").read_text() == fake_pdf(["page 3 of 10", "page 4 of 10"])
    out = capsys.readouterr().out
    assert f"  from: {AWKWARD}.pdf\n" in out
    assert f"  title: {title}\n" in out
    assert out.endswith(f"  note: {NOTE}\n")
    partial = str(poppler.into / f"{name}.pdf.partial")
    assert poppler.calls()[:2] == [
        ["pdfinfo", str(source)],
        ["pdfseparate", "-f", "3", "-l", "4", str(source), "{tmp}/r1/page-%d.pdf"],
    ]
    assert poppler.calls()[2][-1] == partial


def test_help_names_every_flag_and_says_what_it_does(capsys):
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    assert out.startswith(
        "usage: pdf-excerpt [-h] --pages RANGES --name NAME [--into DIR] [--note TEXT]"
    )
    for said in [
        "Write the pages of a PDF that are cited as a PDF of their own",
        "SOURCE.pdf", "the PDF to take pages from; it is never changed",
        "PDF page numbers, counted from 1: 7, 603-616, or 3-5,603-616",
        "the excerpt's file name, without .pdf",
        "the folder to write it into (default: the current folder)",
        "a line for the record, such as the printed page numbers",
        "say what would be written, and write nothing",
        "the folder for scratch work (default: the system's)",
        "the most each of poppler's programs may take (default: 120)",
    ]:
        assert said in " ".join(out.split()), said
