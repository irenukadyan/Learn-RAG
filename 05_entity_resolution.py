import os
import re
import json
import sqlite3
import time
from difflib import SequenceMatcher
from pathlib import Path
import pdfplumber
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")

# 1. Deterministic Name Normalization ("MIRANDA, MADELINE J" -> "MADELINE MIRANDA")
def normalize_name(raw_name: str) -> str:
    if not raw_name:
        return ""
    # Remove punctuation, split words, drop single-letter middle initials, sort alphabetically
    clean = re.sub(r"[^A-Za-z\s]", " ", raw_name).upper()
    tokens = [t for t in clean.split() if len(t) > 1]
    return " ".join(sorted(tokens))

# 2. Entity Resolution: Find or Create a Master Patient ID (MP-001, MP-002...)
def resolve_master_patient(cursor, raw_name: str, dob: str) -> tuple[str, str]:
    canon_name = normalize_name(raw_name)
    cursor.execute("SELECT master_id, canonical_name, dob FROM master_patients")
    existing = cursor.fetchall()

    best_match = None
    best_score = 0.0

    for master_id, existing_name, existing_dob in existing:
        name_sim = SequenceMatcher(None, canon_name, existing_name).ratio()
        # Exact or fuzzy name match + same DOB = High Confidence Match
        if dob and existing_dob and dob == existing_dob and name_sim >= 0.80:
            return master_id, f"MATCHED (DOB + {name_sim:.0%} name sim)"
        # Missing DOB (like itemized bills) -> rely on high name similarity
        if name_sim > best_score:
            best_score = name_sim
            best_match = master_id

    if best_score >= 0.85:
        return best_match, f"FUZZY_MATCHED ({best_score:.0%} name sim, no DOB)"

    # Otherwise create a brand new Master Patient record
    new_id = f"MP-{len(existing) + 1:03d}"
    cursor.execute(
        "INSERT INTO master_patients (master_id, canonical_name, dob) VALUES (?, ?, ?)",
        (new_id, canon_name, dob)
    )
    return new_id, "NEW_PATIENT_CREATED"


# 3. Setup Fresh Relational Schema (Master Patients + Documents)
db_path = Path("storage/metadata.db")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute("DROP TABLE IF EXISTS master_patients")
cursor.execute("DROP TABLE IF EXISTS documents")

cursor.execute("""
CREATE TABLE master_patients (
    master_id TEXT PRIMARY KEY,
    canonical_name TEXT,
    dob TEXT
)
""")

cursor.execute("""
CREATE TABLE documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    master_id TEXT,
    match_status TEXT,
    filename TEXT,
    md_path TEXT,
    doc_type TEXT,
    raw_patient_name TEXT,
    dob TEXT,
    external_patient_id TEXT,
    facility TEXT,
    token_estimate INTEGER
)
""")
conn.commit()


# 4. Ingest P001 through P005 (30 documents)
input_dir = Path("Sample Documents/MedDocs-Synth/dataset/documents/digital")
md_dir = Path("storage/parsed_md")
md_dir.mkdir(parents=True, exist_ok=True)

target_files = [f for f in sorted(input_dir.rglob("*.pdf")) if f.name[:4] in {"P001", "P002", "P003", "P004", "P005"}]
print(f"Ingesting {len(target_files)} files across 5 patients...\n")

for pdf_file in target_files:
    with pdfplumber.open(pdf_file) as pdf:
        md_text = "\n\n---\n\n".join(
            f"## Page {i}\n\n{p.extract_text(layout=True) or ''}" for i, p in enumerate(pdf.pages, 1)
        )
    md_path = md_dir / f"{pdf_file.stem}.md"
    md_path.write_text(md_text, encoding="utf-8")

    prompt = f"""Extract JSON with exact keys: "doc_type" (one of lab_report, radiology_report, clinical_note, discharge_summary, itemized_bill, cms1500_claim, other), "patient_name", "dob" (YYYY-MM-DD or null), "patient_id", "facility".\n\nText:\n{md_text[:2000]}"""
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "qwen/qwen3.8-27b",  # Fast 8B model for quick batch extraction
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0
        }
    )
    meta = json.loads(resp.json()["choices"][0]["message"]["content"])
    master_id, status = resolve_master_patient(cursor, meta.get("patient_name"), meta.get("dob"))

    cursor.execute("""
        INSERT INTO documents (master_id, match_status, filename, md_path, doc_type, raw_patient_name, dob, external_patient_id, facility, token_estimate)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        master_id, status, pdf_file.name, str(md_path), meta.get("doc_type"),
        meta.get("patient_name"), meta.get("dob"), meta.get("patient_id"),
        meta.get("facility"), len(md_text) // 4
    ))
    conn.commit()
    print(f"{pdf_file.name:<14} -> {master_id} | {status:<34} | Raw: {meta.get('patient_name')}")
    time.sleep(0.3)

conn.close()
print("\nEntity Resolution & Multi-Patient Ingestion Complete!")