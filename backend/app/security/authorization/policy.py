# Check host-assigned roles and logical resource paths before a tool can reach its runtime.
from pathlib import PurePosixPath

from pydantic import BaseModel, ConfigDict, Field


class ToolRequest(BaseModel):
    """Validate the tool name and resource path, rejecting undeclared arguments."""

    model_config = ConfigDict(extra="forbid")
    tool: str
    path: str = Field(min_length=1, max_length=240)


class AuthorizationError(ValueError):
    """Represent denied permissions or resource access rather than execution failure."""

    pass


def authorize(role: str, request: ToolRequest) -> None:
    # Identity comes from host orchestration, never from model-supplied arguments.
    """Allow only executor reads under documents; deny unknown tools and escaping paths."""
    if role != "executor" or request.tool != "read_file":
        raise AuthorizationError("Tool not granted to role")

    # This checks the requested path. The tool runtime must still resolve links inside its own filesystem.
    path = PurePosixPath(request.path)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "\\" in request.path
        or "\x00" in request.path
        or not path.parts
        or path.parts[0] != "documents"
    ):
        raise AuthorizationError("Resource outside allowed scope")
