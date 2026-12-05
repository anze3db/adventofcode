import argparse
import getpass
import importlib.util
import os
import sys
from pathlib import Path
from textwrap import dedent

import requests
from dotenv import dotenv_values, load_dotenv, set_key
from rich.console import Console
from rich.markup import escape

from adventofcode import AOC_URL, SOLVED_STATUSES, AoC, AoCError, current_session, whoami
from adventofcode.auth import clean_session, save_session
from adventofcode.benchmark import RESULTS_FILE, run_benchmark
from adventofcode.utils import (
    default_year,
    is_last_day,
    now,
    num_days,
    parse_day,
    unlock_time,
)

load_dotenv(Path(".env").absolute().as_posix())

AOC_YEAR = int(os.getenv("AOC_YEAR", str(default_year())))

# Puzzle inputs are cached in `.cache` (or `.cache.db`, `.cache.dat`, ... depending on the Python's dbm backend).
# Advent of Code asks that inputs aren't shared, so keep them and the session cookie out of git.
GITIGNORE_ENTRIES = (".cache*", ".env")

console = Console(log_path=False)
TEMPLATE = dedent('''\
    """🎄 Solution for Day {day} of Advent of Code {year} 🎄

    Usage:

    uv run adventofcode run {day:02d}.py
    """

    inp = """your input"""
    part1_asserts = [
        (inp, None),
    ]
    part2_asserts = [
        (inp, None),
    ]


    def part1(inp: str) -> str | int | None:
        return None


    def part2(inp: str) -> str | int | None:
        return None
    ''')


def init_templates(year: int, output_dir: Path, days: int) -> None:
    """Generate template files for the specified year."""
    output_dir.mkdir(parents=True, exist_ok=True)

    console.log(f"Generating templates for Advent of Code {year}")

    for day in range(1, days + 1):
        filename = f"{day:02d}.py"
        filepath = output_dir / filename

        if filepath.exists():
            console.log(f"Skipping {filename} (already exists)")
            continue

        filepath.write_text(TEMPLATE.format(day=day, year=year), encoding="utf-8")
        console.log(f"Created {filename}")

    update_gitignore(output_dir / ".gitignore")

    env_path = output_dir / ".env"
    if not env_path.exists():
        env_path.write_text(
            "# Your Advent of Code session cookie comes from `adventofcode login`, which saves it for every folder.\n"
            "# To use a different cookie in this folder only, set it here:\n"
            '# AOC_SESSION=""\n'
            f"AOC_YEAR={year}\n",
            encoding="utf-8",
        )
        console.log("Created .env file")

    if current_session():
        return
    if sys.stdin.isatty():
        answer = console.input("\nNo Advent of Code session cookie is set up yet. Log in now? [Y/n] ")
        if not answer.strip().lower().startswith("n"):
            login()
            return
    console.log("Run [bold]adventofcode login[/bold] to set up your session cookie before solving")


LOGIN_INSTRUCTIONS = f"""\
To fetch your puzzle inputs and submit answers, adventofcode needs your adventofcode.com [bold]session[/bold] cookie:

  1. Log in at {AOC_URL} in your browser.
  2. Open the developer tools (F12, or ⌥⌘I on a Mac) and go to Application (Chrome, Edge)
     or Storage (Firefox, Safari) → Cookies → {AOC_URL}.
  3. Copy the value of the cookie named [bold]session[/bold] and paste it below.
"""


def login(token: str | None = None) -> int:
    """Check a session cookie with adventofcode.com and save it for every folder. Returns the exit code."""
    if token is None:
        if not sys.stdin.isatty():
            token = sys.stdin.read()  # echo "$COOKIE" | adventofcode login
        else:
            console.print(LOGIN_INSTRUCTIONS)
            token = getpass.getpass("Session cookie (hidden as you paste): ")
    session = clean_session(token)
    if not session:
        console.print("[red]No cookie was entered[/red]")
        return 1

    try:
        user = whoami(session)
    except (AoCError, requests.RequestException) as e:
        console.print(f"[red]Could not check the cookie with adventofcode.com: {escape(str(e))}[/red]")
        return 1
    if user is None:
        console.print(
            "[red]adventofcode.com didn't accept that cookie.[/red] Copy the value of the cookie named "
            "[bold]session[/bold] again (only the value) and rerun [bold]adventofcode login[/bold]."
        )
        return 1

    path = save_session(session)
    console.print(f"[green]Logged in as [bold]{user}[/bold].[/green] Every Advent of Code folder will use it.")
    console.print(f"Saved to {path}")
    _sync_session_overrides(session)
    return 0


