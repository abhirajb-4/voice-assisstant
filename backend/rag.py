import os
from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec
from openai import OpenAI

# Load environment variables
load_dotenv()

PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")a
PINECONE_ENV = os.getenv("PINECONE_ENV")  # e.g., 'us-west-2'
PINECONE_INDEX = os.getenv("PINECONE_INDEX")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# Initialize OpenAI client
client = OpenAI(api_key=OPENAI_API_KEY)

# Initialize Pinecone client
pc = Pinecone(api_key=PINECONE_API_KEY)

# Create index if it doesn't exist
if PINECONE_INDEX not in pc.list_indexes().names():
    pc.create_index(
        name=PINECONE_INDEX,
        dimension=1536,  # dimension for text-embedding-3-small
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region=PINECONE_ENV)
    )

index = pc.Index(PINECONE_INDEX)

def embed_text(text: str):
    """Generate embedding for text using OpenAI's latest API."""
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=text
    )
    return response.data[0].embedding

def ingest_document(content_or_path: str, is_text: bool = False):
    """
    Reads the file OR takes raw text, generates embeddings, and stores in Pinecone.
    :param content_or_path: file path or raw text
    :param is_text: set True if content_or_path is raw text
    """
    if is_text:
        content = content_or_path
    else:
        with open(content_or_path, "r", encoding="utf-8") as f:
            content = f.read()

    vectors = [{
        "id": "doc-1",  # You can make this dynamic
        "values": embed_text(content),
        "metadata": {"source": "uploaded_document"}
    }]
    index.upsert(vectors=vectors)
    return {"status": "Document ingested successfully"}

def answer_query(query: str):
    """Search in Pinecone and return relevant answer."""
    query_embedding = embed_text(query)
    results = index.query(vector=query_embedding, top_k=1, include_metadata=True)

    if results.matches:
        return f"Relevant info: {results.matches[0].metadata}"
    else:
        return "No relevant information found."
