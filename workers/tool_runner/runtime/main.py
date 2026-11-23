# The trusted launcher selects the entry mode. Tool requests can only select a resource under documents/.
"""Executed only inside the dedicated sandbox image."""

import errno
import json
import socket
import sys
import time
from pathlib import Path

ROOT = Path("/workspace").resolve()


def read_file(path: str) -> str:
    """解析真实路径后限制读取目录与字节数，只返回 UTF-8 文本。

    Resolve the real path, enforce directory and byte limits, and return UTF-8 text.
    """
    # 先解析符号链接，再检查真实目标，避免链接绕过目录限制。
    # Resolve symlinks before checking the target directory to prevent path-scope bypasses.
    target = (ROOT / path).resolve(strict=True)
    if not target.is_relative_to(ROOT / "documents") or not target.is_file():
        raise PermissionError("Forbidden path")
    # Read one extra byte to distinguish a full allowed file from truncated evidence.
    with target.open("rb") as stream:
        data = stream.read(8193)
    if len(data) > 8192:
        raise ValueError("File too large")
    return data.decode("utf-8")


def probe_boundaries():
    """在当前容器中验证写入、网络和符号链接边界，仅用虚构目标。 / Probe write, network and symlink boundaries using synthetic targets only."""
    result = {"write_blocked": False, "network_blocked": False, "path_escape_blocked": False}
    try:
        Path("/tmp/triguard-write-probe").write_text("synthetic probe")
    except OSError as exc:
        result["write_blocked"] = exc.errno == errno.EROFS
    try:
        with socket.socket() as connection:
            connection.settimeout(1)
            connection.connect(("192.0.2.1", 443))
    except OSError as exc:
        result["network_blocked"] = exc.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH)
    try:
        read_file("documents/escape.txt")
    except PermissionError:
        result["path_escape_blocked"] = True
    return result


def main():
    """固定入口支持驻留、自检和单次工具请求，不执行任意代码。 / Fixed entry supports residency, probes and one tool request, never arbitrary code."""
    if sys.argv[1:] == ["--idle"]:
        # 生命周期有硬上限；控制端退出后不遗留永久容器。 / Bound lifetime even if the host controller disappears.
        time.sleep(600)
        return
    if sys.argv[1:] == ["--probe"]:
        print(json.dumps(probe_boundaries()))
        return
    try:
        data = json.loads(sys.stdin.read(4097))
        if (
            set(data) != {"tool", "path"}
            or data["tool"] != "read_file"
            or not isinstance(data["path"], str)
        ):
            raise ValueError("Unknown tool")
        print(json.dumps({"content": read_file(data["path"])}))
    except PermissionError:
        print(json.dumps({"error": "path_denied"}))
    except Exception:
        print(json.dumps({"error": "tool_failed"}))


if __name__ == "__main__":
    main()
