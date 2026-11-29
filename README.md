# HUMANITI AI — Online Class Quality Evaluator

Evaluates live online class recordings for children using **Google Gemini (`gemini-3.8-flash`)**, **Gradio**, and **Pydantic** structured outputs, returning timestamped dimension scores, noisy/misleading signal checks, execution timing, and actionable recommendations.

## Features
- **Multimodal Assessment:** Evaluates audio tone, pacing, turn-taking, and pauses alongside screen sharing, visuals, and teaching flow.
- **Structured Rating Tiers:** Classifies sessions into **Weak**, **Average**, **Good**, or **Excellent** with `MM:SS` timestamps.
- **Live Progress & Timing:** Shows progress updates plus **Start Time**, **End Time**, and **Total Time**.
- **Flexible Input & Auth:** Supports video upload or direct video URLs, and accepts a Gemini API token in the UI or via `GEMINI_API_KEY`.

## Local Setup
1. Create and activate a virtual environment, then install dependencies:
   ```bash
   pip install -r requirements.txt