"""Litmus and mutant runner. Mutates a scratch copy of a repo, never the repo itself.

usage:
    python3 litmus.py --repo ROOT --config targets.json [--copy-dir DIR] [--out results.json]
        [--python PY] [--test-cmd "..."] [--env KEY=VAL ...]

Config JSON:
    {
      "return_none": [{"label": "...", "file": "src/x.py", "qualname": "Class.method"}],
      "text": [{"label": "...", "file": "src/x.py", "old": "a > b", "new": "a >= b"}]
    }

`return_none` replaces a function body with `return None`; `text` replaces `old` (it must occur
exactly once) with `new`. One mutant at a time, restored in `finally`. Exit code 1 if any survives.
"""

import argparse
import ast
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

IGNORE = shutil.ignore_patterns(
    ".git", ".venv", ".mypy_cache", ".ruff_cache", ".pytest_cache", "__pycache__",
    ".hypothesis", ".idea", ".context_cache",
)  # fmt: skip
TIMEOUT = 300


def find_function(tree: ast.Module, qualname: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    """Locate `Class.method` or `function` in a module."""
    nodes: list[ast.stmt] = tree.body
    found: ast.stmt | None = None
    for part in qualname.split("."):
        for node in nodes:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) and node.name == part:
                found, nodes = node, node.body
                break
        else:
            raise KeyError(qualname)
    if not isinstance(found, ast.FunctionDef | ast.AsyncFunctionDef):
        raise KeyError(f"{qualname} is not a function")
    return found


def return_none(source: str, qualname: str) -> str:
    """Replace the whole body of the function with `return None` (docstring included)."""
    fn = find_function(ast.parse(source), qualname)
    first = fn.body[0]
    lines = source.splitlines(keepends=True)
    lines[first.lineno - 1 : fn.end_lineno] = [" " * first.col_offset + "return None\n"]
    return "".join(lines)


def run_tests(cmd: list[str], cwd: Path, env: dict[str, str]) -> tuple[bool, str]:
    """Return (suite_failed, short_info). A timeout counts as failed (killed)."""
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired:
        return True, "TIMEOUT"
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    first = next((ln for ln in lines if ln.startswith(("FAILED", "ERROR", "/", "src/", "tests/"))), "")
    last = lines[-1] if lines else proc.stderr.strip()[-200:]
    return proc.returncode != 0, f"{first} | {last}"[:400]


def apply(kind: str, original: str, target: dict[str, str]) -> str:
    if kind == "return_none":
        return return_none(original, target["qualname"])
    if original.count(target["old"]) != 1:
        raise ValueError(f"{target['label']}: `old` must occur exactly once")
    return original.replace(target["old"], target["new"])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--copy-dir", type=Path)
    ap.add_argument("--out", type=Path, default=Path("litmus-results.json"))
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--test-cmd", help="default: <python> -m pytest -x -q -p no:cacheprovider --tb=line")
    ap.add_argument("--env", action="append", default=[], metavar="KEY=VAL")
    args = ap.parse_args()

    config: dict[str, list[dict[str, str]]] = json.loads(args.config.read_text())
    copy_dir: Path = args.copy_dir or Path(tempfile.mkdtemp(prefix="litmus-")) / "copy"
    if copy_dir.resolve() == args.repo.resolve() or args.repo.resolve() in copy_dir.resolve().parents:
        sys.exit("refusing: scratch copy must be outside the repo")
    if copy_dir.exists():
        shutil.rmtree(copy_dir)
    shutil.copytree(args.repo, copy_dir, ignore=IGNORE)

    cmd = shlex.split(args.test_cmd) if args.test_cmd else [
        args.python, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--tb=line",
    ]  # fmt: skip
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **dict(e.split("=", 1) for e in args.env)}

    failed, info = run_tests(cmd, copy_dir, env)
    if failed:
        sys.exit(f"baseline is red, fix it first: {info}")

    results: list[dict[str, Any]] = []
    for kind in ("return_none", "text"):
        for target in config.get(kind, []):
            path = copy_dir / target["file"]
            original = path.read_text()
            try:
                path.write_text(apply(kind, original, target))
                killed, info = run_tests(cmd, copy_dir, env)
            finally:
                path.write_text(original)
            name = f"return None: {target['label']}" if kind == "return_none" else target["label"]
            results.append({"mutant": name, "killed": killed, "info": info})
            print(f"{'KILLED' if killed else 'SURVIVED'}  {name} :: {info}", flush=True)

    args.out.write_text(json.dumps(results, indent=1))
    survivors = [r for r in results if not r["killed"]]
    print("\n| Mutant | Result | First failure |\n|---|---|---|")
    for r in results:
        print(f"| {r['mutant']} | {'killed' if r['killed'] else '**SURVIVED**'} | {r['info']} |")
    print(f"\n{len(results) - len(survivors)}/{len(results)} killed; scratch copy: {copy_dir}")
    return 1 if survivors else 0


if __name__ == "__main__":
    sys.exit(main())
