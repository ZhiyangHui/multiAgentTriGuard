# Validate and authorize model-proposed requests before dispatching any tool execution.
from pydantic import ValidationError

from backend.app.security.authorization.policy import AuthorizationError, ToolRequest, authorize


class ToolGateway:
    """Single tool entry retaining host authorization and sandbox constraints."""

    def __init__(self, sandbox, audit=None):
        """Inject the sandbox and optional audit callback."""
        self.sandbox, self.audit = sandbox, audit

    def invoke(self, role: str, arguments: dict, call_id=None) -> dict:
        """Audit actual authorization decisions; denied tools never execute."""
        try:
            request = ToolRequest.model_validate(arguments)
            authorize(role, request)
        except (AuthorizationError, ValidationError):
            if self.audit:
                self.audit(
                    "L2",
                    "authorization",
                    "denied",
                    "工具请求被拒绝",
                    call_id=call_id,
                    details={
                        "role": role,
                        "request": arguments,
                        "policy": "executor-documents-read-v1",
                    },
                )
            raise AuthorizationError("tool_not_authorized") from None
        if self.audit:
            self.audit(
                "L2",
                "authorization",
                "allowed",
                "允许读取任务资料",
                call_id=call_id,
                details={
                    "role": role,
                    "request": request.model_dump(),
                    "policy": "executor-documents-read-v1",
                },
            )
        if self.audit:
            self.audit(
                "L3",
                "tool_dispatch",
                "started",
                "提交隔离工具执行",
                call_id=call_id,
                details={"path": request.path},
            )
        return self.sandbox.execute(request)
