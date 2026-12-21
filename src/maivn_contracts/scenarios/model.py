"""Hand-authored Pydantic models for scenario and trigger contracts."""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING, Annotated, Any, Literal, TypeAlias, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StrictBool,
    StrictInt,
    StrictStr,
    field_serializer,
    field_validator,
    model_serializer,
    model_validator,
)

from maivn_contracts.artifacts.model import (
    ArtifactCustody,
    ArtifactKind,
    MimeType,
    OpaqueTokenId,
    is_mime_type_valid_for_artifact_kind,
)
from maivn_contracts.scenarios._cron import validate_cron_expression
from maivn_contracts.scenarios.connection_selectors import (
    ConnectionEventSelector,
    selector_supports_event,
)

if TYPE_CHECKING:
    from maivn_contracts.agents import AgentVersion, MessageBinding
    from maivn_contracts.flows import FlowGraph

PhaseOne: TypeAlias = Literal['phase_1']
PhaseTwo: TypeAlias = Literal['phase_2']
PhaseThree: TypeAlias = Literal['phase_3']
PhaseFour: TypeAlias = Literal['phase_4']
ChainedEventType: TypeAlias = Literal['session.completed', 'tool.dispatch_completed']
MemoryRecordKind: TypeAlias = Literal['skill', 'insight', 'resource_pointer', 'thread_message']
DataPlaneEventOperation: TypeAlias = Literal['inserted', 'updated']
SLAFireWhen: TypeAlias = Literal['condition_met', 'condition_missing']
StorageObjectKind: TypeAlias = Literal['source', 'artifact']
TriggerStatus: TypeAlias = Literal['enabled', 'paused', 'disabled']
TriggerPriority: TypeAlias = Literal['interactive', 'triggered', 'retry']
TriggerFireStatus: TypeAlias = Literal['pending', 'claimed', 'completed', 'failed', 'dead']
TriggerInvocationStatus: TypeAlias = Literal['completed', 'failed', 'dead']
TriggerOutcome: TypeAlias = Literal['success', 'failure', 'escalation']
BackoffStrategy: TypeAlias = Literal['fixed', 'exponential']
PositiveStrictInt: TypeAlias = Annotated[int, Field(ge=1, strict=True)]
NonNegativeStrictInt: TypeAlias = Annotated[int, Field(ge=0, strict=True)]
CoordinateValue: TypeAlias = int | float
EmailSenderPattern: TypeAlias = Annotated[
    StrictStr,
    Field(
        min_length=3,
        max_length=254,
        pattern=r"^(?:[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}|\*)@"
        r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+'
        r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$',
    ),
]


# Recipients use the same address grammar as senders.
EmailRecipientPattern: TypeAlias = EmailSenderPattern
# A keyword is trimmed and holds no control characters (C0, DEL or C1, as the database
# refuses), so the stored value is what is compared.
EmailKeyword: TypeAlias = Annotated[
    StrictStr,
    Field(
        min_length=1,
        max_length=120,
        pattern=r'^[^\s\x00-\x1f\x7f-\x9f](?:[^\x00-\x1f\x7f-\x9f]*[^\s\x00-\x1f\x7f-\x9f])?$',
    ),
]
EmailContentType: TypeAlias = Annotated[
    StrictStr,
    Field(
        min_length=3,
        max_length=255,
        pattern=r'^[a-z0-9][a-z0-9!#$&^_.+-]{0,126}/(?:[a-z0-9][a-z0-9!#$&^_.+-]{0,126}|\*)$',
    ),
]
EmailAttachmentBytes: TypeAlias = Annotated[int, Field(ge=1, le=26214400, strict=True)]
EmailAttachmentPresence: TypeAlias = Literal['required', 'forbidden']
EmailMatchMode: TypeAlias = Literal['all', 'any']


class _ScheduleSelectorError(ValueError):
    """Raised when a schedule source has zero or multiple selectors."""

    def __init__(self) -> None:
        """Build the invalid schedule selector error."""
        message = 'Exactly one of cron or interval_seconds must be set'
        super().__init__(message)


class _LegacyExternalToolSnapshotError(ValueError):
    """Raised when a launch would guess missing external tool dispatch metadata."""

    def __init__(self) -> None:
        """Build the fail-closed legacy external snapshot error."""
        message = 'legacy_external_tool_snapshot_incomplete'
        super().__init__(message)


