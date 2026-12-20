import os
import base64
from pathlib import Path
import pdfplumber
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# 1. Pick two 'poor' quality scanned PDFs from P001 (P001_RAD_scan has an embedded X-ray!)
scanned_files = [
    Path("Sample Documents/MedDocs-Synth/dataset/documents/scanned/radiology_report/P001_RAD_scan.pdf"),
    Path("Sample Documents/MedDocs-Synth/dataset/documents/scanned/itemized_bill/P001_BILL_scan.pdf"),
]

scan_out_dir = Path("storage/scanned_md")
scan_out_dir.mkdir(parents=True, exist_ok=True)

def transcribe_scanned_page_with_vlm(png_path: Path) -> str:
    b64_img = base64.b64encode(png_path.read_bytes()).decode("utf-8")
    prompt = """You are a medical document OCR & Vision specialist.
1. Transcribe all text, headers, and billing/lab tables from this scanned page into clean Markdown.
2. If an X-ray, scan, or medical image is visible on the page, add a section '### Visual X-Ray / Image Observation' describing the visual findings objectively.
3. If any word or number is too blurry to read with certainty, mark it as [UNCLEAR] rather than guessing."""

    resp = requests.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "qwen/qwen3.8-27b",
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_img}"}}
                ]
            }],
            "temperature": 0,
            "max_tokens": 1500
        }
    )
    data = resp.json()
    if "choices" not in data:
        return f"API Error: {data}"
    return data["choices"][0]["message"]["content"]

for pdf_path in scanned_files:
    print(f"\n=================================================================")
    print(f"Inspecting: {pdf_path.name}")
    print(f"=================================================================")
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        native_text = (page.extract_text() or "").strip()
        print(f"  -> Native text characters found: {len(native_text)}")

        # Triage Rule: < 50 chars triggers Scanned VLM Route!
        if len(native_text) < 50:
            print("  -> TRIGGERED SCANNED VLM ROUTE (Rendering at 300 DPI)...")
            png_path = scan_out_dir / f"{pdf_path.stem}_p1.png"
            page.to_image(resolution=300).save(png_path)

            vlm_md = transcribe_scanned_page_with_vlm(png_path)
            md_path = scan_out_dir / f"{pdf_path.stem}.md"
            md_path.write_text(vlm_md, encoding="utf-8")
            print(f"  -> Saved VLM transcription to {md_path}\n")
            print(vlm_md[:1000])
