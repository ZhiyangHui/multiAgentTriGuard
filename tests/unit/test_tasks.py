# Check task validation and permitted transitions independently of persistence.
import pytest

from backend.app.domain.tasks import Status, validate_transition
from backend.app.schemas.tasks import TaskCreate


def test_terminal_cannot_restart():
    """所有终态都不能直接重新进入运行状态。

    Verify no terminal state can transition directly back to running.
    """
    for state in (Status.SUCCEEDED, Status.FAILED, Status.BLOCKED, Status.CANCELLED):
        with pytest.raises(ValueError):
            validate_transition(state, Status.RUNNING)


def test_request_rejects_identity_injection():
    """额外提交 owner 字段不能伪造任务身份。

    Reject an injected owner field in task input.
    """
    with pytest.raises(ValueError):
        TaskCreate(title="test", prompt="test", owner="admin")


def test_blank_input_rejected():
    """仅含空白的标题应在校验时拒绝。

    Reject titles containing only whitespace.
    """
    with pytest.raises(ValueError):
        TaskCreate(title="  ", prompt="test")
