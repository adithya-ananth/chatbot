import json

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from sse_starlette.sse import EventSourceResponse

# Import your RAG components
from src.core.llm import LLMManager
from src.core.database import VectorDatabase
from src.core.rag import RAGOrchestrator
from src.config import Config

# Global variable to hold our RAG system
rag_system = None

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    This runs once when the server starts up. 
    It loads the heavy ML models into memory so they are ready for requests.
    """
    global rag_system
    print("Initializing IIT Tirupati Chatbot Models... (This might take a moment)")
    
    try:
        llm_manager = LLMManager()
        vector_db = VectorDatabase()
        rag_system = RAGOrchestrator(llm_manager=llm_manager, vector_db=vector_db)
        print("Models loaded successfully!")
    except Exception as e:
        print(f"Failed to load models: {e}")
        
    yield 
    # Clean up when shutting down
    print("Shutting down...")

app = FastAPI(lifespan=lifespan)

#  CORS setup
origins = [
    "*",  # allow all for now
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

#  Data Models
class Query(BaseModel):
    question: str

class EmailData(BaseModel):
    subject: str
    sender: str
    content: str

#  Root endpoint
@app.get("/")
def read_root():
    return {"message": "API is running successfully 🚀"}

#  Ingest endpoint for your Email Scraper
@app.post("/ingest")
def ingest_email(data: EmailData):
    print(f"\n--- New Email Received ---")
    print(f"From: {data.sender}")
    print(f"Subject: {data.subject}")
    print(f"Content Preview: {data.content[:100]}...")
    print(f"--------------------------\n")
    
    return {
        "status": "success", 
        "message": f"Email from {data.sender} ingested successfully."
    }

#  Chatbot endpoint
@app.post("/chat")
async def chat(query: Query, request: Request):
    global rag_system

    if rag_system is None:
        raise HTTPException(status_code=503, detail="AI Models are still loading or failed to load. Please try again in a moment.")

    async def event_generator():
        try:
            print(f"Thinking about: {query.question}")
            generated_chunks = []

            async for token in rag_system.stream_query(query.question):
                if await request.is_disconnected():
                    break

                generated_chunks.append(token)
                yield {
                    "event": "token",
                    "data": token,
                }

            yield {
                "event": "done",
                "data": json.dumps({"status": "success", "response": "".join(generated_chunks)}),
            }
        except Exception as e:
            print(f" Error during generation: {e}")
            yield {
                "event": "error",
                "data": json.dumps({"status": "error", "message": str(e)}),
            }

    return EventSourceResponse(event_generator())


@app.post("/chat_sync")
def chat_sync(query: Query):
    """Backward-compatible JSON chat endpoint for clients not using SSE."""
    global rag_system

    if rag_system is None:
        raise HTTPException(
            status_code=503,
            detail="AI Models are still loading or failed to load. Please try again in a moment.",
        )

    try:
        print(f"[sync] Thinking about: {query.question}")
        bot_reply = rag_system.query(query.question)
        return {
            "response": bot_reply,
            "status": "success",
        }
    except Exception as e:
        print(f" [sync] Error during generation: {e}")
        raise HTTPException(status_code=500, detail=str(e))
