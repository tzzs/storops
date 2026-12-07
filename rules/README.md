# StorOps identification rules

These YAML files are the deterministic knowledge base `src/storops/core/rules.py`
matches paths against, so no agent has to guess what a path is from its name.

| File | Covers |
|---|---|
| `ai-models.yaml` | AI/ML model weights and inference-tool caches |
| `applications.yaml` | Dev tooling and general consumer applications |
| `caches.yaml` | Generic OS/browser/temp caches |
| `windows.yaml`, `linux.yaml`, `macos.yaml` | Per-platform system paths StorOps must never classify as safe to touch |

`ai-models.yaml` / `applications.yaml` / `caches.yaml` currently carry
Windows-token patterns only; the per-platform critical-path files cover all
three platforms. Adding Linux/macOS patterns for the same applications is
open follow-up work.

## Rule schema

Each file is a YAML list of flat rule entries. The authoritative field list,
allowed values and cross-field invariants live in `src/storops/core/schema.py`,
and `tests/unit/test_rule_schema.py` checks every rule file against them -- so
a malformed rule fails CI instead of silently changing what the tool offers.

Required: `id` (unique across all files, kebab-case), `category`,
`cleanup_risk`, and at least one `path_patterns` entry. Defaults:
`confidence: 0.5`, `deletable: false`, `migratable: false`, `owner: user`.

The invariants that matter most when authoring:

- `deletable: true` requires a non-empty `cleanup_consequence` (the agent must
  be able to tell the user what they lose) and is never allowed with
  `cleanup_risk: critical`.
- `migratable: true` requires an explicit `migration_method` other than
  `none`, and `app-config` / `manual` also require a `migration_config_hint`
  (the plan prints it as the exact change the user has to make).

## YAML subset

The reader in `core/rules.py` is purpose-built (no PyYAML dependency) and
understands only: a top-level block sequence of flat mappings; scalars
(quoted/bare strings, `true`/`false`, numbers); one nested block sequence per
item (`path_patterns:` followed by `  - "..."` lines); folded block scalars
(`field: >` plus more-indented lines, joined with spaces); and `#` comments.
It does **not** support flow style (`{ }` / `[ ]`), multi-document files,
anchors/aliases, or literal block scalars (`|`).

## Path patterns

Shell-style wildcards (`*`, `?`), matched case-insensitively against the
normalized absolute path. `%TOKEN%` placeholders expand from the current
environment; the token set is platform-specific and defined in
`core/rules.py::_platform_tokens()` -- a token from another platform's set
never expands, which is why all three platform files are always loaded.

A pattern ending in `/*` also matches the bare directory itself, not just its
contents (see `_pattern_matches()` in `core/rules.py`).

## Matching precedence

`identify_path()` loads `windows.yaml`, `linux.yaml`, `macos.yaml` first, then
`ai-models.yaml`, `applications.yaml`, `caches.yaml`. Within a file the first
matching rule wins, so list specific patterns before broad ones. A path that
matches nothing is reported as `category: unknown`, `cleanup_risk: critical`,
`deletable: false` -- StorOps never invents a classification.
