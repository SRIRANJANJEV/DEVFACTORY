"""DEVFACTORY launcher: sets up environment, starts server, shows tray icon."""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    try:
        import pystray
    except ImportError:
        pystray = None
else:
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError:
        pystray = None

INSTALL_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("LOCALAPPDATA", "")) / "DEVFACTORY"
RUNTIME_DIR = INSTALL_DIR / "runtime"
PYTHON_DIR = RUNTIME_DIR / "python"
GIT_DIR = RUNTIME_DIR / "git"
UV_DIR = RUNTIME_DIR / "uv"
APP_DIR = INSTALL_DIR / "app"
LOG_FILE = DATA_DIR / "launcher.log"


def setup_logging() -> None:
    """Ensure log directory exists."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)


def log(message: str) -> None:
    """Write to log file and stdout."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}\n"
    print(line, end="")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass


def setup_environment() -> dict[str, str]:
    """Set up environment with bundled runtimes."""
    env = os.environ.copy()

    # Set DEVFACTORY_ROOT
    env["DEVFACTORY_ROOT"] = str(DATA_DIR)

    # Add bundled runtimes to PATH
    path_parts = [
        str(GIT_DIR / "cmd"),
        str(GIT_DIR / "usr" / "bin"),
        str(UV_DIR),
        str(PYTHON_DIR),
        str(PYTHON_DIR / "Scripts"),
    ]
    existing_path = env.get("PATH", "")
    env["PATH"] = os.pathsep.join(path_parts + [existing_path])

    # Ensure Python doesn't use user site-packages
    env["PYTHONNOUSERSITE"] = "1"

    return env


def seed_data_dir() -> None:
    """Copy prompts and golden to data directory on first run."""
    prompts_src = APP_DIR / "prompts"
    golden_src = APP_DIR / "golden"
    prompts_dst = DATA_DIR / "prompts"
    golden_dst = DATA_DIR / "golden"

    if prompts_src.is_dir() and not prompts_dst.exists():
        log(f"Copying prompts to {prompts_dst}")
        shutil.copytree(prompts_src, prompts_dst)

    if golden_src.is_dir() and not golden_dst.exists():
        log(f"Copying golden to {golden_dst}")
        shutil.copytree(golden_src, golden_dst)


def check_server_running(host: str = "127.0.0.1", port: int = 8000) -> bool:
    """Check if the server is already running."""
    try:
        import httpx
        client = httpx.Client(timeout=2.0)
        response = client.get(f"http://{host}:{port}/api/system/health")
        return response.status_code == 200
    except Exception:
        return False


def find_free_port(start_port: int = 8000) -> int:
    """Find a free port starting from start_port."""
    import socket
    for port in range(start_port, start_port + 100):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("127.0.0.1", port))
                return port
        except OSError:
            continue
    return start_port


def open_browser(port: int) -> None:
    """Open browser to the application."""
    url = f"http://127.0.0.1:{port}"
    log(f"Opening browser to {url}")
    webbrowser.open(url)


def check_external_tools() -> list[tuple[str, bool, str]]:
    """Check for git, bash, uv, harbor. Returns (name, found, version_or_error)."""
    results = []
    env = setup_environment()

    # Check git
    try:
        result = subprocess.run(
            ["git", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
        results.append(("git", result.returncode == 0, result.stdout.strip() or result.stderr.strip()))
    except Exception as e:
        results.append(("git", False, str(e)))

    # Check bash
    try:
        result = subprocess.run(
            ["bash", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
        results.append(("bash", result.returncode == 0, result.stdout.split()[2] if result.returncode == 0 else result.stderr.strip()))
    except Exception as e:
        results.append(("bash", False, str(e)))

    # Check uv
    try:
        result = subprocess.run(
            ["uv", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
        results.append(("uv", result.returncode == 0, result.stdout.strip() or result.stderr.strip()))
    except Exception as e:
        results.append(("uv", False, str(e)))

    # Check harbor
    try:
        result = subprocess.run(
            ["harbor", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        )
        results.append(("harbor", result.returncode == 0, result.stdout.strip() or result.stderr.strip()))
    except Exception as e:
        results.append(("harbor", False, str(e)))

    return results


def check_docker() -> tuple[bool, str]:
    """Check if Docker is available."""
    try:
        result = subprocess.run(
            ["docker", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return True, result.stdout.strip()
        return False, result.stderr.strip()
    except FileNotFoundError:
        return False, "Docker not found in PATH"
    except Exception as e:
        return False, str(e)


def check_ollama() -> tuple[bool, str]:
    """Check if Ollama is running."""
    try:
        import httpx
        client = httpx.Client(timeout=2.0)
        response = client.get("http://127.0.0.1:11434/api/tags")
        return response.status_code == 200, "Ollama running"
    except Exception:
        return False, "Ollama not running"


def show_optional_dependency_warning(name: str, url: str, description: str) -> None:
    """Show a warning about an optional dependency."""
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        message = f"{name} is not installed.\n\n{description}\n\nDo you want to open the download page?"
        if messagebox.askyesno("DEVFACTORY - Optional Dependency", message):
            webbrowser.open(url)
        root.destroy()
    except Exception:
        log(f"Optional dependency warning for {name}: {url}")


def create_tray_icon(port: int, server_process: subprocess.Popen) -> pystray.Icon | None:
    """Create system tray icon."""
    if pystray is None:
        log("pystray not available, running without tray icon")
        return None

    try:
        # Create a simple icon
        image = Image.new("RGB", (64, 64), color=(0, 120, 215))
        draw = ImageDraw.Draw(image)
        draw.text((10, 20), "DF", fill=(255, 255, 255))

        def on_open(icon, item):
            webbrowser.open(f"http://127.0.0.1:{port}")

        def on_logs(icon, item):
            os.startfile(str(LOG_FILE))

        def on_data(icon, item):
            os.startfile(str(DATA_DIR))

        def on_quit(icon, item):
            server_process.terminate()
            icon.stop()

        menu = pystray.Menu(
            pystray.MenuItem("Open", on_open),
            pystray.MenuItem("Logs", on_logs),
            pystray.MenuItem("Data folder", on_data),
            pystray.MenuItem("Quit", on_quit),
        )

        icon = pystray.Icon("devfactory", image, "DEVFACTORY", menu)
        return icon
    except Exception as e:
        log(f"Failed to create tray icon: {e}")
        return None


def run_selftest() -> int:
    """Run self-test: import modules, check resources, verify tools."""
    log("Starting self-test...")

    # Set DEVFACTORY_ROOT for self-test
    os.environ["DEVFACTORY_ROOT"] = str(DATA_DIR)

    # Add app directory to path for devfactory imports in frozen build
    if getattr(sys, "frozen", False):
        sys.path.insert(0, str(APP_DIR / "backend"))

    # 1. Import every devfactory module
    try:
        import devfactory
        log(f"✓ Imported devfactory {devfactory.__version__}")

        # Try importing key modules
        from devfactory import api, adapters, config, core, llm, models, modules, sandbox, utils
        log("✓ All key modules imported")
    except Exception as e:
        log(f"✗ Failed to import modules: {e}")
        return 1

    # 2. Check resource paths
    try:
        from devfactory.utils.paths import resource_path
        checks = [
            ("frontend/dist", resource_path("frontend", "dist")),
            ("templates", resource_path("backend", "devfactory", "templates")),
            ("prompts", DATA_DIR / "prompts"),
            ("golden", DATA_DIR / "golden"),
        ]
        for name, path in checks:
            if path.exists():
                log(f"✓ {name} exists at {path}")
            else:
                log(f"✗ {name} missing at {path}")
                return 1
    except Exception as e:
        log(f"✗ Resource path check failed: {e}")
        return 1

    # 3. Check external tools
    tools = check_external_tools()
    all_ok = True
    for name, found, info in tools:
        if found:
            log(f"✓ {name}: {info}")
        else:
            log(f"✗ {name}: {info}")
            all_ok = False

    if not all_ok:
        log("Some external tools are missing")
        return 1

    # 4. Run devfactory doctor
    try:
        env = setup_environment()
        result = subprocess.run(
            [sys.executable, "-m", "devfactory.cli", "doctor"],
            capture_output=True,
            text=True,
            timeout=30,
            env=env,
        )
        log(f"Doctor output:\n{result.stdout}")
        if result.stderr:
            log(f"Doctor errors:\n{result.stderr}")
        if result.returncode != 0:
            log(f"✗ Doctor failed with exit code {result.returncode}")
            return 1
        log("✓ Doctor passed")
    except Exception as e:
        log(f"✗ Doctor failed: {e}")
        return 1

    log("Self-test passed")
    return 0


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(description="DEVFACTORY Launcher")
    parser.add_argument("--selftest", action="store_true", help="Run self-test and exit")
    parser.add_argument("--port", type=int, default=8000, help="Port to run server on")
    args = parser.parse_args()

    setup_logging()
    log("DEVFACTORY launcher starting")

    # Seed data directory
    seed_data_dir()

    # Run self-test if requested
    if args.selftest:
        return run_selftest()

    # Check for existing server
    if check_server_running(port=args.port):
        log(f"Server already running on port {args.port}")
        open_browser(args.port)
        return 0

    # Check external tools
    tools = check_external_tools()
    for name, found, info in tools:
        if found:
            log(f"✓ {name}: {info}")
        else:
            log(f"✗ {name}: {info}")

    # Check optional dependencies
    docker_ok, docker_info = check_docker()
    if not docker_ok:
        log(f"Docker not available: {docker_info}")
        show_optional_dependency_warning(
            "Docker Desktop",
            "https://www.docker.com/products/docker-desktop/",
            "Docker is required for Harbor validation runs (nop/oracle). The UI and golden task viewer will work without it.",
        )
    else:
        log(f"✓ Docker: {docker_info}")

    ollama_ok, ollama_info = check_ollama()
    if not ollama_ok:
        log(f"Ollama not available: {ollama_info}")
        show_optional_dependency_warning(
            "Ollama",
            "https://ollama.com",
            "Ollama is optional for local LLM inference. You can also use an Anthropic API key in Settings.",
        )
    else:
        log(f"✓ Ollama: {ollama_info}")

    # Find free port if default is taken
    port = args.port
    if not check_server_running(port=port):
        port = find_free_port(port)
        if port != args.port:
            log(f"Port {args.port} in use, using {port}")

    # Start server
    env = setup_environment()
    python_exe = PYTHON_DIR / "python.exe"
    if not python_exe.exists():
        python_exe = PYTHON_DIR / "python3.exe"

    log(f"Starting server with {python_exe}")
    server_process = subprocess.Popen(
        [
            str(python_exe),
            "-m",
            "uvicorn",
            "devfactory.api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        env=env,
    )

    # Wait for server to be healthy
    log("Waiting for server to start...")
    for i in range(30):
        time.sleep(1)
        if check_server_running(port=port):
            log(f"Server started on port {port}")
            break
    else:
        log("Server failed to start")
        server_process.terminate()
        return 1

    # Open browser
    open_browser(port)

    # Create tray icon and run
    try:
        icon = create_tray_icon(port, server_process)
        if icon:
            log("System tray icon running")
            icon.run()
        else:
            log("No system tray icon, running without it")
            log("Press Ctrl+C to quit")
            # Wait for server process
            server_process.wait()
    except KeyboardInterrupt:
        log("Interrupted, shutting down")
    finally:
        server_process.terminate()
        try:
            server_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_process.kill()
            server_process.wait()

    return 0


if __name__ == "__main__":
    sys.exit(main())
