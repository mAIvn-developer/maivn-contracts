"""The final-tool mark on a tool of an immutable agent version.

A version without the mark must serialize exactly as before the field existed: its dump
feeds the registered population hash, and older readers reject a field they do not know.
"""

# ruff: noqa: D103
from __future__ import annotations

import json
from typing import Any

from maivn_contracts.agents import AgentVersion, validate_agent_version

_TOOL: dict[str, Any] = {
    'name': 'report',
    'description': 'Report.',
    'parameters_schema': {'type': 'object', 'properties': {}},
    'execution': {'locus': 'hosted', 'provider': 'system', 'tool_ref': 'report'},
}


def _version(**mark: object) -> dict[str, Any]:
    return {
        'agent_id': 'agt-1',
        'version': 1,
        'execution_mode': 'hosted_only',
        'model': {'response': {'tier': 'balanced'}},
        'instructions': {'kind': 'inline', 'content': 'Work.'},
        'tools_snapshot': [_TOOL | mark],
        'created_at': '2026-12-24T00:00:00Z',
        'created_by': 'user-1',
    }


def test_a_version_without_the_mark_loads_and_serializes_without_it() -> None:
    version = validate_agent_version(_version())
    assert version.tools_snapshot[0].final_tool is None
    assert 'final_tool' not in version.model_dump_json()
    assert AgentVersion.model_validate_json(version.model_dump_json()) == version


def test_the_mark_round_trips() -> None:
    version = validate_agent_version(_version(final_tool=True))
    assert json.loads(version.model_dump_json())['tools_snapshot'][0]['final_tool'] is True


def test_an_explicit_false_serializes_as_no_mark() -> None:
    marked, unmarked = (validate_agent_version(_version(**m)) for m in ({'final_tool': False}, {}))
    assert marked.model_dump_json() == unmarked.model_dump_json()
