from dotenv import load_dotenv
load_dotenv()

import os
import tempfile
import uuid
import hashlib
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
#
# Make imports work both when running from the `backend/` folder:
#   python -m uvicorn main:app ...
# and when running from the project root:
#   python -m uvicorn backend.main:app ...
#
try:
    from backend.pdf_loader import extract_text_from_pdf
    from backend.chunker import chunk_text
    from backend.rag import (
        create_embeddings,
        analyze_clauses,
        answer_question,
        calculate_overall_risk,
        get_contract_store,
        get_analysis_cache,
        cache_analysis_result,
    )
except ImportError:
    from pdf_loader import extract_text_from_pdf
    from chunker import chunk_text
    from rag import (
        create_embeddings,
        analyze_clauses,
        answer_question,
        calculate_overall_risk,
        get_contract_store,
        get_analysis_cache,
        cache_analysis_result,
    )


app = FastAPI(title="Contract AI Agent")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)


class QuestionRequest(BaseModel):
    question: str
    contract_id: str


@app.post("/analyze")
async def analyze_contract(file: UploadFile = File(...)):
    """
    Upload a contract PDF and analyze it for legal risks.
    Returns risk analysis for each clause.
    Caches results by file hash to avoid re-analysis.
    """
    # Check file type
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    # Read file content and generate hash
    content = await file.read()
    document_id = hashlib.sha256(content).hexdigest()
    
    # Check cache first - CRITICAL: avoid any GPT calls if cached
    cache = get_analysis_cache()
    cached_result = cache.get(document_id)
    
    if cached_result:
        # Return cached result immediately - no GPT calls, no embeddings
        return JSONResponse(content=cached_result)
    
    # Get OpenAI API key
    openai_api_key = os.getenv("OPENAI_API_KEY")
    if not openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY environment variable not set")
    
    # Save uploaded file temporarily for processing
    with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp_file:
        tmp_file.write(content)
        tmp_path = tmp_file.name
    
    try:
        # Extract text from PDF
        text = extract_text_from_pdf(tmp_path)
        
        if not text.strip():
            raise HTTPException(status_code=400, detail="Could not extract text from PDF")
        
        # Split into chunks
        chunks = chunk_text(text)
        
        if not chunks:
            raise HTTPException(status_code=400, detail="No text chunks could be created")
        
        # Safety guard: limit number of clauses analyzed
        MAX_CLAUSES = 8
        chunks = chunks[:MAX_CLAUSES]
        
        # Generate embeddings and store in FAISS
        vectorstore = create_embeddings(chunks, openai_api_key)
        
        # Analyze each clause (ONLY if not cached)
        clause_analyses = analyze_clauses(chunks, openai_api_key)
        
        # Calculate overall risk score
        risk_summary = calculate_overall_risk(clause_analyses)
        
        # Filter to only risky clauses (MEDIUM and HIGH)
        risky_clauses = [
            r for r in clause_analyses 
            if r.get("risk_level") in ["MEDIUM", "HIGH"]
        ]
        
        # Generate contract ID and store vectorstore for RAG retrieval
        contract_id = str(uuid.uuid4())
        contract_store = get_contract_store()
        contract_store.save(contract_id, vectorstore, chunks)
        
        # Prepare response
        response_data = {
            "contract_id": contract_id,
            "total_clauses": len(chunks),
            "risky_clauses_count": len(risky_clauses),
            "risky_clauses": risky_clauses,
            "all_analysis": clause_analyses,
            "overall_risk": risk_summary["overall_risk"],
            "risk_score": risk_summary["risk_score"],
            "total_clauses_analyzed": risk_summary["total_clauses_analyzed"]
        }
        
        # Cache the result for future requests
        cache_analysis_result(document_id, response_data)
        
        return JSONResponse(content=response_data)
    
    finally:
        # Clean up temp file
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@app.post("/ask")
async def ask_question(request: QuestionRequest):
    """
    Ask a question about the contract using RAG retrieval.
    Requires a contract to be analyzed first via /analyze endpoint.
    """
    openai_api_key = os.getenv("OPENAI_API_KEY")
    if not openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY environment variable not set")
    
    # Retrieve contract vectorstore
    contract_store = get_contract_store()
    contract_data = contract_store.get(request.contract_id)
    
    if contract_data is None:
        raise HTTPException(
            status_code=404,
            detail=f"Contract with ID {request.contract_id} not found. Please analyze a contract first via /analyze endpoint."
        )
    
    vectorstore, _ = contract_data
    
    try:
        answer = answer_question(request.question, vectorstore, openai_api_key)
        return JSONResponse(content={"answer": answer})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error answering question: {str(e)}")


@app.get("/")
async def root():
    return {"message": "Contract AI Agent API", "endpoints": ["/analyze", "/ask"]}
