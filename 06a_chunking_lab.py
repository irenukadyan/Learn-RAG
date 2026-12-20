import re
import json
import sqlite3
from pathlib import Path

# 1. Load MP-001's 6 documents from SQLite
conn = sqlite3.connect("storage/metadata.db")
cursor = conn.cursor()
cursor.execute("""
    SELECT d.master_id, m.canonical_name, d.filename, d.doc_type, d.md_path
    FROM documents d
    JOIN master_patients m ON d.master_id = m.master_id
    WHERE d.master_id = 'MP-001'
""")
docs = cursor.fetchall()
conn.close()

out_dir = Path("storage/chunk_lab")
out_dir.mkdir(parents=True, exist_ok=True)

# --- STRATEGY 1: Fixed-Size with Overlap (Blind 400-char slicing) ---
fixed_chunks = []
for master_id, name, fname, dtype, md_path in docs:
    text = Path(md_path).read_text(encoding="utf-8")
    step = 350  # 400 char window, 50 char overlap
    for i in range(0, len(text), step):
        slice_text = text[i : i + 400].strip()
        if slice_text:
            fixed_chunks.append({"id": f"{fname}_fix_{i}", "master_id": master_id, "filename": fname, "text": slice_text})

# --- STRATEGY 2: Recursive / Paragraph Splitting (Max ~600 chars at \n\n) ---
recursive_chunks = []
for master_id, name, fname, dtype, md_path in docs:
    text = Path(md_path).read_text(encoding="utf-8")
    paragraphs = text.split("\n\n")
    buf = ""
    idx = 1
    for p in paragraphs:
        if len(buf) + len(p) < 600:
            buf += ("\n\n" + p if buf else p)
        else:
            if buf.strip():
                recursive_chunks.append({"id": f"{fname}_rec_{idx}", "master_id": master_id, "filename": fname, "text": buf.strip()})
                idx += 1
            buf = p
    if buf.strip():
        recursive_chunks.append({"id": f"{fname}_rec_{idx}", "master_id": master_id, "filename": fname, "text": buf.strip()})

# --- STRATEGY 3: Structure/Table-Intact + Contextual Prefix ---
smart_chunks = []
for master_id, name, fname, dtype, md_path in docs:
    text = Path(md_path).read_text(encoding="utf-8")
    if dtype in {"clinical_note", "discharge_summary"}:
        parts = re.split(r"\n(?=[A-Z][A-Z\s/&-]{4,}\n)", text)
    else:
        parts = text.split("\n\n---\n\n")  # Keep lab & bill tables intact by page

    for idx, part in enumerate(parts, 1):
        if len(part.strip()) > 30:
            prefix = f"[Patient: {name} | ID: {master_id} | Doc: {dtype} | File: {fname}]\n"
            smart_chunks.append({"id": f"{fname}_smt_{idx}", "master_id": master_id, "filename": fname, "text": prefix + part.strip()})

# --- STRATEGY 4: Parent-Child (Small 200-char child linked to full parent page) ---
parent_child_chunks = []
for master_id, name, fname, dtype, md_path in docs:
    text = Path(md_path).read_text(encoding="utf-8")
    pages = text.split("\n\n---\n\n")
    for p_idx, page_text in enumerate(pages, 1):
        parent_text = f"[Patient: {name} | File: {fname} | Page: {p_idx}]\n{page_text.strip()}"
        for c_idx in range(0, len(page_text), 200):
            child_snippet = page_text[c_idx : c_idx + 220].strip()
            if child_snippet:
                parent_child_chunks.append({
                    "id": f"{fname}_p{p_idx}_c{c_idx}",
                    "master_id": master_id,
                    "filename": fname,
                    "child_text": child_snippet,
                    "parent_text": parent_text
                })

# Save all 4 chunk files & print summary comparison
datasets = {
    "1_fixed.json": fixed_chunks,
    "2_recursive.json": recursive_chunks,
    "3_smart_contextual.json": smart_chunks,
    "4_parent_child.json": parent_child_chunks,
}

print("=== CHUNKING LAB RESULTS (MP-001: 6 Documents) ===")
for name, items in datasets.items():
    (out_dir / name).write_text(json.dumps(items, indent=2), encoding="utf-8")
    avg_len = sum(len(x.get("text", x.get("child_text", ""))) for x in items) // len(items)
    print(f"  - {name:<25} -> {len(items):>3} chunks | Avg chunk size: ~{avg_len} chars")
