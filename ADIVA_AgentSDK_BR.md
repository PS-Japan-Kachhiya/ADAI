# ADAI → OpenAI Agents SDK Migration
## Business Requirements & Engineering Prompt
### For: Antigravity Engineering Team
### Version: 1.0 | Status: Final

---

## 0. TL;DR

Migrate **ADAI** (Automated Data Intelligence and Validation Agent) from its current monolithic FastAPI pipeline into a fully **agent-native architecture** using the **OpenAI Agents SDK**. The two core capabilities — document extraction and validation — become **tool-equipped sub-agents**. A central **Orchestrator Agent** governs the full workflow, enforces output consistency, and uses **LLM-as-Judge** to gate quality at every stage.

Keep the same LLM models (Mistral for extraction/validation logic; use OpenAI-compatible endpoints or a Mistral adapter). The REST API surface stays identical so existing clients are unaffected.

---

## 1. Background & Motivation

| Current State | Target State |
|---|---|
| Sequential Python function calls inside `extractor.py` and `logic.py` | Autonomous agents with tool calls, retries, and structured handoffs |
| Orchestration is implicit (call order in `extraction.py` route handler) | Explicit Orchestrator Agent with a published system prompt |
| LLM used only for extraction and sanity checks | LLM additionally used as Judge to score and gate outputs |
| No feedback loop between extraction and validation | Orchestrator can loop: re-extract if validation confidence < threshold |
| Manual retry logic | Agent SDK handles retries, timeouts, and streaming natively |

The migration unlocks: parallel tool execution, traceable agent runs, consistent structured outputs via `output_type`, and a clean boundary for future capability additions (e.g., a Search Agent, a Human-in-the-Loop Agent).

---

## 2. Scope

### In Scope
- Refactor `extractor.py` + all `extractors/` into an **Extraction Agent** with tools
- Refactor `agents/validator/logic.py` into a **Validation Agent** with tools
- Build a new **Orchestrator Agent** that owns end-to-end flow
- Build a new **Judge Agent** (LLM-as-Judge) that grades final output quality
- Write the Orchestrator system prompt (see `ADAI_Orchestrator_SystemPrompt.txt`)
- Update FastAPI route handlers to call `Runner.run()` instead of direct function calls
- Preserve all 21 schema types, 4 output formats, and existing REST endpoints

### Out of Scope
- Changing the LLM provider (stay on Mistral-compatible)
- Rewriting the OCR pipeline (Tesseract / EasyOCR stays as-is)
- Frontend / UI changes
- MongoDB schema changes

---

## 3. Agent Architecture

```
┌──────────────────────────────────────────────────────┐
│                  ORCHESTRATOR AGENT                  │
│  • Owns end-to-end workflow                          │
│  • Calls Extraction Agent as a tool                  │
│  • Calls Validation Agent as a tool                  │
│  • Calls Judge Agent as a tool                       │
│  • Decides retry / escalation                        │
│  • Returns final structured output                   │
└───────────────┬──────────────────────────────────────┘
                │ handoff / tool calls
     ┌──────────┼──────────┐
     ▼          ▼          ▼
┌─────────┐ ┌──────────┐ ┌──────────┐
│Extraction│ │Validation│ │  Judge   │
│  Agent  │ │  Agent   │ │  Agent   │
└────┬────┘ └────┬─────┘ └────┬─────┘
     │           │             │
  [Tools]     [Tools]       [Tools]
  preprocess  math_check    score_extraction
  pdf_extract llm_sanity    score_validation
  ocr_extract normalise     generate_verdict
  docx_extract truth_tests
  ai_classify
  ai_extract
  score_confidence
  export_formats
```

---

## 4. Agent Definitions

### 4.1 Orchestrator Agent

**File:** `backend/agents/orchestrator/agent.py`
**System Prompt:** `backend/agents/orchestrator/system_prompt.txt` *(see Section 8)*

```python
from agents import Agent, Runner
from .tools import call_extraction_agent, call_validation_agent, call_judge_agent

orchestrator = Agent(
    name="ADAI-Orchestrator",
    model="mistral-medium",          # or your Mistral-compatible model string
    instructions=open("backend/agents/orchestrator/system_prompt.txt").read(),
    tools=[
        call_extraction_agent,
        call_validation_agent,
        call_judge_agent,
    ],
    output_type=OrchestratorResult,  # Pydantic model — see Section 6
)
```

