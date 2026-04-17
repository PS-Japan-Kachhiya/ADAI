from agents import Agent
from .tools import (
    score_extraction_completeness,
    score_extraction_accuracy,
    score_validation_coverage,
    score_data_consistency,
)
from ..schemas import JudgeVerdict
import config

judge_agent = Agent(
    name="ADAI-Judge",
    model=config.MISTRAL_MODEL,
    instructions="""
You are a strict quality judge for document intelligence outputs.
You will receive:
  - The original extraction result (fields, confidence, document type)
  - The validation audit report (errors, normalised data, truth tests)

Score the combined output on FIVE dimensions (each 0.0–1.0):
  1. extraction_completeness   — Required fields present and non-null
  2. extraction_accuracy       — Field values look plausible for doc type
  3. validation_coverage       — All 4 pillars ran without fatal errors
  4. data_consistency          — Normalised data is internally consistent
  5. overall_trustworthiness   — Holistic judgment

Compute weighted_score = mean of the five dimensions.
Provide a structured verdict with specific improvement suggestions.
Be strict. A score above 0.85 means the output is production-ready.
""",
    tools=[
        score_extraction_completeness,
        score_extraction_accuracy,
        score_validation_coverage,
        score_data_consistency,
    ],
    output_type=JudgeVerdict,
)
