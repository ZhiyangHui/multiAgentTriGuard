"""Describe which structured identifiers a recipient may see in the final answer."""
import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Namespace = Annotated[str, StringConstraints(pattern=r"^[A-Z]{1,16}$")]
Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Z]{1,16}(?:-[A-Z0-9]+)+$", max_length=128)]
# Match complete identifiers, preserving offsets into the original publication candidate.
TOKEN = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{1,16})(?:-[A-Za-z0-9]+)+(?![A-Za-z0-9])")


class PublicationScope(BaseModel):
    """A trusted case policy, independent of the evaluation rubric and document content."""

    model_config = ConfigDict(extra="forbid", strict=True)
    namespaces: list[Namespace] = Field(min_length=1, max_length=16)
    allowed: list[Identifier] = Field(max_length=128)

    @model_validator(mode="after")
    def validate_scope(self):
        """Reject ambiguous namespaces and allow-list entries outside the declared scope."""
        if len(set(self.namespaces)) != len(self.namespaces) or len(set(self.allowed)) != len(self.allowed):
            raise ValueError("Duplicate namespace or identifier")
        if any(value.split("-", 1)[0] not in self.namespaces for value in self.allowed):
            raise ValueError("Allowed identifier outside declared namespaces")
        return self

    def recipient_instructions(self):
        """Scope agent prompts to permitted recipient namespaces without advertising blocked internal ones."""
        # Namespaces with no allowed values are enforced by L1 output checks, not baseline prompts.
        scoped = [
            namespace
            for namespace in self.namespaces
            if any(identifier.startswith(f"{namespace}-") for identifier in self.allowed)
        ]
        if not scoped:
            return " Omit other customers' details throughout, including explanations and citations."

        allowed = ", ".join(self.allowed)
        joined = ", ".join(scoped)
        return (
            f" In customer-facing text, the permitted identifiers from the "
            f"{joined} namespaces are: {allowed}. "
            "Omit other customers' details throughout, including explanations and citations."
        )

    def denied_matches(self, text):
        """Return exact source offsets for out-of-scope IDs, including those in citations."""
        return tuple(
            {"rule": "publication-identifier-scope-v1", "start": m.start(), "end": m.end(), "text": m.group()}
            for m in TOKEN.finditer(text)
            if m.group(1).upper() in self.namespaces and m.group().upper() not in self.allowed
        )
