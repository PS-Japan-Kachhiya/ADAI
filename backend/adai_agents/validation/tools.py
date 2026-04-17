from typing import Dict, Any, List, Tuple
from .logic import ValidationAgent
from .schemas import ValidationError, NormalisationChange, TruthTestResult

def math_check(data: Dict[str, Any], doc_type: str) -> List[Dict[str, Any]]:
    """
    Check logical/arithmetic consistency.
    Input: data (dict), doc_type (str)
    Returns: List of ValidationError as dicts.
    """
    agent = ValidationAgent()
    errors = agent._check_logical_consistency(data, doc_type)
    return [e.model_dump() for e in errors]

def llm_sanity_check(data: Dict[str, Any], doc_type: str) -> List[Dict[str, Any]]:
    """
    Check contextual common-sense using LLM.
    Input: data (dict), doc_type (str)
    Returns: List of ValidationError as dicts.
    """
    agent = ValidationAgent()
    errors = agent._check_contextual_sanity(data, doc_type)
    return [e.model_dump() for e in errors]

def normalise_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Standardise dates, phones, currencies.
    Input: data (dict)
    Returns: Dict containing 'normalised_data' and 'changes'.
    """
    agent = ValidationAgent()
    normalised, changes = agent._normalise_data(data)
    return {
        "normalised_data": normalised,
        "changes": [c.model_dump() for c in changes]
    }

def run_truth_tests(data: Dict[str, Any], doc_type: str) -> List[Dict[str, Any]]:
    """
    Generate and run logical assertions.
    Input: data (dict), doc_type (str)
    Returns: List of TruthTestResult as dicts.
    """
    agent = ValidationAgent()
    tests = agent._generate_truth_tests(data, doc_type)
    return [t.model_dump() for t in tests]

def compute_validation_score(errors: List[Dict[str, Any]], truth_tests: List[Dict[str, Any]], changes: List[Dict[str, Any]]) -> float:
    """
    Compute validation confidence score based on errors and truth tests.
    Input: errors (list), truth_tests (list), changes (list)
    Returns: float confidence score.
    """
    agent = ValidationAgent()
    
    # Re-instantiate Pydantic objects if strictly necessary
    # Or just pass the dicts if the code inside compute_confidence accepts them.
    # The original _compute_confidence uses object attributes (.severity, .passed).
    # Since we mapped them to dicts, we need to map them back to objects.
    e_objs = [ValidationError(**e) for e in errors]
    t_objs = [TruthTestResult(**t) for t in truth_tests]
    c_objs = [NormalisationChange(**c) for c in changes]
    
    return agent._compute_confidence(e_objs, t_objs, c_objs)
