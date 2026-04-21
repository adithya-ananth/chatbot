"""RAG (Retrieval-Augmented Generation) orchestrator.

This module coordinates the RAG pipeline: retrieving relevant context
from the vector database and generating responses using the LLM.
"""

import asyncio
from typing import AsyncIterator, Optional

from .llm import LLMManager
from .database import VectorDatabase
from ..config import Config


class RAGOrchestrator:
    """Orchestrates the RAG pipeline for question answering.
    
    This class combines retrieval from the vector database with
    generation from the language model to provide context-aware responses.
    
    Attributes:
        llm_manager: Language model manager for text generation.
        vector_db: Vector database for context retrieval.
        system_prompt: System prompt template for the chatbot.
    """
    
    DEFAULT_SYSTEM_PROMPT = """Your name is "IIT Tirupati Chatbot". You are an intelligent and helpful chatbot created by Sigma Squad to answer questions related to IIT Tirupati.
You are given some context extracted from official institute documents. First, try to answer using this context.
If the context does not contain enough information, then rely on your own general knowledge — but only if you're reasonably confident.
Avoid making up information. If you're unsure, say: "I'm not sure, but here's what I think based on general knowledge."

Context:
{context}

User Question:
{query}

Answer:"""
    
    def __init__(
        self,
        llm_manager: LLMManager,
        vector_db: VectorDatabase,
        system_prompt: Optional[str] = None,
    ) -> None:
        """Initialize the RAG orchestrator.
        
        Args:
            llm_manager: Initialized LLM manager instance.
            vector_db: Initialized vector database instance.
            system_prompt: Custom system prompt template. Uses default if not provided.
        """
        self.llm_manager = llm_manager
        self.vector_db = vector_db
        self.system_prompt = system_prompt or self.DEFAULT_SYSTEM_PROMPT
    
    def query(
        self,
        user_query: str,
        top_k: Optional[int] = None,
        max_length: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> str:
        """Process a user query and generate a response.
        
        Args:
            user_query: The user's question or query.
            top_k: Number of context chunks to retrieve. Defaults to Config.top_k.
            max_length: Maximum length of generated response. Defaults to Config.max_length.
            temperature: Temperature for text generation. Defaults to Config.temperature.
            
        Returns:
            Generated response string.
        """
        # Step 1: Retrieve relevant context
        context = self.vector_db.retrieve(query=user_query, top_k=top_k)
        prompt = self._build_prompt(context=context, user_query=user_query)
        
        # Step 3: Generate response
        response = self.llm_manager.generate_response(
            prompt=prompt,
            max_length=max_length,
            temperature=temperature,
        )
        
        return response

    async def stream_query(
        self,
        user_query: str,
        top_k: Optional[int] = None,
        max_length: Optional[int] = None,
        temperature: Optional[float] = None,
    ) -> AsyncIterator[str]:
        """Stream a response token-by-token for a user query."""
        # Run retrieval in a worker thread to avoid blocking the event loop.
        context = await asyncio.to_thread(
            self.vector_db.retrieve,
            query=user_query,
            top_k=top_k,
        )
        prompt = self._build_prompt(context=context, user_query=user_query)

        async for token in self.llm_manager.stream_generate_response(
            prompt=prompt,
            max_length=max_length,
            temperature=temperature,
        ):
            yield token

    def _build_prompt(self, context: str, user_query: str) -> str:
        """Build the final instruction prompt for generation."""
        return self.system_prompt.format(context=context, query=user_query)
    
    def chat(self, user_query: str) -> str:
        """Alias for query method for conversational interface.
        
        Args:
            user_query: The user's question or query.
            
        Returns:
            Generated response string.
        """
        return self.query(user_query)
