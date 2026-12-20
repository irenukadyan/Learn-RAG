from pathlib import Path
import pdfplumber

#1. pick just one sample pdf to test first
sample_pdf = Path("Sample Documents/MedDocs-Synth/dataset/documents/digital/lab_report/P001_LAB.pdf")

#check if python can actually see the pdf from where you ran it
if not sample_pdf.exists():
    print("error: cannot find pdf at:",sample_pdf.resolve())
    exit()

#2. convert the PDF layout into clean markdown text using pymupdf4llm
#md_text = pymupdf4llm.to_markdown(str(sample_pdf))

#2. Extract text and tables using pure python
pages_md=[]
with pdfplumber.open(sample_pdf) as pdf:
    for i, page in enumerate(pdf.pages, start=1):
        text=page.extract_text() or ""
        pages_md.append(f"## Page {i}\n\n {text}")

md_text = "\n\n --\n\n".join(pages_md)

#3. save the output into  your  storage folder
output_file = Path("storage/parsed_md/P001_LAB.md")

#for pdfplumber
output_file.parent.mkdir(parents=True, exist_ok= True)

output_file.write_text(md_text, encoding="utf-8")

print(f"saved parsed text to {output_file.resolve}")