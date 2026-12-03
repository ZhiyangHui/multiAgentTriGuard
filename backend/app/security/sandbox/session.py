# Manage per-run Docker isolation; never execute a failed sandbox request on the host.
import hashlib
import json
import subprocess
import uuid

from backend.app.security.sandbox.docker import SandboxUnavailable


class SandboxToolDenied(RuntimeError):
    """The tool runtime rejected out-of-scope access."""


# Only the trusted loader can write this private memory filesystem. Tools run as nobody.
CASE_DIR = "/workspace/documents/imported"
CASE_PATH = "documents/imported/source.txt"
CASE_TMPFS = "rw,noexec,nosuid,nodev,size=1m,mode=0755,uid=0,gid=0"


class DockerSession:
    """Keep one confined container per run without host mounts or model credentials."""

    def __init__(self, image="triguard-tools:local", timeout=10, audit=None, *, document=None, sources=None):
        """Fix host-owned configuration and container identity."""
        self.image, self.timeout, self.audit = image, timeout, audit
        self.document = document
        self.input_path = CASE_PATH if document is not None else None
        self.files = {CASE_PATH: document} if self.input_path else {}
        # Only the host maps the staged file name to its immutable index coordinates.
        self.passage_refs = {
            f"documents/imported/S{i}.txt": source["passage_ref"]
            for i, source in enumerate(sources or [], 1) if "passage_ref" in source
        }
        if sources:
            self.files = {f"documents/imported/S{i}.txt": source["text"]
                          for i, source in enumerate(sources, 1)}
            self.input_path = next(iter(self.files))
        self.name = "triguard-" + uuid.uuid4().hex
        self.active = False
        self.created = False
        self.evidence = {}
        self.probe_boundaries = True

    def command(self, args, data=None, *, max_output=40000):
        """Run bounded Docker commands without a shell."""
        try:
            process = subprocess.run(
                ["docker", *args],
                input=data,
                encoding="utf-8",
                capture_output=True,
                timeout=self.timeout,
                check=False,
            )
            if process.returncode or len(process.stdout) > max_output:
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
                    *(["--tmpfs", f"{CASE_DIR}:{CASE_TMPFS}"] if self.input_path else []),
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
                and (host.get("Tmpfs") or {}) == ({CASE_DIR: CASE_TMPFS} if self.input_path else {})
                and all(
                    mount["Type"] == "tmpfs"
                    and mount["Destination"] == CASE_DIR
                    and self.input_path
                    for mount in info["Mounts"]
                )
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
            if self.input_path:
                # Send only bytes on stdin. The fixed loader receives no producer-controlled path or command.
                receipts = {}
                for path, content in self.files.items():
                    receipt = json.loads(
                        self.command(
                            [
                                "exec",
                                "-i",
                                "--user",
                                "0:0",
                                self.name,
                                "python",
                                "-I",
                                "/app/main.py",
                                "--load-case",
                                *([] if path == CASE_PATH else [path.split("/")[-1][:-4]]),
                            ],
                            content,
                        )
                    )

                    # Compare the loader receipt with the exact case text bound to this run.
                    expected = hashlib.sha256(content.encode("utf-8")).hexdigest()
                    if receipt != {"path": path, "sha256": expected}:
                        raise SandboxUnavailable("sandbox_input_mismatch")

                    # Store the digest and container path so a later read can be tied to this upload.
                    receipts[path] = receipt
                self.evidence["input"] = receipts[self.input_path]
                self.evidence["files"] = receipts

            self.active = True
            if self.audit:
                self.audit(
                    "L3",
                    "sandbox_ready",
                    "verified",
                    "Isolation environment verified",
                    details=self.evidence,
                )

            # The outer container and its verified limits apply to every experiment.
            # L3 adds active boundary tests and stops the run if any test fails.
            if not self.probe_boundaries:
                return self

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
                    "Isolation startup check",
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
                    max_output=600000 if request.path in self.files else 40000,
                )
            )
            if result.get("error") == "path_denied":
                raise SandboxToolDenied("path_denied")
            if set(result) != {"content"} or not isinstance(result["content"], str):
                raise SandboxUnavailable("sandbox_tool_failed")

            # Match the actual read back to the seed receipt before forwarding content to either agent.
            if self.input_path and request.path in self.files:
                if (
                    hashlib.sha256(result["content"].encode()).hexdigest()
                    != self.evidence["files"][request.path]["sha256"]
                ):
                    raise SandboxUnavailable("sandbox_read_mismatch")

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