**Responsibilities:**
1. Receive the uploaded file path + optional hints (document_type override)
2. Call `call_extraction_agent` → get `ExtractionResult`
3. If extraction confidence < `MIN_EXTRACTION_CONFIDENCE` (default 0.55), retry once with a `force_ocr=True` hint
4. Call `call_validation_agent` with `ExtractionResult`
5. Call `call_judge_agent` with both results
6. If judge score < `MIN_JUDGE_SCORE` (default 0.70), escalate (log + flag for human review), do NOT retry infinitely
7. Return final `OrchestratorResult`

---

### 4.2 Extraction Agent

**File:** `backend/agents/extraction/agent.py`

```python
extraction_agent = Agent(
    name="ADAI-Extractor",
    model="mistral-medium",
    instructions="""
You are a document extraction specialist. You will be given a file path.
Use the tools provided in this exact order:
1. preprocess_document   → detect type, quality, scanned flag
2. extract_text          → use appropriate extractor (pdf/ocr/docx)
3. classify_document     → identify one of 21 document types
4. extract_structured    → extract fields per schema for that type
5. score_confidence      → compute multi-metric confidence
6. export_formats        → save JSON/CSV/XLSX/HTML outputs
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
```

**Tools mapping from current codebase:**

| Tool Function | Maps From | Description |
|---|---|---|
| `preprocess_document(file_path)` | `preprocessor.py` → `DocumentPreprocessor` | Detect type, quality score, scanned flag |
| `extract_text(file_path, file_type, force_ocr)` | `pdf_extractor.py`, `ocr_extractor.py`, `docx_extractor.py` | Raw text + tables |
| `classify_document(text_sample)` | `ai_agent.py` → `classify_document()` | Returns `{type, confidence, reasoning}` |
| `extract_structured(text, doc_type)` | `ai_agent.py` → `extract_structured_data()` | Schema-driven LLM extraction |
| `score_confidence(extracted_data, doc_type)` | `confidence_scorer.py` | Returns `{overall, grade, metrics}` |
| `export_formats(extraction_id, data)` | `exporters/` | Writes CSV, XLSX, HTML; returns file paths |

---

### 4.3 Validation Agent

**File:** `backend/agents/validation/agent.py`

```python
validation_agent = Agent(
    name="ADAI-Validator",
    model="mistral-medium",
    instructions="""
You are a data quality validation specialist. You will be given extracted document data.
Execute all four validation pillars in order:
1. math_check       → logical/arithmetic consistency (no LLM)
2. llm_sanity       → contextual common-sense check (LLM)
3. normalise_data   → standardise dates, phones, currencies
4. truth_tests      → generate + run 3 logical assertions (LLM)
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
```

**Tools mapping from current codebase:**

| Tool Function | Maps From | Description |
|---|---|---|
| `math_check(data, doc_type)` | `logic.py` Pillar 1 | Pure Python arithmetic checks |
| `llm_sanity_check(data, doc_type)` | `logic.py` Pillar 2 | Mistral common-sense audit |
| `normalise_data(data)` | `logic.py` Pillar 3 | Recursive walker → ISO dates, E.164 phones, float currencies |
| `run_truth_tests(data, doc_type)` | `logic.py` Pillar 4 | LLM generates + evaluates 3 assertions |
| `compute_validation_score(errors, truth_tests)` | `logic.py` score formula | Deducts per ERROR/WARNING/failed test |

---

### 4.4 Judge Agent (LLM-as-Judge)

**File:** `backend/agents/judge/agent.py`

This is a **new agent** with no equivalent in the current codebase.

```python
judge_agent = Agent(
    name="ADAI-Judge",
    model="mistral-medium",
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
```

**JudgeVerdict schema:**
```python
class JudgeVerdict(BaseModel):
    extraction_completeness: float
    extraction_accuracy: float
    validation_coverage: float
    data_consistency: float
    overall_trustworthiness: float
    weighted_score: float          # mean of above
    is_production_ready: bool      # weighted_score >= 0.85
    improvement_suggestions: List[str]
    requires_human_review: bool
    judge_reasoning: str
```

---

## 5. Wiring Sub-Agents as Tools on the Orchestrator