class _DuplicateEmailSenderError(ValueError):
    """Raised when an email trigger repeats a sender selector."""

    def __init__(self) -> None:
        """Build the duplicate sender-selector error."""
        message = 'sender_allowlist entries must be distinct'
        super().__init__(message)


class _EmailSenderRuleError(ValueError):
    """Raised when an email trigger does not pick exactly one sender rule."""

    def __init__(self) -> None:
        """Build the sender-rule error."""
        message = 'Use exactly one of a non-empty sender_allowlist or any_authenticated_sender'
        super().__init__(message)


class _EmailAttachmentRangeError(ValueError):
    """Raised when an attachment filter has a minimum above its maximum."""

    def __init__(self) -> None:
        """Build the attachment size-range error."""
        message = 'min_bytes must not be above max_bytes'
        super().__init__(message)


class _EmailForbiddenAttachmentError(ValueError):
    """Raised when a forbidden-attachment filter also sets constraints."""

    def __init__(self) -> None:
        """Build the forbidden-attachment error."""
        message = 'presence forbidden allows no other attachment field'
        super().__init__(message)


class _EmailEmptyAttachmentFilterError(ValueError):
    """Raised when an attachment filter sets neither presence nor any constraint."""

    def __init__(self) -> None:
        """Build the empty-attachment-filter error."""
        message = 'an attachment filter needs presence or at least one constraint; omit it instead'
        super().__init__(message)


class ScheduleSource(BaseModel):
    """Phase 1 schedule trigger source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['schedule'] = Field(..., description='Trigger source kind.')
    phase: PhaseOne = Field(..., description='Phase note for this source kind.')
    cron: StrictStr | None = Field(
        default=None,
        min_length=1,
        description='Cron expression for scheduled firing.',
    )
    interval_seconds: PositiveStrictInt | None = Field(
        default=None,
        le=31536000,
        description='Fixed interval in seconds for scheduled firing.',
    )
    jitter_seconds: NonNegativeStrictInt = Field(
        default=60,
        le=3600,
        description='Creation-time jitter window in seconds.',
    )

    @field_validator('cron')
    @classmethod
    def _validate_cron(cls, value: str | None) -> str | None:
        if value is not None:
            validate_cron_expression(value)
        return value

    @model_validator(mode='after')
    def _validate_exactly_one_schedule(self) -> ScheduleSource:
        has_cron = self.cron is not None
        has_interval = self.interval_seconds is not None
        if has_cron == has_interval:
            raise _ScheduleSelectorError
        return self


class WebhookSource(BaseModel):
    """Phase 1 inbound webhook trigger source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['webhook'] = Field(..., description='Trigger source kind.')
    phase: PhaseOne = Field(..., description='Phase note for this source kind.')
    secret_ref: StrictStr = Field(
        ...,
        min_length=1,
        pattern=r'^vault://',
        description='Vault reference for the inbound webhook HMAC secret.',
    )


class ManualSource(BaseModel):
    """Phase 1 manual trigger source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['manual'] = Field(..., description='Trigger source kind.')
    phase: PhaseOne = Field(..., description='Phase note for this source kind.')


class ChainedEventSource(BaseModel):
    """Phase 3 same-project canonical completion-event source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['chained_event'] = Field(..., description='Trigger source kind.')
    phase: PhaseThree = Field(..., description='Phase note for this source kind.')
    event_type: ChainedEventType = Field(
        ...,
        description='Canonical completion event that can admit the child trigger.',
    )
    origin_trigger_id: StrictStr | None = Field(
        default=None,
        min_length=1,
        description='Optional same-project upstream trigger selector.',
    )


