import logging

from app.services import rag

logging.basicConfig(level=logging.INFO)

if __name__ == "__main__":
    print(f"Indexed {rag.ingest()} chunks.")
