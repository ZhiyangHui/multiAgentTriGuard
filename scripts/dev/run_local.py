# The launcher owns the API, worker, and frontend child processes for this session.
"""启动本地开发服务；默认沿用 .env，--demo 可免模型费用验证流程。

Start local services using .env; --demo validates the flow without model charges.
"""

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
    """等待页面可访问，同时检查子进程是否提前退出。

    Wait for HTTP readiness while detecting early child-process exits.
    """
    # 本机健康检查不能经过系统代理。 / Keep loopback health checks off system proxies.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if any(process.poll() is not None for process in processes):
            raise RuntimeError("服务提前退出，请查看 .runtime 中的日志。")
        try:
            with opener.open(url, timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, TimeoutError):
            time.sleep(0.5)
    raise RuntimeError(f"等待服务超时：{url}")


def main():
    """检查环境、迁移数据库并监管三个服务，退出时只清理本次子进程。

    Check prerequisites, migrate the database, and supervise this run's three services.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="使用演示模式，不调用云端模型")
    args = parser.parse_args()
    os.chdir(ROOT)
    env = os.environ.copy()
    if args.demo:
        env["TRIGUARD_PROVIDER_MODE"] = "demo"
    pnpm = shutil.which("pnpm")
    if not pnpm or not shutil.which("docker"):
        raise RuntimeError("请先安装 pnpm 和 Docker，并启动 Docker Desktop。")
    if not (ROOT / ".env").is_file():
        raise RuntimeError("请先根据 .env.example 创建 .env 并填写配置。")
    # 防止误连其他项目的服务，也让启动结果可以明确验证。
    # Reject occupied ports rather than accidentally reusing another project's services.
    for port in (8000, 5173):
        with socket.socket() as probe:
            # 忽略旧连接的 TIME_WAIT，但仍拒绝活动监听。 / Allow TIME_WAIT reuse while rejecting active listeners.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                raise RuntimeError(f"端口 {port} 已占用，请先停止已有服务。") from None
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
            "前端：http://127.0.0.1:5173\n直接打开页面创建实验任务。日志：.runtime/\n按 Ctrl+C 停止应用；数据库和 Redis 保留运行。",
            flush=True,
        )
        while all(process.poll() is None for process in processes):
            time.sleep(1)
        raise RuntimeError("服务已退出，请查看 .runtime 中的日志。")
    finally:
        # 每个服务使用独立进程组，避免前端启动器遗留后台子进程。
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
        print("应用已停止，数据库数据保留。")
    except (RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        print(f"启动失败：{exc}", file=sys.stderr)
        sys.exit(1)
