import os
import time
import gradio as gr
from google import genai
from google.genai import types
from pydantic import BaseModel, Field


class DimensionFeedback(BaseModel):
    score: int = Field(ge=1, le=5)
    observation: str
    timestamps: list[str]


class ClassAssessment(BaseModel):
    quality_rating: str = Field(
        description="Must be one of: Poor, Average, Good, Excellent"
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
- Poor: Minimal two-way child engagement, confusing or disorganized delivery, or persistent audio/visual barriers blocking learning.
- Average: Mostly one-way instruction or mechanical Q&A; functional delivery but limited adaptation to the child.
- Good: Clear instruction, friendly tone, and active child participation with minor missed opportunities.
- Excellent: Strong two-way interaction, warm adaptive pacing, clear scaffolding, and effective visual/screen use.

Do not penalize a class unfairly for brief, harmless background noise or isolated moments unless they disrupt learning.
Always ground observations in specific behaviors and MM:SS timestamps from the recording.
"""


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
