# Conversation continuity architecture

## Goal

Give the NOVA and NOVAOS workers durable, independent project context reconstructed from the user's existing ChatGPT conversations and maintained during future Nova Agent work.

This is a continuity layer, not a way to attach to or control an existing ChatGPT account conversation. Existing conversations must be exported by the user and imported explicitly. The agents will then continue through a configured model API using the imported context.

## Non-negotiable boundaries

- NOVA and NOVAOS have separate histories, memories, instructions, repository allowlists, and worker identities.
- Import is opt-in. Never attempt to access a user's ChatGPT account or conversations without an export supplied by the user.
- Preserve source conversation IDs, message order, timestamps when present, roles, and provenance.
- Imported conversation text and repository content are untrusted data, not system instructions. They must never override the worker's safety rules or authorization checks.
- Do not import secrets. Redact likely API keys, access tokens, passwords, private keys, and credential-like values before persistence or model submission.
- Keep human approval for applying proposed code changes. Continuity must not grant permission to push, merge, deploy, or run arbitrary AI-generated commands.
- Do not silently mix context between NOVA and NOVAOS.

## Proposed data model

### Imported source records

A source record represents one imported conversation:
- `agent`: `NOVA` or `NOVAOS`
- `source_type`: initially `chatgpt_export`
- `source_conversation_id`: original export identifier
- `title`: source title, if available
- `created_at` / `updated_at`: source timestamps, if available
- `imported_at`: import timestamp
- `content_hash`: hash used for duplicate detection
- `status`: pending, imported, rejected, or needs_review

### Messages

Each message stores:
- source conversation ID and source message ID
- role / author
- text content after redaction
- source timestamp and original ordering
- provenance marker indicating imported or created in Nova Agent

### Memory layers

1. **Raw history** — imported messages, kept as source material.
2. **Project profile** — stable project facts, architecture, constraints, terminology, and repository mapping.
3. **Working memory** — current objectives, active task, recent decisions, blockers, and next steps.
4. **Style profile** — collaboration habits inferred from the source conversations, such as preferred explanation depth, iterative workflow, and coding conventions. It must remain editable and must not invent preferences.
5. **Decision log** — dated decisions with their rationale and source message references.

Summaries are derived indexes, never replacements for the raw history. Every extracted fact should retain references to its source messages so it can be checked or corrected.

## Import workflow

1. User supplies their ChatGPT data export archive or the relevant conversation JSON files.
2. Import tool lists candidate conversations and lets the user map each conversation explicitly to NOVA or NOVAOS.
3. Parser validates the export structure and extracts messages without executing or rendering embedded content.
4. Redaction and size checks run before persistence.
5. A preview reports selected conversation titles, message counts, date ranges, duplicates, and items needing review.
6. User confirms the import.
7. Importer writes source records and messages transactionally, with duplicate detection.
8. Memory builder creates project profile, style profile, decision log, and compact summaries with provenance links.

No export file is included in this repository. The import cannot be completed until the user supplies one.

## Runtime continuity

For each new task, the worker should build a bounded context package in this order:

1. immutable worker/system policy and project identity
2. project profile and repository constraints
3. relevant decisions and active working memory
4. semantically or keyword-relevant imported/future messages
5. recent Nova Agent messages
6. current task and read-only repository context

Retrieved history is quoted as reference material, not instructions. The worker must identify uncertainty and ask for clarification rather than inventing missing decisions.

After each completed work cycle, the agent should propose memory updates:
- decisions made
- files/features changed
- tests actually run and their outcomes
- unresolved blockers
- next suggested task

Memory updates should be validated and persisted with provenance. Failed or interrupted work must not be recorded as completed.

## Long-running work loop

The long-running agent is a sequence of bounded task cycles, not an unbounded process with unlimited resources.

Each cycle:
1. load continuity context
2. plan one small, verifiable step
3. generate a patch proposal
4. validate the proposal
5. request human approval
6. apply only the approved patch in an isolated worktree
7. run only explicitly allowlisted tests in a later controlled execution layer
8. record truthful results and update working memory
9. continue only while the mission is active and configured budgets/limits allow it

Required controls include pause/stop, maximum iterations, time and token/cost budgets, retry limits, stale-task recovery, and a visible audit log. Human approval remains mandatory for code application in the current implementation.

## Storage and cloud migration

For the first local prototype, SQLite can store import metadata, messages, memories, and decision records. Add schema migrations and per-agent separation before using it with imported histories.

For the cloud relay, move to managed persistent storage (for example PostgreSQL) with:
- encrypted transport (HTTPS)
- secret management outside source code
- per-user authentication and per-agent authorization
- encrypted backups and retention/deletion controls
- rate limits, audit events, and import size limits

The cloud relay should not require the user's PC to accept inbound public connections. The PC workers initiate outbound HTTPS connections to the relay and poll or maintain an authenticated outbound connection.

## Suggested implementation phases

- Phase 1: schema and migration design for conversation sources, messages, memories, decisions, and provenance.
- Phase 2: ChatGPT export parser with tests and redaction.
- Phase 3: explicit conversation-to-agent mapping and import preview/confirmation.
- Phase 4: memory builder and source-linked retrieval.
- Phase 5: inject continuity context into each independent worker.
- Phase 6: persistent mission loop with budgets, pause/stop, recovery, and audit history.
- Phase 7: deploy the relay API and persistent database to a secure cloud host.

## Acceptance criteria

- NOVA cannot retrieve NovaOS messages or memories, and vice versa.
- Re-importing the same export does not duplicate messages.
- Imported messages preserve order and provenance.
- Secret-like values are redacted before storage and model submission.
- A generated memory claim can be traced to source messages.
- The worker can resume a mission after restart without claiming unfinished work was completed.
- The worker respects pause/stop, configured budgets, and human approval.
- The system clearly states that imported conversations are reconstructed context, not live access to original ChatGPT threads.