def _sync_session_overrides(session: str) -> None:
    """AOC_SESSION wins over the saved cookie: update it in .env, and point out one set in the shell."""
    env_path = Path(".env")
    from_file = dotenv_values(env_path).get("AOC_SESSION") if env_path.exists() else None
    if from_file and from_file != session:
        set_key(env_path, "AOC_SESSION", session)
        console.print("Updated AOC_SESSION in .env too")
    from_environment = os.environ.get("AOC_SESSION")
    if from_environment and from_environment not in {from_file, session}:
        console.print(
            "[yellow]AOC_SESSION is set in your shell and takes precedence over the saved cookie. "
            "Unset it to use the new one.[/yellow]"
        )


def update_gitignore(gitignore_path: Path) -> None:
    """Make sure cached puzzle inputs and the .env file with the session cookie are ignored by git."""
    content = gitignore_path.read_text(encoding="utf-8") if gitignore_path.exists() else ""
    existing = {line.strip() for line in content.splitlines()}
    missing = [entry for entry in GITIGNORE_ENTRIES if entry not in existing]
    if not missing:
        return
    if content and not content.endswith("\n"):
        content += "\n"
    content += "".join(f"{entry}\n" for entry in missing)
    gitignore_path.write_text(content, encoding="utf-8")
    console.log(f"Added {', '.join(missing)} to {gitignore_path.name}")


def run(filepath: Path, benchmark: bool = False) -> int:  # noqa: FBT001, FBT002
    """Assert, solve and submit both parts of a day. Returns the process exit code."""
    if not filepath.exists():
        console.log(f"[red]File {filepath} does not exist[/red]")
        return 1

    # Files are named like 01.py, 02-alternative.py, numpy03.py, etc.
    day = parse_day(filepath.stem)
    if day is None:
        console.log(f"[red]Could not determine the day from {filepath.name}. Name it like 01.py or 01-alt.py[/red]")
        return 1

    if (unlocks := unlock_time(AOC_YEAR, day)) > now():
        wait = str(unlocks - now()).split(".")[0]
        console.log(f"[yellow]Day {day} of {AOC_YEAR} unlocks in {wait}[/yellow]")
        return 1

    console.log(f"[bold]Running {filepath}[/bold]\n")
    spec = importlib.util.spec_from_file_location(filepath.stem, filepath)
    if not spec or not spec.loader:
        console.log(f"[red]Could not load module from {filepath}[/red]")
        return 1
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    aoc = AoC(
        part_1=module.part1,
        part_2=module.part2,
        day=day,
        year=AOC_YEAR,
    )
    if hasattr(module, "part1_asserts"):
        for test_input, expected in module.part1_asserts:
            aoc.assert_p1(test_input, expected)
    else:
        console.log("[yellow]No part 1 assertions found[/yellow]\n")

    status = aoc.submit_p1_benchmark() if benchmark else aoc.submit_p1()
    if is_last_day(AOC_YEAR, day):
        console.log(f"[green]Day {day} is the last day, there is no part 2 ⭐[/green]\n")
        return 0
    if status == "too_recent":
        console.log("[yellow]Wait a bit before submitting again, then rerun to continue with part 2[/yellow]")
        return 1
    if status not in SOLVED_STATUSES and status != "unknown":
        # Submitting part 2 before part 1 is solved would only get (and cache) a "wrong level" response.
        console.log("[yellow]Solve part 1 before moving on to part 2[/yellow]")
        return 0
    if hasattr(module, "part2_asserts"):
        for test_input, expected in module.part2_asserts:
            aoc.assert_p2(test_input, expected)
    else:
        console.log("[yellow]No part 2 assertions found[/yellow]\n")

    status = aoc.submit_p2_benchmark() if benchmark else aoc.submit_p2()
    return 1 if status == "too_recent" else 0


