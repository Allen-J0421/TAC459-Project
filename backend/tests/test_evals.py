"""Eval harness: label mapping, splits, metrics, and an end-to-end run with a fake Gemini client."""
from __future__ import annotations

import json

import pytest

from app.pipeline import mock
from app.pipeline import perception as perception_mod
from app.pipeline import reasoning as reasoning_mod
from app.schemas import ActionType, Severity
from evals import compare, metrics, run, splits
from evals.mvfoul import EvalItem, load_items
from tests.conftest import FIXTURES

ANNOTATIONS = FIXTURES / "mvfoul" / "annotations.json"
NO, NC, YC, RC = (Severity.NO_OFFENCE.value, Severity.OFFENCE_NO_CARD.value,
                  Severity.OFFENCE_YELLOW.value, Severity.OFFENCE_RED.value)


# ---------- labels ----------

def test_label_mapping():
    items = {i.action_id: i for i in load_items(ANNOTATIONS)}
    sev = {a: (i.gold_severity, i.borderline) for a, i in items.items()}
    assert sev["0"] == (NO, False) and sev["1"] == (NC, False) and sev["2"] == (YC, False) and sev["3"] == (RC, False)
    assert sev["4"] == (None, True)   # Between
    assert sev["5"] == (None, True)   # 2.0
    assert sev["6"] == (None, True)   # 4.0
    assert sev["7"] == (NC, False)    # Offence + "" on a Dive: VARS maps it to No Card
    assert sev["8"] == (None, True)   # Offence + "" otherwise: borderline
    assert items["1"].gold_action == ActionType.TACKLE.value
    assert items["2"].gold_action == ActionType.STANDING_TACKLE.value
    assert items["3"].gold_action == ActionType.HIGH_LEG.value
    assert items["9"].gold_action is None
    assert items["4"].gold_offence is None and items["5"].gold_offence is True and items["0"].gold_offence is False
    assert len(items["2"].views) == 3 and items["2"].views[0]["path"].endswith("action_2/clip_0.mp4")
    assert items["2"].views[1]["replay_speed"] == 2.0


def _synthetic(n_per: int = 30) -> list[EvalItem]:
    items, k = [], 0
    actions = [a.value for a in ActionType if a != ActionType.OTHER]
    for sev in (NO, NC, YC, RC, None):
        for j in range(n_per if sev != RC else 5):
            items.append(EvalItem(str(k), [], sev, actions[k % len(actions)], sev != NO, sev is None))
            k += 1
    return items


def test_splits_deterministic_and_stratified():
    items = _synthetic()
    dev1, hold1 = splits.make_splits(items)
    dev2, _ = splits.make_splits(items)
    assert dev1 == dev2
    assert not set(dev1) & set(hold1) and len(dev1) + len(hold1) == len(items)
    by_id = {i.action_id: i for i in items}
    count = lambda s: sum(1 for a in dev1 if by_id[a].gold_severity == s)
    assert count(RC) == 5 and count(NO) == 10 and count(NC) == 10 and count(YC) == 10
    assert sum(1 for a in dev1 if by_id[a].borderline) == 6
    assert {by_id[a].gold_action for a in dev1} == {i.gold_action for i in items}


# ---------- metrics ----------

def test_balanced_accuracy_and_confusion():
    pairs = [(NO, NO), (NO, NC), (NC, NC), (NC, NC), (NC, NC), (NC, None)]
    assert metrics.balanced_accuracy(pairs) == pytest.approx((0.5 + 0.75) / 2)
    assert metrics.confusion(pairs)[NC]["(error)"] == 1


def test_ece_and_risk_coverage():
    cc = [(0.95, True), (0.95, False), (0.55, True), (0.55, True)]
    value, table = metrics.ece(cc)
    # bin 0.9-1.0: conf .95 acc .5 -> .45 ; bin 0.5-0.6: conf .55 acc 1 -> .45 ; weights 1/2 each
    assert value == pytest.approx(0.45)
    assert [b["n"] for b in table] == [2, 2]
    rc = metrics.risk_coverage(cc)
    # ranked: T, F, T, T (stable sort keeps input order) -> risks 0, 1/2, 1/3, 1/4
    assert rc["aurc"] == pytest.approx((0 + 0.5 + 1 / 3 + 0.25) / 4)
    assert rc["acc_at_80"] == pytest.approx(1 - 0.25)  # ceil(0.8 * 4) = 4 answered


def test_noise_floor_ignores_errors():
    gold = {"severity": NC, "action": "Tackle", "offence": True, "borderline": False}
    ans = lambda sev: {"severity": sev, "action_type": "Tackle"}
    rows = [{"action_id": "1", "repeat": 0, "gold": gold, "pred": ans(NC)},
            {"action_id": "1", "repeat": 1, "gold": gold, "pred": None, "error": "429"},
            {"action_id": "2", "repeat": 0, "gold": gold, "pred": ans(NC)},
            {"action_id": "2", "repeat": 1, "gold": gold, "pred": ans(YC)}]
    assert metrics.noise_floor(rows) == {"actions_repeated": 1, "flipped": 1, "flipped_ids": ["2"]}


