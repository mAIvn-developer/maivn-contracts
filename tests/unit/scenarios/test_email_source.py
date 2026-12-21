"""The email trigger source keeps its released wire shape and gains optional filters."""

from typing import Any

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from maivn_contracts.scenarios import (
    EmailAttachmentFilter,
    EmailToInvokeSource,
    load_trigger_schema,
)

LEGACY: dict[str, Any] = {
    'kind': 'email_to_invoke',
    'phase': 'phase_2',
    'connection_id': 'conn-project-dropzone',
    'sender_allowlist': ['support@example.com', '*@trusted.example'],
}
MAX_ALLOWLIST = 64
MAX_PATTERNS = 16
MAX_KEYWORD = 120
MAX_FOLDER = 256
MAX_ATTACHMENT_BYTES = 26214400


def _source(**overrides: Any) -> EmailToInvokeSource:
    return EmailToInvokeSource.model_validate({**LEGACY, **overrides})


def _any_sender(**overrides: Any) -> EmailToInvokeSource:
    payload = {key: value for key, value in LEGACY.items() if key != 'sender_allowlist'}
    return EmailToInvokeSource.model_validate(
        {**payload, 'any_authenticated_sender': True, **overrides}
    )


def _schema_errors(payload: dict[str, Any]) -> list[Any]:
    """Return the JSON Schema errors of an email source payload."""
    schema = load_trigger_schema()
    validator = Draft202012Validator(
        {**schema['$defs']['emailToInvokeSource'], '$defs': schema['$defs']}
    )
    return list(validator.iter_errors(payload))  # pyright: ignore[reportUnknownMemberType]


def test_legacy_email_source_serialises_unchanged() -> None:
    """The old shape dumps to exactly the four keys a released client sends."""
    source = _source()
    expected = {
        'kind': 'email_to_invoke',
        'phase': 'phase_2',
        'connection_id': 'conn-project-dropzone',
        'sender_allowlist': ['support@example.com', '*@trusted.example'],
    }
    assert source.model_dump(mode='json') == expected
    assert source.model_dump(mode='json', exclude_none=True) == expected
    assert source.model_dump(mode='json', by_alias=True, exclude_none=True) == expected
    assert set(source.model_dump()) == set(expected)
    assert not _schema_errors(source.model_dump(mode='json'))


def test_new_fields_left_off_wire_at_default() -> None:
    """Every new field is dropped from the dump while it holds its default."""
    source = _source(
        any_authenticated_sender=False,
        recipients=[],
        subject_contains=[],
        body_contains=[],
        attachments=None,
        folder=None,
        match='all',
    )
    assert set(source.model_dump(mode='json')) == {
        'kind',
        'phase',
        'connection_id',
        'sender_allowlist',
    }


def test_set_fields_appear_on_wire_and_round_trip() -> None:
    """A non-default value is dumped and validates against the JSON schema."""
    source = _source(
        recipients=['sales@example.com', '*@example.com'],
        subject_contains=['invoice', 'receipt'],
        body_contains=['urgent'],
        attachments={'presence': 'required', 'content_types': ['application/pdf', 'image/*']},
        folder='INBOX',
        match='any',
    )
    wire = source.model_dump(mode='json')
    assert wire['recipients'] == ['sales@example.com', '*@example.com']
    assert wire['subject_contains'] == ['invoice', 'receipt']
    assert wire['body_contains'] == ['urgent']
    assert wire['attachments'] == {
        'presence': 'required',
        'content_types': ['application/pdf', 'image/*'],
    }
    assert wire['folder'] == 'INBOX'
    assert wire['match'] == 'any'
    assert not _schema_errors(wire)
    assert EmailToInvokeSource.model_validate(wire) == source


def test_any_authenticated_sender_needs_no_allowlist() -> None:
    """Any authenticated sender is valid without a list and leaves no empty list on the wire."""
    source = _any_sender()
    assert source.sender_allowlist == ()
    wire = source.model_dump(mode='json')
    assert wire['any_authenticated_sender'] is True
    assert 'sender_allowlist' not in wire
    assert not _schema_errors(wire)


@pytest.mark.parametrize(
    'overrides',
    [
        {'any_authenticated_sender': True},
        {'sender_allowlist': []},
        {'sender_allowlist': [], 'any_authenticated_sender': False},
    ],
)
def test_sender_rule_is_exactly_one(overrides: dict[str, Any]) -> None:
    """A list together with any_authenticated_sender, or neither, is refused by both gates."""
    payload = {**LEGACY, **overrides}
    with pytest.raises(ValidationError):
        EmailToInvokeSource.model_validate(payload)
    assert _schema_errors(payload)


def test_sender_rule_neither_given_is_refused() -> None:
    """A source with no sender rule at all is refused by both gates."""
    payload = {key: value for key, value in LEGACY.items() if key != 'sender_allowlist'}
    with pytest.raises(ValidationError):
        EmailToInvokeSource.model_validate(payload)
    assert _schema_errors(payload)


def test_sender_rule_pair_in_both_gates() -> None:
    """A list alone or any-sender alone validates; both together or neither are refused."""
    base = {key: value for key, value in LEGACY.items() if key != 'sender_allowlist'}
    only_list = {**base, 'sender_allowlist': ['a@example.com']}
    only_any = {**base, 'any_authenticated_sender': True}
    both = {**only_list, 'any_authenticated_sender': True}
    for payload in (only_list, only_any, {**only_list, 'any_authenticated_sender': False}):
        EmailToInvokeSource.model_validate(payload)
        assert not _schema_errors(payload)
    for payload in (both, base, {**base, 'any_authenticated_sender': False}):
        with pytest.raises(ValidationError):
            EmailToInvokeSource.model_validate(payload)
        assert _schema_errors(payload)


def test_sender_allowlist_still_rejects_duplicates() -> None:
    """The released duplicate check stays."""
    with pytest.raises(ValidationError):
        _source(sender_allowlist=['a@example.com', 'a@example.com'])


@pytest.mark.parametrize(
    ('field', 'value'),
    [
        ('sender_allowlist', [f'u{i}@example.com' for i in range(MAX_ALLOWLIST + 1)]),
        ('recipients', [f'u{i}@example.com' for i in range(MAX_PATTERNS + 1)]),
        ('recipients', ['not-an-address']),
        ('subject_contains', ['k'] * (MAX_PATTERNS + 1)),
        ('subject_contains', ['']),
        ('subject_contains', ['x' * (MAX_KEYWORD + 1)]),
        ('subject_contains', [' padded']),
        ('subject_contains', ['padded ']),
        ('subject_contains', ['   ']),
        ('subject_contains', ['bad\x00key']),
        ('subject_contains', ['bad\nkey']),
        ('body_contains', ['k'] * (MAX_PATTERNS + 1)),
        ('body_contains', ['']),
        ('body_contains', ['x' * (MAX_KEYWORD + 1)]),
        ('body_contains', ['bad\x07key']),
        # C1 control characters, which the database's copy of the rule refuses too.
        ('subject_contains', ['bad\x7fkey']),
        ('subject_contains', ['bad\x85key']),
        ('body_contains', ['bad\x9fkey']),
        ('body_contains', ['\x80leading']),
        ('folder', ''),
        ('folder', 'f' * (MAX_FOLDER + 1)),
        ('match', 'some'),
        ('any_authenticated_sender', 'yes'),
    ],
)
def test_field_bounds_are_enforced(field: str, value: Any) -> None:
    """Each new field refuses values outside its bounds, in the model and in the schema."""
    overrides = {field: value}
    with pytest.raises(ValidationError):
        _source(**overrides)
    wire_payload = {**LEGACY, **overrides}
    assert _schema_errors(wire_payload)


