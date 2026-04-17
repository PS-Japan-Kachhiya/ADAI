from agents import Agent
from ..extraction.agent import extraction_agent
from ..validation.agent import validation_agent
from ..judge.agent import judge_agent

call_extraction_agent = extraction_agent.as_tool(
    tool_name="call_extraction_agent",
    tool_description=(
        "Extract structured data from a document file. "
        "Input: {file_path: str, force_ocr: bool}. "
        "Returns ExtractionResult with all fields, confidence score, and output file paths."
    ),
)

call_validation_agent = validation_agent.as_tool(
    tool_name="call_validation_agent",
    tool_description=(
        "Validate extracted document data through 4 quality pillars. "
        "Input: ExtractionResult JSON. "
        "Returns AuditReport with errors, normalised data, and truth test results."
    ),
)

call_judge_agent = judge_agent.as_tool(
    tool_name="call_judge_agent",
    tool_description=(
        "Judge the combined quality of extraction + validation output. "
        "Input: {extraction: ExtractionResult, audit: AuditReport}. "
        "Returns JudgeVerdict with dimension scores and production-readiness flag."
    ),
)
