from dataclasses import replace

import pytest

from examples.reviewed import review, reviewed_tests
from policy_scope.airline import RIDER


def test_explicit_annotations_only_cover_approved_versions():
    before, issues, after = review()
    assert before == "Medical waiver applies"
    assert "stale_annotation" in issues
    assert after == "Fare restriction stands"
    with pytest.raises(ValueError, match="fresh review"):
        reviewed_tests(replace(RIDER, text=RIDER.text.replace("illness", "voluntary change")))
