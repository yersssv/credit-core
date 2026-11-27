import pytest

from scp.pipeline.states import TRANSITIONS, IllegalTransition, Status, check_transition, progress


def test_every_status_has_transition_entry():
    assert set(TRANSITIONS) == set(Status)


def test_happy_path_is_legal():
    path = ["DRAFT", "SUBMITTED", "VALIDATION", "ENRICHMENT", "SCORING", "OFFER_READY", "ACCEPTED", "DISBURSED"]
    for a, b in zip(path, path[1:]):
        check_transition(Status(a), Status(b))


@pytest.mark.parametrize("src,dst", [("DRAFT", "SCORING"), ("DISBURSED", "DRAFT"), ("DECLINED", "OFFER_READY"),
                                     ("OFFER_READY", "DECLINED"), ("WITHDRAWN", "SUBMITTED"), ("SCORING", "ACCEPTED")])
def test_illegal_transitions_raise(src, dst):
    with pytest.raises(IllegalTransition):
        check_transition(Status(src), Status(dst))


def test_declined_can_only_go_to_manual_review():
    assert TRANSITIONS[Status.DECLINED] == {Status.MANUAL_REVIEW}


def test_progress_marks_done_current_pending():
    p = progress(Status.SCORING)
    states = [s["state"] for s in p]
    assert states[:3] == ["done"] * 3 and states[3] == "current" and set(states[4:]) == {"pending"}


def test_progress_for_disbursed_is_all_done_and_draft_all_pending():
    assert all(s["state"] == "done" for s in progress(Status.DISBURSED))
    assert all(s["state"] == "pending" for s in progress(Status.DRAFT))
