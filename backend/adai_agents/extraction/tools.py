from typing import Dict, Any
from pathlib import Path
import json

from extractors.preprocessor import DocumentPreprocessor
from extractors.pdf_extractor import PDFExtractor
from extractors.ocr_extractor import OCRExtractor
from extractors.docx_extractor import DOCXExtractor
from ai_agent import AIAgent
from confidence_scorer import ConfidenceScorer
import config
from logger import logger

def preprocess_document(file_path: str) -> Dict[str, Any]:
    """
    Detect type, quality score, and scanned flag of a document.
    Input: file_path (str)
    Returns: Dict containing file_type, quality_score, readable, and is_scanned.
    """
    preprocessor = DocumentPreprocessor()
    path = Path(file_path)
    file_type = preprocessor.detect_file_type(path)
    quality = preprocessor.assess_quality(path)
    is_scanned = False
    if file_type == 'pdf':
        is_scanned = preprocessor.is_scanned_pdf(path)
    return {
        "file_type": file_type,
        "quality_score": quality.get('quality_score', 0.0),
        "readable": quality.get('readable', True),
        "issues": quality.get('issues', []),
        "is_scanned": is_scanned,
        "ocr_confidence": quality.get('ocr_confidence', 1.0)
    }

def extract_text(file_path: str, file_type: str, force_ocr: bool = False) -> Dict[str, Any]:
    """
    Extract raw text and tables from a file.
    Input: file_path (str), file_type (str, e.g. "pdf", "docx", "image"), force_ocr (bool)
    Returns: Dict with "raw_text", "tables", and "metadata".
    """
    path = Path(file_path)
    tables = []
    metadata = {}
    if file_type == 'pdf' and not force_ocr:
        extractor = PDFExtractor()
    elif file_type == 'docx':
        extractor = DOCXExtractor()
    else:
        extractor = OCRExtractor()
        
    try:
        raw_text = extractor.extract_text(path)
        tables = extractor.extract_tables(path)
        metadata = extractor.extract_metadata(path)
    except Exception as e:
        logger.error(f"Text extraction failed: {e}")
        raw_text = ""
        
    return {
        "raw_text": raw_text,
        "tables": tables,
        "metadata": metadata
    }

def classify_document(text_sample: str) -> Dict[str, Any]:
    """
    Classify document type using AI.
    Input: text_sample (str, typically first 2000 chars)
    Returns: Dict with "document_type" and "confidence".
    """
    if not config.MISTRAL_API_KEY:
        return {"document_type": "unknown", "confidence": 0.0}
    agent = AIAgent()
    return agent.classify_document(text_sample)

def extract_structured(text: str, doc_type: str) -> Dict[str, Any]:
    """
    Extract structured data given raw text and document type.
    Input: text (str) and doc_type (str)
    Returns: Dict containing the schema matching structured data.
    """
    if not config.MISTRAL_API_KEY:
        return {}
    agent = AIAgent()
    return agent.extract_structured_data(text, doc_type)

def score_confidence(extracted_data: Dict[str, Any], doc_type: str) -> Dict[str, Any]:
    """
    Score the confidence of the extracted output.
    Input: extracted_data (dict), doc_type (str)
    Returns: Dict with overall and metric-level confidence scores.
    """
    scorer = ConfidenceScorer()
    return scorer.calculate_comprehensive_confidence(extracted_data, doc_type, {})

def export_formats(extraction_id: str, data: Dict[str, Any]) -> Dict[str, str]:
    """
    Export extracted data to files (JSON, CSV, HTML, Excel).
    Input: extraction_id (str), data (dict of the extracted output)
    Returns: Dict of format ("json", "csv", etc.) pointing to file paths.
    """
    from exporters import CSVExporter, ExcelExporter, HTMLExporter
    
    extraction_folder = config.get_extraction_folder(extraction_id)
    out_files = {}
    
    json_path = config.get_output_filename("extraction", ".json", extraction_folder)
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    out_files['json'] = str(json_path)
    
    try:
        csv_ex = CSVExporter()
        csv_path = config.get_output_filename("extraction", ".csv", extraction_folder)
        csv_ex.export(data, csv_path)
        out_files['csv'] = str(csv_path)
        
        excel_ex = ExcelExporter()
        excel_path = config.get_output_filename("extraction", ".xlsx", extraction_folder)
        excel_ex.export(data, excel_path)
        out_files['xlsx'] = str(excel_path)
        
        html_ex = HTMLExporter()
        html_path = config.get_output_filename("extraction", ".html", extraction_folder)
        html_ex.export(data, html_path)
        out_files['html'] = str(html_path)
    except Exception as e:
        logger.error(f"Export failed: {e}")
        
    return out_files
