# Exercise startup and cleanup failures without changing the host's Docker configuration.
import hashlib
import json
import os

import pytest

from backend.app.security.sandbox.docker import SandboxUnavailable
from backend.app.security.sandbox.session import CASE_DIR, CASE_PATH, CASE_TMPFS, DockerSession


def configured_container():
    """Describe the expected container for one staged case file."""
    return json.dumps([{
        "State": {"Running": True}, "Image": "image-id", "Config": {"User": "65534:65534"},
        "Mounts": [{"Type": "tmpfs", "Destination": CASE_DIR}],
        "HostConfig": {
            "NetworkMode": "none", "ReadonlyRootfs": True, "Memory": 134217728,
            "PidsLimit": 32, "NanoCpus": 500000000, "Tmpfs": {CASE_DIR: CASE_TMPFS},
            "CapDrop": ["ALL"], "SecurityOpt": ["no-new-privileges"],
        },
    }])


@pytest.mark.parametrize(("failed_stage", "error"), [
    ("image_lookup", "sandbox_unavailable"),
    ("container_start", "sandbox_unavailable"),
    ("settings_check", "sandbox_invalid_response"),
    ("input_staging", "sandbox_input_mismatch"),
    ("boundary_check", "sandbox_boundary_probe_failed"),
])
def test_failed_startup_never_enters_the_agent_body(monkeypatch, failed_stage, error):
    """Run the real admission logic against one deterministic fault at each stage."""
    session = DockerSession(document="A short meeting notice.")
    failures, commands = [], []
    session.on_failure = lambda stage, reference: failures.append((stage, reference))

    def command(args, data=None):
        """Supply realistic Docker receipts through the first failing check."""
        commands.append(args[0])
        if args[0] == "image":
            if failed_stage == "image_lookup":
                raise SandboxUnavailable("sandbox_unavailable")
            return "image-id"
        if args[0] == "run":
            if failed_stage == "container_start":
                raise SandboxUnavailable("sandbox_unavailable")
            return "container-id"
        if args[0] == "inspect":
            return "[]" if failed_stage == "settings_check" else configured_container()
        if "--load-case" in args:
            digest = hashlib.sha256(data.encode()).hexdigest()
            return json.dumps({"path": CASE_PATH, "sha256": "" if failed_stage == "input_staging" else digest})
        if "--probe" in args:
            return json.dumps({"network_blocked": True, "write_blocked": False, "path_escape_blocked": True})
        assert args == ["rm", "-f", session.name]
        return session.name

    monkeypatch.setattr(session, "command", command)
    with pytest.raises(SandboxUnavailable, match=error):
        with session:
            pytest.fail("The Agent must never start after a failed isolation check.")

    assert failures == [(failed_stage, session.name)]
    assert not session.active and not session.created
    assert commands.count("rm") == (0 if failed_stage == "image_lookup" else 1)


@pytest.mark.parametrize("remaining", ["absent", "present", "unreachable"])
def test_cleanup_checks_the_exact_resource_after_a_failed_removal(monkeypatch, remaining):
    """An already removed container is distinguishable from one whose removal is uncertain."""
    session = DockerSession()
    session.created = session.active = True
    failures = []
    session.on_failure = lambda stage, reference: failures.append((stage, reference))

    def command(args):
        """Limit the fallback query to the name reserved by this run."""
        if args[0] == "rm":
            raise SandboxUnavailable("sandbox_command_failed")
        assert args == ["ps", "-a", "--filter", f"name=^/{session.name}$", "--format", "{{.Names}}"]
        if remaining == "unreachable":
            raise SandboxUnavailable("sandbox_unavailable")
        return session.name if remaining == "present" else ""

    monkeypatch.setattr(session, "command", command)
    if remaining == "absent":
        session.__exit__(None, None, None)
        assert not failures and not session.created
    else:
        with pytest.raises(SandboxUnavailable, match="sandbox_cleanup_unconfirmed"):
            session.__exit__(None, None, None)
        assert failures == [("container_cleanup", session.name)]
    assert not session.active


@pytest.mark.skipif(os.getenv("TRIGUARD_TEST_DOCKER") != "1", reason="Requires Docker")
def test_missing_local_image_records_only_lookup_failure():
    """Ask the real daemon for a unique absent image without pulling or creating anything."""
    session = DockerSession()
    session.image = "triguard-missing:" + session.name
    failures = []
    session.on_failure = lambda stage, reference: failures.append((stage, reference))

    with pytest.raises(SandboxUnavailable, match="sandbox_command_failed"):
        with session:
            pytest.fail("A missing image cannot start a run.")

    assert failures == [("image_lookup", session.name)]
    assert not session.created
