"""Value-free wire models for POST /v1/document-adjustments."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr

from maivn_contracts.messages.model import (
    Attachment,  # noqa: TC001 - Pydantic resolves nested models at runtime.
    Message,  # noqa: TC001
)


class _AdjustmentModel(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, hide_input_in_errors=True)


class AdjustedDocumentPage(_AdjustmentModel):
    """Per-page outline, skew, and coarse orientation outcome."""

    page: int = Field(ge=1)
    kind: Literal['none', 'deskew', 'quad', 'quad_full', 'crease'] = 'none'
    skew_degrees: float = 0.0
    rotation_degrees: Literal[0, 90, 180, 270] = 0
    reason: str = ''


class AdjustedDocumentItem(_AdjustmentModel):
    """One visual attachment and its pre-run adjustment outcome."""

    message_index: int | None = Field(default=None, ge=0)
    attachment_index: int | None = Field(default=None, ge=0)
    attachment_id: str = Field(min_length=1)
    filename: str = Field(min_length=1, max_length=255)
    status: Literal['adjusted', 'unchanged', 'skipped', 'failed']
    media_type: str = Field(min_length=1)
    adjusted_base64: str | None = Field(default=None, repr=False)
    sha256: str | None = None
    pages: list[AdjustedDocumentPage] = Field(default_factory=list)
    reason: str | None = None


class DocumentAdjustmentRequest(_AdjustmentModel):
    """Pre-run document outline, skew, and tilt adjustment request (enabled by default)."""

    prompt: (
        StrictStr | Message | Annotated[list[Message], Field(min_length=1, max_length=128)] | None
    ) = Field(default=None, repr=False)
    attachments: list[Attachment] = Field(default_factory=list, max_length=32, repr=False)
    enabled: StrictBool = Field(
        default=True,
        description='Run automatic document outline, skew, and tilt adjustment (on by default).',
    )


class DocumentAdjustmentResponse(_AdjustmentModel):
    """Pre-run adjusted attachments and optional ready-to-invoke message copies."""

    enabled: bool = True
    adjusted_count: int = Field(default=0, ge=0)
    items: list[AdjustedDocumentItem] = Field(default_factory=list)
    adjusted_request: list[Message] | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        repr=False,
    )
    adjusted_attachments: list[Attachment] | None = Field(
        default=None,
        max_length=32,
        repr=False,
    )
