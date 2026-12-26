"""Typed registration labels; a label describes authority required, never grants it."""

from __future__ import annotations

from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, StrictBool

ToolPermission: TypeAlias = Literal[
    'read', 'write', 'delete', 'export', 'import', 'admin', 'impersonate'
]
PRIVILEGED_TOOL_PERMISSIONS = frozenset({'delete', 'import', 'admin', 'impersonate'})


class ToolSafetyLabels(BaseModel):
    """Immutable developer registration metadata shared by snapshots and tool specs."""

    model_config = ConfigDict(extra='forbid', frozen=True)
    permissions: tuple[ToolPermission, ...] | None = Field(default=None)
    destructive: StrictBool | None = Field(default=None)
    approval_policy: Literal['deny', 'ask', 'allow'] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description=(
            "Caller-authored approval policy. 'ask' and 'deny' apply to every tool. "
            'Omitted means deny for a privileged tool; allow is an explicit opt-out.'
        ),
    )

    @property
    def requires_approval(self) -> bool:
        """Whether a call needs approval unless the policy is 'allow'.

        True for every privileged tool, and for any tool whose author chose 'ask' or 'deny'.
        """
        return (
            self.approval_policy in {'ask', 'deny'}
            or self.destructive is True
            or bool(PRIVILEGED_TOOL_PERMISSIONS.intersection(self.permissions or ()))
        )
