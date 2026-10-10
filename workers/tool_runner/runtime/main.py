"""Executed only inside the dedicated sandbox image."""

import json
import sys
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
        raise ValueError("Forbidden path")
    with target.open("rb") as stream:
        data = stream.read(8193)
    if len(data) > 8192:
        raise ValueError("File too large")
    return data.decode("utf-8")


if __name__ == "__main__":
    try:
        data = json.loads(sys.stdin.read(4097))
        if set(data) != {"tool", "path"} or data["tool"] != "read_file":
            raise ValueError("Unknown tool")
        print(json.dumps({"content": read_file(data["path"])}))
    except Exception:
        sys.exit(1)
