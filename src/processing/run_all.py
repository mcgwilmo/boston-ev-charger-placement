"""Regenerate everything in data/processed/ from data/raw/.

Runs each numbered step script (01_*.py, 02_*.py, ...) in this folder in order and
stops at the first failure. Usage, from the repository root:

    .venv\\Scripts\\python src\\processing\\run_all.py
"""
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    steps = sorted(p for p in HERE.glob("[0-9][0-9]_*.py"))
    if not steps:
        print("No step scripts found yet.")
        return
    sys.path.insert(0, str(HERE))  # so step scripts can `import config`
    for step in steps:
        print(f"\n=== {step.name} ===")
        runpy.run_path(str(step), run_name="__main__")
    print("\nAll steps finished.")


if __name__ == "__main__":
    main()