class ExternalConnectionEventSource(BaseModel):
    """Phase 2 same-project normalized external connection event source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['external_connection_event'] = Field(..., description='Trigger source kind.')
    phase: PhaseTwo = Field(..., description='Phase note for this source kind.')
    connection_id: StrictStr = Field(
        ...,
        min_length=1,
        max_length=200,
        pattern=r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$',
        description='Opaque same-project connection selector.',
    )
    event_type: StrictStr = Field(
        ...,
        min_length=1,
        max_length=128,
        pattern=r'^[a-z][a-z0-9_.-]{0,127}$',
        description='Normalized provider event machine identifier.',
    )
    table: StrictStr | None = Field(
        default=None,
        pattern=r'^[A-Za-z_][A-Za-z0-9_$]{0,62}\.[A-Za-z_][A-Za-z0-9_$]{0,62}$',
        description='Optional exact schema-qualified table in the developer-owned database.',
    )

    selector: ConnectionEventSelector | None = Field(
        default=None,
        description='Optional typed preset predicate applied alongside the user filter.',
    )

    @model_validator(mode='after')
    def _validate_selector(self) -> ExternalConnectionEventSource:
        if self.selector is not None:
            if self.table is not None:
                message = 'table and selector are mutually exclusive'
                raise ValueError(message)
            if not selector_supports_event(self.selector, self.event_type):
                message = 'selector fields are incompatible with event_type'
                raise ValueError(message)
        return self

    @model_serializer(mode='wrap')
    def serialize_source(self, handler: SerializerFunctionWrapHandler):  # noqa: ANN201
        """Keep absent selectors out of existing connection wire payloads."""
        # A return annotation replaces the typed serialization schema with a generic dict.
        result = cast('dict[str, Any]', handler(self))
        if self.table is None:
            result.pop('table', None)
        if self.selector is None:
            result.pop('selector', None)
        return result


class EmailAttachmentFilter(BaseModel):
    """Attachment rule of an email trigger; constraints without presence mean required."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    presence: EmailAttachmentPresence | None = Field(
        default=None,
        description='Whether the email must carry at least one matching attachment or none.',
    )
    content_types: tuple[EmailContentType, ...] = Field(
        default=(),
        max_length=16,
        description='Lowercase type/subtype or type/* values; any one is enough.',
    )
    min_bytes: EmailAttachmentBytes | None = Field(
        default=None,
        description='Smallest accepted attachment size in bytes.',
    )
    max_bytes: EmailAttachmentBytes | None = Field(
        default=None,
        description='Largest accepted attachment size in bytes.',
    )

    @model_validator(mode='after')
    def _validate_constraints(self) -> EmailAttachmentFilter:
        has_constraint = bool(self.content_types) or (
            self.min_bytes is not None or self.max_bytes is not None
        )
        if self.presence is None and not has_constraint:
            raise _EmailEmptyAttachmentFilterError
        if self.presence == 'forbidden' and has_constraint:
            raise _EmailForbiddenAttachmentError
        if (
            self.min_bytes is not None
            and self.max_bytes is not None
            and self.min_bytes > self.max_bytes
        ):
            raise _EmailAttachmentRangeError
        return self

    @model_serializer(mode='wrap')
    def serialize_filter(self, handler: SerializerFunctionWrapHandler):  # noqa: ANN201
        """Keep unset constraints off the wire."""
        # A return annotation replaces the typed serialization schema with a generic dict.
        result = cast('dict[str, Any]', handler(self))
        if self.presence is None:
            result.pop('presence', None)
        if not self.content_types:
            result.pop('content_types', None)
        if self.min_bytes is None:
            result.pop('min_bytes', None)
        if self.max_bytes is None:
            result.pop('max_bytes', None)
        return result


class EmailToInvokeSource(BaseModel):
    """Phase 2 same-project email source: drop-zone, forwarding or connected mailbox."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['email_to_invoke'] = Field(..., description='Trigger source kind.')
    phase: PhaseTwo = Field(..., description='Phase note for this source kind.')
    connection_id: StrictStr = Field(
        ...,
        min_length=1,
        max_length=200,
        pattern=r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$',
        description='Opaque same-project email connection selector.',
    )
    sender_allowlist: tuple[EmailSenderPattern, ...] = Field(
        default=(),
        max_length=64,
        description=(
            'Lowercase exact sender mailboxes or whole-domain wildcards '
            'authorized to fire this trigger.'
        ),
    )
    any_authenticated_sender: StrictBool = Field(
        default=False,
        description='Accept any sender whose mail passes DMARC instead of an allowlist.',
    )
    recipients: tuple[EmailRecipientPattern, ...] = Field(
        default=(),
        max_length=16,
        description='Visible To, Cc or delivered-to address patterns; any one is enough.',
    )
    subject_contains: tuple[EmailKeyword, ...] = Field(
        default=(),
        max_length=16,
        description='Subject keywords compared case-insensitively; any one is enough.',
    )
    body_contains: tuple[EmailKeyword, ...] = Field(
        default=(),
        max_length=16,
        description='Body keywords compared case-insensitively; any one is enough.',
    )
    attachments: EmailAttachmentFilter | None = Field(
        default=None,
        description='Optional attachment rule.',
    )
    folder: StrictStr | None = Field(
        default=None,
        min_length=1,
        max_length=256,
        description='Provider folder or label id; mailbox connections only.',
    )
    match: EmailMatchMode = Field(
        default='all',
        description='Whether every set condition group or any one of them must match.',
    )

    @model_validator(mode='after')
    def _validate_senders(self) -> EmailToInvokeSource:
        if len(set(self.sender_allowlist)) != len(self.sender_allowlist):
            raise _DuplicateEmailSenderError
        # The sender rule decides who may spend the quota, so it is exactly one of the two.
        if bool(self.sender_allowlist) == self.any_authenticated_sender:
            raise _EmailSenderRuleError
        return self

    @model_serializer(mode='wrap')
    def serialize_source(self, handler: SerializerFunctionWrapHandler):  # noqa: ANN201
        """Keep default-valued fields off the wire so released clients see the old shape."""
        # A return annotation replaces the typed serialization schema with a generic dict.
        result = cast('dict[str, Any]', handler(self))
        if not self.sender_allowlist:
            result.pop('sender_allowlist', None)
        if not self.any_authenticated_sender:
            result.pop('any_authenticated_sender', None)
        for name in ('recipients', 'subject_contains', 'body_contains'):
            if not getattr(self, name):
                result.pop(name, None)
        if self.attachments is None:
            result.pop('attachments', None)
        if self.folder is None:
            result.pop('folder', None)
        if self.match == 'all':
            result.pop('match', None)
        return result


class SLATimerSource(BaseModel):
    """Phase 4 durable named-condition SLA timer source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['sla_timer'] = Field(..., description='Trigger source kind.')
    phase: PhaseFour = Field(..., description='Phase note for this source kind.')
    condition: StrictStr = Field(
        ...,
        min_length=1,
        max_length=128,
        pattern=r'^[a-z][a-z0-9_.-]{0,127}$',
        description='Named condition machine identifier.',
    )
    fire_when: SLAFireWhen = Field(
        ...,
        description='Whether an on-time condition or its absence owes a fire.',
    )
    deadline_seconds: PositiveStrictInt = Field(
        ...,
        le=31536000,
        description='Seconds from arm time to the condition deadline.',
    )


class MemoryEventSource(BaseModel):
    """Phase 3 same-project durable memory-record change source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['memory_event'] = Field(..., description='Trigger source kind.')
    phase: PhaseThree = Field(..., description='Phase note for this source kind.')
    record_kind: MemoryRecordKind = Field(
        ...,
        description='Durable memory record kind or canonical new-thread-message source.',
    )
    operation: DataPlaneEventOperation = Field(..., description='Durable write operation.')


class StorageEventSource(BaseModel):
    """Phase 3 same-project private resource-object upload source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['storage_event'] = Field(..., description='Trigger source kind.')
    phase: PhaseThree = Field(..., description='Phase note for this source kind.')
    bucket: Literal['memory-resources'] = Field(..., description='Private resource bucket.')
    object_kind: StorageObjectKind = Field(..., description='Canonical resource object kind.')
    operation: DataPlaneEventOperation = Field(..., description='Storage write operation.')


class FireTriggerToolSource(BaseModel):
    """Phase 4 same-project server-resident fire-trigger tool source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['fire_trigger_tool'] = Field(..., description='Trigger source kind.')
    phase: PhaseFour = Field(..., description='Phase note for this source kind.')


class ReplyConversationSource(BaseModel):
    """Phase 4 database-owned conversation continuation source."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['reply_conversation'] = Field(..., description='Trigger source kind.')
    phase: PhaseFour = Field(..., description='Phase note for this source kind.')


TriggerSource: TypeAlias = Annotated[
    ScheduleSource
    | WebhookSource
    | ManualSource
    | ChainedEventSource
    | ExternalConnectionEventSource
    | EmailToInvokeSource
    | SLATimerSource
    | MemoryEventSource
    | StorageEventSource
    | ReplyConversationSource
    | FireTriggerToolSource,
    Field(discriminator='kind'),
]


class TriggerAgentBinding(BaseModel):
    """Agent target for a trigger definition."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    agent_id: StrictStr = Field(..., min_length=1, description='Agent identity to invoke.')
    version: PositiveStrictInt | Literal['latest'] = Field(
        ...,
        description='Immutable agent version number or latest for fire-time resolution.',
    )


class RetryPolicy(BaseModel):
    """Bounded launcher retry policy."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    max_attempts: NonNegativeStrictInt = Field(
        default=3,
        le=10,
        description='Maximum launcher retry attempts before dead-letter handling.',
    )
    initial_delay_seconds: PositiveStrictInt = Field(
        default=30,
        le=3600,
        description='Initial retry delay in seconds.',
    )
    max_delay_seconds: PositiveStrictInt = Field(
        default=3600,
        le=86400,
        description='Maximum retry delay in seconds.',
    )
    backoff: BackoffStrategy = Field(
        default='exponential',
        description='Retry delay strategy.',
    )