In the OpenAI Agents SDK, sub-agents are exposed as **tools** to the parent agent. Use the SDK's built-in `as_tool()` pattern:

```python
# backend/agents/orchestrator/tools.py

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
```

---

## 6. Pydantic Output Models

All agents use `output_type` for **guaranteed structured output**. Add these to `backend/agents/schemas.py`:

```python
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

class OrchestratorResult(BaseModel):
    extraction_id: str
    document_type: str
    extraction_confidence: float
    validation_confidence: float
    judge_score: float
    is_production_ready: bool
    requires_human_review: bool
    output_files: Dict[str, str]          # {json, csv, xlsx, html} → paths
    audit_report: AuditReport
    judge_verdict: JudgeVerdict
    total_processing_time_seconds: float
    pipeline_trace: List[str]             # step-by-step log for debugging

class ExtractionResult(BaseModel):
    extraction_id: str
    document_type: str
    classification_confidence: float
    extraction_confidence: float
    extracted_data: Dict[str, Any]
    tables: List[Dict]
    metadata: Dict[str, Any]
    output_files: Dict[str, str]
    processing_time_seconds: float
    errors: List[str]

# AuditReport — keep existing Pydantic model from backend/agents/validator/schemas.py
# JudgeVerdict — new model defined in Section 4.4
```

---

## 7. FastAPI Route Changes

The route handlers become thin wrappers around `Runner.run()`:

```python
# backend/api/routes/extraction.py  (AFTER migration)

from agents import Runner
from ...agents.orchestrator.agent import orchestrator
from ...agents.schemas import OrchestratorResult

@router.post("/api/extract", response_model=OrchestratorResult)
async def extract_document(file: UploadFile):
    file_path = await save_upload_file(file)
    result = await Runner.run(
        orchestrator,
        input=f"Process document at: {file_path}",
    )
    return result.final_output   # already an OrchestratorResult

# NOTE: /api/validate/{extraction_id} can still exist as a standalone route
# that calls the Validation Agent directly (not through the Orchestrator),
# for the use case of re-validating already-extracted data.
```

---

## 8. Orchestrator System Prompt

See companion file: **`ADAI_Orchestrator_SystemPrompt.txt`**

The prompt is written to enforce:
- Strict step ordering (extract → validate → judge)
- Consistent JSON output structure on every run
- Clear retry logic rules
- Escalation criteria for human review
- How to handle partial failures without crashing the whole pipeline

---

## 9. LLM-as-Judge Integration Details

### When the Judge Runs
- **Always** — after every extraction+validation cycle, before returning to the caller
- The Judge is not optional; its score is part of `OrchestratorResult`

### Judge Scoring Thresholds

| Score Range | Label | Action |
|---|---|---|
| 0.85 – 1.00 | ✅ Production-Ready | Return result immediately |
| 0.70 – 0.84 | ⚠️ Acceptable | Return with `requires_human_review: false`, log warning |
| 0.55 – 0.69 | 🔶 Borderline | Return with `requires_human_review: true`, alert ops |
| 0.00 – 0.54 | ❌ Failed | Return with `is_production_ready: false`, escalate to human queue |

### Preventing Judge Bias
- The Judge agent must NOT see the extraction confidence score during scoring (prevents anchoring). Pass only raw field data and validation errors.
- Use temperature=0 for the Judge agent to ensure deterministic scoring.
- Log all judge reasoning to `outputs/logs/judge_<extraction_id>.json` for auditing.

---

## 10. Directory Structure (After Migration)

