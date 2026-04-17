from agents import Agent
from .tools import (
    math_check,
    llm_sanity_check,
    normalise_data,
    run_truth_tests,
    compute_validation_score,
)
from .schemas import AuditReport
import config

validation_agent = Agent(
    name="ADAI-Validator",
    model=config.MISTRAL_MODEL,
    instructions="""
You are a data quality validation specialist. You will be given extracted document data.
Execute all four validation pillars in order:
1. math_check       -> logical/arithmetic consistency (no LLM)
2. llm_sanity       -> contextual common-sense check (LLM)
3. normalise_data   -> standardise dates, phones, currencies
4. truth_tests      -> generate + run 3 logical assertions (LLM)
Compute a final confidence score. Return a complete AuditReport.
Never skip a pillar. If a pillar errors, log it and continue.
""",
    tools=[
        math_check,
        llm_sanity_check,
        normalise_data,
        run_truth_tests,
        compute_validation_score,
    ],
    output_type=AuditReport,
)
