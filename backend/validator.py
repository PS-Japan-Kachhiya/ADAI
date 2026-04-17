"""
ADAI - Data Validation Module

This module handles validation of AI-generated structured data:
- Schema validation
- Data type verification
- Business rule validation
- Quality checks
"""
import os
import json
import time
from pathlib import Path
from typing import Dict, Any, Tuple

import pandas as pd
import config
from logger import logger, log_validation, log_error
from schemas import get_schema

class DataValidator:
    """
    Validates and verifies AI-extracted structured data
    """
    
    def __init__(self):
        """
        Initialize the validator with validation rules
        """
        logger.info("Initializing DataValidator")
        # Schemas are loaded dynamically via get_schema
        self.common_rules = {
            "email": r"^[\w\.-]+@[\w\.-]+\.\w+$",
            "phone": r"^\+?[\d\s-]{10,15}$",
        }
    
    def validate_schema(self, data: Dict[str, Any], document_type: str) -> Tuple[bool, list]:
        """
        Validate data against expected schema
        
        Args:
            data: Structured data from AI
            document_type: The classified type of the document
            
        Returns:
            Validation result (bool) and errors if any
        """
        schema = get_schema(document_type)
        if not schema:
            return False, [f"No schema found for document type: {document_type}"]
            
        is_valid, issues = schema.validate_extracted_data(data)
        
        # Check for missing or null values dynamically across all fields
        def find_nulls(obj, path=""):
            null_issues = []
            if isinstance(obj, dict):
                for k, v in obj.items():
                    null_issues.extend(find_nulls(v, f"{path}.{k}" if path else k))
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    null_issues.extend(find_nulls(v, f"{path}[{i}]"))
            else:
                if obj is None or str(obj).strip() == "":
                    null_issues.append(f"Empty or null value at {path}")
            return null_issues
            
        null_issues = find_nulls(data)
        
        # We classify null issues as warnings, not strict errors, but attach to issues
        issues.extend(null_issues)
            
        return is_valid, issues
    
    def validate_business_rules(self, data: Dict[str, Any], document_type: str) -> Tuple[bool, list]:
        """
        Apply business logic validation
        
        Args:
            data: Structured data from AI
            document_type: The classified document type
            
        Returns:
            Validation result (bool) and warnings if any
        """
        warnings = []
        
        # Implement domain-specific validation rules
        if document_type == 'invoice':
            total = data.get("total_amount")
            subtotal = data.get("subtotal")
            tax = data.get("tax_amount", 0)
            
            if total is not None and subtotal is not None:
                try:
                    if float(total) < float(subtotal):
                        warnings.append("total_amount is less than subtotal")
                        
                    # basic range check
                    if float(total) <= 0:
                        warnings.append("total_amount must be greater than 0")
                except (ValueError, TypeError):
                    warnings.append("Could not parse total_amount or subtotal as numbers")
                    
        # General date format checks using pandas
        def check_dates(obj, path=""):
            date_warnings = []
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if 'date' in k.lower() and v and isinstance(v, str):
                        try:
                            pd.to_datetime(v)
                        except Exception:
                            date_warnings.append(f"Invalid date format at {path}.{k}: {v}")
                    else:
                        date_warnings.extend(check_dates(v, f"{path}.{k}" if path else k))
            elif isinstance(obj, list):
                for i, v in enumerate(obj):
                    date_warnings.extend(check_dates(v, f"{path}[{i}]"))
            return date_warnings
            
        warnings.extend(check_dates(data))
        
        return len(warnings) == 0, warnings
    
    def quality_check(self, data: Dict[str, Any]) -> Tuple[float, list]:
        """
        Perform quality checks on the data
        
        Args:
            data: Structured data from AI
            
        Returns:
            Quality score (0.0 to 1.0) and issues found
        """
        issues = []
        
        def count_nodes(obj):
            if isinstance(obj, dict):
                count, filled = 0, 0
                for v in obj.values():
                    c, f = count_nodes(v)
                    count += c
                    filled += f
                return count, filled
            elif isinstance(obj, list):
                count, filled = 0, 0
                for v in obj:
                    c, f = count_nodes(v)
                    count += c
                    filled += f
                return count, filled
            else:
                return 1, 1 if (obj is not None and str(obj).strip() != "") else 0

        total_fields, filled_fields = count_nodes(data)
        
        if total_fields == 0:
            return 0.0, ["No data fields found to evaluate completeness."]
            
        completeness = filled_fields / total_fields
        if completeness < 0.5:
            issues.append("Data completeness is less than 50%.")
            
        score = completeness
        return score, issues
    
    def validate(self, extraction_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Complete validation pipeline
        
        Args:
            extraction_result: The full result dictionary from extraction phase
            
        Returns:
            Validation report with results and any issues
        """
        logger.info("Starting validation pipeline")
        
        report = {
            "status": "success",
            "timestamp": time.strftime('%Y-%m-%d %H:%M:%S'),
            "schema_validation": {"valid": True, "errors": []},
            "business_rules": {"valid": True, "warnings": []},
            "quality": {"score": 0.0, "issues": []},
            "overall_assessment": "valid",
            "validated_data": None
        }
        
        # Verify structure
        classification = extraction_result.get("classification", {})
        doc_type = classification.get("document_type")
        structured_data = extraction_result.get("structured_data")
        
        if not doc_type or not structured_data:
            report["status"] = "error"
            report["overall_assessment"] = "invalid"
            report["schema_validation"]["errors"].append("Missing document_type or structured_data")
            return report
            
        report["validated_data"] = structured_data
        
        try:
            # 1. Run schema validation
            is_valid, schema_issues = self.validate_schema(structured_data, doc_type)
            report["schema_validation"]["valid"] = len([iss for iss in schema_issues if not iss.startswith("Empty or null")]) == 0
            report["schema_validation"]["errors"] = schema_issues
            
            # 2. Run business rules validation
            biz_valid, biz_warnings = self.validate_business_rules(structured_data, doc_type)
            report["business_rules"]["valid"] = biz_valid
            report["business_rules"]["warnings"] = biz_warnings
            
            # 3. Run quality checks
            quality_score, quality_issues = self.quality_check(structured_data)
            report["quality"]["score"] = quality_score
            report["quality"]["issues"] = quality_issues
            
            # 4. Generate validation report overall assessment
            if not report["schema_validation"]["valid"]:
                report["overall_assessment"] = "invalid"
            elif quality_score < 0.8 or len(biz_warnings) > 0:
                report["overall_assessment"] = "needs_review"
                
            log_validation(doc_type, report["overall_assessment"], quality_score)
            
            # 5. Save validated data to outputs/validated/
            extraction_folder_str = extraction_result.get("extraction_folder")
            if extraction_folder_str:
                extraction_id = Path(extraction_folder_str).name
            else:
                extraction_id = f"validation_{time.strftime('%Y%m%d_%H%M%S')}"
                
            validated_file = config.VALIDATED_DIR / f"{extraction_id}_validation.json"
            
            with open(validated_file, 'w', encoding='utf-8') as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
                
            report["validation_report_file"] = str(validated_file)
            
            # Optionally store using Database
            try:
                from database import store_validation
                store_validation(extraction_id, report)
            except Exception as e:
                logger.error(f"Could not store validation in DB: {e}")
                
        except Exception as e:
            log_error("Validation", str(e), doc_type)
            report["status"] = "error"
            report["overall_assessment"] = "error"
            report["error_message"] = str(e)
            
        return report
