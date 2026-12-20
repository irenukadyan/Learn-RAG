import os
import json
import time
import sqlite3
from datetime import datetime
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# 1. Setup Episodic Memory Table in SQLite (remembers past sessions)
conn = sqlite3.connect("storage/metadata.db")
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS session_summaries (
    session_id TEXT PRIMARY KEY,
    master_id TEXT,
    summary TEXT,
    updated_at TEXT
)
""")
conn.commit()
conn.close()

# 2. Context Pruning Helper: Fetches ONLY top 2 relevant chunks (~800 tokens)
def get_pruned_context(master_id: str, standalone_query: str) -> str:
    chunks = json.loads(Path("storage/chunk_lab/3_smart_contextual.json").read_text(encoding="utf-8"))
    patient_chunks = [c for c in chunks if c["master_id"] == master_id]
    q_words = set(standalone_query.lower().split())
    ranked = sorted(patient_chunks, key=lambda c: len(q_words & set(c["text"].lower().split())), reverse=True)[:2]
    return "\n---\n".join(c["text"] for c in ranked)

# 3. Conversational Agent with State, Query Rewriting, Context Pruning & Rolling Summary
class StatefulClinicalAgent:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.entity_state = {"active_master_id": None, "active_patient_name": None}
        self.recent_messages = []
        self.rolling_summary = "No prior conversation yet."

    def _update_entity_state(self, user_text: str):
        """Pins active patient's master_id in Entity State Memory."""
        conn = sqlite3.connect("storage/metadata.db")
        cursor = conn.cursor()
        cursor.execute("SELECT master_id, canonical_name FROM master_patients")
        for mid, cname in cursor.fetchall():
            if any(part in user_text.upper() for part in cname.split() if len(part) > 3):
                self.entity_state["active_master_id"] = mid
                self.entity_state["active_patient_name"] = cname
                break
        conn.close()

    def _rewrite_query(self, user_message: str) -> str:
        """Resolves pronouns ('that test', 'her') into a standalone search query using recent history."""
        if not self.recent_messages:
            return user_message
        prompt = f"History: {json.dumps(self.recent_messages[-2:])}\nFollow-up: {user_message}\nRewrite the follow-up as a standalone search query replacing pronouns with exact medical terms. Return ONLY the rewritten query."
        resp = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
            json={"model": "qwen/qwen3.8-27b", "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 60}
        )
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip() if "choices" in data else user_message

    def _compress_old_turns(self):
        """Rolling Summary Strategy: Compresses oldest 2 messages once buffer exceeds 4 messages."""
        if len(self.recent_messages) > 4:
            time.sleep(0.8)
            oldest_two = self.recent_messages[:2]
            self.recent_messages = self.recent_messages[2:]
            prompt = f"Existing summary: {self.rolling_summary}\nNew turns: {json.dumps(oldest_two)}\nUpdate the concise bullet summary (max 3 bullets)."
            resp = requests.post(
                GROQ_URL,
                headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
                json={"model": "qwen/qwen3.8-27b", "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 150}
            )
            data = resp.json()
            if "choices" in data:
                self.rolling_summary = data["choices"][0]["message"]["content"].strip()
                print("  [Memory Compressed -> Rolling Summary Updated]")

    def chat(self, user_message: str) -> str:
        # Step A: Update Pinned Entity State
        self._update_entity_state(user_message)
        mid = self.entity_state["active_master_id"]

        # Step B: Rewrite follow-up query & prune context to ~800 tokens
        search_query = self._rewrite_query(user_message)
        if search_query != user_message:
            print(f"  [Rewritten Search Query]: {search_query}")
        pruned_context = get_pruned_context(mid, search_query) if mid else "No active patient selected yet."

        # Step C: Assemble compact prompt (~1,100 tokens total instead of ~10,000!)
        system_prompt = f"""You are a clinical assistant with conversational memory.
[PINNED ENTITY STATE]: {json.dumps(self.entity_state)}
[ROLLING SUMMARY]: {self.rolling_summary}
[PRUNED PATIENT CONTEXT]:
{pruned_context}

Answer concisely using the provided context and conversation history."""

        messages = [{"role": "system", "content": system_prompt}] + self.recent_messages + [{"role": "user", "content": user_message}]

        resp = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
            json={"model": "qwen/qwen3.8-27b", "messages": messages, "temperature": 0, "max_tokens": 400}
        )
        data = resp.json()
        if "choices" not in data:
            return f"API Error: {data}"
        answer = data["choices"][0]["message"]["content"].strip()

        # Step D: Update short-term buffer & compress old turns
        self.recent_messages.append({"role": "user", "content": user_message})
        self.recent_messages.append({"role": "assistant", "content": answer})
        self._compress_old_turns()
        return answer

    def save_episodic_memory(self):
        """Flushes remaining recent_messages into rolling_summary before persisting to SQLite."""
        if self.recent_messages:
            prompt = f"Existing summary: {self.rolling_summary}\nFinal turns: {json.dumps(self.recent_messages)}\nCreate the final complete session summary (max 4 bullets)."
            resp = requests.post(
                GROQ_URL,
                headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
                json={"model": "llama-3.1-8b-instant", "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 200}
            )
            data = resp.json()
            if "choices" in data:
                self.rolling_summary = data["choices"][0]["message"]["content"].strip()

        conn = sqlite3.connect("storage/metadata.db")
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO session_summaries (session_id, master_id, summary, updated_at)
            VALUES (?, ?, ?, ?)
        """, (self.session_id, self.entity_state["active_master_id"], self.rolling_summary, datetime.now().isoformat()))
        conn.commit()
        conn.close()
        print(f"\n[Flushed & Saved Complete Episodic Memory]:\n{self.rolling_summary}")



# ==============================================================================
# TEST 4-TURN CONVERSATION WITH PRUNED CONTEXT & QUERY REWRITING
# ==============================================================================
if __name__ == "__main__":
    agent = StatefulClinicalAgent(session_id="SESS_001")

    turns = [
        "Pull up Madeline Miranda's file and check her HbA1c value.",
        "Was that test billed on her itemized statement, and for how much?",
        "What discharge medications was she sent home with?",
        "Summarize the key findings from our conversation so far."
    ]

    for i, q in enumerate(turns, 1):
        print(f"\n--- Turn {i} ---")
        print(f"User: {q}")
        reply = agent.chat(q)
        print(f"State Memory: {agent.entity_state}")
        print(f"Agent: {reply}")

    agent.save_episodic_memory()
