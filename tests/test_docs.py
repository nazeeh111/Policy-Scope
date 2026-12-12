"""Run the two public Python examples as written."""

from pathlib import Path

import pytest


def test_readme_samples(capsys):
    readme = (Path(__file__).parents[1] / "README.md").read_text()
    snippets = [s.split("```", 1)[0] for s in readme.split("```python\n")[1:]]
    assert len(snippets) == 2
    exec(compile(snippets[0], "README.md:host", "exec"), {})
    assert "missing_evidence" in capsys.readouterr().out
    pytest.importorskip("langgraph")
    exec(compile(snippets[1], "README.md:graph", "exec"), {})
    assert capsys.readouterr().out.splitlines() == [
        "Medical waiver applies",
        "Fare restriction stands",
    ]
