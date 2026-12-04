# Return editable JSON paths for rejected manifests without returning the uploaded material.
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, TypeAdapter, ValidationError

from backend.app.evaluation.cases import Identifier, MeetingNoticeRule

# Only a validated identifier can accompany an error. A malformed ID might contain source text.
case_identifier = TypeAdapter(Identifier)


class FieldIssue(BaseModel):
    """Describe a schema failure using its machine-readable code and submitted JSON path."""

    code: str
    path: list[str | int]
    case_id: str | None = None


class ValidationProblems(BaseModel):
    """Keep the text expected by existing clients alongside the individual field errors."""

    detail: str
    issues: list[FieldIssue]


def case_at_path(body, path):
    """Follow only the known envelope and case index, never arbitrary source fields."""
    container = body
    for key in ("plan", "manifest"):
        if path[:1] == [key] and isinstance(container, dict):
            container = container.get(key)
            path = path[1:]

    if len(path) < 2 or path[0] != "cases" or not isinstance(path[1], int):
        return None, path

    rows = container.get("cases") if isinstance(container, dict) else None
    index = path[1]
    if not isinstance(rows, list) or not 0 <= index < len(rows):
        return None, path

    row = rows[index]
    return row if isinstance(row, dict) else None, path[2:]


def validation_problems(exc: RequestValidationError) -> ValidationProblems:
    """Locate each failure in the original file, including errors inside a batch save request."""
    issues = []
    descriptions = []

    for error in exc.errors():
        path = list(error["loc"][1:])
        case, relative = case_at_path(exc.body, path)
        case_id = None
        if case:
            try:
                case_id = case_identifier.validate_python(case.get("case_id"))
            except ValidationError:
                # The case index still identifies a row with a missing or malformed ID.
                pass

        if case and relative[:1] == ["output_rule"] and relative[1:2] in (
            ["short-answer"], ["meeting-notice"],
        ):
            # Pydantic tries both output rule models. Show the fields for the submitted rule,
            # and remove the internal model name because it does not exist in the JSON file.
            rule = case.get("output_rule")
            meeting = isinstance(rule, dict) and bool(rule.keys() & MeetingNoticeRule.model_fields.keys())
            if relative[1] != ("meeting-notice" if meeting else "short-answer"):
                continue

            del path[len(path) - len(relative) + 1]

        issue = FieldIssue(code=error["type"], path=path, case_id=case_id)
        issues.append(issue)

        label = ".".join(map(str, path)) or "manifest"
        if case_id:
            label = f"{case_id} ({label})"
        descriptions.append(f"{label}: {error['msg']}")

    return ValidationProblems(detail=" | ".join(descriptions), issues=issues)


class CaseRoute(APIRoute):
    """Use the same diagnostic format during preview, case launch and batch submission."""

    def get_route_handler(self):
        """Handle only request parsing errors, before a route can register or queue work."""
        original = super().get_route_handler()

        async def handle(request):
            """Preserve normal route responses and avoid exposing Pydantic's raw input."""
            try:
                return await original(request)
            except RequestValidationError as exc:
                problems = validation_problems(exc)
                return JSONResponse(status_code=422, content=problems.model_dump())

        return handle
