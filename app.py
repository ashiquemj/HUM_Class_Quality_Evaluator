import asyncio
from datetime import datetime
import os
from pathlib import Path
import random
import sys
import tempfile
import time
import urllib.request

if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import gradio as gr
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field


class DimensionFeedback(BaseModel):
    score: int = Field(ge=1, le=5, description="Score from 1 (very weak) to 5 (strong)")
    observation: str
    timestamps: list[str]


class ClassAssessment(BaseModel):
    quality_rating: str = Field(
        description="Must be strictly one of: Weak, Average, Good, Excellent"
    )
    summary: str
    child_engagement: DimensionFeedback
    teaching_tone_and_pacing: DimensionFeedback
    instructional_clarity_and_scaffolding: DimensionFeedback
    screen_and_visual_effectiveness: DimensionFeedback
    misleading_or_noisy_factors: list[str]
    top_recommendations: list[str]


SYSTEM_INSTRUCTION = """
You are an expert evaluator of live online classes for children.
Assess the recording holistically using BOTH audio (tone, warmth, turn-taking, pauses, child speech)
and visuals (screen sharing, whiteboard/activities, visual clarity, distractions).

Calibration rules:
- Weak: Severe breakdowns—such as persistent unintelligible audio or broken video blocking learning, confusing or disorganized instruction, or near-total absence of student interaction or guidance.
- Average: Core topic is covered and students respond (even briefly or mechanically, such as short answers or single moves), despite flat energy, reliance on external videos/slides, choppy transitions, or occasional dead air/waiting.
- Good: Clear instruction, friendly tone, and active child participation with minor missed opportunities.
- Excellent: Strong two-way interaction, warm adaptive pacing, clear scaffolding, and effective visual/screen use.

Do not penalize a class unfairly for brief, harmless background noise or isolated moments unless they disrupt learning.
Always ground observations in specific behaviors and MM:SS timestamps from the recording.
"""


def _download_video_url(url: str) -> str:
    url = url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise ValueError("Video URL must start with http:// or https://.")

    suffix = Path(url.split("?")[0]).suffix.lower()
    if suffix not in {".mp4", ".mov", ".webm", ".mkv", ".avi"}:
        suffix = ".mp4"

    tmp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp_path = tmp_file.name
    tmp_file.close()

    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp_path, "wb") as out:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
    return tmp_path


def _format_markdown_report(data: ClassAssessment) -> str:
    dims = [
        ("Child Engagement & Turn-Taking", data.child_engagement),
        ("Teaching Tone & Pacing", data.teaching_tone_and_pacing),
        ("Instructional Clarity & Scaffolding", data.instructional_clarity_and_scaffolding),
        ("Screen & Visual Effectiveness", data.screen_and_visual_effectiveness),
    ]

    lines = [
        f"## Quality Rating: **{data.quality_rating}**",
        "",
        f"**Overview:** {data.summary}",
        "",
        "### Dimension Breakdown",
    ]

    for label, fb in dims:
        ts_str = ", ".join(fb.timestamps) if fb.timestamps else "N/A"
        lines.append(f"- **{label} ({fb.score}/5):** {fb.observation} *(Timestamps: {ts_str})*")

    lines.append("")
    lines.append("### Noisy or Potentially Misleading Signals Checked")
    if data.misleading_or_noisy_factors:
        for item in data.misleading_or_noisy_factors:
            lines.append(f"- {item}")
    else:
        lines.append("- None noted.")

    lines.append("")
    lines.append("### Actionable Recommendations")
    for idx, rec in enumerate(data.top_recommendations, start=1):
        lines.append(f"{idx}. {rec}")

    return "\n".join(lines)


def _generate_with_retry(
    client: genai.Client,
    contents: list,
    config: types.GenerateContentConfig,
    on_retry=None,
):
    models_to_try = ["gemini-3.8-flash", "gemini-2.5-flash"]
    max_retries_per_model = 4

    for model_name in models_to_try:
        for attempt in range(max_retries_per_model):
            try:
                return client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
            except errors.ServerError as exc:
                is_503 = (
                    getattr(exc, "code", None) == 503
                    or "503" in str(exc)
                    or "UNAVAILABLE" in str(exc)
                )
                if not is_503:
                    raise

                delay = min(30.0, (2 ** attempt) * 2.0 + random.uniform(0.2, 1.0))
                if attempt < max_retries_per_model - 1:
                    if on_retry:
                        on_retry(model_name, attempt + 1, delay)
                    time.sleep(delay)
                elif model_name != models_to_try[-1]:
                    if on_retry:
                        on_retry(model_name, attempt + 1, 0.0, switching=True)
                    break
                else:
                    raise