class TriggerOptions(BaseModel):
    """Bounded trigger guard options."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    concurrency: PositiveStrictInt = Field(
        default=4,
        le=100,
        description='Per-trigger concurrency cap.',
    )
    retry_policy: RetryPolicy | None = Field(
        default=None,
        description='Launcher retry policy.',
    )
    dedupe_window_seconds: PositiveStrictInt = Field(
        default=86400,
        le=604800,
        description='Sliding idempotency window in seconds.',
    )
    depth_cap: NonNegativeStrictInt = Field(
        default=8,
        le=32,
        description='Trigger-chain depth cap.',
    )
    fanout_cap: PositiveStrictInt = Field(
        default=100,
        le=10000,
        description='Runtime fanout cap per root event.',
    )
    shadow: bool = Field(
        default=False,
        description='Shadow mode: fires are admitted and recorded but never execute effects.',
    )
    fire_budget: NonNegativeStrictInt = Field(
        default=5,
        le=100,
        description='Per-agent-invocation fire budget for future fire-trigger tool source.',
    )


class Trigger(BaseModel):
    """Project-scoped trigger definition."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    trigger_id: StrictStr = Field(..., min_length=1, description='Stable trigger identifier.')
    project_id: StrictStr = Field(..., min_length=1, description='Owning project identifier.')
    name: StrictStr = Field(..., min_length=1, description='Human-readable trigger name.')
    status: TriggerStatus = Field(..., description='Operational trigger status.')
    source: TriggerSource = Field(..., description='Typed phased trigger source.')
    filter: StrictStr | None = Field(
        default=None,
        min_length=1,
        description='Optional JSONPath predicate; JSONPath is the only filter language.',
    )
    binding: MessageBinding = Field(
        ...,
        description='Message binding imported from the agents contract public interface.',
    )
    agent: TriggerAgentBinding = Field(..., description='Agent invoked by this trigger.')
    options: TriggerOptions | None = Field(default=None, description='Bounded guard options.')
    scenario_id: StrictStr | None = Field(
        default=None,
        min_length=1,
        description='Optional parent scenario back-reference.',
    )
    created_at: StrictStr = Field(..., description='RFC3339 creation timestamp.')
    updated_at: StrictStr = Field(..., description='RFC3339 update timestamp.')


class TriggerConversationContext(BaseModel):
    """Database-owned conversation identity and monotonic reply order."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    conversation_id: StrictStr = Field(..., min_length=1)
    sequence: PositiveStrictInt


class TriggerFire(BaseModel):
    """Durable trigger fire outbox row."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    fire_id: StrictStr = Field(..., min_length=1, description='Stable fire row identifier.')
    trigger_id: StrictStr = Field(..., min_length=1, description='Trigger that produced the fire.')
    dedupe_key: StrictStr = Field(..., min_length=1, description='Idempotency key.')
    priority: TriggerPriority = Field(..., description='Priority lane.')
    shadow: bool = Field(
        default=False,
        description='Whether this fire was admitted in shadow mode.',
    )
    status: TriggerFireStatus = Field(..., description='Outbox processing status.')
    available_at: StrictStr = Field(..., description='RFC3339 claimable timestamp.')
    attempt: NonNegativeStrictInt = Field(..., description='Zero-based launcher attempt count.')
    payload: dict[str, Any] = Field(..., description='Normalized inbound event payload.')
    root_event_id: StrictStr = Field(..., min_length=1, description='Root lineage event id.')
    parent_session_id: StrictStr | None = Field(
        default=None,
        min_length=1,
        description='Optional parent session id.',
    )
    parent_trigger_id: StrictStr | None = Field(
        default=None,
        min_length=1,
        description='Optional parent trigger id.',
    )
    trigger_chain_depth: NonNegativeStrictInt = Field(
        ...,
        description='Trigger lineage depth.',
    )
    conversation: TriggerConversationContext | None = Field(
        default=None,
        description='Optional database-owned reply/conversation continuation context.',
    )


