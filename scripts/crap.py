"""CRAP gate: CRAP = CC^2 * (1 - coverage)^3 + CC per function in src/app.

CC comes from radon; coverage is the line coverage of the unit tests (coverage.py).
Exits 1 if any function exceeds the threshold. Run from the repository root.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from radon.complexity import cc_visit

MAX_CRAP = 10.0
SRC = Path("src/app")


def flatten(blocks: list[Any]) -> Iterator[Any]:
    """Yield functions, methods and nested functions (not classes) from radon blocks."""
    for b in blocks:
        if hasattr(b, "methods"):
            yield from flatten(b.methods)
        else:
            yield b
            yield from flatten(b.closures)


def run_coverage(tmp: str) -> dict[str, Any]:
    """Run the unit tests under coverage and return coverage's JSON report."""
    data, out = f"{tmp}/.coverage", f"{tmp}/cov.json"
    run = [
        "-m",
        "coverage",
        "run",
        f"--data-file={data}",
        f"--include={SRC}/*",
        "-m",
        "pytest",
        "-q",
    ]
    # Fixed argument list (no shell, no untrusted input).
    result = subprocess.run([sys.executable, *run], check=False)  # noqa: S603
    if result.returncode != 0:
        sys.exit("unit tests failed; CRAP not computed")
    # Fixed argument list (no shell, no untrusted input).
    subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "coverage",
            "json",
            f"--data-file={data}",
            "-o",
            out,
            "-q",
        ],
        check=True,
    )
    files: dict[str, Any] = json.loads(Path(out).read_text())["files"]
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--max",
        type=float,
        default=MAX_CRAP,
        help="CRAP threshold (default %(default)s)",
    )
    limit = parser.parse_args().max
    with tempfile.TemporaryDirectory() as tmp:
        files = run_coverage(tmp)
    rows: list[tuple[float, str, int, float]] = []
    for path in sorted(SRC.rglob("*.py")):
        cov = files.get(path.as_posix(), {})
        executed, missing = (
            set(cov.get("executed_lines", [])),
            set(cov.get("missing_lines", [])),
        )
        found = {
            (f.lineno, f.fullname): f for f in flatten(cc_visit(path.read_text()))
        }  # radon repeats some
        for f in found.values():
            lines = set(range(f.lineno, f.endline + 1))
            hit, total = len(executed & lines), len((executed | missing) & lines)
            coverage = hit / total if total else 1.0
            crap = f.complexity**2 * (1 - coverage) ** 3 + f.complexity
            name = f"{path.relative_to(SRC).as_posix()}:{f.fullname}"
            rows.append((crap, name, f.complexity, coverage))
    rows.sort(reverse=True)
    print(f"{'function':<60} {'CC':>3} {'cov%':>6} {'CRAP':>7}")
    for crap, name, cc, coverage in rows:
        print(f"{name:<60} {cc:>3} {coverage * 100:>6.1f} {crap:>7.2f}")
    bad = [r for r in rows if r[0] > limit]
    for crap, name, *_ in bad:
        print(f"FAIL: {name} CRAP {crap:.2f} > {limit:g}")
    max_crap = max((r[0] for r in rows), default=0.0)
    print(
        f"{len(rows)} functions, max CRAP {max_crap:.2f}, threshold {limit:g}: {'FAIL' if bad else 'OK'}"
    )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
