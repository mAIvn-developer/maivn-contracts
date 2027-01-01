"""Common decision for a registered action on either side of a run."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    from maivn_contracts.tools.authorization import ToolSafetyLabels

REVIEW_HEADER = 'X-Maivn-Action-Review'
REVIEW_VERSION = 'exact-v1'
REVIEW_OUTCOME_HEADER = 'X-Maivn-Review-Outcome'
REVIEW_LIMIT = 3


def review_surface(
    tools: Iterable[tuple[str, ToolSafetyLabels, bool, bool]], *, active: bool = False
) -> tuple[bool, tuple[str, ...]]:
    """Only explicit approvals activate the rule. Never infer intent from a question's type."""
    missing: set[str] = set()
    for identifier, labels, constructor, named_review in tools:
        policy = labels.approval_policy
        if named_review or policy == 'ask':
            active = True
            continue
        # An explicit opt-out covers only that tool. A denied call is never dispatched.
        if policy in ('deny', 'allow'):
            continue
        if not labels.requires_approval and (constructor or labels.permissions == ('read',)):
            continue
        missing.add(identifier)
    return active, tuple(sorted(missing)) if active else ()
