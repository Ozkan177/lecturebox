"""Builds the Lambda package folder build/pdf_processor (handler + pure-Python dependencies).

Usage (from anywhere): python functions/pdf_processor/package.py
infra/aws zips this folder with the archive_file data source.
"""

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "build" / "pdf_processor"


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--no-compile", "--disable-pip-version-check",
         "-r", str(HERE / "requirements.txt"), "--target", str(OUT)],
        check=True,
    )
    shutil.copy2(HERE / "handler.py", OUT / "handler.py")
    for cache in OUT.rglob("__pycache__"):
        shutil.rmtree(cache)
    print(f"Lambda package ready: {OUT}")


if __name__ == "__main__":
    main()
