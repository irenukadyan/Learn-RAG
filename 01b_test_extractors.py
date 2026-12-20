from pathlib import Path
import pdfplumber


sample_pdf = Path("Sample Documents/MedDocs-Synth/dataset/documents/digital/lab_report/P001_LAB.pdf")

with pdfplumber.open(sample_pdf) as pdf:
    page = pdf.pages[0]

    #check how many embeededimages /charts exist on this page
    print(f"Embeeded images / charts on page: {len(page.images)}")



    #method 1: Raw space-separated text--
    raw_text =  page.extract_text(layout=True)
    print ("===Method1: Raw Text (first 400 characters) ===")
    print (raw_text[:1200])

    # ---Method 2: table grid detection -> clean Markdown Tables
    print("\n==Method 2: Detected Tables ==")
    tables=page.extract_tables(table_settings={
        "vertical_strategy":"text",
        "horizontal_strategy":"text",
        "snap_tolerance":4,})
    
    print(f"Found{len(tables)} table(s) on page 1.")
    for t_idx, table in enumerate(tables):
        print(f"\n--Table{t_idx+1} ---")
        for row in table[:10]:
            #clean newlines inside cells and join with markdown pipes
            clean_row = [str(cell).replace("\n", " ").strip() if cell else "" for cell in row]
            print("| "+" | ".join(clean_row) + " |")