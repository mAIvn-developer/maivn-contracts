"""The optional approval label is an exact answer, never a guessed affirmative."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from maivn_contracts.tools import ToolArgumentDependency


def _configured(choices: object, label: object) -> ToolArgumentDependency:
    return ToolArgumentDependency.model_validate(
        {
            'arg_name': 'decision',
            'response_schema': {'type': 'string', 'enum': choices},
            'approval_choice': label,
        }
    )


def test_legacy_list_is_input_only_and_does_not_change_its_wire_shape() -> None:
    """Keep existing choice payloads as plain input."""
    item = ToolArgumentDependency(
        arg_name='decision', response_schema={'type': 'string', 'enum': ['Yes', 'No']}
    )
    assert not item.matches_approval_choice('Yes')
    assert not item.matches_approval_choice(answer=True)
    assert 'approval_choice' not in item.model_dump(mode='json')
    assert 'approval_choice' not in item.model_dump_json()


def test_only_the_named_label_matches_exactly() -> None:
    """Match the configured choice verbatim."""
    item = _configured(['Send now', 'Save draft', 'Cancel'], 'Send now')
    assert item.matches_approval_choice('Send now')
    for value in (
        'Send now ',
        'send now',
        'Save draft',
        'Cancel',
        'Yes',
        True,
        1,
        None,
        ['Send now'],
    ):
        assert not item.matches_approval_choice(value)
    assert ToolArgumentDependency.model_validate_json(item.model_dump_json()) == item
    assert item.model_dump()['approval_choice'] == 'Send now'


@pytest.mark.parametrize(
    ('choices', 'label'),
    [
        ([], 'Yes'),
        (['Yes'], 'Yes'),
        (['Yes', 'No'], 'yes'),
        (['Yes', 'No'], ' Yes '),
        (['Yes', 'Yes'], 'Yes'),
        (['Yes', ' YES '], 'Yes'),
        (['Å', 'A\u030a'], 'Å'),
        (['', 'No'], ''),
        ([' ', 'No'], ' '),
        (['Yes', True], 'Yes'),
        (['Yes', 'No'], True),
        ('Yes', 'Yes'),
    ],
)
def test_rejects_ambiguous_or_missing_labels(choices: object, label: object) -> None:
    """Reject an approval that is absent, ambiguous, or has the wrong type."""
    with pytest.raises(ValidationError):
        _configured(choices, label)


def test_an_approval_label_needs_a_string_list() -> None:
    """Allow labels only on lists of string options."""
    for schema in ({}, {'type': 'string'}, {'type': 'boolean', 'enum': ['Yes', 'No']}):
        with pytest.raises(ValidationError):
            ToolArgumentDependency.model_validate(
                {'arg_name': 'decision', 'response_schema': schema, 'approval_choice': 'Yes'}
            )


def test_changed_options_are_checked_again_before_a_match() -> None:
    """Recheck membership after the available answers change."""
    item = _configured(['Send', 'Cancel'], 'Send')
    item.response_schema['enum'] = ['Send']
    assert not item.matches_approval_choice('Send')
    item.response_schema['enum'] = ['Other', 'Cancel']
    assert not item.matches_approval_choice('Send')
    item.response_schema['enum'] = ['Send', 'Send ']
    assert not item.matches_approval_choice('Send')
