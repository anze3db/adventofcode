import dbm
import functools
import os
import shelve
import sys
import time
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from timeit import Timer
from typing import Any, Literal

import percache
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from rich.console import Console
from rich.markup import escape

from adventofcode.__about__ import __version__
from adventofcode.auth import read_saved_session
from adventofcode.puzzle import to_markdown, to_rich, to_text
from adventofcode.utils import PART_1_RETURN_STR, PART_2_RETURN_STR, default_year, format_time, parse_day

load_dotenv(Path(".env").absolute().as_posix())
console = Console(log_path=False)

AOC_URL = "https://adventofcode.com"
# Advent of Code asks automated tools to identify themselves in the User-Agent header.
HEADERS = {"User-Agent": f"adventofcode/{__version__} (+https://github.com/anze3db/adventofcode)"}

AOC_SESSION = os.getenv("AOC_SESSION")
AOC_YEAR = int(os.getenv("AOC_YEAR", str(default_year())))

AOC_NOT_SET_MSG = (
    "No Advent of Code session cookie is set up. Run `adventofcode login` to set it up for every folder, "
    "or set AOC_SESSION in this folder's .env file."
)
SESSION_EXPIRED_MSG = (
    "adventofcode.com didn't accept your session cookie. It has probably expired (they last about a month) "
    "or wasn't copied completely: run `adventofcode login` to set up a new one."
)

PuzzleFormat = Literal["text", "markdown", "html"]
SubmitStatus = Literal["correct", "incorrect", "already_solved", "too_recent", "skipped", "unknown"]
# Answers that count as "this part is done": the next part can be submitted.
SOLVED_STATUSES = frozenset({"correct", "already_solved"})


class AoCError(Exception):
    """Something went wrong talking to adventofcode.com."""


class SessionExpiredError(AoCError):
    """adventofcode.com doesn't recognise the session cookie."""

    def __init__(self, msg: str = SESSION_EXPIRED_MSG):
        super().__init__(msg)


class PuzzleNotAvailableError(AoCError):
    """The requested puzzle part isn't unlocked yet."""


class AnswerTooRecentError(AoCError):
    """adventofcode.com asked us to wait before submitting another answer.

    Raised from the cached `submit` so the response is never cached and the answer can be retried.
    """


_cache: percache.Cache | None = None


def _open_cache() -> percache.Cache:
    """Open the cache of puzzle inputs and submitted answers the first time it's needed, not on import."""
    global _cache  # noqa: PLW0603
    if _cache is None:
        path = os.getenv("AOC_CACHE", ".cache")
        try:
            # Open the shelf here so a failure doesn't leave a half-built percache.Cache behind
            # (its __del__ prints a traceback).
            shelf = shelve.open(path, protocol=-1)  # noqa: S301
        except dbm.error as e:
            msg = (
                f"Could not open the cache at {path!r} ({e}). It was probably created by another Python version: "
                "run with that version again, or delete the cache (answers you already submitted will be "
                "submitted again)."
            )
            raise AoCError(msg) from e
        _cache = percache.Cache(shelf, livesync=True)
    return _cache


