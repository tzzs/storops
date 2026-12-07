"""Executable check of the `rules/*.yaml` schema.

`src/storops/core/schema.py` holds the authoritative vocabulary (categories,
risk levels, owners, migration methods) and the cross-field invariants for the
hand-edited rule files. This test runs it over every real rule, so a rule with
a typo, a `deletable: true` rule with no `cleanup_consequence`, or a
`migratable: true` rule with `migration_method: none` fails CI instead of
quietly changing what the tool offers the user.
"""
from __future__ import annotations

from storops.core import rules
from storops.core.schema import (
    CLEANUP_RISKS,
    MIGRATION_METHODS,
    OWNERS,
    RULE_CATEGORIES,
    validate_rule,
)

ALL_RULES = rules.load_rules()


def test_every_rule_satisfies_the_schema():
    problems = []
    for rule in ALL_RULES:
        for problem in validate_rule(rule):
            problems.append(f"{rule.id}: {problem}")
    assert not problems, "invalid rule(s):\n" + "\n".join(problems)


def test_rule_ids_are_unique_across_all_files():
    ids = [rule.id for rule in ALL_RULES]
    duplicates = {rule_id for rule_id in ids if ids.count(rule_id) > 1}
    assert not duplicates, f"duplicate rule id(s): {sorted(duplicates)}"


def test_no_rule_offers_critical_risk_for_deletion():
    offenders = [rule.id for rule in ALL_RULES if rule.deletable and rule.cleanup_risk == "critical"]
    assert not offenders, f"critical paths must never be deletable: {offenders}"


def test_every_deletable_rule_states_its_consequence():
    # The agent is required to tell the user what they lose before approving
    # anything; a rule without a consequence makes that impossible.
    offenders = [
        rule.id
        for rule in ALL_RULES
        if rule.deletable and not (rule.cleanup_consequence or "").strip()
    ]
    assert not offenders, f"deletable rule(s) without cleanup_consequence: {offenders}"


def test_every_migratable_rule_says_how_to_migrate():
    offenders = []
    for rule in ALL_RULES:
        if not rule.migratable:
            continue
        if rule.migration_method is None or rule.migration_method == "none":
            offenders.append(f"{rule.id} (migration_method={rule.migration_method!r})")
        elif rule.migration_method in ("app-config", "manual") and not (
            rule.migration_config_hint or ""
        ).strip():
            offenders.append(f"{rule.id} (missing migration_config_hint)")
    assert not offenders, f"migratable rule(s) that do not say how to migrate: {offenders}"


def test_schema_vocabulary_has_no_unused_entries():
    # Guards the vocabulary against going stale in either direction: a value
    # no rule uses is dead weight, a value a rule uses but the vocabulary
    # omits is caught by test_every_rule_satisfies_the_schema.
    used_categories = {rule.category for rule in ALL_RULES}
    assert used_categories <= RULE_CATEGORIES
    assert used_categories == RULE_CATEGORIES, (
        f"unused categories in the schema: {sorted(RULE_CATEGORIES - used_categories)}"
    )
    assert {rule.cleanup_risk for rule in ALL_RULES} == set(CLEANUP_RISKS)
    assert {rule.owner for rule in ALL_RULES} <= set(OWNERS)
    assert {rule.migration_method for rule in ALL_RULES if rule.migration_method} <= set(
        MIGRATION_METHODS
    )
