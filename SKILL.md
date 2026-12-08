---
name: storops
description: 'Storage Operations for AI Agents. Cross-platform (Windows, Linux, macOS): diagnose why a drive or volume is full, identify what specific applications/caches/AI-model files are consuming space, and safely clean up or migrate them -- with mandatory user confirmation before any write and verification after every migration. Use when the user asks things like "why is my C: drive full", "why is my disk full" / "/ is full", "clean up disk space", "move LM Studio / Ollama / Docker / <app> to another drive", or "is it safe to delete <path>".'
slug: storops
displayName: StorOps
# x-release-please-start-version
version: 1.1.0
# x-release-please-end
summary: '面向 AI Agent 的存储运维能力：跨平台（Windows / Linux / macOS）诊断磁盘空间占用、安全清理与迁移，写入前必须确认，迁移后自动验证。'
license: MIT
---

# StorOps

**See where your storage goes. Understand why. Move what matters. Clean what doesn't.**

StorOps answers what a disk consumer *is*, whether it is safe to touch, and
carries out a cleanup or migration once the user says go. This file is the
behaviour contract; the CLI's own output carries the rest.

## Contract

1. **Read first.** `storops scan`, `storops inspect`, `storops search`,
   `storops identify` and both `plan` subcommands never modify the user's
   files -- run them freely, without asking. Never jump straight to
   `execute`.
2. **Never guess a path.** `storops identify <path>` is the only authority on
   what a path is: category, risk, deletable, migratable, consequence. Relay
   its answer verbatim; an unmatched path comes back `unknown` / `critical` --
   report that, never reason from the folder name, never read "cache" or
   "temp" as permission to delete, and never route around the CLI's refusal to
   touch critical paths.
3. **Writes need the user's explicit yes.** `cleanup execute` and `migrate
   execute` act only on a plan file the user has seen, and only with
   `--confirm`. Show the plan, wait for a real yes, then pass `--confirm` --
   never pre-emptively, never on the user's behalf.
4. **Never move data under a running app.** A plan that says the app must be
   closed is refused without `--app-closed`. Ask the user to close the app;
   do not kill it yourself.
5. **State the consequence before approval.** Every deletable rule carries a
   `Consequence` ("this will need to be re-downloaded"), and the plan's
   `--json` output includes it -- relay it.
6. **Verify every migration.** Run `storops verify --result-file <result
   file>` and report PASS/FAIL per check. If it fails, say so and stop --
   never delete anything to "resolve" a failed verification.
7. **Mention backend advice once.** If a `--json` result carries a non-null
   `BackendAdvice`, mention it to the user once per conversation (e.g.
   "installing gdu makes these scans noticeably faster").

## Workflow: "why is my drive full?"

`storops scan <drive>` for the biggest immediate consumers, then one
`storops search <path> --folders --max-depth 2` to see inside several large
entries at once (each `inspect` re-walks its whole subtree). `storops
identify` anything notable, then present a ranked breakdown: what it is, how
big, risk, and the recommended action (KEEP / DELETE / MOVE / CHECK). Delete
nothing at this stage.

On macOS, per-directory sizes will not add up to the volume's used space
(APFS block sharing -- clones and Time Machine local snapshots -- cannot be
attributed to a single path). Report the ranking and the individual sizes;
never compute "everything else" by subtracting them from the volume total.

## Workflow: "clean up disk space" / "delete X"

`storops cleanup plan` (default `--max-risk low`; raise it only if the user
asks for medium/high-risk items too) prints the itemized plan grouped by
risk, with sizes, applications, consequences and the total reclaimable.
Present it and get the user's confirmation -- regenerate with a tighter
`--max-risk` if they want a subset, and never hand-edit `Approved` flags
without saying exactly what changed. Then `storops cleanup execute
--plan-file <path> --confirm` and report per item (deleted / skipped /
failed) plus the total reclaimed. A `failed` item is reported, not retried
forcefully.

## Workflow: "migrate X to another drive"

`storops identify` the source; if it is not `Migratable`, say so and why
instead of improvising a path. `storops migrate plan <source>
<destination>` picks the method (the app's own config change, or a link as
fallback) and prints the ordered steps; present source, destination, size,
method and whether the app must be closed first, then get confirmation. Run
`storops migrate execute --plan-file <path> --confirm` (plus `--app-closed`
once the user confirms the app is closed). If the method was an app config
change, tell the user the exact change to make from the plan's
`MigrationHint` -- StorOps does not edit app config itself. Then `storops
verify` and report.

Every command supports `--json`; run `python -m storops <command> --help`
(or `storops <command>` if installed) for the exact flags. The CLI prints the
next command to run after every plan -- follow it.
