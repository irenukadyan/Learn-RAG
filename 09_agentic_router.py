import os
import re
import math
import json
import sqlite3
from collections import Counter
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")

# ==============================================================================
# 1. DEFINE THE AGENT'S PYTHON TOOLS
# ==============================================================================
def lookup_patient_info(name_query: str) -> str:
    """Resolves a patient name to their canonical master_id and returns document/token stats."""
    conn = sqlite3.connect("storage/metadata.db")
    cursor = conn.cursor()
    cursor.execute("""
        SELECT m.master_id, m.canonical_name, m.dob, COUNT(d.id), SUM(d.token_estimate)
        FROM master_patients m
        JOIN documents d ON m.master_id = d.master_id
        WHERE m.canonical_name LIKE ?
        GROUP BY m.master_id
    """, (f"%{name_query.upper()}%",))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return json.dumps({"error": f"No patient found matching '{name_query}'"})
    return json.dumps({
        "master_id": row[0],
        "canonical_name": row[1],
        "dob": row[2],
        "doc_count": row[3],
        "total_tokens": row[4],
        "recommended_strategy": "direct_context_audit" if row[4] < 20000 else "hybrid_rag_search"
    })

def direct_context_audit(master_id: str, question: str) -> str:
    """Loads ALL Markdown documents for a patient (<20k tokens) for full cross-document reasoning."""
    conn = sqlite3.connect("storage/metadata.db")
    cursor = conn.cursor()
    cursor.execute("SELECT filename, doc_type, md_path FROM documents WHERE master_id = ?", (master_id,))
    rows = cursor.fetchall()
    conn.close()

    full_text = "\n\n".join(
        f"=== {fn} ({dt}) ===\n{Path(mp).read_text(encoding='utf-8')}" for fn, dt, mp in rows
    )
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "qwen/qwen3.8-27b",
            "messages": [
                {"role": "system", "content": "Answer strictly using the full patient records provided. Cite exact filenames."},
                {"role": "user", "content": f"Records:\n{full_text}\n\nQuestion: {question}"}
            ],
            "temperature": 0,
            "max_tokens": 1000
        }
    )
    return resp.json()["choices"][0]["message"]["content"]

def hybrid_rag_search(master_id: str, query: str) -> str:
    """Searches smart chunks using Hybrid (Cosine + Exact Code) retrieval for fast targeted lookups."""
    chunks = json.loads(Path("storage/chunk_lab/3_smart_contextual.json").read_text(encoding="utf-8"))
    patient_chunks = [c for c in chunks if c["master_id"] == master_id]

    q_tok = re.findall(r"[a-z0-9.]+", query.lower())
    def score(text: str) -> float:
        d_tok = re.findall(r"[a-z0-9.]+", text.lower())
        qc, dc = Counter(q_tok), Counter(d_tok)
        common = set(qc) & set(dc)
        dot = sum(qc[w] * dc[w] for w in common)
        norm = math.sqrt(sum(v*v for v in qc.values())) * math.sqrt(sum(v*v for v in dc.values()))
        sim = dot / norm if norm else 0.0
        codes = re.findall(r"\b\d{5}\b|hba1c|glucose|troponin", query.lower())
        boost = sum(0.25 for c in codes if c in text.lower())
        return sim + boost

    top_chunks = sorted(patient_chunks, key=lambda c: score(c["text"]), reverse=True)[:2]
    context = "\n---\n".join(c["text"] for c in top_chunks)
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "qwen/qwen3.8-27b",
            "messages": [
                {"role": "system", "content": "Answer concisely from the retrieved chunks."},
                {"role": "user", "content": f"Chunks:\n{context}\n\nQuestion: {query}"}
            ],
            "temperature": 0,
            "max_tokens": 500
        }
    )
    return resp.json()["choices"][0]["message"]["content"]

# Map tool names to actual Python functions
TOOL_MAP = {
    "lookup_patient_info": lookup_patient_info,
    "direct_context_audit": direct_context_audit,
    "hybrid_rag_search": hybrid_rag_search,
}

# ==============================================================================
# 2. TOOL SCHEMAS FOR GROQ AGENT ROUTER
# ==============================================================================
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "lookup_patient_info",
            "description": "Always call this FIRST to find a patient's master_id and check total token count.",
            "parameters": {
                "type": "object",
                "properties": {"name_query": {"type": "string", "description": "Last or first name of patient"}},
                "required": ["name_query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "direct_context_audit",
            "description": "Use when total_tokens < 20000 OR when comparing/auditing multiple documents together.",
            "parameters": {
                "type": "object",
                "properties": {
                    "master_id": {"type": "string"},
                    "question": {"type": "string"}
                },
                "required": ["master_id", "question"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "hybrid_rag_search",
            "description": "Use when total_tokens >= 20000 OR for fast single-fact lookups.",
            "parameters": {
                "type": "object",
                "properties": {
                    "master_id": {"type": "string"},
                    "query": {"type": "string"}
                },
                "required": ["master_id", "query"]
            }
        }
    }
]

# ==============================================================================
# 3. AGENTIC REACT EXECUTION LOOP (With Max-Step Circuit Breaker)
# ==============================================================================
def run_agent(user_question: str, max_steps: int = 5):
    print(f"\nUSER QUESTION: {user_question}")
    messages = [
        {
            "role": "system",
            "content": "You are a clinical & billing AI orchestrator. Step 1: Call lookup_patient_info to resolve the patient's master_id and token count. Step 2: Route to direct_context_audit (if <20k tokens or cross-doc audit) or hybrid_rag_search (if >20k tokens or simple lookup). Step 3: Present the final clear answer."
        },
        {"role": "user", "content": user_question}
    ]

    for step in range(1, max_steps + 1):
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
            json={
                "model": "qwen/qwen3.8-27b",
                "messages": messages,
                "tools": TOOLS_SCHEMA,
                "tool_choice": "auto",
                "temperature": 0
            }
        )

        if resp.status_code != 200:
             print("Groq API Error:", resp.status_code, resp.text)
             return

        msg = resp.json()["choices"][0]["message"]
        messages.append(msg)

        # If the agent didn't call a tool, it has reached its final answer!
        if not msg.get("tool_calls"):
            print(f"\n[Step {step} - FINAL AGENT ANSWER]:\n{msg['content']}")
            return

        # Otherwise execute each requested tool and feed the observation back
        for tc in msg["tool_calls"]:
            fn_name = tc["function"]["name"]
            fn_args = json.loads(tc["function"]["arguments"])
            print(f"  [Step {step} - Tool Call]: {fn_name}({fn_args})")

            tool_result = TOOL_MAP[fn_name](**fn_args)
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "name": fn_name,
                "content": tool_result
            })

if __name__ == "__main__":
    run_agent("Check Madeline Miranda's records and tell me if CPT 99284 on her bill is supported by her clinical note.")
