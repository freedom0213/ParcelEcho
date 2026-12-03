from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

VersionNumber = Annotated[int, Field(ge=1)]


class TemplateView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    label: str
    active_version: int
    activated_at: str
    activated_by: int | None


class VersionView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: int
    content: str
    created_at: str
    created_by: int | None
    published_at: str | None
    published_by: int | None


class DraftRequest(BaseModel):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class DraftResult(BaseModel):
    version: VersionView
    reused: bool


class ActivationRequest(BaseModel):
    version: VersionNumber
    expected_active_version: VersionNumber


class PreviewRequest(BaseModel):
    version: VersionNumber
    sample: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
    facts: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2500)] = ""


class PreviewResult(BaseModel):
    key: str
    version: int
    model: str
    output: str
