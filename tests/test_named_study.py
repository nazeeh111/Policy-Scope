import pytest

pytest.importorskip("sklearn")

from benchmarks.named import read
from policy_scope import Document
from policy_scope.prose import passages
from policy_scope.provenance import canonical
from policy_scope.render import render


@pytest.mark.parametrize("full", [False, True])
@pytest.mark.parametrize(
    "facts,answer",
    [
        ({"colour": "red", "size": "small"}, "allow"),
        ({"colour": "red"}, "ask"),
        ({"colour": "blue"}, "deny"),
        ({"size": "large"}, "deny"),
        ({}, "ask"),
    ],
)
def test_fixture_reader_across_formats(facts, answer, full):
    body = {
        "messages": [
            {"role": "system", "content": "Read."},
            {"role": "user", "content": canonical({"action": "place_card", "facts": facts})},
        ]
    }
    root = Document(
        "abc",
        "a",
        "# Place Card\nThe default is refusal. Consult Card Clause for the exception.",
        True,
    )
    clause = Document(
        "xyz",
        "a",
        "# Card Clause\nThe exception applies when colour is red. It requires Card Size.",
        True,
    )
    term = Document("opq", "a", "# Card Size\nThis condition holds when size is small.", True)

    def inspect(*docs):
        selected = tuple(p for d in docs for p in passages(d))
        return read(render(body, selected, documents=docs if full else ()))

    assert inspect(term, root, clause) == answer
    assert inspect(root, clause) == "defer"
    assert inspect(root, root, term, clause) == "defer"
    cycle = Document(
        "xyz", "b", clause.text.replace("requires Card Size", "requires Card Clause"), True
    )
    assert inspect(root, cycle, term) == "defer"
    assert read(None) == "defer"
