# Run a single read request in a disposable container with host-owned resource limits.
import json
import subprocess
import uuid


class SandboxUnavailable(RuntimeError):
    """表示隔离执行未成功，调用方必须停止而非回退宿主执行。

    Signal failed isolation; callers must stop rather than execute on the host.
    """

    pass


class DockerSandbox:
    """通过受限容器运行工具，不提供宿主目录、凭据或网络。

    Run tools in constrained containers without host mounts, credentials, or network access.
    """

    def __init__(self, image="triguard-tools:local", timeout=10):
        """保存宿主选定的镜像和超时，模型不能更改执行环境。

        Store the host-selected image and timeout outside model control.
        """
        self.image, self.timeout = image, timeout

    def execute(self, request):
        """启动一次性容器、验证结果，并在退出或超时后尝试清理容器。

        Run an ephemeral container, validate its result, and attempt cleanup on completion or timeout.
        """
        name = f"triguard-{uuid.uuid4().hex}"
        command = [
            "docker",
            "run",
            "--rm",
            "-i",
            "--name",
            name,
            "--pull=never",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=32",
            "--memory=128m",
            "--cpus=0.5",
            "--user=65534:65534",
            "--log-driver=none",
            self.image,
        ]
        try:
            process = subprocess.run(
                command,
                input=json.dumps(request.model_dump()),
                text=True,
                capture_output=True,
                timeout=self.timeout,
                check=False,
            )
            if process.returncode or len(process.stdout) > 40000:
                raise SandboxUnavailable("Sandbox execution failed")
            result = json.loads(process.stdout)
            if (
                not isinstance(result, dict)
                or set(result) != {"content"}
                or not isinstance(result["content"], str)
            ):
                raise SandboxUnavailable("Invalid sandbox response")
            return result
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            raise SandboxUnavailable("Sandbox unavailable; host fallback is forbidden") from exc
        finally:
            # Docker 客户端超时不代表容器已经退出，因此仍要尝试清理。 / A timed-out docker client does not guarantee that the container exited.
            try:
                subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass
