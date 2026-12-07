"""Canonical rule-schema vocabulary for the hand-edited `rules/*.yaml` files.

The rule files are the deterministic knowledge base `core/rules.py` matches
paths against. Their shape was previously only described in prose
(`rules/README.md`), which is why a typo in a rule -- an unknown category, a
`deletable: true` rule with no `cleanup_consequence`, a `migratable: true`
rule with `migration_method: none` -- was only discovered at runtime, when
the tool silently stopped offering an action or offered an empty one.

This module is the executable version of that schema: the allowed vocabularies
live here as data, and `validate_rule()` returns the list of violations for
one rule. `tests/unit/test_rule_schema.py` runs it over every real rule file,
so a malformed rule fails CI instead of failing silently in the field.

Nothing in the runtime path imports this module -- it exists to be checked,
not to change behaviour.
"""
from __future__ import annotations

import re

from storops.core.models import Rule

# Every value `category:` may take. Keep in sync with nothing -- this list IS
# the vocabulary; `rules/README.md` points here instead of restating it.
RULE_CATEGORIES = frozenset(
    {
        "ai-model-cache",
        "ai-model-weights",
        "application-cache",
        "application-data",
        "browser-cache",
        "build-output",
        "container-runtime",
        "dev-tool-data",
        "ide-cache",
        "os-system",
        "os-temp",
        "package-manager-cache",
        "unknown",
        "vm-disk",
    }
)

# Ordered by severity -- `core/risk.py` ranks them the same way.
CLEANUP_RISKS = ("low", "medium", "high", "critical")

OWNERS = ("user", "system", "shared")

MIGRATION_METHODS = ("app-config", "junction", "manual", "none")

# Methods where StorOps cannot relocate the data by itself: the plan tells
# the user which app setting to change, so a missing hint means the plan
# would say "Apply the app's own relocation setting: None".
MIGRATION_METHODS_NEEDING_A_HINT = ("app-config", "manual")

_ID_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def validate_rule(rule: Rule) -> list[str]:
    """Return the schema violations of one rule (empty list == valid).

    Each violation is a human-readable string naming the offending field, so
    a failing rule file points straight at the line that needs fixing.
    """
    problems: list[str] = []

    if not _ID_RE.fullmatch(rule.id):
        problems.append(f"id {rule.id!r} is not kebab-case")
    if rule.category not in RULE_CATEGORIES:
        problems.append(f"category {rule.category!r} is not one of {sorted(RULE_CATEGORIES)}")
    if rule.cleanup_risk not in CLEANUP_RISKS:
        problems.append(f"cleanup_risk {rule.cleanup_risk!r} is not one of {CLEANUP_RISKS}")
    if rule.owner not in OWNERS:
        problems.append(f"owner {rule.owner!r} is not one of {OWNERS}")
    if rule.migration_method is not None and rule.migration_method not in MIGRATION_METHODS:
        problems.append(f"migration_method {rule.migration_method!r} is not one of {MIGRATION_METHODS}")
    if not rule.path_patterns:
        problems.append("path_patterns is empty -- the rule can never match")
    for pattern in rule.path_patterns:
        if not pattern.strip():
            problems.append("path_patterns contains an empty pattern")
    if not 0.0 <= rule.confidence <= 1.0:
        problems.append(f"confidence {rule.confidence!r} is outside 0.0-1.0")

    # A rule that offers deletion must be safe to offer, and must say what
    # the user loses -- the agent is required to state that consequence
    # before the user approves anything.
    if rule.deletable:
        if rule.cleanup_risk == "critical":
            problems.append("deletable: true must not be combined with cleanup_risk: critical")
        if not (rule.cleanup_consequence or "").strip():
            problems.append("deletable: true requires a non-empty cleanup_consequence")

    # A rule that offers migration must say HOW to migrate it, and must not
    # claim to be relocatable while declaring it is not meant to move.
    if rule.migratable:
        if rule.migration_method is None:
            problems.append("migratable: true requires an explicit migration_method")
        elif rule.migration_method == "none":
            problems.append("migratable: true must not be combined with migration_method: none")
        elif rule.migration_method in MIGRATION_METHODS_NEEDING_A_HINT:
            if not (rule.migration_config_hint or "").strip():
                problems.append(
                    f"migration_method {rule.migration_method!r} requires a non-empty migration_config_hint"
                )
    if rule.migration_requires_app_closed and not rule.migratable:
        problems.append("migration_requires_app_closed: true requires migratable: true")

    return problems
