import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.tier2

KIT = Path(__file__).resolve().parent.parent
LAUNCHERS = ("file-tickets", "pdf-excerpt", "sources-to-text")


@pytest.fixture
def kit(tmp_path):
    """A copy of the kit's code in a folder of its own, so that what running it
    leaves behind can be seen."""
    copy = tmp_path / "kit"
    copy.mkdir()
    shutil.copytree(KIT / "booktools", copy / "booktools", ignore=shutil.ignore_patterns("__pycache__"))
    for launcher in LAUNCHERS:
        shutil.copy2(KIT / launcher, copy / launcher)
    return copy


def run(kit, command, *args, cwd):
    env = {"PATH": os.environ["PATH"]}
    return subprocess.run(
        [sys.executable, str(kit / command), *args],
        cwd=cwd, env=env, capture_output=True, text=True, timeout=60,
    )


def test_file_tickets_runs_from_another_folder_against_backlog_on_the_path(kit, tmp_path):
    from tests.stubs import backlog_project, backlog_stub, only

    project = backlog_project(tmp_path / "project")
    stub = backlog_stub(tmp_path / "bin")
    (tmp_path / "tickets.json").write_text('[{"title": "One"}]', encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(kit / "file-tickets"), "tickets.json", "--project", str(project)],
        cwd=tmp_path, env={"PATH": only(stub)}, capture_output=True, text=True, timeout=60,
    )
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines() == ["TASK-1  filed  One", "1 filed, 0 failed, 0 skipped"]
    assert list(kit.rglob("__pycache__")) == []


def test_sources_to_text_runs_from_another_folder_with_two_workers(kit, tmp_path):
    sources = tmp_path / "sources"
    sources.mkdir()
    for name in ("a.md", "b.txt", "c.md"):
        (sources / name).write_text(name * 3, encoding="utf-8")
    done = run(kit, "sources-to-text", ".", "--workers", "2", cwd=sources)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines()[-1] == "3 converted, 0 skipped, 0 failed"
    assert sorted(path.name for path in (sources / "text").iterdir()) == [
        ".convert-log.txt", "a.md.txt", "b.txt.txt", "c.md.txt",
    ]
    assert list(kit.rglob("__pycache__")) == []


def test_pdf_excerpt_runs_from_a_sources_folder_and_writes_into_it_by_default(kit, tmp_path):
    from tests.test_pdf_excerpt import PROGRAMS, STANDIN, fake_pdf, numbered

    bin = tmp_path / "bin"
    bin.mkdir()
    for program in PROGRAMS:
        (bin / program).symlink_to(STANDIN)
    sources = tmp_path / "book" / "sources"
    sources.mkdir(parents=True)
    big = tmp_path / "downloads" / "big.pdf"
    big.parent.mkdir()
    big.write_text(numbered(20))
    done = subprocess.run(
        [sys.executable, str(kit / "pdf-excerpt"), str(big), "--pages", "12-13", "--name", "ch"],
        cwd=sources, env={"PATH": str(bin)}, capture_output=True, text=True, timeout=60,
    )
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines()[0] == "wrote ch.pdf: 2 pages, into ."
    assert sorted(path.name for path in sources.iterdir()) == ["ch.pdf"]
    assert (sources / "ch.pdf").read_text() == fake_pdf(["page 12 of 20", "page 13 of 20"])
    assert list(kit.rglob("__pycache__")) == []