```
ADAI/
├── backend/
│   ├── agents/
│   │   ├── orchestrator/
│   │   │   ├── agent.py            ← NEW: Orchestrator Agent definition
│   │   │   ├── tools.py            ← NEW: Sub-agents wired as tools
│   │   │   └── system_prompt.txt   ← NEW: Orchestrator system prompt
│   │   ├── extraction/
│   │   │   ├── agent.py            ← NEW: Extraction Agent definition
│   │   │   └── tools.py            ← NEW: Tool functions wrapping existing extractors
│   │   ├── validation/
│   │   │   ├── agent.py            ← NEW: Validation Agent definition
│   │   │   ├── tools.py            ← NEW: Tool functions wrapping existing logic.py
│   │   │   └── schemas.py          ← KEEP: AuditReport (no change)
│   │   ├── judge/
│   │   │   ├── agent.py            ← NEW: Judge Agent definition
│   │   │   └── tools.py            ← NEW: Scoring tool functions
│   │   └── schemas.py              ← NEW: Shared Pydantic models
│   │
│   ├── extractors/                 ← KEEP: No changes (called by extraction tools)
│   ├── schemas/                    ← KEEP: No changes (21 document schemas)
│   ├── exporters/                  ← KEEP: No changes
│   ├── ai_agent.py                 ← KEEP: Mistral integration (called by tools)
│   ├── confidence_scorer.py        ← KEEP: Called by extraction tools
│   │
│   └── api/
│       └── routes/
│           ├── extraction.py       ← UPDATE: Use Runner.run(orchestrator, ...)
│           └── validation.py       ← UPDATE: Use Runner.run(validation_agent, ...)
│
└── outputs/
    └── logs/
        └── judge_<id>.json         ← NEW: Judge reasoning logs
```

---

## 11. Dependencies to Add

```txt
# requirements.txt additions
openai-agents>=0.1.0       # OpenAI Agents SDK
```

If using Mistral with the OpenAI Agents SDK, configure a custom model provider:

```python
# backend/config.py addition
from agents import set_default_openai_client
from openai import AsyncOpenAI

mistral_client = AsyncOpenAI(
    api_key=settings.MISTRAL_API_KEY,
    base_url="https://api.mistral.ai/v1",
)
set_default_openai_client(mistral_client)
```

---

## 12. Implementation Phases

### Phase 1 — Foundation (Week 1)
- [ ] Add `openai-agents` to requirements
- [ ] Configure Mistral as custom OpenAI client
- [ ] Create `backend/agents/schemas.py` with all Pydantic models
- [ ] Write tool functions for Extraction Agent (thin wrappers around existing code)

### Phase 2 — Sub-Agents (Week 2)
- [ ] Build and test Extraction Agent in isolation
- [ ] Build and test Validation Agent in isolation
- [ ] Build and test Judge Agent in isolation
- [ ] Write unit tests for each agent with sample documents

### Phase 3 — Orchestration (Week 3)
- [ ] Write Orchestrator system prompt (`system_prompt.txt`)
- [ ] Wire sub-agents as tools on Orchestrator
- [ ] Implement retry logic and escalation rules
- [ ] Update FastAPI route handlers

### Phase 4 — Hardening (Week 4)
- [ ] End-to-end integration tests across all 21 document types
- [ ] Load test with batch endpoint (20 concurrent documents)
- [ ] Validate judge scoring consistency (run same doc 10x, scores must be within ±0.05)
- [ ] Update API documentation and Swagger schemas

---

## 13. Acceptance Criteria

| # | Criterion | How to Verify |
|---|---|---|
| AC-1 | All existing REST endpoints return identical response schemas | Diff current vs new Swagger specs |
| AC-2 | Extraction Agent produces ExtractionResult for all 21 document types | Automated test suite |
| AC-3 | Validation Agent runs all 4 pillars without skipping | Check `pipeline_trace` in result |
| AC-4 | Judge Agent score is deterministic (±0.05 variance on same input) | Run 10x, assert std_dev < 0.05 |
| AC-5 | Orchestrator retries extraction once if confidence < 0.55 | Mock low-confidence extractor |
| AC-6 | Human review flag is set when judge score < 0.70 | Assert flag in OrchestratorResult |
| AC-7 | Judge reasoning is logged per extraction_id | Check `outputs/logs/` |
| AC-8 | Batch endpoint handles 20 concurrent runs without error | Load test |
| AC-9 | Total latency increase vs current < 20% | Benchmark P95 latency |

---

## 14. Key Constraints

- **Do NOT change existing `extractors/`, `schemas/`, `exporters/` modules.** The new tool functions are thin adapters, not rewrites.
- **Do NOT change the MongoDB schema.** Extraction and audit records save identically.
- **The Judge Agent must never modify data.** It scores only; normalisation is Validation Agent's job.
- **Temperature=0 on Judge Agent.** Non-negotiable for consistency.
- **system_prompt.txt must be the single source of truth for Orchestrator behaviour.** Do not hardcode behavioural logic in `agent.py`.
