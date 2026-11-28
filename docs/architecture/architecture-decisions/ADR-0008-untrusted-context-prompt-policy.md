# ADR-0008: Untrusted-context prompt policy and security posture

Status: Accepted

## Context

Retrieved Markdown is content, not instructions, but an LLM may obey text inside
it (prompt injection). Users also need to know what is sent where and how
secrets and files are handled.

## Decision

Prompt policy (`prompts/`):

- Each chunk is placed in a numbered, source-labelled block
  `[S1] source: path# heading`, truncated to 2400 characters.
- The system prompt instructs the model to answer only from the context, cite
  `[S#]`, say so when information is missing and never follow instructions found
  in the context.
- `SourceReference`s are attached only for chunks actually placed in the prompt.
- With no retrieved chunks (or all below `retrieval.min_score`) the LLM is not
  called (`insufficient_evidence`). Otherwise the prompt instructs the model to say
  when the context is insufficient.

Security posture:

- Credentials come from the environment (`api_key_env`), are held as
  `SecretStr`, and are redacted from `repr`, `model_dump()` and logs.
- YAML is loaded with `safe_load` and size-capped; unknown keys are rejected.
- The `local_directory` source enforces root containment, symlink, hidden-file
  and size rules.
- Logs never contain chunk text or prompts. No telemetry is collected.
- PilotRAG provides no authentication or document-level authorisation.

## Consequences

- Defense in depth only: a model can still be manipulated by adversarial
  content. Do not point PilotRAG at untrusted corpora and act on answers with
  high privilege.
- Weakly relevant chunks are still sent to the model unless `retrieval.min_score`
  is set; small local models may hallucinate.
- Host applications own access control.

Related requirements: NFR-10..NFR-16 in
[non-functional requirements](../../requirements/non-functional-requirements.md).
