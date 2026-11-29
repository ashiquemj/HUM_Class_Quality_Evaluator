import os
<<<<<<< HEAD
import time
=======
import tempfile
import time

import urllib.request
from pathlib import Path

import asyncio
import sys

if sys.platform.startswith("win"):
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

>>>>>>> 6115db4 (Update model with latest code)
import gradio as gr
from google import genai
from google.genai import types
from pydantic import BaseModel, Field


class DimensionFeedback(BaseModel):
<<<<<<< HEAD
    score: int = Field(ge=1, le=5)
=======
    score: int = Field(ge=1, le=5, description="Score from 1 (very weak) to 5 (strong)")
>>>>>>> 6115db4 (Update model with latest code)
    observation: str
    timestamps: list[str]


class ClassAssessment(BaseModel):
    quality_rating: str = Field(
<<<<<<< HEAD
        description="Must be one of: Poor, Average, Good, Excellent"
=======
        description="Must be strictly one of: Week, Average, Good, Excellent"
>>>>>>> 6115db4 (Update model with latest code)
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
<<<<<<< HEAD
- Poor: Minimal two-way child engagement, confusing or disorganized delivery, or persistent audio/visual barriers blocking learning.
=======
- Week: Minimal two-way child engagement, confusing or disorganized delivery, or persistent audio/visual barriers blocking learning.
>>>>>>> 6115db4 (Update model with latest code)
- Average: Mostly one-way instruction or mechanical Q&A; functional delivery but limited adaptation to the child.
- Good: Clear instruction, friendly tone, and active child participation with minor missed opportunities.
- Excellent: Strong two-way interaction, warm adaptive pacing, clear scaffolding, and effective visual/screen use.

Do not penalize a class unfairly for brief, harmless background noise or isolated moments unless they disrupt learning.
Always ground observations in specific behaviors and MM:SS timestamps from the recording.
"""


<<<<<<< HEAD
def assess_class_recording(video_path: str, api_key: str) -> str:
    key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if not key:
        return "Error: Please provide a Gemini API key or set GEMINI_API_KEY."
    if not video_path:
        return "Error: Please upload a class recording."

    client = genai.Client(api_key=key)
    uploaded = client.files.upload(file=video_path)

    try:
        while uploaded.state.name == "PROCESSING":
            time.sleep(2)
            uploaded = client.files.get(name=uploaded.name)

        if uploaded.state.name != "ACTIVE":
            return f"Error: File processing failed with state {uploaded.state.name}."

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[
                uploaded,
                "Evaluate this online class recording for children and return a detailed assessment.",
            ],
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=ClassAssessment,
                temperature=0.2,
            ),
        )
        return response.text
    finally:
        try:
            client.files.delete(name=uploaded.name)
        except Exception:
            pass


with gr.Blocks(title="8x8 Class Quality Evaluator") as demo:
    gr.Markdown("# Online Class Quality Evaluator")
    gr.Markdown("Upload a class recording to classify quality (**Poor / Average / Good / Excellent**) with timestamped evidence.")

    with gr.Row():
        video_input = gr.Video(label="Class Recording (MP4 / MOV / WebM)")
        api_key_input = gr.Textbox(
            label="Gemini API Key (optional if set in environment)",
            type="password",
            placeholder="AIza...",
        )

    submit_btn = gr.Button("Assess Class", variant="primary")
    output_json = gr.Code(label="Assessment Output (JSON)", language="json")

    submit_btn.click(
        fn=assess_class_recording,
        inputs=[video_input, api_key_input],
        outputs=output_json,
    )

if __name__ == "__main__":
    demo.launch()
=======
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

    downloaded_path = None
    source_path = video_path

    try:
        progress(0.05, desc="Preparing video source...")
        yield "⏳ Preparing video source...", ""

        if not source_path and video_url and video_url.strip():
            progress(0.15, desc="Downloading video from URL...")
            yield "⏳ Downloading video from URL...", ""
            downloaded_path = _download_video_url(video_url)
            source_path = downloaded_path

        if not source_path:
            yield "Error: Please upload a class recording or provide a direct video URL.", ""
            return

        client = genai.Client(api_key=key)

        progress(0.30, desc="Uploading recording to Gemini...")
        yield "⏳ Uploading recording to Gemini (this can take 20–40s for larger videos)...", ""
        uploaded = client.files.upload(file=source_path)

        try:
            poll_count = 0
            while uploaded.state.name == "PROCESSING":
                poll_count += 1
                progress(min(0.70, 0.35 + poll_count * 0.05), desc="Processing video on Gemini...")
                yield f"⏳ Gemini is processing the video frames/audio (check #{poll_count})...", ""
                time.sleep(2)
                uploaded = client.files.get(name=uploaded.name)

            if uploaded.state.name != "ACTIVE":
                yield f"Error: File processing failed with state `{uploaded.state.name}`.", ""
                return

            progress(0.80, desc="Evaluating class quality...")
            yield "⏳ Analyzing audio, visuals, and teaching rubric...", ""

            response = client.models.generate_content(
                model="gemini-3.8-flash",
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
            )

            progress(1.0, desc="Done")
            raw_json = response.text or "{}"
            parsed = ClassAssessment.model_validate_json(raw_json)
            yield _format_markdown_report(parsed), raw_json
        finally:
            try:
                client.files.delete(name=uploaded.name)
            except Exception:
                pass
    except Exception as exc:
        yield f"Error during assessment: `{type(exc).__name__}: {exc}`", ""
    finally:
        if downloaded_path and os.path.exists(downloaded_path):
            try:
                os.remove(downloaded_path)
            except Exception:
                pass

with gr.Blocks(title="Class Quality Evaluator") as demo:
    gr.Markdown("# HUMANITI AI-Online Class Quality Evaluator")
    gr.Markdown(
        "Upload a class recording or enter a direct video link to classify quality "
        "(**Week / Average / Good / Excellent**) with timestamped evidence."
    )

    with gr.Row():
        with gr.Column():
            video_input = gr.Video(label="Upload Class Recording (MP4 / MOV / WebM)")
            url_input = gr.Textbox(
                label="Or Direct Video URL (optional)",
                placeholder="https://example.com/sample-class.mp4",
            )
            api_key_input = gr.Textbox(
                label="Gemini API Key (optional if set in environment)",
                type="password",
                placeholder="AIza...",
            )
            submit_btn = gr.Button("Assess Class", variant="primary")

        with gr.Column():
            report_output = gr.Markdown(label="Assessment Report")
            with gr.Accordion("Raw Structured JSON", open=False):
                json_output = gr.Code(label="JSON Output", language="json")

    submit_btn.click(
        fn=assess_class_recording,
        inputs=[video_input, url_input, api_key_input],
        outputs=[report_output, json_output],
    )

if __name__ == "__main__":
    demo.launch()
>>>>>>> 6115db4 (Update model with latest code)
