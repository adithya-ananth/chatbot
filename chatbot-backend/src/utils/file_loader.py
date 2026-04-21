"""File loading and text processing utilities.

This module handles PDF file processing, structural text extraction using LlamaParse's JSON output,
and semantic text chunking (with metadata) for vector database ingestion.
"""

import os
from typing import List, Dict, Union
import re
import nltk
from nltk.tokenize import sent_tokenize
from llama_parse import LlamaParse

from ..config import Config

# Ensure the required NLTK data is downloaded for sentence tokenization
nltk.download("punkt", quiet=True)
nltk.download("punkt_tab", quiet=True)


class PDFLoader:
    """Handles advanced PDF file loading, JSON structural parsing, and intelligent chunking.

    This class uses LlamaParse to extract structured JSON from PDFs,
    maps it down into logical elements (headings, paragraphs, tables, lists),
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
        self.chunk_size = chunk_size if chunk_size is not None else 300
        self.chunk_overlap = chunk_overlap if chunk_overlap is not None else 30

        self.parser = LlamaParse(api_key=Config.llama_cloud_api_key, verbose=True)

    # -------------------------
    # PDF → JSON
    # -------------------------
    def get_pdf_json(self, pdf_path: str) -> Union[List, Dict]:
        """Extract structured JSON data from a PDF file using LlamaParse.

        Args:
            pdf_path: Path to the PDF file to be parsed.

        Returns:
            The raw JSON data object returned by LlamaCloud.
        """
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        return self.parser.get_json_result(pdf_path)

    # -------------------------
    # JSON → ELEMENTS (FIXED NESTING)
    # -------------------------
    def extract_elements_from_json(self, json_data: Union[List, Dict]) -> List[Dict]:
        """Convert LlamaParse JSON output into a structured list of typed elements.

        Args:
            json_data: The raw JSON output from LlamaParse.

        Returns:
            A list of dictionaries, where each dict has a 'type' (heading, table,
            list, paragraph) and 'text' content, ready for chunking.
        """
        elements = []
        pages = []

        # Safely drill down to the 'pages' array regardless of LlamaParse's wrapper structure
        if isinstance(json_data, list):
            for doc in json_data:
                if isinstance(doc, dict) and "pages" in doc:
                    pages.extend(doc["pages"])  # It's a list of documents
                else:
                    pages.append(doc)  # Fallback if it's a direct list of pages
        elif isinstance(json_data, dict):
            if "pages" in json_data:
                pages.extend(json_data["pages"])
            else:
                pages.append(json_data)

        # Extract items from each page
        for page in pages:
            # LlamaParse usually stores page content in 'items'
            items = page.get("items", [])

            for item in items:
                # Determine the element type (default to paragraph if unknown)
                raw_type = str(item.get("type", "paragraph")).lower()

                if "heading" in raw_type:
                    mapped_type = "heading"
                elif "table" in raw_type:
                    mapped_type = "table"
                elif "list" in raw_type:
                    mapped_type = "list"
                else:
                    mapped_type = "paragraph"

                # Extract the text. 'md' is preferred for tables/lists to keep formatting
                text = item.get("md", item.get("text", item.get("value", "")))

                if text and str(text).strip():
                    elements.append(
                        {"type": mapped_type, "text": self.clean_text(str(text))}
                    )

        return elements

    # -------------------------
    # CLEAN TEXT
    # -------------------------
    def clean_text(self, text: str) -> str:
        """Clean extracted text.

        Args:
            text: The raw text extracted from JSON nodes.

        Returns:
            Cleaned text with excessive blank lines removed.
        """
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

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

            if current_len + tokens > self.chunk_size:
                chunks.append(" ".join(current))
                overlap = current[-2:] if len(current) >= 2 else current
                current = overlap.copy()
                current_len = sum(self.count_tokens(s) for s in current)

            current.append(sent)
            current_len += tokens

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
            if element["type"] == "heading":
                current_section = element["text"]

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

            elif element["type"] == "paragraph":
                para_chunks = self.sentence_chunk(element["text"])

                for c in para_chunks:
                    chunks.append(
                        {
                            "text": f"{current_section}\n\n{c}"
                            if current_section
                            else c,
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
        """Execute the full pipeline: Load JSON, Structure, and Chunk.

        Args:
            pdf_path: Path to the target PDF file.

        Returns:
            A list of structured dictionary chunks containing text and metadata.
        """
        # 1. Get raw JSON from LlamaCloud
        json_data = self.get_pdf_json(pdf_path)

        # 2. Extract structured elements from JSON
        elements = self.extract_elements_from_json(json_data)

        # 3. Categorize document based on filename hints
        filename = os.path.basename(pdf_path)
        filename_lower = filename.lower()

        if any(word in filename_lower for word in ["syllabus", "outline", "course"]):
            doc_type = "long"
        else:
            doc_type = "short"

        # 4. Chunk it!
        return self.chunk_elements(elements, filename, doc_type)
