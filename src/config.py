"""Configuration management for the IIT Tirupati Chatbot.

This module centralizes all configuration settings including API keys,
model parameters, database paths, and other application settings.
"""

import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv


# Load environment variables from .env file
load_dotenv()


class Config:
    """Central configuration class for the chatbot application.
    
    Attributes:
        llama_cloud_api_key: API key for Llama Cloud services.
        huggingface_token: Hugging Face API token for model access.
        model_name: Name of the language model to use.
        embedding_model_name: Name of the embedding model for vector search.
        db_path: Path to the ChromaDB database directory.
        collection_name: Name of the ChromaDB collection.
        pdf_folder: Path to the folder containing PDF documents.
        chunk_size: Size of text chunks for splitting documents.
        chunk_overlap: Overlap between text chunks.
        top_k: Number of top results to retrieve from vector database.
        max_length: Maximum length for generated responses.
        temperature: Temperature parameter for text generation.
        device: Device to run the model on (cuda/cpu).
    """
    
    # API Keys
    llama_cloud_api_key: str = os.getenv("LLAMA_CLOUD_API_KEY", "")
    huggingface_token: str = os.getenv("HUGGINGFACE_TOKEN", "")
    
    # Model Configuration
    model_name: str = os.getenv("MODEL_NAME", "Qwen/Qwen2.5-7B")
    embedding_model_name: str = os.getenv(
        "EMBEDDING_MODEL_NAME", 
        "BAAI/bge-large-en-v1.5"
    )
    
    # Database Configuration
    db_path: str = os.getenv("DB_PATH", "./modules/db")
    short_collection_name: str = os.getenv("SHORT_COLLECTION_NAME", "short_pdfschatiitp")
    long_collection_name: str = os.getenv("LONG_COLLECTION_NAME", "long_pdfschatiitp")

    # Qdrant Configuration
    qdrant_url: str = os.getenv("QDRANT_URL", "")
    qdrant_api_key: str = os.getenv("QDRANT_API_KEY", "")
    
    # PDF Processing Configuration
    pdf_folder: str = os.getenv(
        "PDF_FOLDER", 
        str(Path(__file__).parent.parent / "pdfs" / "ChatbotPDFS")
    )
    
    # Text Splitting Configuration
    chunk_size: int = int(os.getenv("CHUNK_SIZE", "500"))
    chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "50"))
    
    # Retrieval Configuration
    top_k: int = int(os.getenv("TOP_K", "3"))
    
    # Generation Configuration
    max_length: int = int(os.getenv("MAX_LENGTH", "1024"))
    temperature: float = float(os.getenv("TEMPERATURE", "0.7"))
    max_new_tokens: int = int(os.getenv("MAX_NEW_TOKENS", "1024"))
    
    # Device Configuration
    device: Optional[str] = None
    
    # CUDA Memory Configuration
    pytorch_cuda_alloc_conf: str = os.getenv(
        "PYTORCH_CUDA_ALLOC_CONF",
        "max_split_size_mb:32,garbage_collection_threshold:0.6"
    )
    
    @classmethod
    def validate(cls) -> None:
        """Validate that required configuration values are set.
        
        Raises:
            ValueError: If required configuration values are missing.
        """
        if not cls.llama_cloud_api_key:
            raise ValueError(
                "LLAMA_CLOUD_API_KEY is not set. Please set it in your .env file."
            )
    
    @classmethod
    def get_device(cls) -> str:
        """Get the device string for model execution.
        
        Returns:
            Device string ('cuda:X' or 'cpu').
        """
        if cls.device is None:
            import torch
            if torch.cuda.is_available():
                cls.device = f'cuda:{torch.cuda.current_device()}'
            else:
                cls.device = 'cpu'
        return cls.device
