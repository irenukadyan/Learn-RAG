import os
import re
import math
import json
from collections import Counter
from pathlib import Path
import requests
from dotenv import load_dotenv


load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")


# 1. Load the 4 Chunk Datasets created in Step 6A
lab_dir = Path("storage/chunk_lab")
fixed_chunks = json.loads((lab_dir / "1_fixed.json").read_text(encoding="utf-8"))
recursive_chunks = json.loads((lab_dir / "2_recursive.json").read_text(encoding="utf-8"))
smart_chunks = json.loads((lab_dir / "3_smart_contextual.json").read_text(encoding="utf-8"))
pc_chunks = json.loads((lab_dir / "4_parent_child.json").read_text(encoding="utf-8"))

# --- Pure-Python Math Helpers (Zero External DLLs Needed) ---
def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9.]+", text.lower())

def cosine_sim(q_tokens: list[str], doc_tokens: list[str]) -> float:
    q_counts, d_counts = Counter(q_tokens), Counter(doc_tokens)
    common = set(q_counts.keys()) & set(d_counts.keys())
    dot = sum(q_counts[w] * d_counts[w] for w in common)
    norm = math.sqrt(sum(v*v for v in q_counts.values())) * math.sqrt(sum(v*v for v in d_counts.values()))
    return dot / norm if norm else 0.0

def exact_keyword_boost(query: str, text: str) -> float:
    # Boost exact matches for medical/CPT codes (e.g., 99284, 83036, hba1c, glucose)
    codes = re.findall(r"\b(?:cpt\s*)?\d{5}\b|hba1c|glucose|troponin", query.lower())
    hits = sum(1 for c in codes if c.replace("cpt ", "") in text.lower())
    return hits * 0.25

def ask_groq(system_msg: str, user_msg: str) -> str:
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "qwen/qwen3.8-27b",
            "messages": [{"role": "system", "content": system_msg}, {"role": "user", "content": user_msg}],
            "temperature": 0,
            "max_tokens": 500
        }
    )
    return resp.json()["choices"][0]["message"]["content"].strip()


# ==============================================================================
# PATTERN 1: Naive RAG (Top-3 Cosine Similarity on Fixed Chunks)
# ==============================================================================
def pattern_1_naive(query: str) -> str:
    q_tok = tokenize(query)
    scored = sorted(fixed_chunks, key=lambda c: cosine_sim(q_tok, tokenize(c["text"])), reverse=True)[:3]
    context = "\n---\n".join(c["text"] for c in scored)
    return ask_groq("Answer strictly from context. If missing, say NOT FOUND.", f"Context:\n{context}\n\nQuestion: {query}")

# ==============================================================================
# PATTERN 2: Hybrid Search (Vector + Exact Code Boost) + LLM Reranking
# ==============================================================================
def pattern_2_hybrid_rerank(query: str) -> str:
    q_tok = tokenize(query)
    # Step A: Hybrid score = semantic cosine + exact medical code keyword boost
    scored = sorted(
        smart_chunks,
        key=lambda c: cosine_sim(q_tok, tokenize(c["text"])) + exact_keyword_boost(query, c["text"]),
        reverse=True
    )[:5]
    # Step B: LLM Reranker picks the top 2 most relevant chunks from the 5 candidates
    candidates = "\n".join(f"[{i}] {c['text'][:300]}..." for i, c in enumerate(scored))
    pick = ask_groq("Return ONLY the 2 best chunk indices (e.g., 0,2) to answer the question.", f"Question: {query}\n\nCandidates:\n{candidates}")
    indices = [int(x) for x in re.findall(r"\d+", pick) if int(x) < len(scored)][:2] or [0, 1]
    context = "\n---\n".join(scored[i]["text"] for i in indices)
    return ask_groq("Answer strictly from context.", f"Context:\n{context}\n\nQuestion: {query}")

