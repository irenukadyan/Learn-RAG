import re
import json
import sqlite3
from pathlib import Path

# 1. Fetch all documents for MP-001 (Madeline Miranda) from SQLite
conn = sqlite3.connect("storage/metadata.db")
cursor = conn.cursor()

cursor.execute("""
    SELECT d.master_id, m.canonical_name, d.filename, d.doc_type, d.md_path
    FROM documents d
    JOIN master_patients m ON d.master_id = m.master_id
    WHERE d.master_id = 'MP-001'
""")
rows = cursor.fetchall()
conn.close()

# 2. Helper: Split narrative clinical notes by ALL-CAPS section headers or Page breaks
def chunk_narrative(text: str) -> list[str]:
    # Split before lines that look like ALL-CAPS section headers (e.g., ASSESSMENT AND PLAN)
    sections = re.split(r"\n(?=[A-Z][A-Z\s/&-]{4,}\n)", text)
    return [s.strip() for s in sections if len(s.strip()) > 40]

# 3. Helper: Keep structured tables/bills intact per page
def chunk_structured(text: str) -> list[str]:
    pages = text.split("\n\n---\n\n")
    return [p.strip() for p in pages if len(p.strip()) > 40]

# 4. Apply Document-Type-Aware Chunking + Contextual Retrieval Prefix
all_chunks = []

for master_id, canon_name, filename, doc_type, md_path in rows:
    raw_text = Path(md_path).read_text(encoding="utf-8")

    # Route by document type
    if doc_type in {"clinical_note", "discharge_summary"}:
        raw_chunks = chunk_narrative(raw_text)
        strategy = "section_header"
    else:
        raw_chunks = chunk_structured(raw_text)
        strategy = "page_table_intact"

    for idx, chunk_body in enumerate(raw_chunks):
        # Contextual Retrieval Prefix (prevents orphan chunks!)
        context_header = f"[Patient: {canon_name} | Master ID: {master_id} | Doc: {doc_type} | File: {filename} | Chunk: {idx + 1}]"
        full_chunk_text = f"{context_header}\n{chunk_body}"

        all_chunks.append({
            "chunk_id": f"{Path(filename).stem}_c{idx + 1}",
            "master_id": master_id,
            "patient_name": canon_name,
            "doc_type": doc_type,
            "filename": filename,
            "strategy": strategy,
            "token_estimate": len(full_chunk_text) // 4,
            "text": full_chunk_text
        })

# 5. Save chunks to JSON so we can inspect them before embedding
out_path = Path("storage/chunks.json")
out_path.write_text(json.dumps(all_chunks, indent=2), encoding="utf-8")

print(f"Created {len(all_chunks)} smart chunks across {len(rows)} documents!")
for c in all_chunks:
    print(f"  - {c['chunk_id']:<16} | {c['strategy']:<18} | ~{c['token_estimate']} tokens")