"""Vector database management using Qdrant.

This module handles Qdrant initialization, document ingestion,
and similarity search for RAG retrieval.
"""

import os
from typing import List, Optional
import torch
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct
import uuid
from langchain_community.embeddings import HuggingFaceEmbeddings

from ..config import Config
from ..utils.file_loader import PDFLoader


class DatabaseQdrant:
    """Manages Qdrant vector database operations.

    This class handles collection creation, document ingestion,
    and similarity search for retrieving relevant context.

    Attributes:
        client: Qdrant persistent client.
        collection: Qdrant collection instance.
        embeddings: Embedding model for vector generation.
        pdf_loader: PDF loader for processing documents.
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        collection_name: Optional[str] = None,
        embedding_model_name: Optional[str] = None,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
    ) -> None:
        """Initialize the vector database.

        Args:
            db_path: Path to Qdrant database. Defaults to Config.db_path.
            collection_name: Name of the collection. Defaults to Config.collection_name.
            embedding_model_name: Name of embedding model. Defaults to Config.embedding_model_name.
            chunk_size: Size of text chunks. Defaults to Config.chunk_size.
            chunk_overlap: Overlap between chunks. Defaults to Config.chunk_overlap.
        """
        self.db_path = db_path or Config.db_path
        self.collection_name = collection_name or Config.collection_name
        embedding_model_name = embedding_model_name or Config.embedding_model_name

        self.embeddings = HuggingFaceEmbeddings(model_name=embedding_model_name)

        self.pdf_loader = PDFLoader(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

        self.client = QdrantClient(
            url=Config.qdrant_url,
            api_key=Config.qdrant_api_key,
            https=False,
        )

        # Get embedding dimension dynamically
        embedding_dim = len(self.embeddings.embed_query("test"))

        # Create collection if not exists
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=embedding_dim,
                    distance=Distance.COSINE,
                ),
            )
            print(f"Created collection: {self.collection_name}")
        else:
            print(f"Using existing collection: {self.collection_name}")

    def add_documents(
        self,
        documents: List[str],
        ids: Optional[List[str]] = None,
        metadatas: Optional[List[dict]] = None,
    ) -> None:
        """Add documents to the collection.

        Args:
            documents: List of document texts to add.
            ids: Optional list of document IDs. Auto-generated if not provided.
            metadatas: Optional list of metadata dictionaries.
        """
        if not documents:
            raise ValueError("Documents list cannot be empty")

        # Generate embeddings
        embeddings_list = self.embeddings.embed_documents(documents)

        # Generate IDs if not provided
        if ids is None:
            ids = [str(uuid.uuid4()) for _ in documents]

        points = []
        for i in range(len(documents)):
            points.append(
                PointStruct(
                    id=ids[i],
                    vector=embeddings_list[i],
                    payload={
                        "text": documents[i],
                        "metadata": metadatas[i] if metadatas else {},
                    },
                )
            )

        self.client.upsert(collection_name=self.collection_name, points=points)

        print(f"Added {len(documents)} documents to collection")

    def add_pdf(self, pdf_path: str) -> None:
        """Process and add a single PDF file to the collection.

        Args:
            pdf_path: Path to the PDF file.
        """
        filename = os.path.basename(pdf_path)
        print(f"Processing PDF: {filename}")

        # Load structured chunks
        chunks = self.pdf_loader.load_and_split(pdf_path)
        print(f"Split into {len(chunks)} chunks")

        # Prepare points for upsertion
        points = []

        for chunk in chunks:
            text = chunk["text"]
            metadata = chunk["metadata"]

            vector = self.embeddings.embed_query(text)

            if vector and len(vector) > 0:
                points.append(
                    PointStruct(
                        id=str(uuid.uuid4()),
                        vector=vector,
                        payload={
                            "text": text,
                            "metadata": metadata,
                        },
                    )
                )

        if points:
            self.client.upsert(collection_name=self.collection_name, points=points)
            print(f"Added {len(points)} chunks from {filename}")
        else:
            print(f"No embeddings generated for {filename}")

        # Clean up memory
        torch.cuda.empty_cache()

    def process_pdf_directory(
        self,
        directory_path: Optional[str] = None,
        reset: bool = False,
    ) -> None:
        """Process all PDFs in a directory and add them to the collection.

        Args:
            directory_path: Path to directory containing PDFs.
                Defaults to Config.pdf_folder.
            reset: Whether to reset the collection before processing.
        """
        if reset:
            self.reset_collection()  # Note: Ensure reset_collection() is implemented if `reset` is True

        directory_path = directory_path or Config.pdf_folder

        if not os.path.exists(directory_path):
            raise FileNotFoundError(f"Directory not found: {directory_path}")

        # Process each PDF in the directory
        for filename in os.listdir(directory_path):
            if filename.endswith(".pdf"):
                pdf_path = os.path.join(directory_path, filename)
                try:
                    self.add_pdf(pdf_path)
                except Exception as e:
                    print(f"Error processing {filename}: {str(e)}")
                    continue

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
    ) -> str:
        """Retrieve relevant context for a query.

        Args:
            query: Query string to search for.
            top_k: Number of top results to retrieve.
                Defaults to Config.top_k.

        Returns:
            Retrieved context as a single string.
        """
        top_k = top_k or Config.top_k

        # Generate query embedding
        query_vector = self.embeddings.embed_query(query)

        # Query the collection
        results = self.client.query_points(
            collection_name=self.collection_name, query=query_vector, limit=top_k
        )

        texts = [point.payload["text"] for point in results.points]

        return " ".join(texts) if texts else "No relevant information found."

    def check_collection(self) -> bool:
        """Check if the collection has any documents.

        Returns:
            True if collection has documents, False otherwise.
        """
        results = self.client.scroll(collection_name=self.collection_name, limit=1)[0]

        if results:
            print(f"Collection has documents. Sample ID: {results[0].id}")
            if results[0].payload:
                sample_text = results[0].payload["text"][:100] + "..."
                print(f"Sample text: {sample_text}")
            return True
        else:
            print("Collection is empty.")
            return False
