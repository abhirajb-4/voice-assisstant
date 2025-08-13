from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from rag_service import rag_service
from config import config
import os
import uvicorn

app = FastAPI(
    title="CareWell RAG API",
    version="2.0",
    description="Enhanced RAG system with conversation history and confidence scoring",
    docs_url="/docs"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure upload directory exists
os.makedirs(config.UPLOAD_DIR, exist_ok=True)

@app.post("/upload_docs")
async def upload_docs(file: UploadFile = File(...)):
    try:
        # Validate file
        if not any(file.filename.endswith(ext) for ext in config.ALLOWED_FILE_TYPES):
            raise HTTPException(400, "Unsupported file type")
        if file.size > config.MAX_FILE_SIZE:
            raise HTTPException(400, "File too large")
        
        # Save file
        file_location = os.path.join(config.UPLOAD_DIR, file.filename)
        with open(file_location, "wb") as f:
            content = await file.read()
            f.write(content)
        
        # Ingest content
        doc_id = rag_service.ingest_document(
            content.decode("utf-8"), 
            file.filename
        )
        return {"status": "success", "id": doc_id}
    
    except Exception as e:
        raise HTTPException(500, str(e))

@app.post("/upload_text")
async def upload_text(content: str = Form(...), source: str = Form(None)):
    try:
        doc_id = rag_service.ingest_document(content, source)
        return {"status": "success", "id": doc_id}
    except Exception as e:
        raise HTTPException(500, str(e))

@app.post("/ask")
async def ask_question(
    question: str = Form(...),
    conversation_id: str = Form(None),
    top_k: int = Form(3)
):
    try:
        response = rag_service.cached_query(question, conversation_id, top_k)
        # Optionally add conversation_id to response for frontend to use
        response["conversation_id"] = conversation_id or "default"
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/conversations")
async def list_conversations():
    """List all active conversations"""
    return {"conversations": list(rag_service.conversations.keys())}

@app.delete("/conversations/{conversation_id}")
async def clear_conversation(conversation_id: str):
    """Clear a specific conversation"""
    if conversation_id in rag_service.conversations:
        del rag_service.conversations[conversation_id]
    return {"status": "success"}

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "groq_model": config.GROQ_MODEL,
        "cache_size": len(rag_service.query_cache),
        "active_conversations": len(rag_service.conversations)
    }

@app.post("/transcribe")
async def transcribe(audio: UploadFile = File(...)):
    # Save uploaded file temporarily
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    temp_file.write(await audio.read())
    temp_file.close()
    
    # Transcribe audio with Whisper
    result = model.transcribe(temp_file.name, language="en")
    
    os.unlink(temp_file.name)  # clean up temp file
    
    return {"transcript": result["text"]}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)