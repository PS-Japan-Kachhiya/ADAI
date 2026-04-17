"""
ADAI - Autonomous Data Intelligence & Verification Agent
Main Application Entry Point

This module serves as the main FastAPI application entry point.
It orchestrates the document processing pipeline:
- Document upload endpoints
- Coordination between extractor, AI agent, and validator
- Response handling and logging
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
import uvicorn

import config
from logger import logger, log_api_call

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager replacing startup and shutdown events
    """
    logger.info("=" * 60)
    logger.info(f"Starting {config.PROJECT_NAME}")
    logger.info(f"API Host: {config.API_HOST}:{config.API_PORT}")
    logger.info(f"Debug Mode: {config.DEBUG_MODE}")
    logger.info("=" * 60)
    
    yield
    
    logger.info("=" * 60)
    logger.info(f"Shutting down {config.PROJECT_NAME}")
    logger.info("=" * 60)

# Initialize FastAPI application
app = FastAPI(
    title=config.PROJECT_NAME,
    description="AI-powered backend system for document processing and validation",
    version="1.0.0",
    debug=config.DEBUG_MODE,
    lifespan=lifespan,
    docs_url=None,  # Disable default docs
    openapi_version="3.0.2"  # Forces Swagger UI to correctly render file uploads
)

@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui_html():
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=app.title + " - Swagger UI",
        oauth2_redirect_url=app.swagger_ui_oauth2_redirect_url,
        swagger_js_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.9.0/swagger-ui-bundle.js",
        swagger_css_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.9.0/swagger-ui.min.css",
    )

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure this based on your needs
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from fastapi.responses import RedirectResponse

@app.get("/")
async def root():
    """
    Root endpoint - Redirects to docs
    """
    log_api_call("/", "GET")
    return RedirectResponse(url="/docs")



# Include routers from routes.py when implemented
from routes import router
app.include_router(router)


def main():
    """
    Main function to start the FastAPI application
    """
    logger.info("Starting uvicorn server...")
    uvicorn.run(
        "main:app",
        host=config.API_HOST,
        port=config.API_PORT,
        reload=config.DEBUG_MODE,
        log_level=config.LOG_LEVEL.lower()
    )


if __name__ == "__main__":
    main()

