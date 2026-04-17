"""
ADAI - API Routes Module

This module defines all FastAPI routes/endpoints:
- Document upload endpoint
- Processing status endpoint
- Results retrieval endpoint
- Health check endpoint
"""

import os
import shutil
import uuid
import time
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks
from typing import Dict, Any

from logger import logger, log_api_call, log_file_upload, log_error
import config
from extractor import DocumentExtractor
from database import store_extraction, get_extraction_from_db

# Create APIRouter instance
router = APIRouter()

# In-memory job tracking (for simple status updates)
# In production, you might also use a database or Redis for this.
JOBS: Dict[str, Dict[str, Any]] = {}

def process_document_task(job_id: str, file_path: Path):
    """
    Background task to process the document
    """
    start_time = time.time()
    try:
        JOBS[job_id]["status"] = "processing"
        
        # Initialize the extractor
        extractor = DocumentExtractor()
        
        # Extract the document
        result = extractor.extract(str(file_path))
        
        if result.get("status") == "error":
            JOBS[job_id]["status"] = "error"
            JOBS[job_id]["error"] = result.get("error", "Unknown error during extraction")
            return
            
        JOBS[job_id]["status"] = "completed"
        JOBS[job_id]["result"] = result
        
        # Extract the extraction folder name to use as extraction_id
        # extractor.extract includes 'extraction_folder' in the result
        extraction_folder_str = result.get("extraction_folder")
        if extraction_folder_str:
            extraction_id = Path(extraction_folder_str).name
            JOBS[job_id]["extraction_id"] = extraction_id
            
            # Store in MongoDB
            try:
                store_extraction(extraction_id, result)
            except Exception as e:
                logger.error(f"Failed to store extraction in MongoDB: {e}")
                JOBS[job_id]["error"] = f"Failed to db save: {e}"
        
    except Exception as e:
        logger.error(f"Error processing document for job {job_id}: {e}")
        JOBS[job_id]["status"] = "failed"
        JOBS[job_id]["error"] = str(e)


@router.post("/upload")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., json_schema_extra={"format": "binary"})
):
    """
    Endpoint to upload and trigger processing for a document.
    """
    log_api_call("/upload", "POST")
    
    # Validate file type
    ext = Path(file.filename).suffix.lower()
    if ext not in config.ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type. Allowed: {config.ALLOWED_EXTENSIONS}")
        
    # Read the file contents safely to validate size
    contents = await file.read()
    file_size = len(contents)
    if file_size > config.MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail=f"File too large. Max size {config.MAX_FILE_SIZE} bytes.")
    
    # Go back to start of file to save it properly if not written from contents
    
    # Save file temporarily in a data folder
    job_id = str(uuid.uuid4())
    temp_dir = config.DATA_DIR / "uploads"
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_file_path = temp_dir / f"{job_id}_{file.filename}"
    
    try:
        with open(temp_file_path, "wb") as f:
            f.write(contents)
        log_file_upload(file.filename, str(temp_file_path), file_size)
    except Exception as e:
        logger.error(f"Failed to save uploaded file: {e}")
        raise HTTPException(status_code=500, detail="Failed to save file temporarily")
        
    # Create the job
    JOBS[job_id] = {
        "job_id": job_id,
        "filename": file.filename,
        "status": "queued",
        "created_at": time.time(),
        "error": None
    }
    
    # Trigger background processing
    background_tasks.add_task(process_document_task, job_id, temp_file_path)
    
    return {
        "message": "File uploaded and processing started",
        "job_id": job_id,
        "filename": file.filename
    }


@router.get("/status/{job_id}")
async def get_status(job_id: str):
    """
    Check processing status of a job
    """
    log_api_call(f"/status/{job_id}", "GET")
    
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
        
    job = JOBS[job_id]
    
    response = {
        "job_id": job_id,
        "status": job["status"]
    }
    
    if job["error"]:
        response["error"] = job["error"]
        
    return response


@router.get("/results/{job_id}")
async def get_results(job_id: str):
    """
    Retrieve processed results
    """
    log_api_call(f"/results/{job_id}", "GET")
    
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
        
    job = JOBS[job_id]
    
    if job["status"] != "completed":
        raise HTTPException(
            status_code=400, 
            detail=f"Job is not completed. Current status: {job['status']}"
        )
        
    result = job.get("result", {})
    
    # Alternatively, you could look up by extraction_id in MongoDB via `get_extraction_from_db`
    return {
        "job_id": job_id,
        "filename": job["filename"],
        "status": "success",
        "data": result
    }


@router.post("/validate/{job_id}")
async def validate_job(job_id: str):
    """
    Validate the extracted structured data for a completed job.
    """
    log_api_call(f"/validate/{job_id}", "POST")
    
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
        
    job = JOBS[job_id]
    
    if job["status"] != "completed":
        raise HTTPException(
            status_code=400, 
            detail=f"Job is not completed. Current status: {job['status']}"
        )
        
    result = job.get("result", {})
    if not result:
        raise HTTPException(status_code=404, detail="No extracted data found to validate")
        
    try:
        from validator import DataValidator
        validator = DataValidator()
        validation_report = validator.validate(result)
        
        # Save report memory locally so it's easily reviewable
        job["validation_report"] = validation_report
        
        return {
            "job_id": job_id,
            "status": "success",
            "report": validation_report
        }
    except Exception as e:
        logger.error(f"Validation failed for job {job_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Validation failed: {str(e)}")


@router.get("/health")
async def health_check():
    """
    Return API health status
    """
    log_api_call("/health", "GET")
    # Quick connectivity check could be added here
    return {
        "status": "healthy",
        "api": "up",
        "dependencies": "operational"
    }


@router.get("/logs/{job_id}")
async def get_job_logs(job_id: str):
    """
    Retrieve processing logs for a job
    """
    log_api_call(f"/logs/{job_id}", "GET")
    
    if job_id not in JOBS:
        raise HTTPException(status_code=404, detail="Job not found")
        
    job = JOBS[job_id]
    
    if "result" in job and "extraction_log" in job["result"]:
        return {
            "job_id": job_id,
            "logs": job["result"]["extraction_log"]
        }
        
    return {
        "job_id": job_id,
        "logs": ["No logs available yet. Job status: " + job["status"]]
    }
