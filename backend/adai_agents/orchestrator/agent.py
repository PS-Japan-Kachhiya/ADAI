import os
from pathlib import Path
from agents import Agent
from .tools import call_extraction_agent, call_validation_agent, call_judge_agent
from ..schemas import OrchestratorResult
import config

# Note: system_prompt.txt should be in the same folder as this file
prompt_path = Path(__file__).parent / "system_prompt.txt"
instructions = ""
if prompt_path.exists():
    with open(prompt_path, "r", encoding="utf-8") as f:
        instructions = f.read()

orchestrator = Agent(
    name="ADAI-Orchestrator",
    model=config.MISTRAL_MODEL,
    instructions=instructions,
    tools=[
        call_extraction_agent,
        call_validation_agent,
        call_judge_agent,
    ],
    output_type=OrchestratorResult,
)
