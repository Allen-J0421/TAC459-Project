"""LangSmith tracing: trace shape per case, and the Gemini llm run's inputs/outputs (local mode, nothing sent)."""
from types import SimpleNamespace

from langsmith.run_helpers import trace, tracing_context

from app import db
from app.config import settings
from app.gemini_client import GeminiClient
from app.pipeline import runner
from app.schemas import FeedbackOut
from app.tracing import llm_inputs, llm_outputs

from .test_api import FakeGemini


def _feedback(score=70):
    return FeedbackOut(assessment="ok", strengths=[], gaps=[], misconceptions=[], rule_refs=[],
                       personalized_tip="t", score=score, addressed_node_ids=[], missed_node_ids=[])


def _names(run):
    return [run.name, [_names(c) for c in run.child_runs]]


def test_case_is_one_trace_with_pipeline_steps(monkeypatch):
    monkeypatch.setattr(settings, "mock_gemini", False)
    monkeypatch.setattr(runner, "get_client", lambda: FakeGemini())
    db.init_db()
    db.create_case(case_id="c1", mode="review", description="Defender slides in",
                   video_paths=["/tmp/a.mp4"], profile_id=None)
    with tracing_context(enabled="local"), trace("test") as root:
        runner.run_pipeline("c1")
    assert db.get_case("c1")["status"] == "done"
    (case_run,) = root.child_runs
    assert case_run.name == "refai.case" and case_run.inputs["case_id"] == "c1"
    assert [c.name for c in case_run.child_runs] == ["perception", "reasoning", "graph_check"]
    assert "client" not in case_run.child_runs[0].inputs and "book" not in case_run.child_runs[1].inputs
    assert case_run.outputs["decision"]["severity"]


def test_failed_case_trace_records_error(monkeypatch):
    def boom():
        raise RuntimeError("no key")
    monkeypatch.setattr(settings, "mock_gemini", False)
    monkeypatch.setattr(runner, "get_client", boom)
    db.init_db()
    db.create_case(case_id="c2", mode="review", description="", video_paths=["/tmp/a.mp4"], profile_id=None)
    with tracing_context(enabled="local"), trace("test") as root:
        runner.run_pipeline("c2")  # error is still reported to the UI, not raised
    assert db.get_case("c2")["status"] == "error"
    assert "no key" in root.child_runs[0].error


class _FakeModels:
    def generate_content(self, *, model, contents, config):
        um = SimpleNamespace(prompt_token_count=1200, candidates_token_count=80, thoughts_token_count=300,
                             total_token_count=1580)
        text = _feedback().model_dump_json()
        return SimpleNamespace(usage_metadata=um, text=text)


def test_gemini_call_is_llm_run_with_tokens_and_video_placeholder():
    gc = object.__new__(GeminiClient)
    gc.client, gc.model = SimpleNamespace(models=_FakeModels()), "gemini-test"
    video = SimpleNamespace(name="files/abc", display_name="clip.mp4", uri="https://x", mime_type="video/mp4")
    with tracing_context(enabled="local"), trace("test") as root:
        fb, usage = gc.generate(call="feedback", contents=["Camera view 0:", video, "Report."], out=FeedbackOut,
                                system="SYS")
    assert fb.score == 70 and usage["thinking_tokens"] == 300
    (run,) = root.child_runs
    assert run.name == "gemini:feedback" and run.run_type == "llm"
    meta = run.extra["metadata"]
    assert meta["ls_provider"] == "google" and meta["ls_model_name"] == "gemini-test"
    user = run.inputs["messages"][1]["content"]
    assert "[video file clip.mp4 · video/mp4]" in user and "https://x" not in user
    assert run.outputs["usage_metadata"] == {"input_tokens": 1200, "output_tokens": 80, "total_tokens": 1580,
                                             "output_token_details": {"reasoning": 300}}


def test_llm_helpers_handle_text_only_calls():
    msgs = llm_inputs({"contents": ["hello"], "system": "s", "out": FeedbackOut})["messages"]
    assert msgs == [{"role": "system", "content": "s"}, {"role": "user", "content": "hello"}]
    out = llm_outputs((_feedback(1), {"prompt_tokens": 5, "output_tokens": 2}))
    assert out["usage_metadata"] == {"input_tokens": 5, "output_tokens": 2, "total_tokens": 7}