def cache(func):
    """Cache the result of `func` in the `.cache` file (`AOC_CACHE`) so it survives between runs."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return _open_cache()(func)(*args, **kwargs)

    return wrapper


class PerfResult:
    """Container to capture result from within a print_perf context."""

    def __init__(self):
        self.value = None


@contextmanager
def print_perf(typ=""):
    t0 = time.perf_counter()
    result = PerfResult()
    yield result
    # A coarse clock can measure 0 for a very fast part, and a 0 time reads as "no answer" in the benchmark
    diff = max(time.perf_counter() - t0, 1e-9)
    if result.value is not None:
        console.log(f"{format_time(diff)} to {typ}: {escape(str(result.value))}")
    else:
        console.log(f"{format_time(diff)} to {typ}")


class AoC:
    def __init__(
        self,
        part_1: Callable[[str], str | int | None] | None = None,
        part_2: Callable[[str], str | int | None] | None = None,
        *,
        day: int | None = None,
        year: int | None = None,
    ):
        if day is None:
            day = parse_day(Path(sys.argv[0]).stem)
            if day is None:
                msg = f"Could not determine the day from {sys.argv[0]!r}. Pass day= explicitly."
                raise ValueError(msg)
        if year is None:
            year = AOC_YEAR

        console.log(f"Solving {day=} {year=}")
        self.day = day
        self.year = year
        self.part_1 = part_1
        self.part_2 = part_2

    def print_p1(self):
        self._print_puzzle(part=1)

    def print_p2(self):
        self._print_puzzle(part=2)

    def _print_puzzle(self, part: int):
        """Print the puzzle with its highlights and code styled, as on adventofcode.com."""
        try:
            console.print(to_rich(get_puzzle_html(self.day, self.year, part=part)))
        except PuzzleNotAvailableError as e:
            console.log(f"[yellow]{escape(str(e))}[/yellow]")

    def get_puzzle(self, part: int, format: PuzzleFormat = "text") -> str:  # noqa: A002
        """The puzzle description for a part, as plain text, Markdown or HTML."""
        return get_puzzle(self.day, self.year, part=part, format=format)

    def get_input(self):
        return get_input(year=self.year, day=self.day)

    def assert_p1(self, inp: str, expected: Any):
        self._assert(self._solver(1), inp, expected, part=1)

    def assert_p2(self, inp: str, expected: Any):
        self._assert(self._solver(2), inp, expected, part=2)

    def _assert(self, solver: Callable[[str], Any], inp: str, expected: Any, part: int):
        with print_perf(f"assert part{part}"):
            res = solver(inp)

        if res is None:
            console.log(f"[red]part_{part} returned [white]None[/white] for input:[/red]\n{escape(inp[:100])}")
            sys.exit(part * 10)
        if res != expected:
            console.log(
                f"[red]part_{part} returned [white]{escape(str(res))}[/white]"
                f" instead of expected [white]{escape(str(expected))}[/white]"
                f" for input:[/red]\n{escape(inp[:100])}"
            )
            sys.exit(part * 10 + 1)

    def _solver(self, part: int) -> Callable[[str], Any]:
        solver = self.part_1 if part == 1 else self.part_2
        if solver is None:
            msg = f"AoC was created without a part_{part} function"
            raise TypeError(msg)
        return solver

    def submit_p1(self, answer: Any | None = None) -> SubmitStatus:
        """Submit part 1. Without an `answer`, solve the puzzle input with `part_1` and submit the result."""
        return self._submit(1, answer)

    def submit_p2(self, answer: Any | None = None) -> SubmitStatus:
        """Submit part 2. Without an `answer`, solve the puzzle input with `part_2` and submit the result."""
        return self._submit(2, answer)

    def _submit(self, level: int, answer: Any | None) -> SubmitStatus:
        if answer is None:
            solver = self._solver(level)
            inp = self.get_input()
            with print_perf(PART_1_RETURN_STR if level == 1 else PART_2_RETURN_STR) as perf:
                answer = solver(inp)
                perf.value = answer
        return submit_answer(year=self.year, day=self.day, level=level, answer=answer)

    def submit_p1_benchmark(self) -> SubmitStatus:
        return self._submit_benchmark(1)

    def submit_p2_benchmark(self) -> SubmitStatus:
        return self._submit_benchmark(2)

    def _submit_benchmark(self, level: int) -> SubmitStatus:
        solver = self._solver(level)
        inp = self.get_input()
        answer = solver(inp)
        num_loops, total_time = Timer(lambda: solver(inp)).autorange()
        label = PART_1_RETURN_STR if level == 1 else PART_2_RETURN_STR
        console.log(f"{format_time(total_time / num_loops)} to {label}")
        return submit_answer(year=self.year, day=self.day, level=level, answer=answer)


def _get(url: str, *, session: str | None) -> requests.Response:
    return requests.get(
        url,
        cookies={"session": session} if session else None,
        headers=HEADERS,
        timeout=10,
    )


def current_session() -> str | None:
    """The session cookie: AOC_SESSION (from the environment or .env) first, then the one `adventofcode login` saved."""
    return AOC_SESSION or read_saved_session()


def _require_session() -> str:
    if not (session := current_session()):
        raise AoCError(AOC_NOT_SET_MSG)
    return session


def _rejected(result: requests.Response) -> bool:
    """Whether adventofcode.com rejected the session cookie we sent.

    An expired cookie gets the logged-out page ("Please log in", a [Log In] link); a cookie the site doesn't
    recognise at all gets a 500 Internal Server Error.
    """
    return result.status_code == 500 or "please log in" in result.text.lower() or "/auth/login" in result.text


def whoami(session: str) -> str | None:
    """The adventofcode.com user name for a session cookie, or None when the site doesn't accept the cookie."""
    result = _get(f"{AOC_URL}/2015", session=session)  # The first event's page is always there.
    if _rejected(result):
        return None
    if result.status_code != 200:
        msg = f"Could not reach adventofcode.com ({result.status_code})"
        raise AoCError(msg)
    user = BeautifulSoup(result.text, features="html.parser").select_one("div.user")
    if user is None:
        return None
    for extra in user.find_all(["span", "a"]):  # The star count and the AoC++ badge
        extra.decompose()
    return user.get_text(strip=True) or "an anonymous user"


