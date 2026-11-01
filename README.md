# book-tools

Two command-line programs for an author writing a non-fiction book with an AI assistant doing
the checking and record-keeping and [Backlog.md](https://github.com/MrLesk/Backlog.md) as the
issue tracker: one files tickets, one turns a folder of sources into searchable text. Neither is
tied to any one book or publisher. Each does one job, takes every path as an argument, and never
writes over a file it was given. Until 1 November 2026 this repository also held four commands for
a manuscript in Microsoft Word (`propose-edits`, `note-map`, `compare-saves`, `check-spacing`);
they are now [word-tools](https://github.com/douglassquirrel/word-tools), unchanged.

| Command | Job |
|---|---|
|---|---|
| `file-tickets` | File tickets into a Backlog project from a JSON list, with every character arriving unchanged, and check each one |
| `sources-to-text` | Turn a folder of source PDFs into searchable text with page markers, using OCR where a page has no text |

## Requirements

- **macOS** (built and tested on macOS 26.6), with the **Python 3** that comes with Apple's
  command line tools (3.9 or later). No Python packages are needed.
- From [Homebrew](https://brew.sh), each needed by `sources-to-text` only:
  - `poppler` (which provides `pdftotext` and `pdftoppm`) and `tesseract`, for `.pdf` files.
  - `pandoc`, for `.epub` files. On a Mac without Homebrew, use the installer package from
    [pandoc.org](https://pandoc.org).
- **Backlog, which is yours to install**: `brew install backlog-md` (or `npm i -g backlog.md`).
  Needed by `file-tickets` only. The kit never installs, updates or configures Backlog.
  Tested with Backlog 1.53.0.
- **Pillow, optional**: `brew install pillow` (Homebrew's Python refuses `pip install`; for
  a Python that is not Homebrew's, `python3 -m pip install --user Pillow`). With it, `sources-to-text`
  notices a page scanned sideways or upside down; without it each page is read as it stands
  and the command says so.

A command that needs a program you have not installed refuses to start and tells you what
to install.

## Installation

    brew install poppler tesseract pandoc backlog-md     # poppler+tesseract+pandoc: sources-to-text; backlog: file-tickets
    git clone https://github.com/douglassquirrel/book-tools.git ~/projects/book-tools && cd ~/projects/book-tools
    ./file-tickets --help

The two commands are the files of those names in the repository's folder. Run them from
there, give their full path, or link them into a folder on your `PATH`.

## Quick start

In a scratch folder, with two invented sources (a `.md` and a `.txt` need no outside program):

    mkdir -p sources && printf 'Notes on the first interview.\n' > sources/interview-1.md
    printf 'A clipping, kept as text.\n' > sources/clipping.txt
    ./sources-to-text sources

```
clipping.txt: copied
interview-1.md: copied
2 converted, 0 skipped, 0 failed
```

The text is in `sources/text/`, one `NAME.txt` per source, with `.convert-log.txt` beside them.
Then, with a Backlog project made by `backlog init` in a folder `book`, see what two tickets
would become, without filing them:

    printf '[{"title": "Check the quote on page 12"}, {"title": "Find the source for the 1998 figure", "priority": "high"}]\n' > tickets.json
    ./file-tickets tickets.json --project book --dry-run

```
backlog task create -- 'Check the quote on page 12'
backlog task view ID --json
backlog task create --priority high -- 'Find the source for the 1998 figure'
backlog task view ID --json
dry run: 2 tickets would be filed in book; nothing run
```

## Usage

### `file-tickets`: tickets into Backlog from JSON

    file-tickets TICKETS.json --project DIR [--dry-run] [--results FILE] [--skip-existing]
                 [--ignore-locks] [--timeout SECONDS]

`DIR` is a folder where `backlog init` has been run. **The tickets file** is a JSON list;
only `title` is required. A complete example:

```json
[
  {
    "title": "Ch. 3: Table 3.1 row 4 cites the 2019 figure, source says 2021",
    "description": "## Current state\n\n**Book now says:** …",
    "priority": "medium",
    "labels": ["ch3", "fact-check"],
    "milestone": "First feedback",
    "status": "To Do",
    "comments": [{"author": "Claude", "text": "Source: …"}]
  },
  {"title": "Only a title"}
]
```

`priority` is `high`, `medium` or `low`. A title must be on one line; a label may not hold a
comma.

For each ticket, in order, the command runs `backlog task create`, then adds each comment,
then reads the ticket back with `backlog task view --json` and compares it with what was
sent. Nothing passes through a shell, so quotes, backticks and dollar signs arrive
untouched. Backlog itself trims a description, turns CRLF into LF and several blank lines
into one; the comparison allows for exactly that and nothing more. One line is printed per
ticket (this run was against Backlog 1.53.0 in a throwaway project):

```
TASK-1  filed  Ch. 3: a "quoted" `tick` $HOME title
TASK-2  filed  -5 degrees: a title starting with a dash
-  FAILED  Bad status (backlog said: Invalid status: Nonsense. Valid statuses are: To Do, In Progress, Done)
2 filed, 1 failed, 0 skipped
```

A ticket that fails does not stop the batch; the exit code is 1 if any failed.

| Flag | Meaning |
|---|---|
| `--project DIR` | The Backlog project's folder. |
| `--results FILE` | Record each ticket's position, title, id and outcome here, after every ticket. If the file exists it is read first: tickets already filed are skipped (`already filed`), so an interrupted batch can be finished by running the same command again without filing anything twice. A ticket that was created but could not be confirmed is never created again; it is reported until you put it right by hand. A results file that belongs to another tickets file is refused. |
| `--skip-existing` | Skip a ticket whose exact title is already in the project, open or done. |
| `--dry-run` | Print each `backlog` command that would run, quoted for reading, and run nothing. |
| `--ignore-locks` | Start even though Backlog has left a lock in `backlog/.locks/`. The command reports locks before and after, and never removes one. |
| `--timeout SECONDS` | How long one `backlog` command may take (default 120). If one runs over, the whole batch stops, since going on could file tickets twice or out of order. |

### `sources-to-text`: a folder of sources to searchable text

    sources-to-text SOURCES_DIR [--out DIR] [--workers N] [--seconds S] [--min-chars 80]
                    [--dpi-scale 2800] [--no-rotate] [--redo FILE...] [--skip NAME ...]
                    [--clear-locks] [--tmp DIR] [--timeout SECONDS] [--ocr-timeout SECONDS]

Every file directly in `SOURCES_DIR` (not in its sub-folders) gets a text counterpart,
`NAME.txt`, in the output folder, smallest file first. A file that already has one is left
alone.

    ./sources-to-text sources

```
talk.mp4: skipped (not a kind this command converts)
notes.md: copied
ledger.pdf: 1 pages, 0 read by OCR, 0 turned
2 converted, 1 skipped, 0 failed
```

- **`.pdf`**: the text of each page under a header, in exactly one of these forms:

  ```
  === PDF page 3 of 12 ===
  === PDF page 3 of 12 (OCR) ===
  === PDF page 3 of 12 (OCR, page turned 90° clockwise) ===
  ```

  A page with fewer than `--min-chars` characters (spaces aside) is rendered and read by
  OCR. If Pillow is installed, a page that reads poorly is also tried turned 90°, 180° and
  270°, and a turn that reads clearly better is kept.
- **`.epub`**: converted with pandoc. **`.md`, `.txt`**: copied unchanged, so that a search
  of the output folder covers every source.
- Anything else is skipped and logged. `SOURCES.md`, `PDF-COVERAGE.md` and `.DS_Store` are
  ignored. If your own index of the sources is kept in the folder under another name, give
  it to `--skip`: a file named there is left alone and is not counted as skipped (without
  that, an index `INDEX.md` would be copied to `INDEX.md.txt` like any other `.md` file).

| Flag | Meaning |
|---|---|
| `--out DIR` | Where the text goes (default `SOURCES_DIR/text`). |
| `--workers N` | Share the work between N processes. |
| `--seconds S` | Stop after about this long. The PDF in hand keeps its finished pages, and the next run goes on from there. |
| `--min-chars N` | The threshold for OCR (default 80). |
| `--dpi-scale PIXELS` | The longer side of the page image made for OCR (default 2800). |
| `--no-rotate` | Try no turns. |
| `--redo FILE...` | Convert these files again from scratch, writing `NAME.txt.new` beside the old text and saying which pages differ. The old text is never replaced: that is yours to decide. |
| `--skip NAME...` | File names to leave alone: no text is made for them and they are not counted. |
| `--clear-locks` | Remove locks left by a run that was killed (see below). |
| `--tmp DIR` | Where to make the scratch folder for page images. |
| `--timeout SECONDS` | How long `pdftotext`, `pdftoppm` or pandoc may take over one call (default 120). |
| `--ocr-timeout SECONDS` | How long Tesseract may take over one page (default 600). |

A file that cannot be converted (a program fails or runs over its time) is reported as
`FAILED` with the reason, and the run goes on to the next; the exit code is then 1.

Where the system will not let the command remove a lock, a page cache or a part-written
file it made (some shells forbid deleting in a connected folder), it says so in one line on
standard error, `could not remove the lock .lock-NAME: Operation not permitted; remove it by
hand`, counts the file as converted if its text is complete, goes on, adds `; N could not be
removed` to the last line, and exits 1.

## The files the commands write

| Command | Writes | Where |
|---|---|---|
| `file-tickets` | The results file (JSON: `index`, `title`, `id`, `outcome` per ticket), only with `--results` | The path given. Tickets themselves are written by Backlog, in the project. |
| `sources-to-text` | `NAME.txt` for each source (`NAME.txt.new` with `--redo`); `.convert-log.txt`, one line per file (`NAME pages=M ocr=K turned=T`, `NAME md`, `SKIP NAME`, `FAILED NAME: reason`); while a PDF is part done, `.NAME.pages.json`, its page cache, removed when the file completes; while a file is being converted, a lock folder `.lock-NAME`, removed when it is done | The output folder. |

Scratch files (the copy before it is verified, page images, committed versions fetched by
`--git`) go in a temporary folder that is removed when the command ends, also when it is
interrupted. No command writes anything beside its input, and none leaves a `__pycache__`.

## Errors and exit codes

| Code | Meaning |
|---|---|
| 0 | Complete success, including nothing to do. |
| 1 | The run happened and found a problem: an edit could not be placed, a check failed, a ticket failed, a note is unclear, a paragraph is not at the expected spacing, a source could not be converted, a save could not be read, the system refused the command a file. |
| 2 | The command refused to start: a bad flag, a missing program, a missing or faulty input, an output that exists. Nothing was done. |
| 130 | Interrupted (Ctrl-C). Nothing half-written is left behind, unless the system forbids removing it, which the command then says. |

What to do about the refusals and failures you are most likely to meet:

| Message | What to do |
|---|---|
| `… was not found` (backlog, pdftotext, pdftoppm, tesseract, pandoc) | Install it with the command in the message. |
| `N-0042 is retired …`, `… is not in the registry`, `the note N-0042 is not in this save` | The note the edit was written for is gone, or the ID is mistyped. Check the map. |
| `no reading text: …; nothing written. To bring the registry up to date without it, run again without --extract` | pandoc failed, or counted the notes differently from the manuscript (a marker with no note, a note in a text box). Nothing was written, the registry included. Run without `--extract` to update the registry alone. |
| `stopped by the system: Operation not permitted: FILE` (or `Permission denied`, `No space left on device`) | The system would not let the command read or write that file. The run stopped there (exit 1); nothing is left half written. Put right the permission or the disk, and run again. |
| `could not remove … ; remove it by hand` | The system refused to let the command delete something it made. Delete the named file or folder yourself (or grant the permission and run again). |
| `"find" text not found …` | The text is not in the place searched. Check `where`, and that the text is copied exactly, curly quotes included. |
| `"find" text occurs N times …; add "occurrence"` | Add `"occurrence": 2` (or whichever). |
| `the "find" text crosses a note marker …` | Shorten the edit so that it lies on one side of the marker, or make two edits. |
| `… touches an existing tracked insertion` | Accept or reject that change in Word, save, and run again. |
| `Backlog has left a lock in the project: backlog/.locks/…` | Make sure no `backlog` command is running, then remove the lock folder by hand, or add `--ignore-locks`. The kit never removes one. |
| `… is not a Backlog project` | Run `backlog init` in that folder first. |
| `N notes are unclear …` | Add the `--assign` flags the listing shows, one per note. |
| `NAME is locked (.lock-NAME)` | Another `sources-to-text` may be working on it. If none is, run again with `--clear-locks`. |

## Testing

    /usr/bin/python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
    .venv/bin/pytest        # the whole suite, with coverage
    .venv/bin/ruff check .  # lint

The suite needs none of pandoc, poppler, Tesseract or Backlog: each is replaced by a
small stand-in program on a `PATH` of its own, which records what it was given and can be
told to fail. Every document in the tests is invented and built by the tests themselves; no
real manuscript, source or ticket is in this repository.

Coverage of `booktools/` is 99% (statements and branches; 94 tests). The four statements
no test in the suite's own process runs are the lines of `sources-to-text` that only its
worker processes run (writing their tally, and the module's entry point), which the
`--workers` tests exercise in child processes where coverage is not measured.

`.venv/bin/pytest -m tier1` runs the tests of pure functions alone, and `-m tier2` the tests
of whole commands.

**Checks to make by hand against real files**, which the suite cannot make. All are
read-only on your book folder; write only into a scratch folder.

1. `sources-to-text --redo` on a few sources *copied into a scratch folder with their
   existing text*: the new text matches the old, or differs only as the programs' versions
   explain.
2. With Pillow installed, `sources-to-text` on a PDF with a page scanned sideways: the
   page's header says it was turned, and the text under it reads properly.

## Known limitations

- **`file-tickets`** knows a ticket's title, description, priority, labels, milestone, status
  and comments, and nothing else: no assignee, acceptance criteria or dependencies. Any
  other key in a tickets file is refused as an unknown key; set those in Backlog afterwards.
- **`sources-to-text`** reads only the files directly in the folder, not sub-folders.
  Turning pages needs Pillow.

**Deliberately not part of the kit:** packaging a submission, review copies, art decks,
any one publisher's rules, a graphical interface, network access, calls to an AI model, and
any editing of a manuscript (that is `word-tools`' work, and even there a manuscript is only read).

## Notes for users

Dated lines about anything a user of the commands, or a reader of what they write, needs to
know. The first version of each command was built on 3 October 2026.

- 3 October 2026: `sources-to-text` copies `.txt` sources as well as `.md`; a program that
  fails now fails the file, with the reason, instead of writing an empty page.
- 3 October 2026: page turning in `sources-to-text` was checked with the real Pillow
  (12.3.0) and Tesseract (5.5.3): pages scanned sideways and upside down are found and
  read. On a map whose labels run in every direction the choice of turn is a toss-up.
- 3 October 2026: `file-tickets` checks the priority, labels, milestone and status of each
  ticket it reads back, as well as its title, description and comments.
- 5 October 2026: where the system refuses to let a command remove a lock, a page cache or
  a part-written file it made, the command now says `could not remove …; remove it by hand`
  on standard error instead of stopping with a Python traceback. `sources-to-text` then goes
  on, ends its last line with `; N could not be removed`, and exits 1.
- 5 October 2026: when the system refuses a command a file it must read or write (no
  permission, a full disk), every command now stops with one line, `stopped by the system:
  REASON: FILE`, and exit code 1, where it used to stop with a Python traceback.
- 5 October 2026: nothing changed in `sources-to-text --skip`, but note what it is for: name
  your own index file of the sources there and it is neither copied nor counted.
- 5 October 2026: advice added on the size of a book folder kept in git (keep figures out
  of the manuscript until submission; `git count-objects -vH`).
- 1 November 2026: **the four Word commands (`propose-edits`, `note-map`, `compare-saves`, `check-spacing`)
  moved, unchanged, to [word-tools](https://github.com/douglassquirrel/word-tools)**; this repository keeps
  `file-tickets` and `sources-to-text`. Run the Word commands from the `word-tools` folder now. The
  section on keeping a book folder in git went with them (it is about diffs of the manuscript).

## Contributing

Development is test-first: every piece of behaviour starts as a failing test. The test
runner and linter (`pytest`, `pytest-cov`, `ruff`) are in `requirements-dev.txt` and are
needed only for development, never to run the commands.

## Licence

MIT. See [LICENSE](LICENSE).

