# Retrieval-Augmented Generation (RAG) Architecture Flow

This document outlines the step-by-step process of how your application processes PDF uploads and answers user queries using a true RAG architecture.

## Phase 1: When a PDF is Uploaded

1. **Clear Old Data**  
   The vector database (ChromaDB) is cleared to ensure that the system only focuses on the newly uploaded document, preventing cross-contamination of context from old files.

2. **Extract Text**  
   The backend uses the `pypdf` library to read the uploaded file and extract all raw text from every page of the document.

3. **Chunking the Text**  
   The massive wall of text is broken down into smaller, overlapping "chunks" (currently set to 1000 characters per chunk, with 200 characters overlapping). The overlap ensures that sentences and context aren't cut perfectly in half.

4. **Creating Embeddings**  
   Each individual text chunk is sent to the `gemini-embedding-001` model. This model converts the text into a "vector embedding," which is a multi-dimensional array of numbers representing the semantic meaning of that chunk.

5. **Vector Storage**  
   These chunks and their corresponding number-embeddings are permanently stored in **ChromaDB**, which acts as our local Vector Database.

---

## Phase 2: When a User Asks a Question

1. **Embed the Question**  
   The typed question is sent to the embedding model (`gemini-embedding-001`) and converted into a vector, the exact same way the document chunks were processed.

2. **Semantic Search (Retrieval)**  
   The system performs a similarity search within ChromaDB to find which text chunks from the PDF are mathematically "closest" in meaning to the question's embedding. It retrieves only the top most relevant chunks (currently up to 10).

3. **Build the Prompt**  
   The retrieved chunks are collected and inserted into a system prompt that looks like: *"You are an assistant. Answer the user's question based ONLY on this provided text context..."*

4. **Generate Answer**  
   This composite prompt (containing only the most relevant parts of the PDF alongside the user's question) is sent to the `gemini-2.5-flash` model. The LLM reads this limited context and synthesizes the final conversational answer for the user.

### Why Not Send the Whole PDF?
Sending an entire PDF every time would easily exceed the token limits of the LLM, cost significantly more per query, and increase response latency. RAG ensures the AI only reads the 10 most relevant paragraphs rather than an entire 100-page document for every single interaction.
