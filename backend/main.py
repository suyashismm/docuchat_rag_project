import os
import shutil
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List
try:
    from backend import rag
except ImportError:
    import rag

app = FastAPI(title="RAG Chatbot API")

# Allow CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatMessage(BaseModel):
    role: str
    text: str

class ChatRequest(BaseModel):
    message: str
    history: List[ChatMessage] = []

@app.post("/api/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    
    # Save the file temporarily (use /tmp in serverless environments like Vercel)
    temp_dir = "/tmp" if os.getenv("VERCEL") else "."
    temp_file_path = os.path.join(temp_dir, f"temp_{file.filename}")
    try:
        with open(temp_file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Process and store the PDF
        num_chunks = rag.process_and_store_pdf(temp_file_path)
        return {"filename": file.filename, "message": f"Successfully processed and stored {num_chunks} chunks.", "success": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        # Cleanup
        if os.path.exists(temp_file_path):
            os.remove(temp_file_path)

@app.post("/api/chat")
async def chat(request: ChatRequest):
    if not request.message:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    
    def event_generator():
        try:
            for event_data in rag.stream_query_rag(request.message, request.history):
                yield f"data: {event_data}\n\n"
        except Exception as e:
            yield f"data: {{\"error\": \"{str(e)}\"}}\n\n"
            
    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.delete("/api/clear")
async def clear_database():
    success = rag.clear_database()
    if success:
        return {"message": "Database cleared successfully", "success": True}
    else:
        raise HTTPException(status_code=500, detail="Failed to clear database")

@app.get("/api/health")
async def health_check():
    return {"status": "ok"}

@app.get("/api/status")
async def get_status():
    try:
        count = rag.collection.count()
        return {"has_document": count > 0, "count": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

