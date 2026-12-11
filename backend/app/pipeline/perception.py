"""Gemini call 1: video (1..MAX_VIEWS camera views) -> neutral, timestamped observations."""
from __future__ import annotations

from pathlib import Path

from ..config import settings
from ..schemas import PerceptionOut
from ..tracing import drop, step_outputs, traceable
from . import mock

PROMPT = (Path(__file__).resolve().parents[1] / "prompts" / "perception.md").read_text(encoding="utf-8")


def _video_input(f):
    """Uploaded file -> content part. VIDEO_FPS overrides Gemini's default sampling of 1 frame per second."""
    if not settings.video_fps:
        return f
    from google.genai import types

    return types.Part(file_data=types.FileData(file_uri=f.uri, mime_type=f.mime_type),
                      video_metadata=types.VideoMetadata(fps=settings.video_fps))


@traceable(name="perception", process_inputs=drop("client"), process_outputs=step_outputs)
def run(client, video_paths: list[str], description: str) -> tuple[PerceptionOut, dict]:
    if client is None:
        return mock.perception(len(video_paths)), mock.usage("perception")
    uploaded = []
    try:
        contents: list = []
        for i, path in enumerate(video_paths):
            f = client.upload_video(path)
            uploaded.append(f)
            contents += [f"Camera view {i}:", _video_input(f)]
        contents.append(
            f"Number of views: {len(video_paths)}.\n"
            f"Referee's description of the incident (may be empty): {description.strip() or '(none)'}\n"
            "Report the observations."
        )
        return client.generate(call="perception", contents=contents, out=PerceptionOut, system=PROMPT)
    finally:
        for f in uploaded:
            client.delete_file(f)
