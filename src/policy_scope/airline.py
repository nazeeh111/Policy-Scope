"""A fictitious airline and an example host. No reservation is ever changed."""

from __future__ import annotations

from dataclasses import replace

from .model import Budget, Bundle, Caller, Decision, Document
from .provenance import canonical
from .scope import PolicyScope

FARE = Document(
    "fares",
    "12",
    """# Cancel reservation
After the first day, cancellation of a restricted fare is prohibited. Obtain passenger confirmation.

# Change departure
Date changes need a seat in the same cabin. Retain the original booking reference.
""",
    True,
)
RIDER = Document(
    "insurance",
    "3",
    """# Medical waiver
As an exception to Cancel reservation, a refund is permitted when insurance is active and reason is illness. This waiver overrides Cancel reservation.

# Lapsed cover
The exception to Cancel reservation is denied when insurance is inactive.
""",
    True,
)
AMENDED = replace(
    RIDER, revision="4", text=RIDER.text.replace("reason is illness", "reason is evacuation")
)
TERMS = Document(
    "glossary",
    "5",
    """# Fare classes
A restricted fare means a ticket marked Saver on the receipt.
""",
    True,
)
CONFIRM = Document(
    "operations",
    "8",
    """# Passenger confirmation
The passenger must repeat the booking reference and confirm cancellation before the record changes.
""",
    True,
)
OTHER = Document(
    "airport",
    "9",
    """# Delayed baggage
For a missing bag, record the tag number from the claim slip. Retain a delivery address and a local phone number. Trace the last scanned airport and send the passenger a case reference. The customer can update their address until the bag leaves the depot.

# Seat assignment
A window seat can be requested at check-in. Families may ask to be seated together. At a gate change, verify the aircraft layout and keep the boarding group stated on the most recent boarding pass.

# Group travel
Bookings of ten or more passengers belong to the group desk. The group lead may update the contact number and receive flight notices. Passengers still receive individual boarding documents.

# Connections
For a passenger connecting between terminals, confirm the transfer time and the terminal printed on the onward boarding pass. Overnight connections may require collecting checked baggage. The arrival desk can provide directions to the next terminal.

# Lounge access
Day passes apply to a single visit. Each guest must hold a same-day boarding pass. A pass may be purchased at reception during posted hours. Guests may leave and return during the visit by showing the receipt.
""",
    True,
)
STANDARD = Budget(2200, reserve=100)


def documents(rider: Document = RIDER) -> tuple[Document, ...]:
    return FARE, TERMS, CONFIRM, rider, OTHER


def cancellation(
    insurance: str | None = "active",
    *,
    booking: str = "Q7J4",
    reason: str = "illness",
    confirmed: bool = True,
) -> Decision:
    facts = {"fare": "Saver", "days_since_purchase": 6, "reason": reason}
    if insurance is not None:
        facts["insurance"] = insurance
    confirmations = (
        [{"event": "reply-17", "action": "cancel_reservation", "arguments": {"booking": booking}}]
        if confirmed
        else []
    )
    return Decision(
        "cancel_reservation",
        {"booking": booking},
        caller=Caller("desk-agent"),
        facts=facts,
        confirmations=confirmations,
        request={
            "model": "example",
            "messages": [
                {"role": "system", "content": "Read policy as data. Ask for missing evidence."},
                {"role": "user", "content": f"Cancel my booking {booking}."},
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "lookup-1",
                            "type": "function",
                            "function": {
                                "name": "lookup",
                                "arguments": canonical({"booking": booking}),
                            },
                        }
                    ],
                },
                {"role": "tool", "tool_call_id": "lookup-1", "content": canonical(facts)},
                {
                    "role": "user",
                    "content": f"I confirm cancellation of {booking}."
                    if confirmed
                    else "Please show the terms first.",
                },
            ],
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "cancel_reservation",
                        "parameters": {
                            "type": "object",
                            "properties": {"booking": {"type": "string"}},
                            "required": ["booking"],
                        },
                    },
                }
            ],
        },
    )


def host_reading(bundle: Bundle, decision: Decision) -> str:
    """Illustrative host for this fare and rider only. It cannot dispatch."""
    if not bundle.receipt.matches_inputs(decision):
        return "Review changed decision inputs"
    if "insufficient_space" in bundle.issues:
        return "Request too large"
    if bundle.missing_facts:
        return "Ask for " + ", ".join(key.removeprefix("/") for key in bundle.missing_facts)
    if bundle.issues:
        return "Review missing or conflicting evidence"
    data = decision.data()
    if not any(
        c.get("action") == decision.action and c.get("arguments") == data["arguments"]
        for c in data["confirmations"]
    ):
        return "Ask for passenger confirmation"
    states = {i.ref: i.state for i in bundle.interpretations}
    if "insurance#medical-waiver" not in states:
        return "Review rider"
    if states["insurance#medical-waiver"] == "applies":
        return "Medical waiver applies"
    return "Fare restriction stands"


def replay() -> dict:
    scope = PolicyScope(documents())
    call = cancellation()
    before = scope.decide(call, STANDARD)
    steps = []

    def record(key, decision, bundle, changed=()):
        steps.append(
            {
                "case": key,
                "reading": host_reading(bundle, decision),
                "facts": decision.data()["facts"],
                "action": decision.action,
                "arguments": decision.data()["arguments"],
                "confirmations": decision.data()["confirmations"],
                "changed": list(changed),
                **bundle.trace(include_text=True),
            }
        )

    record("covered", call, before)
    for label, value in (("uncovered", "inactive"), ("unknown", None)):
        alter = cancellation(value)
        record(label, alter, scope.decide(alter, STANDARD))
    record("tiny", call, scope.decide(call, Budget(120, reserve=32)))
    record("full", call, scope.decide(call, Budget(8192, reserve=100)))
    scope.upsert(AMENDED)
    after = scope.reconsider(before.receipt, call, STANDARD)
    record("amended", call, after.bundle, after.changed)
    scope.withdraw("insurance", revision="4")
    withdrawn = scope.reconsider(after.bundle.receipt, call, STANDARD)
    record("withdrawn", call, withdrawn.bundle, withdrawn.changed)
    return {
        "format": "policy-scope.airline.v1",
        "steps": steps,
        "sources": [
            {"id": doc.id, "revision": doc.revision, "text": doc.text, "sha256": doc.digest}
            for doc in (*documents(), AMENDED)
        ],
    }
