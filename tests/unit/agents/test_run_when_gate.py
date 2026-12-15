"""The run-when gate and per-member system tools on an immutable agent version.

Both travel inside ``TriggerLaunch.agent_version_snapshot``. A version without a gate
must serialize exactly as before the field existed: its dump feeds the registered
routing population hash, and released clients never see a field they do not know.
"""

# ruff: noqa: D103
from __future__ import annotations

import json
from typing import Any

import jsonschema
import pytest
from pydantic import ValidationError

from maivn_contracts.agents import (
    AgentVersion,
    InvokeAgentSpec,
    InvokeSystemToolsConfig,
    RunWhenChoice,
    RunWhenGate,
    VersionOptions,
    load_agent_version_schema,
    validate_agent_version,
)

_GATE: dict[str, Any] = {
    'question': 'Is this email an invoice?',
    'choices': [
        {'key': 'invoice', 'description': 'A bill or invoice asking for payment'},
        {'key': 'other', 'description': 'Anything else'},
    ],
    'run_when': ['invoice'],
}


def _version(**options: Any) -> dict[str, Any]:
    version: dict[str, Any] = {
        'agent_id': 'agt-mail-sorter',
        'version': 3,
        'execution_mode': 'hosted_only',
        'model': {'response': {'tier': 'balanced'}},
        'instructions': {'kind': 'inline', 'content': 'Route each email.'},
        'tools_snapshot': [],
        'created_at': '2026-11-30T00:00:00Z',
        'created_by': 'user-1',
    }
    if options:
        version['options'] = options
    return version


def _member(**extra: Any) -> dict[str, Any]:
    return {
        'name': 'sorter',
        'tool_ids': [],
        'tools': [],
        'attached_skill_ids': [],
        'use_as_final_output': True,
        'final_tool_ids': [],
        'peer_dependencies': [],
        **extra,
    }


def test_gate_round_trips_through_schema_and_model() -> None:
    version = validate_agent_version(_version(allowed_system_tools=['decide'], run_when=_GATE))
    assert version.options is not None
    assert version.options.run_when == RunWhenGate.model_validate(_GATE)
    dumped = version.model_dump(mode='json', exclude_none=True)
    assert dumped['options']['run_when'] == _GATE
    assert validate_agent_version(dumped) == version


def test_unset_gate_is_omitted_so_old_dumps_stay_byte_identical() -> None:
    options = VersionOptions(reasoning='low', allowed_system_tools=['decide'])
    assert 'run_when' not in options.model_dump()
    assert 'run_when' not in options.model_dump_json()
    version = AgentVersion.model_validate(_version(reasoning='low'))
    assert '"run_when"' not in version.model_dump_json()
    # The same bytes a pre-gate contract produced: every other field still dumps as before.
    assert json.loads(version.model_dump_json())['options'] == {
        'reasoning': 'low',
        'stream_response': None,
        'status_messages': None,
        'force_final_tool': None,
        'sticky_workers': None,
        'targeted_tools': None,
        'max_results': None,
        'allowed_system_tools': None,
    }


@pytest.mark.parametrize(
    ('change', 'message'),
    [
        ({'run_when': ['missing']}, 'declared choices'),
        ({'run_when': ['invoice', 'other']}, 'at least one choice that skips'),
        ({'run_when': ['invoice', 'invoice']}, 'unique'),
        (
            {
                'choices': [
                    {'key': 'a', 'description': 'x'},
                    {'key': 'a', 'description': 'y'},
                ],
                'run_when': ['a'],
            },
            'unique',
        ),
        ({'choices': [{'key': 'invoice', 'description': 'only'}]}, 'at least 2'),
        ({'run_when': []}, 'at least 1'),
        ({'question': ''}, 'at least 1'),
    ],
)
def test_inconsistent_gates_are_refused(change: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        RunWhenGate.model_validate({**_GATE, **change})


def test_schema_refuses_unknown_gate_fields() -> None:
    with pytest.raises(jsonschema.ValidationError):
        validate_agent_version(_version(run_when={**_GATE, 'model': 'x'}))


def test_member_system_tools_survive_a_saved_version() -> None:
    """Per-member system tools reach a deployed roster; the schema used to drop them."""
    member = _member(system_tools_config={'allowed_system_tools': ['decide']})
    payload = {**_version(), 'swarm_roster': True, 'agents_snapshot': [member]}
    version = validate_agent_version(payload)
    assert version.agents_snapshot is not None
    config = version.agents_snapshot[0].system_tools_config
    assert config == InvokeSystemToolsConfig(allowed_system_tools=['decide'])
    dumped = version.model_dump(mode='json', exclude_none=True)
    assert validate_agent_version(dumped) == version


@pytest.mark.parametrize(
    ('definition', 'model'),
    [
        ('versionOptions', VersionOptions),
        ('runWhenGate', RunWhenGate),
        ('runWhenChoice', RunWhenChoice),
        ('invokeAgentSpec', InvokeAgentSpec),
        ('invokeSystemToolsConfig', InvokeSystemToolsConfig),
    ],
)
def test_models_and_schema_definitions_agree_field_for_field(
    definition: str, model: type[Any]
) -> None:
    schema = load_agent_version_schema()['$defs'][definition]
    assert set(schema['properties']) == set(model.model_fields)
    assert schema['additionalProperties'] is False
