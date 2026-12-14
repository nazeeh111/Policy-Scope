"""A host supplies reviewed links and typed fact mappings for known revisions."""

from policy_scope import Decision, Link, PolicyScope, Test
from policy_scope.airline import (
    AMENDED,
    RIDER,
    STANDARD,
    cancellation,
    documents,
    host_reading,
)

ROOT = "fares#cancel-reservation"
WAIVER = "insurance#medical-waiver"
LAPSED = "insurance#lapsed-cover"
LINKS = (
    Link(ROOT, "glossary#fare-classes", "definition"),
    Link(ROOT, "operations#passenger-confirmation", "prerequisite"),
    Link(ROOT, WAIVER, "exception"),
    Link(ROOT, WAIVER, "precedence"),
    Link(ROOT, LAPSED, "exception"),
)


def reviewed_tests(rider):
    # The example host reviewed these exact documents. A title or revision
    # string alone cannot approve a mapping for a new document.
    if rider == RIDER:
        reason = "illness"
    elif rider == AMENDED:
        reason = "evacuation"
    else:
        raise ValueError("a fresh review of this rider is required")
    return {
        WAIVER: (Test("/insurance", "active"), Test("/reason", reason)),
        LAPSED: (Test("/insurance", "inactive"),),
    }


def review():
    proposed = cancellation()
    call = Decision(proposed.action, caller=proposed.caller, roots=(ROOT,), **proposed.data())
    scope = PolicyScope(
        documents(),
        links=LINKS,
        conditions=reviewed_tests(RIDER),
        infer_links=False,
        prefer_full=False,
    )
    original = scope.decide(call, STANDARD)
    assert all(e.origin == "supplied" for e in original.links)
    assert not original.issues
    # In production perform updates and publication in a host transaction.
    scope.upsert(AMENDED, expected_revision=RIDER.revision)
    stale = scope.reconsider(original.receipt, call, STANDARD)
    assert stale.reconsider and "stale_annotation" in stale.bundle.issues
    # Replace the complete reviewed mapping, including the new condition.
    revision = scope.annotation_revision
    scope.replace_annotations(
        links=LINKS, conditions=reviewed_tests(AMENDED), expected_revision=revision
    )
    fresh = scope.reconsider(original.receipt, call, STANDARD)
    assert fresh.reconsider and not fresh.bundle.issues
    assert all(item.origin == "supplied" for item in fresh.bundle.interpretations)
    return (host_reading(original, call), stale.bundle.issues, host_reading(fresh.bundle, call))


if __name__ == "__main__":
    before, issues, after = review()
    print(before)
    print("New source ·", ", ".join(issues))
    print(after)
