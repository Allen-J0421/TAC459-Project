from app.pipeline.training import score_verdict

AI = {"severity": "Offence + Yellow Card", "action_type": "Tackle"}


def ans(sev, act):
    return {"severity": sev, "action_type": act, "restart": "Unknown"}


def test_exact_match_scores_100():
    v = score_verdict(ans("Offence + Yellow Card", "Tackle"), AI)
    assert v["vs_ai"]["points"] == 100 and v["vs_expert"] is None


def test_offence_agrees_but_wrong_card_gets_partial():
    v = score_verdict(ans("Offence + Red Card", "Tackle"), AI)["vs_ai"]
    assert v["severity_match"] is False and v["offence_agrees"] is True and v["points"] == 70


def test_no_offence_vs_offence_and_wrong_action():
    assert score_verdict(ans("No Offence", "Dive"), AI)["vs_ai"]["points"] == 0


def test_inconclusive_ai_scores_action_only_and_expert_is_compared():
    v = score_verdict(ans("No Offence", "Tackle"), {"severity": "Inconclusive", "action_type": "Tackle"},
                      expert_label={"severity": "No Offence", "action_type": "Challenge"})
    assert v["vs_ai"]["severity_match"] is None and v["vs_ai"]["points"] == 100
    assert v["vs_expert"]["points"] == 60
