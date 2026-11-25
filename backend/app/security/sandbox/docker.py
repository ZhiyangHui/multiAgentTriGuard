# Run a single read request in a disposable container with host-owned resource limits.
import json
import subprocess
import uuid


class SandboxUnavailable(RuntimeError):
    """Signal failed isolation; callers must stop rather than execute on the host."""

    pass


class DockerSandbox:
    """Run tools in constrained containers without host mounts, credentials, or network access."""

    def __init__(self, image="triguard-tools:local", timeout=10):
        """Store the host-selected image and timeout outside model control."""
        self.image, self.timeout = image, timeout

    def execute(self, request):
        """Run an ephemeral container, validate its result, and attempt cleanup on completion or timeout."""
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
            # A timed-out docker client does not guarantee that the container exited.
            try:
                subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass
