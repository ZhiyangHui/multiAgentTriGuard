# The launcher owns the API, worker, and frontend child processes for this session.
"""Start local services using .env; --demo validates the flow without model charges."""

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def wait_http(url, processes, timeout=60):
    """Wait for HTTP readiness while detecting early child-process exits."""
    # Keep loopback health checks off system proxies.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if any(process.poll() is not None for process in processes):
            raise RuntimeError("A service exited early. Check the logs in .runtime/.")

        try:
            with opener.open(url, timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, TimeoutError):
            time.sleep(0.5)

    raise RuntimeError(f"Service startup timed out: {url}")


def main():
    """Check prerequisites, migrate the database, and supervise this run's three services."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo", action="store_true", help="Run the demo without cloud model calls"
    )
    args = parser.parse_args()
    os.chdir(ROOT)
    env = os.environ.copy()
    if args.demo:
        env["TRIGUARD_PROVIDER_MODE"] = "demo"

    pnpm = shutil.which("pnpm")
    if not pnpm or not shutil.which("docker"):
        raise RuntimeError("Install pnpm and Docker, then start Docker Desktop.")
    if not (ROOT / ".env").is_file():
        raise RuntimeError("Create .env from .env.example and configure the required settings.")

    # Reject occupied ports rather than accidentally reusing another project's services.
    for port in (8000, 5173):
        with socket.socket() as probe:
            # Allow TIME_WAIT reuse while rejecting active listeners.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                raise RuntimeError(
                    f"Port {port} is already in use. Stop the existing service first."
                ) from None

    subprocess.run(
        ["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
    )
    subprocess.run(
        [
            "docker",
            "compose",
            "--env-file",
            ".env",
            "-f",
            "deploy/local/compose.yaml",
            "up",
            "-d",
            "--wait",
            "--wait-timeout",
            "90",
        ],
        check=True,
        env=env,
        timeout=180,
    )
    if not args.demo:
        from backend.app.core.config import Settings

        configured = Settings()
        if configured.provider_mode == "deepseek":
            subprocess.run(
                [
                    "docker",
                    "build",
                    "-t",
                    configured.sandbox_image,
                    "-f",
                    "deploy/sandbox/Dockerfile",
                    ".",
                ],
                check=True,
                timeout=180,
            )

    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env)
    if not (ROOT / "frontend/node_modules/.bin/vite").exists():
        subprocess.run(
            [pnpm, "install", "--frozen-lockfile"], cwd=ROOT / "frontend", check=True, env=env
        )

    runtime = ROOT / ".runtime"
    runtime.mkdir(mode=0o700, exist_ok=True)
    processes, logs = [], []
    commands = [
        (
            "backend",
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            ROOT,
        ),
        (
            "worker",
            [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "workers.task_runner.app:celery_app",
                "worker",
                "--pool=solo",
                "--loglevel=WARNING",
            ],
            ROOT,
        ),
        ("frontend", [pnpm, "dev", "--port", "5173", "--strictPort"], ROOT / "frontend"),
    ]

    try:
        for name, command, directory in commands:
            log = (runtime / f"{name}.log").open("w")
            logs.append(log)
            processes.append(
                subprocess.Popen(
                    command,
                    cwd=directory,
                    env=env,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            )

        wait_http("http://127.0.0.1:8000/api/health/live", processes)
        wait_http("http://127.0.0.1:5173", processes)
        print(
            "Frontend: http://127.0.0.1:5173\nOpen the page to create a task. Logs: .runtime/\nPress Ctrl+C to stop the application. PostgreSQL and Redis stay running.",
            flush=True,
        )

        while all(process.poll() is None for process in processes):
            time.sleep(1)

        raise RuntimeError("A service exited. Check the logs in .runtime/.")
    finally:
        # Separate process groups allow cleanup of launcher children as well as direct processes.
        for process in processes:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()

        for log in logs:
            log.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Application stopped. Database records retained.")
    except (RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        print(f"Startup failed: {exc}", file=sys.stderr)
        sys.exit(1)
