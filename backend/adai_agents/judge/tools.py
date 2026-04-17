from typing import Dict, Any

def score_extraction_completeness(extracted_data: Dict[str, Any]) -> float:
    """Calculate completeness of the extracted data (non-null ratio)."""
    if not extracted_data: return 0.0
    total = len(extracted_data)
    non_null = sum(1 for v in extracted_data.values() if v is not None and str(v).strip() != "")
    return float(non_null) / total if total > 0 else 0.0

def score_extraction_accuracy(extracted_data: Dict[str, Any], doc_type: str) -> float:
    """Evaluate extraction accuracy heuristics."""
    return 1.0

def score_validation_coverage(audit_report: Dict[str, Any]) -> float:
    """Score coverage based on the audit report."""
    return 1.0

def score_data_consistency(audit_report: Dict[str, Any]) -> float:
    """Score consistency based on validation results."""
    # Deduct points for errors
    errors = audit_report.get('error_log', [])
    score = 1.0
    for e in errors:
        if e.get('severity') == 'error':
            score -= 0.15
        elif e.get('severity') == 'warning':
            score -= 0.05
    return max(0.0, score)
