import os
import sqlite3
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")

# 1. Parameterized SQL Lookup (handles case & name-order variations)
conn = sqlite3.connect("storage/metadata.db")
cursor = conn.cursor()

cursor.execute("""
    SELECT filename, doc_type, md_path, token_estimate 
    FROM documents 
    WHERE UPPER(patient_name) LIKE ? AND UPPER(patient_name) LIKE ?
""", ("%MIRANDA%", "%MADELINE%"))

rows = cursor.fetchall()
conn.close()


print(f"Found {len(rows)} documents in SQLite:")
for r in rows:
    print(f"  - {r[0]} ({r[1]}) -> ~{r[3]} tokens")


# 2. Direct Context Injection: Stitch all 6 Markdown files into one prompt
combined_docs = []
for filename, doc_type, md_path, _ in rows:
    text = Path(md_path).read_text(encoding="utf-8")
    combined_docs.append(f"=== DOCUMENT: {filename} ({doc_type}) ===\n{text}")

full_context = "\n\n".join(combined_docs)

# 3. Cross-Document Audit Question
question = "Compare the procedures and diagnoses in the clinical note and discharge summary against the itemized bill and CMS-1500 claim. Are there any discrepancies or extra charges?"

response = requests.post(
    "https://api.groq.com/openai/v1/chat/completions",
    headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
    json={
        "model": "qwen/qwen3.8-27b",
        "messages": [
            {"role": "system", "content": "You are a medical billing auditor. Answer strictly using the provided patient documents and cite exact filenames."},
            {"role": "user", "content": f"Patient Records:\n\n{full_context}\n\nQuestion: {question}"}
        ],
        "temperature": 0
    }
)


print("\n=== GROQ CROSS-DOCUMENT AUDIT ===")
print(response.json()["choices"][0]["message"]["content"])