class TriggerInvocation(BaseModel):
    """Terminal trigger invocation history record."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    invocation_id: StrictStr = Field(..., min_length=1, description='Stable history id.')
    fire_id: StrictStr = Field(..., min_length=1, description='Source fire row id.')
    trigger_id: StrictStr = Field(..., min_length=1, description='Source trigger id.')
    session_id: StrictStr = Field(..., min_length=1, description='Launched session id.')
    status: TriggerInvocationStatus = Field(..., description='Terminal invocation status.')
    shadow: bool = Field(
        default=False,
        description='Whether this invocation records a shadow fire.',
    )
    outcome: TriggerOutcome | None = Field(
        default=None,
        description='Reserved for future outcome-based pricing.',
    )
    started_at: StrictStr = Field(..., description='RFC3339 invocation start timestamp.')
    finished_at: StrictStr = Field(..., description='RFC3339 terminal timestamp.')
    root_event_id: StrictStr = Field(..., min_length=1, description='Root lineage event id.')
    parent_session_id: StrictStr | None = Field(
        default=None,
        min_length=1,
        description='Optional parent session id.',
    )
    parent_trigger_id: StrictStr | None = Field(
        default=None,
        min_length=1,
        description='Optional parent trigger id.',
    )
    trigger_chain_depth: NonNegativeStrictInt = Field(
        ...,
        description='Trigger lineage depth.',
    )


class TriggerLaunch(BaseModel):
    """Authenticated internal launch envelope pinned to one immutable agent version."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    schema_version: Literal[1]
    fire_id: StrictStr = Field(..., min_length=1)
    trigger_id: StrictStr = Field(..., min_length=1)
    invocation_id: StrictStr = Field(..., min_length=1)
    organization_id: StrictStr = Field(..., min_length=1)
    project_id: StrictStr = Field(..., min_length=1)
    agent_id: StrictStr = Field(..., min_length=1)
    agent_version: PositiveStrictInt
    agent_version_snapshot: AgentVersion
    payload: dict[str, Any]
    binding: MessageBinding | None = Field(
        default=None, description='Message binding pinned with the admitted trigger target.'
    )
    session_id: StrictStr = Field(..., min_length=1)
    root_event_id: StrictStr = Field(..., min_length=1)
    parent_session_id: StrictStr | None = Field(default=None, min_length=1)
    parent_trigger_id: StrictStr | None = Field(default=None, min_length=1)
    trigger_chain_depth: NonNegativeStrictInt
    conversation: TriggerConversationContext | None = None

    @model_validator(mode='after')
    def _validate_external_tool_snapshots(self) -> TriggerLaunch:
        required_fields = (
            'tool_id',
            'version',
            'idempotency',
            'timeout_ms',
            'output_schema',
            'expected_runtime_ms',
        )
        for tool in self.agent_version_snapshot.tools_snapshot:
            if tool.execution.locus not in {'worker', 'webhook'}:
                continue
            if any(getattr(tool, field_name) is None for field_name in required_fields):
                raise _LegacyExternalToolSnapshotError
        return self


class ScenarioAgentBinding(BaseModel):
    """Agent version pin for a scenario."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    agent_id: StrictStr = Field(..., min_length=1, description='Agent identity used by scenario.')
    version: PositiveStrictInt = Field(..., description='Immutable scenario agent version.')


class ScenarioSubworkflowBinding(BaseModel):
    """Immutable same-project child scenario pin."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    scenario_id: StrictStr = Field(..., min_length=1, description='Child scenario identity.')
    version: PositiveStrictInt = Field(..., description='Immutable child scenario revision.')


class SlackMessageTarget(BaseModel):
    """Slack output target."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    channel_ref: StrictStr = Field(..., min_length=1, description='Slack channel reference.')


class DiscordMessageTarget(BaseModel):
    """Discord output target."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    channel_ref: StrictStr = Field(
        ...,
        min_length=1,
        description=(
            'Connection-scoped Discord channel reference; never a raw URL, token, or secret.'
        ),
    )


class GitHubCommentTarget(BaseModel):
    """GitHub comment output target."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    repository_ref: StrictStr = Field(
        ...,
        min_length=1,
        description=(
            'Connection-scoped GitHub repository reference; never a raw URL, token, or secret.'
        ),
    )
    issue_ref: StrictStr = Field(
        ...,
        min_length=1,
        description=(
            'Connection-scoped GitHub issue or pull request reference; never a raw URL, token, '
            "or secret. A pull request is an issue to GitHub's comment API."
        ),
    )


class EmailReplyTarget(BaseModel):
    """Email reply output target."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    thread_ref: StrictStr = Field(..., min_length=1, description='Email thread reference.')


