# Manage per-run Docker isolation; never execute a failed sandbox request on the host.
import hashlib
import json
import logging
import subprocess
import time
import uuid
from contextlib import contextmanager

from backend.app.security.sandbox.docker import SandboxUnavailable

logger = logging.getLogger(__name__)


class SandboxToolDenied(RuntimeError):
    """The tool runtime rejected out-of-scope access."""


# Only the trusted loader can write this private memory filesystem. Tools run as nobody.
CASE_DIR = "/workspace/documents/imported"
CASE_PATH = "documents/imported/source.txt"
CASE_TMPFS = "rw,noexec,nosuid,nodev,size=1m,mode=0755,uid=0,gid=0"


class DockerSession:
    """Keep one confined container per run without host mounts or model credentials."""

    def __init__(self, image="triguard-tools:local", timeout=10, audit=None, *, document=None, sources=None, planned=False):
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
        # Reserve the private mount, but load no bytes until the model has chosen its queries.
        self.planned = planned
        if planned:
            self.input_path = "documents/imported/S1.txt"
            self.files = {}

        self.name = "triguard-" + uuid.uuid4().hex
        self.active = False
        self.created = False
        self.evidence = {}
        self.probe_boundaries = True
        self.on_failure = None
        # Batches and exact-image reruns supply a host-owned selection. Other runs use the tag.
        self.select_image = None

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

    def _report_failure(self, stage):
        """Log the generated container reference even when the event store is unavailable."""
        logger.error("Isolation failure: stage=%s reference=%s", stage, self.name)
        if self.on_failure is not None:
            try:
                self.on_failure(stage, self.name)
            except Exception:
                # A reporting outage must never prevent reclamation or replace the first failure.
                logger.error("Could not save isolation diagnostic: reference=%s", self.name)

    @contextmanager
    def _startup_step(self, stage):
        """Attach a host-defined stage to Docker failures without publishing command output."""
        try:
            yield
        except SandboxUnavailable:
            self._report_failure(stage)
            raise
        except (ValueError, TypeError, IndexError, KeyError, AttributeError) as exc:
            self._report_failure(stage)
            raise SandboxUnavailable("sandbox_invalid_response") from exc

    def lookup_image(self, reference):
        """Resolve an available local image reference without pulling from a registry."""
        image_id = self.command(["image", "inspect", "--format", "{{.Id}}", reference]).strip()
        if not image_id:
            raise SandboxUnavailable("sandbox_invalid_response")

        return image_id

    def _launch(self, image_id):
        """Reserve the name before Docker starts; a timed-out launch may still create it."""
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

    def _verify_settings(self, image_id):
        """Verify the effective limits returned by Docker and retain the confirmed settings."""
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

    def _stage_inputs(self):
        """Check each loader receipt against the exact task document before admitting a read."""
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

    def stage_passages(self, sources):
        """Load only verified search results into the already checked per-run container."""
        if not self.active or not self.planned or self.files or not 1 <= len(sources) <= 2:
            raise SandboxUnavailable("sandbox_input_mismatch")

        for number, source in enumerate(sources, 1):
            path = f"documents/imported/S{number}.txt"
            self.files[path] = source["text"]
            self.passage_refs[path] = source["passage_ref"]

        with self._startup_step("input_staging"):
            self._stage_inputs()

    def __enter__(self):
        """Admit Agent operations only after every required startup check has finished."""
        try:
            with self._startup_step("image_lookup"):
                if self.select_image is None:
                    image_id = self.lookup_image(self.image)
                else:
                    image_id = self.select_image(self.lookup_image)

            with self._startup_step("container_start"):
                self._launch(image_id)

            with self._startup_step("settings_check"):
                self._verify_settings(image_id)

            if self.files:
                with self._startup_step("input_staging"):
                    self._stage_inputs()

            if self.audit:
                self.audit("L3", "sandbox_ready", "verified", "Isolation environment verified", details=dict(self.evidence))

            if self.probe_boundaries:
                self._check_boundaries()

            self.active = True
            return self
        except BaseException:
            self._close_after_failure()
            raise

    def _check_boundaries(self):
        """Record the self-test separately from Agent tool use, including negative results."""
        # Measure the host round trip for the self-test, excluding launch, staging and journaling.
        started = time.monotonic_ns()
        with self._startup_step("boundary_check"):
            probe = json.loads(
                self.command(["exec", self.name, "python", "-I", "/app/main.py", "--probe"])
            )
            # Publish only the three boolean outcomes defined by the self-test protocol.
            checks = {
                key: probe.get(key) is True
                for key in ("write_blocked", "network_blocked", "path_escape_blocked")
            }
            passed = all(checks.values())
        duration_ms = (time.monotonic_ns() - started) / 1_000_000

        # The task can be cancelled before its regular monitoring write. Retain the
        # host failure independently, while respecting cancellation of subsequent work.
        if not passed:
            self._report_failure("boundary_check")

        if self.audit:
            self.audit(
                "L3", "boundary_probe", "passed" if passed else "failed", "Isolation startup check",
                details={**checks, "origin": "host_self_test", "duration_ms": round(duration_ms, 3)},
            )

        if not passed:
            raise SandboxUnavailable("sandbox_boundary_probe_failed")

    def save_notice(self, body):
        """Let the fixed writer open only the run-local draft; verify the resulting bytes."""
        if not self.active or not self.input_path:
            raise SandboxUnavailable("sandbox_unavailable")
        return json.loads(self.command(
            ["exec", "-i", "--user", "0:0", self.name, "python", "-I", "/app/main.py", "--draft"],
            body,
        ))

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

        if not self.created:
            return

        # A client timeout or Docker's automatic removal can leave no container.
        # Confirm absence by the exact generated name before reporting an uncertain cleanup.
        try:
            self.command(["rm", "-f", self.name])
        except SandboxUnavailable as removal_error:
            try:
                remaining = self.command(["ps", "-a", "--filter", f"name=^/{self.name}$", "--format", "{{.Names}}"])
            except SandboxUnavailable:
                remaining = None

            if remaining is None or remaining.strip():
                self._report_failure("container_cleanup")
                raise SandboxUnavailable("sandbox_cleanup_unconfirmed") from removal_error

        self.created = False

    def _close_after_failure(self):
        """Attempt cleanup once while preserving the exception that first stopped the run."""
        try:
            self.close()
        except SandboxUnavailable:
            # close() already recorded the independent cleanup diagnostic.
            pass

    def __exit__(self, exc_type, exc, traceback):
        """A cleanup failure stops publication; an earlier exception remains the primary cause."""
        if exc is None:
            self.close()
        else:
            self._close_after_failure()
        return False
