"""File loading and text processing utilities.

This module handles PDF file processing, structural text extraction using LlamaParse,
and semantic text chunking (with metadata) for vector database ingestion.
"""

import os
from typing import List, Dict
import re
import nltk
from nltk.tokenize import sent_tokenize
from llama_parse import LlamaParse

from ..config import Config

# Ensure the required NLTK data is downloaded for sentence tokenization
nltk.download("punkt", quiet=True)


class PDFLoader:
    """Handles advanced PDF file loading, markdown parsing, and intelligent chunking.
    
    This class uses LlamaParse to extract structural markdown from PDFs, 
    breaks it down into logical elements (headings, paragraphs, tables, lists), 
    and chunks the text while preserving context and metadata.
    
    Attributes:
        chunk_size (int): Maximum target size (in words/tokens) for a text chunk.
        chunk_overlap (int): Number of words/tokens to overlap between chunks.
        parser (LlamaParse): The LlamaParse instance used for extracting PDF data.
    """

    def __init__(self, chunk_size: int = 300, chunk_overlap: int = 30) -> None:
        """Initialize the PDF loader.
        
        Args:
            chunk_size: Target maximum token count per chunk. Defaults to 300.
            chunk_overlap: Target token overlap between consecutive chunks. Defaults to 30.
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        self.parser = LlamaParse(
            api_key=Config.llama_cloud_api_key, 
            result_type="markdown"
        )

    # -------------------------
    # PARSE PDF
    # -------------------------
    def parse_pdf(self, pdf_path: str) -> str:
        """Extract text from a PDF file using LlamaParse.
        
        Args:
            pdf_path: Path to the PDF file to be parsed.
            
        Returns:
            A single string containing the combined markdown text of all pages.
        """
        documents = self.parser.load_data(pdf_path)
        return "\n\n".join([doc.text for doc in documents])

    # -------------------------
    # CLEAN TEXT
    # -------------------------
    def clean_text(self, text: str) -> str:
        """Clean the extracted markdown text.
        
        Args:
            text: The raw markdown text.
            
        Returns:
            Cleaned text with excessive blank lines removed.
        """
        # Replace 3 or more consecutive newlines with exactly 2 newlines
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    # -------------------------
    # MARKDOWN → ELEMENTS
    # -------------------------
    def parse_markdown(self, text: str) -> List[Dict]:
        """Convert markdown text into a structured list of typed elements.
        
        Groups lines of text into logical blocks such as headings, tables, 
        lists, and standard paragraphs to maintain document structure.
        
        Args:
            text: Cleaned markdown text.
            
        Returns:
            A list of dictionaries, where each dict has a 'type' (heading, table, 
            list, paragraph) and 'text' content.
        """
        lines = text.split("\n")

        elements = []
        buffer = []
        current_type = "paragraph"

        def flush():
            """Helper function to append the current buffer as an element."""
            if buffer:
                elements.append(
                    {"type": current_type, "text": "\n".join(buffer).strip()}
                )

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Identify headings
            if line.startswith("#"):
                flush()
                elements.append(
                    {"type": "heading", "text": line.replace("#", "").strip()}
                )
                buffer = []
                current_type = "paragraph"

            # Identify markdown tables
            elif "|" in line:
                flush()
                elements.append({"type": "table", "text": line})
                buffer = []
                current_type = "paragraph"

            # Identify unordered lists
            elif line.startswith("-") or line.startswith("*"):
                if current_type != "list":
                    flush()
                    buffer = []
                current_type = "list"
                buffer.append(line)

            # Standard paragraphs
            else:
                if current_type != "paragraph":
                    flush()
                    buffer = []
                current_type = "paragraph"
                buffer.append(line)

        flush() # Ensure the final buffer is added
        return elements

    # -------------------------
    # TOKEN COUNT
    # -------------------------
    def count_tokens(self, text: str) -> int:
        """Estimate the token count of a given text.
        
        Args:
            text: The text to be measured.
            
        Returns:
            Integer count of tokens (currently estimated via word count).
        """
        return len(text.split())

    # -------------------------
    # SENTENCE CHUNKING
    # -------------------------
    def sentence_chunk(self, text: str) -> List[str]:
        """Split a long paragraph into chunks based on sentence boundaries.
        
        Ensures chunks do not exceed the configured `chunk_size` while 
        maintaining the configured `chunk_overlap` between chunks.
        
        Args:
            text: A single string of paragraph text.
            
        Returns:
            A list of text chunks.
        """
        sentences = sent_tokenize(text)

        chunks = []
        current = []
        current_len = 0

        for sent in sentences:
            tokens = self.count_tokens(sent)

            # If adding this sentence exceeds the limit, save the current chunk
            if current_len + tokens > self.chunk_size:
                chunks.append(" ".join(current))

                # Handle overlap: keep the last 2 sentences (or fewer if small)
                overlap = current[-2:] if len(current) >= 2 else current
                current = overlap.copy()
                current_len = sum(self.count_tokens(s) for s in current)

            current.append(sent)
            current_len += tokens

        # Add any remaining sentences as the final chunk
        if current:
            chunks.append(" ".join(current))

        return chunks

    # -------------------------
    # CHUNK ELEMENTS
    # -------------------------
    def chunk_elements(
        self, elements: List[Dict], source: str, doc_type: str
    ) -> List[Dict]:
        """Convert parsed elements into database-ready chunk dictionaries.
        
        Applies metadata (source, section heading, document type, chunk ID) 
        and appropriately chunks paragraphs while keeping tables/lists intact.
        
        Args:
            elements: List of structured element dictionaries.
            source: The filename or source identifier of the document.
            doc_type: Broad categorization of the document (e.g., 'short' or 'long').
            
        Returns:
            A list of dictionary chunks ready for vector embeddings.
        """
        chunks = []
        current_section = None
        chunk_id = 0

        for element in elements:
            # Track the most recent heading to use as metadata context
            if element["type"] == "heading":
                current_section = element["text"]

            # Keep tables and lists completely intact as single chunks
            elif element["type"] in ["table", "list"]:
                chunks.append(
                    {
                        "text": element["text"],
                        "metadata": {
                            "source": source,
                            "section": current_section,
                            "type": doc_type,
                            "chunk_id": chunk_id,
                        },
                    }
                )
                chunk_id += 1

            # Break paragraphs down further if they exceed chunk limits
            elif element["type"] == "paragraph":
                para_chunks = self.sentence_chunk(element["text"])

                for c in para_chunks:
                    # Prepend the section heading to the text to retain context
                    chunks.append(
                        {
                            "text": f"{current_section}\n\n{c}",
                            "metadata": {
                                "source": source,
                                "section": current_section,
                                "type": doc_type,
                                "chunk_id": chunk_id,
                            },
                        }
                    )
                    chunk_id += 1

        return chunks

    # -------------------------
    # MAIN FUNCTION
    # -------------------------
    def load_and_split(self, pdf_path: str) -> List[Dict]:
        """Execute the full pipeline: Load, Parse, Clean, Structure, and Chunk.
        
        Args:
            pdf_path: Path to the target PDF file.
            
        Returns:
            A list of structured dictionary chunks containing text and metadata.
        """
        raw = self.parse_pdf(pdf_path)
        cleaned = self.clean_text(raw)
        elements = self.parse_markdown(cleaned)

        # Categorize document based on filename hints
        filename = os.path.basename(pdf_path)
        filename_lower = filename.lower()

        if any(word in filename_lower for word in ["syllabus", "outline", "course"]):
            doc_type = "long"
        else:
            doc_type = "short"
        return self.chunk_elements(elements,filename, doc_type)
