import os
import json
import time
import hashlib
import sqlite3
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# 1. Setup SQLite Cache & Observability Logs
conn = sqlite3.connect("storage/metadata.db")
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS query_cache (
    cache_key TEXT PRIMARY KEY,
    master_id TEXT,
    user_role TEXT,
    question TEXT,
    answer TEXT,
    faithfulness_score REAL
)
""")
conn.commit()
conn.close()

def get_patient_context(master_id: str) -> str:
    conn = sqlite3.connect("storage/metadata.db")
    cursor = conn.cursor()
    cursor.execute("SELECT filename, md_path FROM documents WHERE master_id = ?", (master_id,))
    rows = cursor.fetchall()
    conn.close()
    return "\n\n".join(f"=== {fn} ===\n{Path(mp).read_text(encoding='utf-8')}" for fn, mp in rows)

# 2. LLM-as-a-Judge Evaluator (Checks Faithfulness to Source Documents)
def evaluate_faithfulness(context: str, question: str, answer: str) -> float:
    judge_prompt = f"""You are a strict RAG Faithfulness Judge.
Check if EVERY claim and number in the Answer is directly supported by the Context.
Return ONLY valid JSON: {{"faithfulness_score": <float 0.0 to 1.0>, "reason": "<1 short sentence>"}}

Context (excerpt):
{context[:4000]}

Question: {question}
Answer: {answer}"""

    resp = requests.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "qwen/qwen3.8-27b",
            "messages": [{"role": "user", "content": judge_prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0
        }
    )
    res = json.loads(resp.json()["choices"][0]["message"]["content"])
    print(f"   [Eval Judge]: Score = {res['faithfulness_score']} | {res['reason']}")
    return float(res["faithfulness_score"])

# 3. Cached + Evaluated Query Pipeline (Includes user_role in cache key to prevent RBAC leaks!)
def ask_with_cache_and_eval(master_id: str, user_role: str, question: str) -> str:
    start_time = time.perf_counter()
    raw_key = f"{master_id}|{user_role}|{question.strip().lower()}"
    cache_key = hashlib.sha256(raw_key.encode()).hexdigest()

    # Check Cache First
    conn = sqlite3.connect("storage/metadata.db")
    cursor = conn.cursor()
    cursor.execute("SELECT answer, faithfulness_score FROM query_cache WHERE cache_key = ?", (cache_key,))
    cached = cursor.fetchone()

    if cached:
        conn.close()
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        print(f"   [CACHE HIT] Returned verified answer in {elapsed_ms:.1f} ms (Cost: $0.00 | Faithfulness: {cached[1]})")
        return cached[0]

    # Cache Miss -> Run LLM + Faithfulness Eval Gate
    print("   [CACHE MISS] Calling Groq LLM...")
    context = get_patient_context(master_id)
    resp = requests.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "qwen/qwen3.8-27b",
            "messages": [
                {"role": "system", "content": "Answer strictly using the provided medical documents."},
                {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"}
            ],
            "temperature": 0,
            "max_tokens": 300
        }
    )
    answer = resp.json()["choices"][0]["message"]["content"].strip()
    score = evaluate_faithfulness(context, question, answer)

    # Only cache answers that pass our Quality Gate (Faithfulness >= 0.90)
    if score >= 0.90:
        cursor.execute(
            "INSERT INTO query_cache (cache_key, master_id, user_role, question, answer, faithfulness_score) VALUES (?, ?, ?, ?, ?, ?)",
            (cache_key, master_id, user_role, question, answer, score)
        )
        conn.commit()
    conn.close()

    elapsed_ms = (time.perf_counter() - start_time) * 1000
    print(f"   [COMPLETED] Generated & cached in {elapsed_ms:.1f} ms")
    return answer

# 4. Upstream Data & Schema Drift Monitor
def run_drift_audit():
    conn = sqlite3.connect("storage/metadata.db")
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*), SUM(CASE WHEN dob IS NULL THEN 1 ELSE 0 END), SUM(CASE WHEN facility IS NULL THEN 1 ELSE 0 END) FROM documents")
    total, null_dob, null_fac = cursor.fetchone()
    conn.close()

    dob_null_pct = (null_dob / total) * 100 if total else 0
    fac_null_pct = (null_fac / total) * 100 if total else 0
    print("\n=== DATA & SCHEMA DRIFT MONITOR ===")
    print(f"  Total Indexed Docs : {total}")
    print(f"  Missing DOB Rate   : {dob_null_pct:.1f}% ({null_dob}/{total}) -> {'ALERT (>5% threshold)' if dob_null_pct > 5 else 'OK'}")
    print(f"  Missing Facility   : {fac_null_pct:.1f}% ({null_fac}/{total}) -> {'ALERT (>5% threshold)' if fac_null_pct > 5 else 'OK'}")

if __name__ == "__main__":
    q = "What was Madeline Miranda's HbA1c value and how much was billed for CPT 83036?"
    print("=== RUN 1: Cold Query (Cache Miss + Faithfulness Gate) ===")
    ans1 = ask_with_cache_and_eval("MP-001", "billing_auditor", q)
    print("  Answer:", ans1)

    print("\n=== RUN 2: Repeat Query (Warm Cache Hit) ===")
    ans2 = ask_with_cache_and_eval("MP-001", "billing_auditor", q)
    print("  Answer:", ans2)

    run_drift_audit()
