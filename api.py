from fastapi import FastAPI
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# ✅ CORS setup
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

# ✅ Data Models
class Query(BaseModel):
    question: str

class EmailData(BaseModel):
    subject: str
    sender: str
    content: str

# ✅ Root endpoint
@app.get("/")
def read_root():
    return {"message": "API is running successfully 🚀"}

# ✅ NEW: Ingest endpoint for your Email Scraper
@app.post("/ingest")
def ingest_email(data: EmailData):
    """
    This endpoint receives data from your email scraper.
    For now, it prints to the terminal. Later, you can save 
    this to a database or a PDF for your RAG model.
    """
    print(f"\n--- New Email Received ---")
    print(f"From: {data.sender}")
    print(f"Subject: {data.subject}")
    print(f"Content Preview: {data.content[:100]}...")
    print(f"--------------------------\n")
    
    return {
        "status": "success", 
        "message": f"Email from {data.sender} ingested successfully."
    }

# ✅ Chatbot endpoint
@app.post("/chat")
def chat(query: Query):
    user_question = query.question

    # 🔥 Replace this later with your ML / RAG model
    # Now that you have /ingest, your RAG model will look at 
    # the emails you've sent to provide better answers!
    response = f"Echo: {user_question}"

    return {
        "response": response,
        "status": "success"
    }