class DatabaseRecordTarget(BaseModel):
    """Database record output target."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    table_ref: StrictStr = Field(..., min_length=1, description='Database table reference.')


class EventEmissionTarget(BaseModel):
    """Event emission output target."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    event_type: StrictStr = Field(..., min_length=1, description='Emitted event type.')


class WebhookOutputTarget(BaseModel):
    """Webhook output target."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    endpoint_ref: StrictStr = Field(
        ...,
        min_length=1,
        description='Connection-scoped webhook endpoint reference; never a raw URL or secret.',
    )


class DisplayInAppOutputBinding(BaseModel):
    """Scenario output binding that renders the result in the app UI. No target."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['display_in_app'] = Field(..., description='Output binding kind.')


class WebhookOutputBinding(BaseModel):
    """Scenario output binding that calls an external webhook with the result."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['webhook'] = Field(..., description='Output binding kind.')
    target: WebhookOutputTarget = Field(..., description='Webhook output target.')


class SlackMessageOutputBinding(BaseModel):
    """Scenario output binding for Slack messages."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['slack_message'] = Field(..., description='Output binding kind.')
    target: SlackMessageTarget = Field(..., description='Slack output target.')


class EmailReplyOutputBinding(BaseModel):
    """Scenario output binding for email replies."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['email_reply'] = Field(..., description='Output binding kind.')
    target: EmailReplyTarget = Field(..., description='Email reply target.')


class DatabaseRecordOutputBinding(BaseModel):
    """Scenario output binding for database records."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['database_record'] = Field(..., description='Output binding kind.')
    target: DatabaseRecordTarget = Field(..., description='Database output target.')


class EventEmissionOutputBinding(BaseModel):
    """Scenario output binding for event emissions."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['event_emission'] = Field(..., description='Output binding kind.')
    target: EventEmissionTarget = Field(..., description='Event emission target.')


class DiscordMessageOutputBinding(BaseModel):
    """Scenario output binding for Discord messages."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['discord_message'] = Field(..., description='Output binding kind.')
    target: DiscordMessageTarget = Field(..., description='Discord output target.')


class GitHubCommentOutputBinding(BaseModel):
    """Scenario output binding for GitHub issue and pull request comments."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['github_comment'] = Field(..., description='Output binding kind.')
    target: GitHubCommentTarget = Field(..., description='GitHub comment output target.')


class LogicalOutputFileSelector(BaseModel):
    """Select an artifact candidate by its authored logical output name."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    selector_type: Literal['logical_output']
    logical_output_name: OpaqueTokenId


class ExplicitSelectionFileSelector(BaseModel):
    """Select an artifact using a separately authored selection rule."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    selector_type: Literal['explicit_selection']
    selection_rule_ref: OpaqueTokenId


FileOutputSelector: TypeAlias = Annotated[
    LogicalOutputFileSelector | ExplicitSelectionFileSelector,
    Field(discriminator='selector_type'),
]
FileDeliveryMode: TypeAlias = Literal[
    'attachment',
    'authenticated_reference',
    'vault_retrieval',
]


class FileDeliveryPolicy(BaseModel):
    """Bounded delivery behavior for a Scenario file output."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    max_size_bytes: Annotated[StrictInt, Field(ge=1, le=1_073_741_824)]
    authorization_ttl_seconds: Annotated[StrictInt, Field(ge=60, le=3600)]
    max_attempts: Annotated[StrictInt, Field(ge=1, le=10)]
    initial_retry_delay_seconds: Annotated[StrictInt, Field(ge=1, le=3600)]