def get_puzzle(day: int, year: int, part: int, format: PuzzleFormat = "text") -> str:  # noqa: A002
    """The puzzle description for a part.

    `format` is "text" (plain text), "markdown" (highlights in bold, code as code; examples with highlights stay
    HTML, since Markdown can't highlight inside a code block) or "html" (the page's <article> as it is).
    """
    html = get_puzzle_html(day, year, part=part)
    match format:
        case "html":
            return html
        case "markdown":
            return to_markdown(html)
        case "text":
            return to_text(html)
    msg = f"format must be 'text', 'markdown' or 'html', not {format!r}"
    raise ValueError(msg)


@cache
def get_puzzle_html(day: int, year: int, part: int) -> str:
    """The <article> with the description of a puzzle part, fetched once and cached."""
    console.log("Fetching puzzle text from server")
    session = current_session()
    result = _get(f"{AOC_URL}/{year}/day/{day}", session=session)
    if session and _rejected(result):
        raise SessionExpiredError
    if result.status_code != 200:
        msg = f"Could not fetch the puzzle for {year} day {day} ({result.status_code}): {result.text.strip()}"
        raise PuzzleNotAvailableError(msg)

    soup = BeautifulSoup(result.text, features="html.parser")
    articles = soup.body.main.find_all("article")
    if len(articles) < part:
        # Raised rather than returned so a "not available yet" answer is never cached.
        msg = f"Part {part} is not available yet"
        raise PuzzleNotAvailableError(msg)

    return str(articles[part - 1])


@cache
def get_input(year: int, day: int) -> str:
    session = _require_session()
    console.log("Fetching from server")
    result = _get(f"{AOC_URL}/{year}/day/{day}/input", session=session)
    if result.status_code != 200 and _rejected(result):
        raise SessionExpiredError
    if result.status_code != 200:
        msg = f"Could not fetch {AOC_URL}/{year}/day/{day}/input ({result.status_code}): {result.text.strip()}"
        raise AoCError(msg)

    return result.text


def parse_submit_response(text: str) -> SubmitStatus:
    """Classify the message adventofcode.com shows after an answer is submitted."""
    if "That's the right answer" in text:
        return "correct"
    if "That's not the right answer" in text:
        return "incorrect"
    if "You gave an answer too recently" in text:
        return "too_recent"
    if "You don't seem to be solving the right level" in text:
        return "already_solved"
    return "unknown"


# The cache key is derived from the function name and arguments (keyword names included), so keep both stable:
# renaming it would resubmit every answer (including known wrong ones) that was ever cached.
@cache
def submit(year: int, day: int, level: int, answer: Any) -> SubmitStatus:
    """Submit an answer once. The response is cached so the same answer is never submitted twice.

    Raises AnswerTooRecentError (which isn't cached) when adventofcode.com asks us to wait.
    """
    session = _require_session()
    console.log(f"Posting [bold]{escape(str(answer))}[/bold] for {day=} {level=}")
    result = requests.post(
        f"{AOC_URL}/{year}/day/{day}/answer",
        {"level": level, "answer": answer},
        cookies={"session": session},
        headers=HEADERS,
        timeout=10,
    )
    if _rejected(result):
        raise SessionExpiredError
    if result.status_code != 200:
        msg = f"Submitting the answer failed ({result.status_code}): {result.text.strip()}"
        raise AoCError(msg)
    soup = BeautifulSoup(result.text, features="html.parser")
    text = soup.body.main.article.get_text() if soup.body and soup.body.main and soup.body.main.article else ""
    status = parse_submit_response(text)
    color = {"correct": "green", "incorrect": "red", "too_recent": "yellow"}.get(status, "white")
    console.log(f"[{color}]{escape(text.strip())}[/{color}]")
    if status == "too_recent":
        raise AnswerTooRecentError(text.strip())
    return status


def submit_answer(year: int, day: int, level: int, answer: Any) -> SubmitStatus:
    """Submit an answer unless it's empty or was already submitted. Never raises for rate limiting."""
    if answer is None or str(answer).strip() == "":
        console.log(f"Skipping submission of empty answer {escape(repr(answer))} for {day=} {level=}")
        return "skipped"
    try:
        # Keyword arguments are part of the cache key: keep calling it exactly like this.
        # Answers cached before statuses were tracked come back as None: they were submitted, the outcome is unknown.
        return submit(year=year, day=day, level=level, answer=answer) or "unknown"
    except AnswerTooRecentError:
        return "too_recent"
