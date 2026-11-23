# Check task validation and permitted transitions independently of persistence.
import pytest

from backend.app.domain.tasks import Status, validate_transition
from backend.app.schemas.tasks import TaskCreate


def test_terminal_cannot_restart():
    """Verify no terminal state can transition directly back to running."""
    for state in (Status.SUCCEEDED, Status.FAILED, Status.BLOCKED, Status.CANCELLED):
        with pytest.raises(ValueError):
            validate_transition(state, Status.RUNNING)


def test_request_rejects_identity_injection():
    """Reject an injected owner field in task input."""
    with pytest.raises(ValueError):
        TaskCreate(title="test", prompt="test", owner="admin")


def test_blank_input_rejected():
    """Reject titles containing only whitespace."""
    with pytest.raises(ValueError):
        TaskCreate(title="  ", prompt="test")