def assess_class_recording(
    video_path: str | None,
    video_url: str | None,
    api_key: str,
    progress: gr.Progress = gr.Progress(),
):
    key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if not key:
        yield "Error: Please provide a Gemini API key or set `GEMINI_API_KEY`.", ""
        return

    start_dt = datetime.now()
    start_str = start_dt.strftime("%I:%M:%S %p")
    start_perf = time.perf_counter()

    def _timing_banner(end_str: str | None = None, duration_sec: float | None = None) -> str:
        if end_str is None:
            return f"**Start Time:** `{start_str}` | **Status:** Running...\n\n---\n\n"
        return (
            f"**Start Time:** `{start_str}` &nbsp;|&nbsp; "
            f"**End Time:** `{end_str}` &nbsp;|&nbsp; "
            f"**Total Time:** `{duration_sec:.1f}s`\n\n---\n\n"
        )

    downloaded_path = None
    source_path = video_path

    try:
        progress(0.05, desc="Preparing video source...")
        yield _timing_banner() + "⏳ Preparing video source...", ""

        if not source_path and video_url and video_url.strip():
            progress(0.15, desc="Downloading video from URL...")
            yield _timing_banner() + "⏳ Downloading video from URL...", ""
            downloaded_path = _download_video_url(video_url)
            source_path = downloaded_path

        if not source_path:
            yield _timing_banner(
                datetime.now().strftime("%I:%M:%S %p"),
                time.perf_counter() - start_perf,
            ) + "Error: Please upload a class recording or provide a direct video URL.", ""
            return

        client = genai.Client(api_key=key)

        progress(0.30, desc="Uploading recording to Gemini...")
        yield _timing_banner() + "⏳ Uploading recording to Gemini (this can take 20–40s for larger videos)...", ""
        uploaded = client.files.upload(file=source_path)

        try:
            poll_count = 0
            while uploaded.state.name == "PROCESSING":
                poll_count += 1
                progress(min(0.70, 0.35 + poll_count * 0.05), desc="Processing video on Gemini...")
                yield _timing_banner() + f"⏳ Gemini is processing the video frames/audio (check #{poll_count})...", ""
                time.sleep(2)
                uploaded = client.files.get(name=uploaded.name)

            if uploaded.state.name != "ACTIVE":
                yield _timing_banner(
                    datetime.now().strftime("%I:%M:%S %p"),
                    time.perf_counter() - start_perf,
                ) + f"Error: File processing failed with state `{uploaded.state.name}`.", ""
                return

            progress(0.80, desc="Evaluating class quality...")
            yield _timing_banner() + "⏳ Evaluating class quality (analyzing audio, visuals, and teaching rubric)...", ""

            retry_note = {"msg": ""}

            def _on_retry(model_name: str, attempt: int, delay: float, switching: bool = False):
                if switching:
                    retry_note["msg"] = f" (`{model_name}` busy; trying fallback model...)"
                else:
                    retry_note["msg"] = f" (503 high demand on `{model_name}`; retry #{attempt} in {delay:.1f}s...)"

            response = _generate_with_retry(
                client=client,
                contents=[
                    uploaded,
                    "Evaluate this online class recording for children and return a structured assessment.",
                ],
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=ClassAssessment,
                    thinking_config=types.ThinkingConfig(thinking_level="LOW"),
                ),
                on_retry=_on_retry,
            )

            end_str = datetime.now().strftime("%I:%M:%S %p")
            total_sec = time.perf_counter() - start_perf

            progress(1.0, desc="Done")
            raw_json = response.text or "{}"
            parsed = ClassAssessment.model_validate_json(raw_json)
            yield _timing_banner(end_str, total_sec) + _format_markdown_report(parsed), raw_json
        finally:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:
                pass
    except Exception as exc:
        end_str = datetime.now().strftime("%I:%M:%S %p")
        total_sec = time.perf_counter() - start_perf
        yield _timing_banner(end_str, total_sec) + f"Error during assessment: `{type(exc).__name__}: {exc}`", ""
    finally:
        if downloaded_path and os.path.exists(downloaded_path):
            try:
                os.remove(downloaded_path)
            except Exception:
                pass


CUSTOM_CSS = """
#report-panel,
#report-panel .prose,
#report-panel > div {
    max-height: none !important;
    height: auto !important;
    overflow: visible !important;
}
#report-card {
    padding: 16px;
    border-radius: 10px;
    border: 1px solid var(--border-color-primary);
    background: var(--background-fill-secondary);
    overflow: visible !important;
}
"""

with gr.Blocks(title="Class Quality Evaluator") as demo:
    gr.Markdown("# HUMANITI AI-Online Class Quality Evaluator")
    gr.Markdown(
        "Upload a class recording or enter a direct video link to classify quality "
        "(**Weak / Average / Good / Excellent**) with timestamped evidence."
    )

    with gr.Row(equal_height=False):
        with gr.Column(scale=1):
            video_input = gr.Video(label="Upload Class Recording (MP4 / MOV / WebM)")
            url_input = gr.Textbox(
                label="Or Direct Video URL (optional)",
                placeholder="https://example.com/sample-class.mp4",
            )
            api_key_input = gr.Textbox(
                label="Gemini API Key (optional if set in environment)",
                type="password",
                placeholder="Provide / Enter the Token",
            )
            submit_btn = gr.Button("Assess Class", variant="primary")

        with gr.Column(scale=1, elem_id="report-card"):
            report_output = gr.Markdown(
                value="*Upload a class recording and click **Assess Class** to start evaluation.*",
                elem_id="report-panel",
            )
            with gr.Accordion("Raw Structured JSON", open=False):
                json_output = gr.Code(label="JSON Output", language="json")

    submit_btn.click(
        fn=assess_class_recording,
        inputs=[video_input, url_input, api_key_input],
        outputs=[report_output, json_output],
    )

if __name__ == "__main__":
    demo.launch(css=CUSTOM_CSS)