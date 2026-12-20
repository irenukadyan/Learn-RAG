import os
import json
import sqlite3
import time
from pathlib import Path
import pdfplumber
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY=os.environ.get("GROQ_API_KEY")

#1. Helper function: parse pdpf text + flag any embedded visuals
def parse_pdf_to_md(pdf_path: Path) -> str:
    page_md=[]
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages,start=1):
            text=page.extract_text(layout=True) or ""

            #detect non logo images (>100*100)
            visuals = [img for img in page.images if img["width"]>=100 and img["height"]>=100]
            visual_note = f"\n\n> *[visual Notice: {len(visuals)} embeeded chart/image detected on page {page_num}]*" if visuals else ""
            page_md.append(f"## Page {page_num}\n\n{text}{visual_note}")
    return "\n\n--\n\n".join(page_md)


#2. Helper function: Extract JSON metadata via GROq
def extract_metadata(md_text:str) -> dict:
    prompt = f"""
Extract metadata from this medical document into a valid JSON object with these exact keys:
- "doc_type": one of ["lab_report", "radiology_report", "clinical_note", "discharge_summary", "itemized_bill", "cms1500_claim", "other"]
- "patient_name": string or null
- "dob": string (YYYY-MM-DD) or null
- "patient_id": string or null
- "facility": string or null

Document text:
{md_text[:2000]}
"""
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "qwen/qwen3.8-27b",
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
            "temperature": 0
        }
    )
    return json.loads(response.json()["choices"][0]["message"]["content"])        

#3. Main batch loop for all P001 digital documents
input_dir = Path("Sample Documents/MedDocs-Synth/dataset/documents/digital")
md_dir = Path("storage/parsed_md")
md_dir.mkdir(parents=True, exist_ok=True)

conn = sqlite3.connect("storage/metadata.db")
cursor = conn.cursor()

# Find all P001_*.pdf files across subfolders
p001_files = sorted(input_dir.rglob("P001_*.pdf"))
print(f"Found {len(p001_files)} documents for P001.\n")

for pdf_file in p001_files:
    # Check if already processed so we don't insert duplicates
    cursor.execute("SELECT id FROM documents WHERE filename = ?", (pdf_file.name,))
    if cursor.fetchone():
        print(f"Skipping {pdf_file.name} (already in database)")
        continue

    print(f"Processing {pdf_file.name}...")
    md_text = parse_pdf_to_md(pdf_file)
    md_path = md_dir / f"{pdf_file.stem}.md"
    md_path.write_text(md_text, encoding="utf-8")

    meta = extract_metadata(md_text)
    token_estimate = len(md_text) // 4

    cursor.execute("""
        INSERT INTO documents (filename, md_path, doc_type, patient_name, dob, patient_id, facility, token_estimate)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        pdf_file.name, str(md_path), meta.get("doc_type"),
        meta.get("patient_name"), meta.get("dob"), meta.get("patient_id"),
        meta.get("facility"), token_estimate
    ))
    conn.commit()
    print(f"  -> Saved: {meta.get('doc_type')} | {meta.get('patient_name')} | {token_estimate} tokens")
    time.sleep(0.5)  # Gentle pause to respect API rate limits

conn.close()
print("\nBatch ingestion complete!")