def test_score_row():
    gold = {"severity": YC, "action": "Tackle", "offence": True, "borderline": False}
    s = metrics.score_row(gold, {"severity": NC, "action_type": "Tackle", "confidence": 0.8, "review_recommended": False})
    assert s["severity_correct"] is False and s["within_one"] is True and s["action_correct"] is True
    assert s["offence_correct"] is True and s["points"] == 30 + 40
    s = metrics.score_row(gold, {"severity": Severity.INCONCLUSIVE.value, "action_type": "Tackle",
                                 "confidence": 0.3, "review_recommended": True})
    assert s["abstained"] and s["flagged"] and s["severity_correct"] is False and s["within_one"] is False
    s = metrics.score_row(gold, None)
    assert s["severity_correct"] is False and s["abstained"] is None


# ---------- end to end ----------

class FakeGemini:
    def __init__(self):
        self.calls = []

    def upload_video(self, path):
        return f"file:{path}"

    def delete_file(self, f):
        pass

    def generate(self, *, call, contents, out, system, temperature=None):
        self.calls.append(call)
        if call == "perception":
            return mock.perception(1), {**mock.usage(call), "model": "fake", "prompt_tokens": 100, "total_tokens": 120}
        from app.config import settings
        from app.rules_loader import load_rulebook
        return (mock.reasoning(mock.perception(1), load_rulebook(settings.rules_dir)),
                {**mock.usage(call), "model": "fake", "prompt_tokens": 50, "total_tokens": 60})


@pytest.fixture
def eval_env(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "EVALS_DIR", tmp_path / "evals")
    # run_eval swaps prompt constants; restore them after the test
    monkeypatch.setattr(perception_mod, "PROMPT", perception_mod.PROMPT)
    monkeypatch.setattr(reasoning_mod, "PROMPT", reasoning_mod.PROMPT)
    return tmp_path


def _args(*extra):
    return run.build_parser().parse_args(["--annotations", str(ANNOTATIONS), "--split", "all", "--no-trace",
                                          "--concurrency", "2", *extra])


def test_end_to_end_resume_cache_report(eval_env):
    fake = FakeGemini()
    run_dir = run.run_eval(_args("--tag", "t1"), client=fake)
    rows = run.load_rows(run_dir / "results.jsonl")
    assert len(rows) == 10 and not any(r["error"] for r in rows)
    assert fake.calls.count("perception") == 10 and fake.calls.count("reasoning") == 10
    by_id = {r["action_id"]: r for r in rows}  # the mock always answers Offence + No Card / Tackle
    assert by_id["1"]["scores"]["severity_correct"] is True and by_id["1"]["scores"]["action_correct"] is True
    assert by_id["2"]["scores"]["severity_correct"] is False and by_id["4"]["scores"]["severity_correct"] is None
    assert (run_dir / "report.md").exists() and (eval_env / "evals" / "leaderboard.md").exists()
    assert "Leaderboard" in (run_dir / "report.md").read_text()

    # resume: same config -> same dir, nothing re-run
    fake2 = FakeGemini()
    assert run.run_eval(_args("--tag", "t1"), client=fake2) == run_dir
    assert fake2.calls == []

    # reasoning-only change -> new run dir, perception served from cache
    prompt = eval_env / "reasoning.md"
    prompt.write_text(reasoning_mod.PROMPT + "\nExtra rule.", encoding="utf-8")
    fake3 = FakeGemini()
    run_dir3 = run.run_eval(_args("--tag", "t2", "--reasoning-prompt", str(prompt)), client=fake3)
    assert run_dir3 != run_dir
    assert fake3.calls.count("perception") == 0 and fake3.calls.count("reasoning") == 10
    assert all(r["perception_cached"] for r in run.load_rows(run_dir3 / "results.jsonl"))

    text = compare.compare(run_dir, run_dir3)
    assert "net +0.0" in text and "sign test" in text


def test_repeats_noise_floor_and_errors(eval_env):
    class Flaky(FakeGemini):
        def generate(self, **kw):
            if kw["call"] == "reasoning" and len(self.calls) == 1:
                self.calls.append("boom")
                raise RuntimeError("Gemini returned output that does not match the ReasoningOut schema")
            return super().generate(**kw)

    run_dir = run.run_eval(_args("--tag", "rep", "--ids", "0,1", "--repeats", "2", "--no-cache",
                                 "--concurrency", "1"), client=run.RetryingClient(Flaky(), base_delay_s=0))
    rows = run.load_rows(run_dir / "results.jsonl")
    assert len(rows) == 4 and not any(r["error"] for r in rows)  # the schema failure was retried
    summary = json.loads((run_dir / "summary.json").read_text())
    assert summary["noise"] == {"actions_repeated": 2, "flipped": 0, "flipped_ids": []}
