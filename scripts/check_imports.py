"""Architecture boundary gate: run import-linter contracts from pyproject.toml.

Checks that `app.services` depends only on ports (not adapters/db/api/frameworks)
and that `app.ports` has no inward dependency on the rest of the app. Run from the
repository root.
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

from importlinter.cli import lint_imports  # noqa: E402


def main() -> int:
    return lint_imports()


if __name__ == "__main__":
    sys.exit(main())
