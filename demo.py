"""Run the bundled example or check a local UTF-8 JSON file."""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=ROOT / "example.json")
    args = parser.parse_args()
    try:
        with args.file.open("rb") as source:
            return subprocess.run(
                [sys.executable, "-I", "-B", str(ROOT / "calculate.py")],
                stdin=source,
            ).returncode
    except OSError as error:
        print(f"Cannot open or run the example: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
