from agents import Agent
from .tools import (
    preprocess_document,
    extract_text,
    classify_document,
    extract_structured,
    score_confidence,
    export_formats,
)
from ..schemas import ExtractionResult
import config

extraction_agent = Agent(
    name="ADAI-Extractor",
    model=config.MISTRAL_MODEL,
    instructions="""
You are a document extraction specialist. You will be given a file path.
Use the tools provided in this exact order:
1. preprocess_document   -> detect type, quality, scanned flag
2. extract_text          -> use appropriate extractor (pdf/ocr/docx)
3. classify_document     -> identify one of 21 document types
4. extract_structured    -> extract fields per schema for that type
5. score_confidence      -> compute multi-metric confidence
6. export_formats        -> save JSON/CSV/XLSX/HTML outputs
Return a complete ExtractionResult. Never skip a step.
If any step fails, set the relevant field to null and record the error.
""",
    tools=[
        preprocess_document,
        extract_text,
        classify_document,
        extract_structured,
        score_confidence,
        export_formats,
    ],
    output_type=ExtractionResult,
)
