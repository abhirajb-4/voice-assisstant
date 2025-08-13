import chromadb
import uuid
from groq import Groq
import time
import re
import asyncio
import threading
from cachetools import TTLCache
from config import config
from functools import wraps

class RAGService:
    def __init__(self):
        # Initialize ChromaDB
        self.client = chromadb.Client()
        self.collection = self.client.get_or_create_collection("carewell_docs")
        
        # Initialize Groq client
        self.groq_client = Groq(api_key=config.GROQ_API_KEY)

        # Initialize conversation history and cache
        self.conversations = {}
        self.query_cache = TTLCache(maxsize=config.CACHE_SIZE, ttl=config.CACHE_TTL)
    
    def _get_conversation_history(self, conversation_id: str) -> list:
        """Retrieve conversation history"""
        return self.conversations.get(conversation_id, [])
    
    def _update_conversation_history(self, conversation_id: str, role: str, content: str):
        """Update conversation history"""
        if conversation_id not in self.conversations:
            self.conversations[conversation_id] = []
        
        # Append new message and trim history
        self.conversations[conversation_id].append({"role": role, "content": content})
        self.conversations[conversation_id] = self.conversations[conversation_id][-config.MAX_CONVERSATION_HISTORY:]
    
    def _generate_groq_response(self, context: str, question: str, conversation_id: str = None) -> str:
        """Generate answer using Groq's LLM with conversation history"""
        try:
            # Prepare messages with conversation history
            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are a helpful assistant for CareWell Health Services. "
                        "Answer questions concisely using ONLY the provided context. "
                        "Be factual. Respond in 1-2 sentences maximum. "
                        "Context:\n\n" + context
                    )
                }
            ]
            
            # Add conversation history if exists
            if conversation_id:
                for msg in self._get_conversation_history(conversation_id):
                    messages.append(msg)
            
            # Add current question
            messages.append({"role": "user", "content": question})
            
            # Generate response
            chat_completion = self.groq_client.chat.completions.create(
                messages=messages,
                model=config.GROQ_MODEL,
                temperature=0.3,
                max_tokens=256,
                top_p=1,
                stream=False,
                stop=None,
            )
            
            response = chat_completion.choices[0].message.content
            
            # Update conversation history
            if conversation_id:
                self._update_conversation_history(conversation_id, "user", question)
                self._update_conversation_history(conversation_id, "assistant", response)
            
            return response
        
        except Exception as e:
            return f"Error: {str(e)}"
    
    def _calculate_confidence(self, answer: str, context: str) -> float:
        """Calculate confidence score for answer (0-1)"""
        # Simple confidence heuristics
        confidence = 0.7  # Base confidence
        
        # Increase confidence if answer contains numbers from context
        context_numbers = set(re.findall(r'\d+', context))
        answer_numbers = set(re.findall(r'\d+', answer))
        if answer_numbers and answer_numbers.issubset(context_numbers):
            confidence += 0.2
        
        # Decrease confidence for uncertainty phrases
        uncertainty_phrases = ["I don't know", "not sure", "not specified", "not mentioned"]
        if any(phrase in answer.lower() for phrase in uncertainty_phrases):
            confidence -= 0.3
            
        return max(0.1, min(0.99, confidence))
    
    def _determine_answer_type(self, answer: str) -> str:
        """Determine answer type based on content"""
        if re.search(r'\d+', answer):
            return "fact"
        elif "yes" in answer.lower() or "no" in answer.lower():
            return "boolean"
        elif len(answer.split()) > 15:
            return "summary"
        return "general"
    
    def cached_query(self, question: str, conversation_id: str = None, top_k: int = 3):
        """Cached query method with conversation support"""
        cache_key = f"{conversation_id or 'global'}:{question}:{top_k}"
        
        # Return cached result if available
        if cache_key in self.query_cache:
            return self.query_cache[cache_key]
        
        # Execute and cache result
        result = self._execute_query(question, conversation_id, top_k)
        self.query_cache[cache_key] = result
        return result
    
    def _execute_query(self, question: str, conversation_id: str = None, top_k: int = 3) -> dict:
        """Execute query with enhanced features"""
        start_time = time.time()
        
        # Run Chroma retrieval in a thread
        with threading.Lock():
            chroma_results = self.collection.query(
                query_texts=[question],
                n_results=top_k,
                include=["documents", "metadatas", "distances"]
            )
        
        # Extract results
        documents = chroma_results["documents"][0]
        metadatas = chroma_results["metadatas"][0]
        distances = chroma_results["distances"][0]
        
        # Convert distances to similarity scores (0-1 where 1 is most similar)
        scores = [max(0, 1 - (distance / 2)) for distance in distances]
        
        # Prepare context with sources
        context_parts = []
        for doc, meta, score in zip(documents, metadatas, scores):
            context_parts.append(f"[SOURCE: {meta.get('source', 'unknown')} | CONFIDENCE: {score:.2f}]\n{doc}")
        context = "\n\n---\n\n".join(context_parts)
        
        # Generate answer using Groq
        answer = self._generate_groq_response(context, question, conversation_id)
        
        # Handle low-confidence answers
        uncertainty_phrases = ["I don't know", "not sure", "not specified", "not mentioned"]
        if any(phrase in answer.lower() for phrase in uncertainty_phrases) and documents:
            answer = documents[0]
        
        # Prepare response
        response = {
            "answer": {
                "text": answer,
                "type": self._determine_answer_type(answer),
                "confidence": self._calculate_confidence(answer, context)
            },
            "sources": [
                {"source": meta["source"], "similarity": score}
                for meta, score in zip(metadatas, scores)
            ],
            "response_time": round(time.time() - start_time, 2)
        }
        
        return response
    
    def ingest_document(self, content: str, source: str = None) -> str:
        """Store documents in ChromaDB"""
        doc_id = str(uuid.uuid4())
        self.collection.add(
            documents=[content],
            metadatas=[{"source": source or "upload"}],
            ids=[doc_id]
        )
        return doc_id

# Singleton instance
rag_service = RAGService()