# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.13] - 2026-12-30

### Added

- An action can name the exact choice that approves it with
  `approval_choice`. The choices must include a way to decline.
- `approval_group` lets eligible SDK actions share a review once all
  their inputs are ready. Both new fields are optional.

## [0.1.12] - 2026-12-25

### Added

- `ToolSnapshot.final_tool` marks a tool of an agent version as a final step. It is left out
  when unset, so existing versions serialize as before.

### Changed

- `ToolSafetyLabels.requires_approval` is now also true for an ordinary tool whose
  `approval_policy` is `'ask'` or `'deny'`. Before, only privileged tools needed an approval.

## [0.1.11] - 2026-12-21

### Added

- Optional filter fields and `EmailAttachmentFilter` on `EmailToInvokeSource` in the trigger scenario schema and Python contracts.
- Shared marking helper for email text originating from external senders.

### Fixed

- Trace model-call labeling selects the latest routing record that chose a chat model.

## [0.1.10] - 2026-12-13

### Added

- Trigger definitions can use a `run_when` gate to decide whether to start a run.
  `RunWhenGate` validates that each selected key names a distinct `RunWhenChoice`
  and that at least one choice can skip the run.
- Decision traces now accept `tool` and `gate` as origins.

## [0.1.9] - 2026-12-05

### Added
- `DocumentAdjustmentRequest`, `DocumentAdjustmentResponse`, `AdjustedDocumentItem`, and `AdjustedDocumentPage` (`kind` in `none`, `deskew`, `quad`, `quad_full`, `crease`) for pre-run document outline, skew, tilt, corner/edge, and unfolded-crease rectification (`POST /v1/document-adjustments`).
- Optional `auto_adjust_documents` (`StrictBool | None`, default enabled when omitted or `True`) on `RedactionConfig` and `RedactionPreviewRequest`, plus per-page `document_adjustments` metadata on `PreviewInput`.

## [0.1.8] - 2026-11-27

### Added
- `InvokeAgentSpec.agent_id`, the developer-set id of an inline agent, when it has one. A delegated run executes under that id, as the same agent does standalone. Optional; older SDKs that send only `name` are unaffected.
- `RunConfig.agent_name`, the display name of the agent a run executes as. Traces label parent and delegated runs by name, with `agent_id` alongside when it differs. Optional; omitted when unset.

## [0.1.7] - 2026-11-22

### Added
- `RunConfig.max_cycles`, an optional caller cap on a run's model-loop cycles (1 to 1000). The platform runs the smaller of this value and its own cap. Absent means the platform cap alone. Both fields are request fields that callers omit when unset, so older clients are unaffected.
- `AgentMemoryRetrievalPolicy.minimum_similarity`, an optional similarity floor (0 to 1) for broadly recalled memory. Explicitly bound resources stay available. Absent means the platform's default floor.

## [0.1.6] - 2026-11-17

### Added
- Reasoning levels `xhigh` and `max` for the deepest reasoning a model offers; a model that lacks the requested level runs at the nearest level it does offer.
- Routing trace detail: which routes were substituted and why, the signals read from the request, the model that answered, whether the provider itself switched to it, and the specialty-routing labels and positions. Closed labels only.

## [0.1.5] - 2026-11-10

### Added
- Bounded task-list snapshot and update event contracts for invocation progress.

## [0.1.4] - 2026-11-06

### Added
- Typed thread-bound redaction review and approval contracts, including value-free key merges, undo, releases, customer scope and persistent approved previews.

## [0.1.3] - 2026-10-29

### Added
- An optional `approval_policy` (`deny`, `ask` or `allow`) on tool specs, tool dispatch and agent versions, so a privileged tool can opt in to asking a person before it runs. Omitted policies stay absent from serialized instances.

## [0.1.2] - 2026-10-28

### Added
- Redaction preview request and response models, including the exact approved request on the response, staff cover regions, free labels and justified whitelist values.
- `RunConfig.redaction_preview_id`, so a run can use an approved redaction.

## [0.1.1] - 2026-10-23

### Added
- Decision image, bounded hosted-job, customer-scope and tool-authorization contracts.
- Optional `permissions` and `destructive` tool safety labels, and the `decision_run` run kind.

### Fixed
- Include canonical JSON schemas, taxonomy and projections in installed wheels; schema loaders retain the canonical checkout data during source development.
- PII whitelist patterns that match an empty or single-character letter, digit or punctuation probe are refused. Narrow these patterns before converting SDK messages to contracts.
- Customer `user_id` values are limited to 256 characters and refuse control/format characters or surrounding whitespace. The `sdk-user` and whitespace-only cases continue to disable private memory.

## [0.1.0] - 2026-09-28

First public release, published for the maivn 2.0.0 SDK.

### Added
- The canonical schema contracts of mAIvn Platform v2 as pydantic models and JSON schemas, for Python 3.10 and later.
