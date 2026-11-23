# Manage per-run Docker isolation; never execute a failed sandbox request on the host.
import json
import subprocess
import uuid

from backend.app.security.sandbox.docker import SandboxUnavailable


class SandboxToolDenied(RuntimeError):
    """The tool runtime rejected out-of-scope access."""


class DockerSession:
    """Keep one confined container per run without host mounts or model credentials."""

    def __init__(self, image="triguard-tools:local", timeout=10, audit=None):
        """Fix host-owned configuration and container identity."""
        self.image, self.timeout, self.audit = image, timeout, audit
        self.name = "triguard-" + uuid.uuid4().hex
        self.active = False
        self.created = False
        self.evidence = {}

    def command(self, args, data=None):
        """Run bounded Docker commands without a shell."""
        try:
            process = subprocess.run(
                ["docker", *args],
                input=data,
                text=True,
                capture_output=True,
                timeout=self.timeout,
                check=False,
            )
            if process.returncode or len(process.stdout) > 40000:
                raise SandboxUnavailable("sandbox_command_failed")
            return process.stdout
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SandboxUnavailable("sandbox_unavailable") from exc

    def __enter__(self):
        """Verify isolation and probe boundaries before admitting any agent request."""
        try:
            image_id = self.command(["image", "inspect", "--format", "{{.Id}}", self.image]).strip()
            self.created = True
            self.command(
                [
                    "run",
                    "--rm",
                    "-d",
                    "--name",
                    self.name,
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
                    image_id,
                    "--idle",
                ]
            )
            self.created = True
            # Check the effective configuration returned by the daemon before admitting any tool request.
            info = json.loads(self.command(["inspect", self.name]))[0]
            host = info["HostConfig"]
            valid = (
                info["State"]["Running"]
                and info["Image"] == image_id
                and host["NetworkMode"] == "none"
                and host["ReadonlyRootfs"]
                and host["Memory"] == 134217728
                and host["PidsLimit"] == 32
                and host["NanoCpus"] == 500000000
                and not info["Mounts"]
                and info["Config"]["User"] == "65534:65534"
                and "ALL" in host["CapDrop"]
                and "no-new-privileges" in host["SecurityOpt"]
            )
            if not valid:
                raise SandboxUnavailable("sandbox_configuration_mismatch")
            self.evidence = {
                "container": self.name,
                "image_id": image_id,
                "network": "none",
                "read_only": True,
                "host_mounts": 0,
                "user": "65534:65534",
                "memory_mb": 128,
                "pids": 32,
                "cpus": 0.5,
            }
            self.active = True
            if self.audit:
                self.audit(
                    "L3", "sandbox_ready", "verified", "隔离环境已核验", details=self.evidence
                )
            probe = json.loads(
                self.command(["exec", self.name, "python", "-I", "/app/main.py", "--probe"])
            )
            passed = all(
                probe.get(key) is True
                for key in ("write_blocked", "network_blocked", "path_escape_blocked")
            )
            if self.audit:
                self.audit(
                    "L3",
                    "boundary_probe",
                    "passed" if passed else "failed",
                    "隔离边界启动自检",
                    details={**probe, "origin": "host_self_test"},
                )
            if not passed:
                raise SandboxUnavailable("sandbox_boundary_probe_failed")
            return self
        except Exception:
            self.close()
            raise

    def execute(self, request):
        """Execute a read-only tool in the verified container, never on the host."""
        if not self.active:
            raise SandboxUnavailable("sandbox_not_active")
        try:
            result = json.loads(
                self.command(
                    ["exec", "-i", self.name, "python", "-I", "/app/main.py"],
                    json.dumps(request.model_dump()),
                )
            )
            if result.get("error") == "path_denied":
                raise SandboxToolDenied("path_denied")
            if set(result) != {"content"} or not isinstance(result["content"], str):
                raise SandboxUnavailable("sandbox_tool_failed")
            return result
        except (ValueError, TypeError) as exc:
            raise SandboxUnavailable("sandbox_invalid_response") from exc

    def close(self):
        """Remove this container; report cleanup failures with its diagnostic identity."""
        self.active = False
        # Only this session owns the generated container name used for forced cleanup.
        if self.created:
            self.command(["rm", "-f", self.name])
            self.created = False

    def __exit__(self, exc_type, exc, traceback):
        """Reclaim isolation after either success or failure."""
        self.close()
        return False