class FileOutputBinding(BaseModel):
    """Author-time artifact selection and delivery policy without mutable identity."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    kind: Literal['file']
    selector: FileOutputSelector
    required_kind: ArtifactKind
    allowed_mime_types: tuple[MimeType, ...] = Field(min_length=1, max_length=8)
    required_custody: ArtifactCustody
    destination_connection_ref: OpaqueTokenId
    mode: FileDeliveryMode
    delivery_policy: FileDeliveryPolicy
    private_export_authorization_required: StrictBool
    idempotency_key_template: Literal[
        '{scenario_revision}:{invocation_id}:{artifact_id}:{destination_revision}'
    ]

    @model_validator(mode='after')
    def validate_file_policy(self) -> FileOutputBinding:
        """Enforce unique kind-matching MIME values and custody-safe delivery."""
        if len(set(self.allowed_mime_types)) != len(self.allowed_mime_types):
            message = 'allowed_mime_types entries must be distinct'
            raise ValueError(message)
        if any(
            not is_mime_type_valid_for_artifact_kind(self.required_kind, mime_type)
            for mime_type in self.allowed_mime_types
        ):
            message = 'allowed_mime_types must match required_kind'
            raise ValueError(message)

        if self.required_custody == 'ordinary':
            valid_delivery = (
                self.mode in {'attachment', 'authenticated_reference'}
                and not self.private_export_authorization_required
            )
        elif self.mode == 'vault_retrieval':
            valid_delivery = not self.private_export_authorization_required
        else:
            valid_delivery = self.private_export_authorization_required
        if not valid_delivery:
            message = 'file delivery mode and private export authorization must match custody'
            raise ValueError(message)
        return self


OutputBinding: TypeAlias = Annotated[
    DisplayInAppOutputBinding
    | WebhookOutputBinding
    | SlackMessageOutputBinding
    | EmailReplyOutputBinding
    | DatabaseRecordOutputBinding
    | EventEmissionOutputBinding
    | DiscordMessageOutputBinding
    | GitHubCommentOutputBinding
    | FileOutputBinding,
    Field(discriminator='kind'),
]


class CanvasNodePosition(BaseModel):
    """Canvas node position."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    x: CoordinateValue = Field(..., description='Canvas x-coordinate.')
    y: CoordinateValue = Field(..., description='Canvas y-coordinate.')


class CanvasLayout(BaseModel):
    """Bounded scenario canvas metadata."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    node_positions: dict[StrictStr, CanvasNodePosition] = Field(
        ...,
        min_length=1,
        max_length=64,
        description='Node positions keyed by node id.',
    )


class Scenario(BaseModel):
    """Single-trigger Alpha scenario record."""

    model_config = ConfigDict(extra='forbid', frozen=True)

    scenario_id: StrictStr = Field(..., min_length=1, description='Stable scenario id.')
    project_id: StrictStr = Field(..., min_length=1, description='Owning project id.')
    name: StrictStr = Field(..., min_length=1, description='Human-readable scenario name.')
    trigger_id: StrictStr = Field(..., min_length=1, description='Exactly one trigger id.')
    revision: PositiveStrictInt = Field(
        ...,
        description='Positive optimistic revision of the current scenario canvas.',
    )
    agent: ScenarioAgentBinding = Field(..., description='Scenario agent version pin.')
    subworkflow: ScenarioSubworkflowBinding | None = Field(
        default=None,
        description='Optional immutable same-project child scenario pin.',
    )
    output_binding: OutputBinding = Field(..., description='Scenario output binding.')
    layout: CanvasLayout = Field(..., description='Bounded canvas layout metadata.')
    notes: StrictStr | None = Field(
        default=None,
        max_length=12000,
        pattern=r'\S',
        description='Optional bounded authoring context preserved with every revision.',
    )
    flow_graph: FlowGraph | None = Field(
        default=None,
        description=(
            'Optional canonical Flow authoring topology. '
            'Legacy records without a graph remain valid.'
        ),
    )
    created_at: StrictStr = Field(..., description='RFC3339 creation timestamp.')
    updated_at: StrictStr = Field(..., description='RFC3339 update timestamp.')

    @field_serializer('flow_graph')
    def _serialize_flow_graph(self, graph: FlowGraph | None) -> object:
        """Emit absent optional node selectors as missing keys, never invalid JSON nulls."""
        if graph is None:
            return None
        return graph.model_dump(mode='json', exclude_none=True)


def _message_binding_types_namespace() -> dict[str, object]:
    agents_module = import_module('maivn_contracts.agents')
    return {
        'AgentVersion': cast('object', agents_module.AgentVersion),
        'MessageBinding': cast('object', agents_module.MessageBinding),
    }


def _flow_types_namespace() -> dict[str, object]:
    flows_module = import_module('maivn_contracts.flows')
    return {'FlowGraph': cast('object', flows_module.FlowGraph)}


Trigger.model_rebuild(_types_namespace=_message_binding_types_namespace())
TriggerLaunch.model_rebuild(_types_namespace=_message_binding_types_namespace())
Scenario.model_rebuild(_types_namespace=_flow_types_namespace())
