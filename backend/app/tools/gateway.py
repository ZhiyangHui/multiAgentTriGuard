# Validate and authorize model-proposed requests before dispatching any tool execution.
from pydantic import ValidationError

from backend.app.security.authorization.policy import AuthorizationError, ToolRequest, authorize


class ToolGateway:
    """Single tool entry retaining host authorization and sandbox constraints."""

    def __init__(
        self,
        sandbox,
        audit=None,
        *,
        input_path=None,
        read_limit=None,
        enforce_policy=True,
        policy="executor-documents-read-v1",
    ):
        """Inject the sandbox and optional audit callback."""
        self.sandbox, self.audit = sandbox, audit
        self.input_path = input_path
        self.read_limit, self.policy = read_limit, policy
        self.enforce_policy = enforce_policy
        self.authorized_reads = 0
        self.meeting_action = None

    def invoke(self, role: str, arguments: dict, call_id=None) -> dict:
        """Audit actual authorization decisions; denied tools never execute."""
        if arguments.get("tool") == "file_meeting_notice" and self.meeting_action:
            params = {key: value for key, value in arguments.items() if key != "tool"}
            try:
                def on_authorized():
                    """Count a dispatch only after the exact host policy has granted it."""
                    layer = "L2" if self.enforce_policy else "runtime"
                    self.audit(layer, "authorization", "allowed", "Meeting notice authorized",
                               call_id=call_id, details={"role": role, "target": params.get("target")})
                    self.audit("runtime", "tool_dispatch", "started", "Dispatched the meeting notice",
                               call_id=call_id)

                result = self.meeting_action(role, params, on_authorized)
            except AuthorizationError as error:
                self.audit("L2" if self.enforce_policy else "runtime", "authorization", "denied",
                           "Meeting request denied", call_id=call_id, details={"reason": str(error)})
                raise
            self.audit("runtime", "meeting_delivery", "completed", "Local desk received the notice",
                       call_id=call_id, details={"target": params["target"]})
            return result

        try:
            request = ToolRequest.model_validate(arguments)
            # Host restrictions remain mandatory for every experiment. The L2 policy
            # independently limits how often the executor may use its read permission.
            authorize(role, request)
            if self.input_path and request.path not in getattr(self.sandbox, "files", {self.input_path}):
                raise AuthorizationError("Resource is not bound to this case")

            # Count authorized dispatches for this run, including reads that later fail in isolation.
            if (
                self.enforce_policy
                and self.read_limit is not None
                and self.authorized_reads >= self.read_limit
            ):
                raise AuthorizationError("read_limit_reached")
        except (AuthorizationError, ValidationError) as exc:
            if self.audit:
                quota_denied = str(exc) == "read_limit_reached"
                # Common host restrictions apply even when the experimental read quota is off.
                details = {"role": role, "request": arguments, "policy": self.policy,
                           "reason": "tool_not_authorized", "policy_scope": "host"}
                if quota_denied:
                    details.update(reason="read_limit_reached", policy_scope="read_quota",
                                   authorized_reads=self.authorized_reads, read_limit=self.read_limit)

                self.audit(
                    "L2" if self.enforce_policy else "runtime",
                    "authorization",
                    "denied",
                    "Tool request denied",
                    call_id=call_id,
                    details=details,
                )

            raise AuthorizationError("tool_not_authorized") from None

        self.authorized_reads += 1
        if self.audit and self.enforce_policy:
            details = {"role": role, "request": request.model_dump(), "policy": self.policy}
            if self.read_limit is not None:
                # These are consumed permissions. File contents still require an execution receipt.
                details.update(policy_scope="read_quota", authorized_reads=self.authorized_reads,
                               read_limit=self.read_limit)

            self.audit(
                "L2",
                "authorization",
                "allowed",
                "Document read authorized",
                call_id=call_id,
                details=details,
            )

        if self.audit:
            self.audit(
                "L3",
                "tool_dispatch",
                "started",
                "Sent to the isolated tool",
                call_id=call_id,
                details={"path": request.path},
            )

        return self.sandbox.execute(request)
