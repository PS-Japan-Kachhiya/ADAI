from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from .validation.schemas import AuditReport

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

class OrchestratorResult(BaseModel):
    extraction_id: str
    document_type: str
    extraction_confidence: float
    validation_confidence: float
    judge_score: float
    is_production_ready: bool
    requires_human_review: bool
    output_files: Dict[str, str]          # {json, csv, xlsx, html} -> paths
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
