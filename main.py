"""Main entry point for the IIT Tirupati Chatbot CLI application.

This script provides an interactive command-line interface for chatting
with the RAG-based chatbot.
"""

import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from src.config import Config
from src.core.llm import LLMManager
from src.core.database import VectorDatabase
from src.core.rag import RAGOrchestrator


def initialize_database(vector_db: VectorDatabase) -> None:
    """Initialize the database with PDF files if requested.
    
    Args:
        vector_db: Initialized vector database instance.
    """
    initialize = input(
        "Do you want to initialize the database with PDF files? (y/n): "
    ).lower().strip()
    
    if initialize == 'y':
        reset = input(
            "Do you want to reset the existing collection? (y/n): "
        ).lower().strip() == 'y'
        
        vector_db.process_pdf_directory(reset=reset)
        print("Database initialization complete!")
    else:
        print("Skipping database initialization.")


def main() -> None:
    """Main function to run the chatbot CLI."""
    # Validate configuration
    try:
        Config.validate()
    except ValueError as e:
        print(f"Configuration Error: {e}")
        sys.exit(1)
    
    print("Initializing IIT Tirupati Chatbot...")
    print(f"Using model: {Config.model_name}")
    print(f"Using device: {Config.get_device()}")
    
    # Initialize components
    try:
        print("\nLoading language model...")
        llm_manager = LLMManager()
        
        print("Initializing vector database...")
        vector_db = VectorDatabase()
        
        # Check if database needs initialization
        has_documents = vector_db.check_collection()
        if not has_documents:
            print("\nDatabase is empty. Initialization required.")
            initialize_database(vector_db)
        else:
            initialize = input(
                "\nDo you want to add more PDFs to the database? (y/n): "
            ).lower().strip()
            if initialize == 'y':
                initialize_database(vector_db)
        
        # Create RAG orchestrator
        print("\nInitializing RAG system...")
        rag = RAGOrchestrator(llm_manager=llm_manager, vector_db=vector_db)
        
        # Interactive chat loop
        print("\n" + "="*60)
        print("IIT Tirupati Chatbot is ready!")
        print("Type 'exit' or 'quit' to end the conversation.")
        print("="*60 + "\n")
        
        while True:
            try:
                user_query = input("You: ").strip()
                
                if user_query.lower() in ['exit', 'quit', 'q']:
                    print("\nThank you for using IIT Tirupati Chatbot. Goodbye!")
                    break
                
                if not user_query:
                    continue
                
                print("\nThinking...")
                response = rag.query(user_query)
                print(f"\nChatbot: {response}\n")
                
            except KeyboardInterrupt:
                print("\n\nInterrupted by user. Goodbye!")
                break
            except Exception as e:
                print(f"\nError: {str(e)}")
                print("Please try again or type 'exit' to quit.\n")
    
    except Exception as e:
        print(f"Initialization Error: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
