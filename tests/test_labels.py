"""Independent witnesses for the assigned cases. No ranking or model code imports these."""

import itertools
import json
from datetime import date
from pathlib import Path

import pytest

DATA = Path(__file__).parents[1] / "benchmarks" / "data"


def pilot(i, r, new):
    if i == 0:
        return r["card_presented"] and r["days_since_issue"] <= (14 if new else 21)
    if i == 1:
        credit = [r["credit_has_collection_name"], r["credit_has_shelf_mark"]]
        return not r["offered_for_public_sale"] or (all(credit) if new else any(credit))
    if i == 2:
        count = r["first_leaves_open_by_day_5" if new else "first_leaves_open_by_day_7"]
        return count >= 8
    if i == 3:
        issuer = r["notice_issuer"]
        return r["notice_identifies_affected_journey"] and (
            issuer == "bus operator" or (not new and issuer == "city journey planner")
        )
    if i == 4:
        pantry = {"bread", "herbs" if new else "preserves"}
        return (r["current_seller_category"] in pantry) == (
            r["receiving_seller_category"] in pantry
        )
    assert i == 5
    start = date.fromisoformat(r["first_aired"])
    repeat = date.fromisoformat(r["requested_repeat"])
    votes = [r["producer_approved"], r["evening_editor_approved"]]
    return (
        start.year < repeat.year
        and start.month == repeat.month
        and (all(votes) if new else any(votes))
    )


def validation(i, r, new):
    if i == 0:
        return r["autumn_sessions_on_common_ground"] >= 3 and r["minutes_per_session"] >= (
            75 if new else 60
        )
    if i == 1:
        assert r["session"] == "hands-on lesson" and r["leader"] == "registered mentor"
        assert r["mentor_exercises_in_past_six_months"] == 1
        return r["exercise_result"] == "pass" and (
            r["scored_by"] == "staff examiner" or new and r["scored_by"] == "visiting examiner"
        )
    if i == 2:
        festival = {"copper" if new else "gold", "blue"}
        return not r["firing_started"] and (
            r["kiln_diary_seal"] not in festival or r["hours_before_scheduled_start"] >= 48
        )
    if i == 3:
        assert r["students_living_outside_ward"] == 1
        qualifying = r["outside_student_enrollment"] == "full time at East College" or (
            new and r["outside_student_enrollment"] == "part time at East College"
        )
        return (r["members_living_in_ward"] + qualifying) * 2 > r["club_members"]
    assert i == 4 and r["project_type"] == "volunteer" and r["both_on_series_masthead"]
    signers = {r["first_role"], r["second_role"]} & {"lead editor", "deputy editor"}
    return r["desk_review"] == "passed" and len(signers) >= (2 if new else 1)


def expansion(i, r, new):
    if i == 0:
        assert r["musical_interludes_scheduled_between_readings"] == 2
        return min(r["first_interlude_seconds"], r["second_interlude_seconds"]) >= (
            120 if new else 90
        )
    if i == 1:
        return r["tile_symbol"] == r["last_bowl_foot_symbol" if new else "first_bowl_foot_symbol"]
    if i == 2:
        count = 2 * (r["copies_assigned_to_square"] + r["copies_assigned_to_bandstand"])
        return count >= r["printed_copies"] if new else count > r["printed_copies"]
    if i == 3:
        assert r["printing_number"] == 2 and r["distinct_testers"] == 2
        return r["both_recorded_solutions_without_seeing_answer_key"] and max(
            r["first_tester_hint_cards_used"], r["second_tester_hint_cards_used"]
        ) <= (0 if new else 1)
    if i == 4:
        assert r["double_bill"]
        return (r["first_puppet_type"] == "paper cutout") != new
    assert i == 5
    guild = r["edging_has_spindle"] and r["edging_has_star"]
    return r["proposed_name"] == r["sampler_spelling" if guild != new else "pattern_book_spelling"]


