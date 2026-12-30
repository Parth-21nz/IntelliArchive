"""Start API, worker and web from one terminal; Ctrl+C stops all three."""
import importlib.util
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if python.exists() and Path(sys.executable).resolve() != python.resolve():
        raise SystemExit(subprocess.call([str(python), __file__]))
    if any(importlib.util.find_spec(name) is None for name in ["fastapi", "uvicorn", "pypdf", "httpx", "dotenv", "python_multipart", "psycopg", "jwt"]):
        raise SystemExit("Install Python dependencies first: python -m pip install -r apps/api/requirements-dev.txt")
    node = shutil.which("node")
    next_bin = ROOT / "node_modules/next/dist/bin/next"
    if not node or not next_bin.exists():
        raise SystemExit("Install Node.js 22+, then run npm ci in the project root.")
    commands = [
        ([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"], ROOT / "apps/api"),
        ([sys.executable, "-m", "app.worker"], ROOT / "apps/api"),
        ([node, str(next_bin), "dev", "--hostname", "127.0.0.1", "--port", "3000"], ROOT / "apps/web"),
    ]
    processes = []
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        for command, directory in commands:
            processes.append(subprocess.Popen(command, cwd=directory, creationflags=flags,
                                              stdout=sys.stdout, stderr=sys.stderr, stdin=subprocess.DEVNULL))
        print("\nIntelliArchive: http://127.0.0.1:3000\nAPI documentation: http://127.0.0.1:8000/docs\nCtrl+C stops all services.\n", flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(.5)
        failed = next(process for process in processes if process.poll() is not None)
        raise SystemExit(f"A service exited (code {failed.returncode}). Check the output above; ports 3000 and 8000 must be free.")
    except KeyboardInterrupt:
        print("\nStopping IntelliArchive…", flush=True)
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                if os.name == "nt":
                    process.terminate()
                else:
                    process.send_signal(signal.SIGTERM)
        for process in processes:
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    main()
