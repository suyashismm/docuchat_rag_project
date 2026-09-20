import os
import uuid
import chromadb
from pypdf import PdfReader
from google import genai
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
if not os.getenv("GEMINI_API_KEY"):
    parent_env = os.path.join(os.path.dirname(__file__), "..", ".env")
    if os.path.exists(parent_env):
        load_dotenv(parent_env)

# Configure Gemini
# We assume GEMINI_API_KEY is available in the environment
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
client = None
if GEMINI_API_KEY:
    client = genai.Client(api_key=GEMINI_API_KEY)

MAX_HISTORY_MESSAGES = 4

# Initialize ChromaDB client (persistent storage)
db_client = chromadb.PersistentClient(path="./chroma_db")
collection = db_client.get_or_create_collection(name="pdf_docs")

def get_gemini_embedding(text):
    """Generate embeddings using Gemini API."""
    if not client:
        print("Gemini API key is missing.")
        return []
    try:
        result = client.models.embed_content(
            model="gemini-embedding-001",
            contents=text,
        )
        return result.embeddings[0].values
    except Exception as e:
        print(f"Error generating embedding: {e}")
        return []

def extract_text_from_pdf(file_path):
    """Extract text from the given PDF file."""
    reader = PdfReader(file_path)
    pages = []
    for i, page in enumerate(reader.pages):
        page_text = page.extract_text()
        if page_text:
            pages.append({"text": page_text + "\n", "page": i + 1})
    return pages

def chunk_text(text, chunk_size=1000, overlap=200):
    """Split text into overlapping chunks."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks

def process_and_store_pdf(file_path):
    """Extract text, chunk, embed, and store in ChromaDB."""
    # Clear existing documents from the collection so we only have the latest PDF's context
    try:
        existing_data = collection.get()
        if existing_data and existing_data['ids']:
            collection.delete(ids=existing_data['ids'])
            print(f"DEBUG: Deleted {len(existing_data['ids'])} existing chunks from previous uploads.")
    except Exception as e:
        print(f"Error clearing previous documents: {e}")

    pages = extract_text_from_pdf(file_path)
    if not pages:
        raise ValueError("Could not extract any text from the PDF.")
    
    documents = []
    embeddings = []
    metadatas = []
    ids = []
    
    for page in pages:
        chunks = chunk_text(page["text"])
        for i, chunk in enumerate(chunks):
            if not chunk.strip():
                continue
            embedding = get_gemini_embedding(chunk)
            if embedding:
                documents.append(chunk)
                embeddings.append(embedding)
                metadatas.append({"source": os.path.basename(file_path), "chunk_index": i, "page": page["page"]})
                ids.append(str(uuid.uuid4()))
    
    if documents:
        # Add to ChromaDB collection
        collection.add(
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
            ids=ids
        )
    return len(documents)

def clear_database():
    """Clear all documents from the ChromaDB collection."""
    try:
        existing_data = collection.get()
        if existing_data and existing_data['ids']:
            collection.delete(ids=existing_data['ids'])
            print(f"DEBUG: Cleared database.")
        return True
    except Exception as e:
        print(f"Error clearing database: {e}")
        return False

def rewrite_query(user_query, history_str):
    """Rewrite the user's query to be a standalone question based on history."""
    if not client or not history_str.strip():
        return user_query
        
    prompt = f"""
    Given the following conversation history and the user's new question, rewrite the question into a standalone query that can be understood without the context.
    If the user's question contains pronouns (it, they, he, she, this, that) or refers to something in the history, replace them with the actual subject.
    If the question is already clear, return it exactly as is. Do not answer the question, just rewrite it.
    
    History:
    {history_str}
    
    User Question: {user_query}
    Rewritten Question:
    """
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        rewritten = response.text.strip()
        print(f"DEBUG: Rewrote query '{user_query}' -> '{rewritten}'")
        return rewritten
    except Exception as e:
        print(f"Error rewriting query: {e}")
        return user_query

def stream_query_rag(query_text, history=None, n_results=10):
    """Query the RAG system and generate a response stream using Gemini."""
    import json
    
    # 0. Check if any documents exist
    if collection.count() == 0:
        yield json.dumps({"error": "Please upload a PDF document first before asking questions."})
        return
    
    if history is None:
        history = []
        
    # SLIDING WINDOW: Keep only the last MAX_HISTORY_MESSAGES
    recent_history = history[-MAX_HISTORY_MESSAGES:] if len(history) > MAX_HISTORY_MESSAGES else history
        
    history_str = ""
    for msg in recent_history:
        role = "User" if msg.role == "user" else "Assistant"
        history_str += f"{role}: {msg.text}\n\n"
        
    # Notify UI that we are thinking
    yield json.dumps({"chunk": "_Thinking..._\n\n"})
    import time
    time.sleep(0.05)
    
    # 1. Rewrite query if we have history
    search_query = query_text
    if history_str.strip():
        search_query = rewrite_query(query_text, history_str)

    # 2. Embed the user's (rewritten) query
    query_embedding = get_gemini_embedding(search_query)
    
    if not query_embedding:
        yield json.dumps({"error": "Sorry, I encountered an error creating the embedding for your query."})
        return

    # 3. Retrieve relevant chunks from ChromaDB
    # If the collection is small, it might not have n_results items yet.
    try:
        count = collection.count()
        actual_n_results = min(n_results, count) if count > 0 else 1
        
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=actual_n_results
        )
    except Exception as e:
        print(f"ChromaDB Query Error: {e}")
        yield json.dumps({"error": "I could not retrieve context from the database."})
        return
    
    if not results['documents'] or not results['documents'][0]:
        yield json.dumps({"error": "I don't have enough context from the uploaded documents to answer that."})
        return

    retrieved_texts = results['documents'][0]
    retrieved_metadatas = results['metadatas'][0]
    context = "\n\n".join(retrieved_texts)
    
    print(f"DEBUG: Retrieved {len(retrieved_texts)} chunks for query: '{query_text}'")
    
    # 3. Create prompt for the LLM
    prompt = f"""
You are a helpful and intelligent document assistant. Your task is to answer the user's question based primarily on the provided context retrieved from the user's uploaded documents.

If the user is asking for a general summary (e.g., "explain this document" or "what is this about"), synthesize a comprehensive overview using the pieces of context provided. 
If the user's question is referencing something said earlier in the conversation, look at the `Conversation History` to understand the context.
If the context contains enough information to infer the answer, please do so. 
Only say "I don't know based on the provided documents" if the context is completely unrelated to the user's specific factual question.

Context from uploaded documents:
--------------------------------
{context}
--------------------------------

Conversation History:
--------------------------------
{history_str}
--------------------------------

User Question: {query_text}
Answer:
"""
    
    # 4. Generate response using Gemini
    try:
        import time
        response = client.models.generate_content_stream(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        for chunk in response:
            if chunk.text:
                # Gemini 2.5 Flash is so fast it returns the entire text in 1-2 massive chunks.
                # To make the UI look like ChatGPT, we slice it and add artificial typing delay.
                text_piece = chunk.text
                for i in range(0, len(text_piece), 3):
                    yield json.dumps({"chunk": text_piece[i:i+3]})
                    time.sleep(0.015)
                
        sources = []
        for text, meta in zip(retrieved_texts, retrieved_metadatas):
            sources.append({
                "text": text,
                "page": meta.get("page", "Unknown")
            })
        yield json.dumps({"sources": sources})
    except Exception as e:
        print(f"Error generating response: {e}")
        yield json.dumps({"error": "Sorry, I encountered an error generating the response."})