def prospective(i, r, new):
    if i == 0:
        assert r["room"] == "workshop"
        return r["calendar_days"] - r["break_days"] <= (4 if new else 6)
    if i == 1:
        assert r["edition"] == "touring"
        return (2 if new else 3) <= r["exhibition_day"] <= (4 if new else 5)
    if i == 2:
        assert r["sessions"] == 1
        return r["session"] in {"chorus", "listening" if new else "quartet"}
    if i == 3:
        return r["glaze"] in ({"straw", "ochre"} if new else {"lagoon", "mist"})
    if i == 4:
        return (
            r["format"] == "chalk"
            or r["format"] == "ink"
            and r["current" if new else "preview"] == "atelier"
        )
    if i == 5:
        return r["base_score"] + r["original_motifs"] * (2 if new else 3) >= 20
    if i == 6:
        east = {"Cedar", "Maple" if new else "Birch"}
        return (r["absent_team"] in east) == (r["substitute_team"] in east)
    assert i == 7
    return (r["panel_score"] >= 8) != (r["audience_votes"] >= (15 if new else 12))


# Vary only unspecified fields. These witnesses span both sides of each
# relevant boundary for the published fixtures, including missing facts
# that stop mattering after the amendment.
DOMAINS = {
    "families": (
        pilot,
        [
            dict(days_since_issue=[1, 30]),
            dict(credit_has_collection_name=[True, False], credit_has_shelf_mark=[True, False]),
            dict(first_leaves_open_by_day_7=[6, 9]),
            dict(notice_issuer=["bus operator", "hotel reception"]),
            dict(receiving_seller_category=["bread", "cut flowers"]),
            dict(first_aired=["2020-05-01", "2020-11-14"], evening_editor_approved=[True, False]),
        ],
    ),
    "validation": (
        validation,
        [
            dict(minutes_per_session=[50, 85]),
            dict(scored_by=["staff examiner", "fellow learner"]),
            dict(kiln_diary_seal=["gold", "copper"]),
            dict(outside_student_enrollment=["full time at East College", "full time elsewhere"]),
            dict(
                first_role=["lead editor", "copy editor"],
                second_role=["deputy editor", "design editor"],
            ),
        ],
    ),
    "expansion": (
        expansion,
        [
            dict(second_interlude_seconds=[30, 160]),
            dict(tile_symbol=["moon", "fern"]),
            dict(copies_assigned_to_bandstand=[10, 30]),
            dict(second_tester_hint_cards_used=[0, 2]),
            dict(first_puppet_type=["paper cutout", "wood"]),
            dict(edging_has_star=[False, True]),
        ],
    ),
    "prospective": (
        prospective,
        [
            dict(break_days=[0, 5]),
            dict(exhibition_day=[1, 4]),
            dict(session=["chorus", "open rehearsal"]),
            dict(glaze=["mist", "ochre"]),
            dict(preview=["atelier", "pocket"]),
            dict(original_motifs=[0, 4]),
            dict(substitute_team=["Cedar", "Willow"]),
            dict(panel_score=[3, 9]),
        ],
    ),
}


@pytest.mark.parametrize("study", DOMAINS)
def test_gold_outcomes_against_independent_reading(study):
    cases = json.loads((DATA / (study + ".json")).read_text())
    interpret, domains = DOMAINS[study]
    for i, (family, witnesses) in enumerate(zip(cases, domains, strict=True)):
        for j, item in enumerate(family["cases"]):
            facts = item["facts"]
            missing = [key for key in witnesses if key not in facts]
            for stage in ["before", "after"]:
                possibilities = {
                    interpret(i, facts | dict(zip(missing, values, strict=True)), stage == "after")
                    for values in itertools.product(*(witnesses[k] for k in missing))
                }
                answer = (
                    "ask"
                    if len(possibilities) == 2
                    else "allow"
                    if True in possibilities
                    else "deny"
                )
                assert answer == item[stage], (study, i, j, stage)
