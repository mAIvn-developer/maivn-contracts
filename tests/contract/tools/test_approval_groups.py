"""Only declared SDK actions can share a decision. Old registrations stay byte compatible."""

import pytest
from jsonschema.exceptions import ValidationError as SchemaError
from pydantic import ValidationError

from maivn_contracts.tools import FunctionToolSpec, validate_tool_spec


def _action(**values: object) -> dict[str, object]:
    return {
        'tool_id': 'send',
        'kind': 'function',
        'namespace': 'sdk',
        'version': 'v1',
        'timeout_ms': 3000,
        'idempotency': 'non_idempotent',
        'name': 'send',
        'description': 'Deliver a message.',
        'input_schema': {'type': 'object'},
        'approval_policy': 'ask',
        **values,
    }


def test_group_is_optional_and_keeps_an_individual_registration_unchanged() -> None:
    """Leave the new field out unless the author selected a group."""
    original = FunctionToolSpec.model_validate(_action())
    assert 'approval_group' not in original.model_dump(mode='json')
    configured = _action(approval_group='delivery')
    assert FunctionToolSpec.model_validate(configured).approval_group == 'delivery'
    assert validate_tool_spec(configured) == FunctionToolSpec.model_validate(configured)


@pytest.mark.parametrize(
    'patch',
    [
        {'namespace': 'hosted'},
        {'approval_policy': 'allow'},
        {'approval_policy': 'deny'},
        {'model_constructor': True},
        {'approval_group': ' '},
        {'approval_group': True},
        {
            'interrupt_dependencies': [
                {
                    'arg_name': 'choice',
                    'response_schema': {'type': 'string', 'enum': ['Act', 'Wait']},
                    'approval_choice': 'Act',
                }
            ]
        },
    ],
)
def test_group_cannot_replace_a_different_kind_of_decision(patch: dict[str, object]) -> None:
    """Reject mixed policy declarations before any tool can start."""
    proposed = {**_action(approval_group='delivery'), **patch}
    with pytest.raises(ValidationError):
        FunctionToolSpec.model_validate(proposed)
    with pytest.raises(SchemaError):
        validate_tool_spec(proposed)