# ==============================================================================
# PATTERN 3: Parent-Child (Search 200-char Child -> Return Full Parent Page)
# ==============================================================================
def pattern_3_parent_child(query: str) -> str:
    q_tok = tokenize(query)
    best_children = sorted(pc_chunks, key=lambda c: cosine_sim(q_tok, tokenize(c["child_text"])), reverse=True)[:2]
    # Swap tiny child snippets for their full parent pages (deduplicated)
    parent_pages = list(dict.fromkeys(c["parent_text"] for c in best_children))
    context = "\n---\n".join(parent_pages)
    return ask_groq("Answer strictly from context.", f"Context:\n{context}\n\nQuestion: {query}")

# ==============================================================================
# PATTERN 4: Contextual Retrieval (Prefix-Enhanced Search)
# ==============================================================================
def pattern_4_contextual(query: str) -> str:
    q_tok = tokenize(query)
    # Contextual headers ([Patient: MADELINE MIRANDA | Doc: lab_report]) guide retrieval directly
    scored = sorted(smart_chunks, key=lambda c: cosine_sim(q_tok, tokenize(c["text"])), reverse=True)[:3]
    context = "\n---\n".join(c["text"] for c in scored)
    return ask_groq("Answer strictly from context.", f"Context:\n{context}\n\nQuestion: {query}")

# ==============================================================================
# PATTERN 5: HyDE (Hypothetical Document Embeddings)
# ==============================================================================
def pattern_5_hyde(query: str) -> str:
    # Step A: Ask LLM to write a fake medical note sentence answering the vague query
    hypothetical_doc = ask_groq(
        "Write a 2-sentence clinical lab report snippet that would answer this patient question using standard medical terms.",
        query
    )
    print(f"   [HyDE Generated Query]: {hypothetical_doc}")
    # Step B: Search using the hypothetical medical terms instead of the vague user query
    h_tok = tokenize(hypothetical_doc)
    scored = sorted(recursive_chunks, key=lambda c: cosine_sim(h_tok, tokenize(c["text"])), reverse=True)[:3]
    context = "\n---\n".join(c["text"] for c in scored)
    return ask_groq("Answer strictly from context.", f"Context:\n{context}\n\nQuestion: {query}")

# ==============================================================================
# PATTERN 6: Mini GraphRAG (Entity Triples + Multi-Hop Traversal)
# ==============================================================================
def pattern_6_graph_rag(query: str) -> str:
    # Extract structured knowledge graph triples from MP-001's smart chunks
    sample_context = "\n".join(c["text"] for c in smart_chunks if "LAB" in c["filename"] or "BILL" in c["filename"])
    triples = ask_groq(
        "Extract key medical & billing relationships as bullet triples: (Entity 1) --[RELATION]--> (Entity 2). Include Ordering Provider, Facility, Lab Tests, Results, and Billed CPT charges.",
        sample_context
    )
    print(f"   [Extracted Graph Triples]:\n{triples}\n")
    return ask_groq("Answer the multi-hop question using ONLY these Knowledge Graph triples.", f"Graph:\n{triples}\n\nQuestion: {query}")

# ==============================================================================
# RUN SIDE-BY-SIDE LAB BENCHMARK
# ==============================================================================
if __name__ == "__main__":
    q1 = "What was charged for CPT 99284 and what was the patient's Glucose value?"
    print("=================================================================")
    print(f"TEST 1 (Exact Code + Lab Value): {q1}")
    print("=================================================================")
    print("1. Naive RAG (Fixed Chunks):\n  ->", pattern_1_naive(q1))
    print("\n2. Hybrid Search + Reranker (Smart Chunks):\n  ->", pattern_2_hybrid_rerank(q1))

    q2 = "Did the heart blood test show any emergency heart attack damage?"
    print("\n=================================================================")
    print(f"TEST 2 (Vague Non-Medical Phrasing): {q2}")
    print("=================================================================")
    print("3. Parent-Child Retrieval:\n  ->", pattern_3_parent_child(q2))
    print("\n5. HyDE Retrieval:\n  ->", pattern_5_hyde(q2))

    q3 = "Which facility ordered the lab test that showed high HbA1c, and how much was billed for CPT 83036?"
    print("\n=================================================================")
    print(f"TEST 3 (Multi-Hop Connection): {q3}")
    print("=================================================================")
    print("4. Contextual Retrieval:\n  ->", pattern_4_contextual(q3))
    print("\n6. Mini GraphRAG:\n  ->", pattern_6_graph_rag(q3))