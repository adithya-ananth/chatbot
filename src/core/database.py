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
from tqdm import tqdm

from ..config import Config
from ..utils.file_loader import PDFLoader


class VectorDatabase:
    """Manages Qdrant vector database operations."""

    def __init__(
        self,
        db_path: Optional[str] = None,
        short_collection_name: Optional[str] = None,
        long_collection_name: Optional[str] = None,
        embedding_model_name: Optional[str] = None,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
    ) -> None:

        self.short_collection_name = short_collection_name or Config.short_collection_name
        self.long_collection_name = long_collection_name or Config.long_collection_name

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

        # Get embedding dimension
        embedding_dim = len(self.embeddings.embed_query("test"))

        # Create both collections
        for collection in [self.short_collection_name, self.long_collection_name]:
            if not self.client.collection_exists(collection):
                self.client.create_collection(
                    collection_name=collection,
                    vectors_config=VectorParams(
                        size=embedding_dim,
                        distance=Distance.COSINE,
                    ),
                )
                print(f"Created collection: {collection}")
            else:
                print(f"Using existing collection: {collection}")

    def add_pdf(self, pdf_path: str) -> None:
        """Process and add a single PDF file to the correct collection."""

        filename = os.path.basename(pdf_path)
        parent_folder = os.path.basename(os.path.dirname(pdf_path))

        print(f"Processing PDF: {filename}")

        # Decide collection based on folder
        if parent_folder == "short":
            collection_name = self.short_collection_name
        elif parent_folder == "long":
            collection_name = self.long_collection_name
        else:
            print(f"Skipping {filename}: not inside 'short' or 'long' folder")
            return

        # Load chunks
        chunks = self.pdf_loader.load_and_split(pdf_path)
        print(f"Split into {len(chunks)} chunks")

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
            self.client.upsert(collection_name=collection_name, points=points)
            print(f"Added {len(points)} chunks from {filename}")
        else:
            print(f"No embeddings generated for {filename}")

        torch.cuda.empty_cache()

    def process_pdf_directory(
        self,
        directory_path: Optional[str] = None,
        reset: bool = False,
    ) -> None:

        if reset:
            self.reset_collection()

        directory_path = directory_path or Config.pdf_folder

        if not os.path.exists(directory_path):
            raise FileNotFoundError(f"Directory not found: {directory_path}")

        # Traverse subfolders (short/long)
        pdf_paths = []
        for root, _, files in os.walk(directory_path):
            for f in files:
                if f.endswith(".pdf"):
                    pdf_paths.append(os.path.join(root, f))

        for pdf_path in tqdm(pdf_paths, desc="Processing PDFs"):
            try:
                self.add_pdf(pdf_path)
            except Exception as e:
                tqdm.write(f"Error processing {os.path.basename(pdf_path)}: {str(e)}")

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
    ) -> str:

        top_k = top_k or Config.top_k

        query_vector = self.embeddings.embed_query(query)

        # Query BOTH collections
        results_short = self.client.query_points(
            collection_name=self.short_collection_name,
            query=query_vector,
            limit=top_k,
        )

        results_long = self.client.query_points(
            collection_name=self.long_collection_name,
            query=query_vector,
            limit=top_k,
        )

        # Merge + sort
        combined = results_short.points + results_long.points
        combined.sort(key=lambda x: x.score, reverse=True)

        texts = [point.payload["text"] for point in combined[:top_k]]

        return " ".join(texts) if texts else "No relevant information found."

    def check_collection(self) -> bool:

        has_data = False

        for collection_name in [self.short_collection_name, self.long_collection_name]:
            results = self.client.scroll(collection_name=collection_name, limit=1)[0]

            if results:
                print(f"[{collection_name}] has data")
                has_data = True
            else:
                print(f"[{collection_name}] is empty")

        return has_data