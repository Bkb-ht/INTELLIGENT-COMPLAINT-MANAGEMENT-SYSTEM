import os
import subprocess
import sys
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


def main() -> None:
    if os.environ.get("VERCEL_ENV") != "production":
        print("Skipping database setup outside the Vercel Production environment.")
        return

    subprocess.run(
        [sys.executable, "manage.py", "migrate", "--noinput"],
        check=True,
        cwd=BASE_DIR,
    )
    subprocess.run(
        [sys.executable, "manage.py", "bootstrap_system"],
        check=True,
        cwd=BASE_DIR,
    )


if __name__ == "__main__":
    main()
