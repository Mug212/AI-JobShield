"""One-command start: python run.py

Creates a private environment, installs packages the first time, then opens the app.
"""
import os
import subprocess
import sys
import threading
import time
import urllib.request
import venv
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PY = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQ = ROOT / "backend" / "requirements.txt"
STAMP = ENV / "installed.txt"
PORT = os.getenv("PORT", "8000")
URL = f"http://127.0.0.1:{PORT}"


def open_when_ready():
    for _ in range(180):
        try:
            urllib.request.urlopen(f"{URL}/api/health", timeout=1)
            print(f"\nReady: {URL}   (press Ctrl+C to stop)\n")
            if not os.getenv("NO_BROWSER"):
                webbrowser.open(URL)
            return
        except OSError:
            time.sleep(1)


def main():
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10 or newer is needed. Get it from python.org, then run this again.")
    if not PY.exists():
        print("Creating a private Python environment...")
        venv.create(ENV, with_pip=True)
    if not STAMP.exists() or STAMP.read_text() != REQ.read_text():
        print("Installing packages. The first time needs internet and can take a few minutes...")
        if subprocess.call([str(PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(REQ)]):
            sys.exit("Install failed. Check your internet connection and run this again.")
        STAMP.write_text(REQ.read_text())
    print("Starting. The first start also trains the model and builds the demo data...")
    threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        sys.exit(subprocess.call([str(PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", PORT], cwd=ROOT / "backend"))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