def main() -> None:
    """Main entry point for the CLI."""
    parser = argparse.ArgumentParser(
        prog="adventofcode",
        description="Helper utilities for solving Advent of Code puzzles",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Init command
    init_parser = subparsers.add_parser(
        "init",
        help="Initialize template files for Advent of Code",
        description=(
            "Initialize all template files for a given year. "
            "Creates one Python file per day with boilerplate code for solving puzzles."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=dedent("""\
            Examples:
                adventofcode init                    # Initialize templates for the current year in current directory
                adventofcode init --year 2023        # Initialize templates for 2023 in the current directory
                adventofcode init --year 2024 ./2024 # Initialize templates for 2024 in the ./2024 directory
            """),
    )
    init_parser.add_argument(
        "directory",
        type=Path,
        nargs="?",
        default=Path("."),
        help="Directory for generated files (default: current directory)",
    )
    init_parser.add_argument(
        "-y",
        "--year",
        type=int,
        default=AOC_YEAR,
        help="Year to generate templates for (default: AOC_YEAR env variable or current year)",
    )

    # Benchmark command
    benchmark_parser = subparsers.add_parser(
        "benchmark",
        help="Run all days and generate benchmark results",
        description=("Run all day solutions, measure execution times, and update the README with a benchmark table."),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=dedent("""\
            Examples:
                adventofcode benchmark                  # Run benchmarks in current directory
                adventofcode benchmark ./2024           # Run benchmarks in the ./2024 directory
                adventofcode benchmark 02.py            # Run benchmarks for day 2 only
                adventofcode benchmark ./2024/02.py     # Run benchmarks in the ./2024 directory for day 2 only

            The benchmark will:
            1. Find the selected day files (01.py, 02.py, 03-numpy.py, etc.)
            2. Run each day script (adventofcode run 01.py --benchmark, or python 01.py)
            3. Parse the execution times from the output
            4. Display a live-updating table in the console
            5. Store the results in {results_file} and rebuild the README.md benchmark table from them

            Note: Each day script must complete successfully (exit code 0)
            to be marked as passing. The timing is parsed from the AoC
            class output (e.g., "0.12ms to return part1 result: 42").
            """).format(results_file=RESULTS_FILE),
    )
    benchmark_parser.add_argument(
        "path",
        type=Path,
        nargs="?",
        default=Path("."),
        help="Path where benchmarked file(s) are located (default: current directory)",
    )

    # Run Command
    run_parser = subparsers.add_parser(
        "run",
        help="Run a specific day's solution",
        description="Run the solution for a specific day and display the output.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=dedent("""\
            Examples:
                adventofcode run 01.py # Run day 1 solution in current directory
            """),
    )
    run_parser.add_argument(
        "-b",
        "--benchmark",
        action="store_true",
        help="Benchmark each part with Time.autorange()",
        default=False,
    )
    run_parser.add_argument(
        "filepath",
        type=Path,
        help="Path to the day file to run (e.g., 01.py)",
    )

    # Login command
    subparsers.add_parser(
        "login",
        help="Set up your adventofcode.com session cookie",
        description=(
            "Check your adventofcode.com session cookie and save it, so every Advent of Code folder on this "
            "computer can fetch inputs and submit answers."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=dedent("""\
            Examples:
                adventofcode login                       # Paste the cookie when asked
                echo "$COOKIE" | adventofcode login      # Read the cookie from stdin
            """),
    )

    args = parser.parse_args()

    match args.command:
        case "init":
            init_templates(args.year, args.directory, num_days(args.year))
        case "benchmark":
            sys.exit(run_benchmark(args.path, AOC_YEAR))
        case "login":
            sys.exit(login())
        case "run":
            try:
                sys.exit(run(args.filepath, benchmark=args.benchmark))
            except AoCError as e:
                console.log(f"[red]{escape(str(e))}[/red]")
                sys.exit(1)
        case _:
            parser.print_help()


if __name__ == "__main__":
    main()