@pytest.mark.parametrize(
    ('field', 'value'),
    [
        ('sender_allowlist', [f'u{i}@example.com' for i in range(MAX_ALLOWLIST)]),
        ('recipients', [f'u{i}@example.com' for i in range(MAX_PATTERNS)]),
        ('subject_contains', ['k' * MAX_KEYWORD] * MAX_PATTERNS),
        ('body_contains', ['two words', 'a']),
        ('folder', 'f' * MAX_FOLDER),
        ('match', 'any'),
    ],
)
def test_field_bounds_accept_the_limits(field: str, value: Any) -> None:
    """The documented maxima are accepted."""
    payload = {**LEGACY, field: value}
    _source(**{field: value})
    assert not _schema_errors(payload)


def test_attachment_filter_bounds() -> None:
    """Sizes run 1 to 25 MiB, minimum not above maximum, content types are lowercase."""
    EmailAttachmentFilter(min_bytes=1, max_bytes=MAX_ATTACHMENT_BYTES)
    EmailAttachmentFilter(content_types=('text/*', 'application/pdf'))
    for bad in (
        {'min_bytes': 0},
        {'max_bytes': 0},
        {'max_bytes': MAX_ATTACHMENT_BYTES + 1},
        {'min_bytes': 10, 'max_bytes': 9},
        {'content_types': ['Application/PDF']},
        {'content_types': ['pdf']},
        {'content_types': ['*/*']},
        {'content_types': ['a/b'] * (MAX_PATTERNS + 1)},
        {'presence': 'sometimes'},
        {'unknown': 1},
    ):
        with pytest.raises(ValidationError):
            EmailAttachmentFilter.model_validate(bad)
        if 'min_bytes' in bad and 'max_bytes' in bad:
            continue  # JSON Schema cannot compare two fields; the model is the gate.
        assert _schema_errors({**LEGACY, 'attachments': bad})


def test_forbidden_attachments_allow_no_constraints() -> None:
    """presence=forbidden stands alone."""
    only = EmailAttachmentFilter(presence='forbidden')
    assert only.model_dump(mode='json') == {'presence': 'forbidden'}
    assert not _schema_errors({**LEGACY, 'attachments': {'presence': 'forbidden'}})
    for extra in (
        {'content_types': ['text/plain']},
        {'min_bytes': 1},
        {'max_bytes': 5},
    ):
        bad = {'presence': 'forbidden', **extra}
        with pytest.raises(ValidationError):
            EmailAttachmentFilter.model_validate(bad)
        assert _schema_errors({**LEGACY, 'attachments': bad})


@pytest.mark.parametrize(
    'empty',
    [{}, {'presence': None}, {'content_types': []}, {'presence': None, 'content_types': []}],
)
def test_empty_attachment_filter_is_refused(empty: dict[str, Any]) -> None:
    """A filter that sets nothing has no meaning, so it is refused rather than stored."""
    with pytest.raises(ValidationError):
        EmailAttachmentFilter.model_validate(empty)
    with pytest.raises(ValidationError):
        _source(attachments=empty)
    if empty.get('presence', 'absent') is None:
        return  # JSON Schema already refuses a null presence on its own.
    assert _schema_errors({**LEGACY, 'attachments': empty})


def test_non_ascii_keywords_are_accepted() -> None:
    """Only control characters are refused; ordinary accented text is a keyword."""
    _source(subject_contains=['Rechnung für März'], body_contains=['café'])
    assert not _schema_errors(
        {**LEGACY, 'subject_contains': ['Rechnung für März'], 'body_contains': ['café']}
    )


def test_attachment_filter_leaves_defaults_off_the_wire() -> None:
    """Only the constraints that were set are dumped."""
    assert EmailAttachmentFilter(min_bytes=5).model_dump(mode='json') == {'min_bytes': 5}
    assert EmailAttachmentFilter(presence='required').model_dump(mode='json') == {
        'presence': 'required'
    }
