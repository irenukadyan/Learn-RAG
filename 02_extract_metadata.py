import os
import json
import sqlite3
from pathlib import Path
import requests
from dotenv import load_dotenv

#1. load API key
load_dotenv()
API_Key=os.environ.get("GROQ_API_KEY")

#2. setup local sqllite database (simulate postgressi n production)
db_path=Path("storage/metadata.db")
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute("""
create table if not exists documents(
id integer primary key autoincrement,
filename Text,
md_path Text,
doc_type Text,
patient_name Text,
dob Text,patient_id Text,
facility text,
token_estimate integer
)

""")
conn.commit()

#3. Read our parsed markdown from step 1
md_file = Path("storage/parsed_md/P001_LAB.md")
md_text = md_file.read_text(encoding="utf-8")

#4. ask GROQ fast text model to extract structured json metadata
prompt = f"""
Extract metadata from this medical document into a valid json object with this exact keys:
- "doc_type": one of ["lab_report", "radiology_report", "clinical_note", "discharge_summary", "itemized_bill", "cms1500_claim", "others"]
- "patient_name": string or null
- "dob":string (YYYY-MM-DD) or null
- "patient_id": string or null
- "facility":string or null

Document text: {md_text[:2000]}

"""

response = requests.post(
    "https://api.groq.com/openai/v1/chat/completions",
    headers={
        "Authorization":f"Bearer {API_Key}",
        "content-type":"application/json",
    },
    json={
        "model":"qwen/qwen3.8-27b",
        "messages":[{"role":"user", "content":prompt}],
        "response_format":{"type":"json_object"},
        "temperature":0
    }
)

if response.status_code !=200:
    print("GROQ API Error: ", response.status_code, response.text)
    exit()

meta = json.loads(response.json()["choices"][0]["message"]["content"])
print("Extracted Metadata: ",json.dumps(meta, indent=2))

#5. save the record into sqllite
token_estimate = len(md_text) // 4
cursor.execute("""
Insert into documents (filename, md_path, doc_type, patient_name, dob, patient_id, facility, token_estimate)
values (? ,?, ?, ?, ?, ?, ?, ?)
""", (
    "P001_LAB.pdf",
    str(md_file),
    meta.get("doc_type"),
    meta.get("patient_name"),
    meta.get("dob"),
    meta.get("patient_id"),
    meta.get("facility"),
    token_estimate
))
conn.commit()
conn.close()
print("saved to sqlite database: ",db_path.resolve())