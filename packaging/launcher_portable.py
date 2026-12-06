"""Simple launcher for portable DEVFACTORY build."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

# In frozen build, data directory is next to the exe
if getattr(sys, "frozen", False):
    DATA_DIR = Path(sys.executable).parent
else:
    DATA_DIR = Path(__file__).parent.parent


def check_tools() -> dict[str, tuple[bool, str]]:
    """Check for required external tools."""
    tools = {}

    # Check git
    try:
        result = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=5)
        tools["git"] = (result.returncode == 0, result.stdout.strip() or result.stderr.strip())
    except Exception as e:
        tools["git"] = (False, str(e))

    # Check bash
    try:
        result = subprocess.run(["bash", "--version"], capture_output=True, text=True, timeout=5)
        tools["bash"] = (result.returncode == 0, result.stdout.split()[2] if result.returncode == 0 else result.stderr.strip())
    except Exception as e:
        tools["bash"] = (False, str(e))

    # Check uv
    try:
        result = subprocess.run(["uv", "--version"], capture_output=True, text=True, timeout=5)
        tools["uv"] = (result.returncode == 0, result.stdout.strip() or result.stderr.strip())
    except Exception as e:
        tools["uv"] = (False, str(e))

    return tools


def check_server(host: str = "127.0.0.1", port: int = 8000) -> bool:
    """Check if server is running."""
    try:
        import httpx
        client = httpx.Client(timeout=2.0)
        response = client.get(f"http://{host}:{port}/api/system/health")
        return response.status_code == 200
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="DEVFACTORY Portable Launcher")
    parser.add_argument("--port", type=int, default=8000, help="Port to run server on")
    args = parser.parse_args()

    print("DEVFACTORY Portable Launcher")
    print(f"Data directory: {DATA_DIR}")

    # Set DEVFACTORY_ROOT
    os.environ["DEVFACTORY_ROOT"] = str(DATA_DIR)

    # Add app/backend to path for imports
    if getattr(sys, "frozen", False):
        app_backend = Path(sys._MEIPASS) / "devfactory"
        if app_backend.exists():
            sys.path.insert(0, str(app_backend))
    else:
        sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

    # Check tools
    print("\nChecking external tools...")
    tools = check_tools()
    missing = []
    for name, (found, info) in tools.items():
        if found:
            print(f"  [OK] {name}: {info}")
        else:
            print(f"  [MISSING] {name}: {info}")
            missing.append(name)

    if missing:
        print(f"\nWARNING: Missing tools: {', '.join(missing)}")
        print("The UI will work, but full pipeline requires these tools.")
        print("Install them from:")
        if "git" in missing or "bash" in missing:
            print("  - Git for Windows: https://git-scm.com/download/win")
        if "uv" in missing:
            print("  - uv: https://docs.astral.sh/uv/getting-started/installation/")

    # Check if server already running
    if check_server(port=args.port):
        print(f"\nServer already running on port {args.port}")
        webbrowser.open(f"http://127.0.0.1:{args.port}")
        return 0

    # Start server
    print(f"\nStarting server on port {args.port}...")
    try:
        import uvicorn
        from devfactory.api.main import app

        # Open browser after a short delay
        import threading
        def open_browser():
            import time
            time.sleep(2)
            for _ in range(10):
                if check_server(port=args.port):
                    webbrowser.open(f"http://127.0.0.1:{args.port}")
                    break
                time.sleep(1)

        threading.Thread(target=open_browser, daemon=True).start()

        uvicorn.run(app, host="127.0.0.1", port=args.port)
    except ImportError as e:
        print(f"Error importing devfactory: {e}")
        print("Make sure devfactory is installed in the bundle")
        return 1
    except Exception as e:
        print(f"Error starting server: {e}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
