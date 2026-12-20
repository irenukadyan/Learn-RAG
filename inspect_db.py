import sqlite3

conn = sqlite3.connect("storage/metadata.db")
cursor = conn.cursor()

#fetch all columns from the documet table
cursor.execute(
    """
select id, filename, doc_type, patient_name, dob, patient_id, facility, token_estimate from documents
"""
)
rows = cursor.fetchall()

print(f"{'ID':<3} | {'Filename':<14} | {'Doc Type':<18} | {'Patient Name':<22} | {'DOB':<10} | {'Patient ID':<12} | {'Tokens':<6} | {'Facility'}")
print("-" * 125)

total_tokens =0
for r in rows:
    doc_id, fname, dtype, pname, dob, pid, facility, tokens = r
    total_tokens +=tokens or 0
    print(f"{doc_id:<3} | {str(fname):<14} | {str(dtype):<18} | {str(pname):<22} | {str(dob):<10} | {str(pid):<12} | {tokens:<6} | {facility}")

print(" - "*125)
print(f"Total Documents: {len(rows)} | Total Combined Tokens: {total_tokens}")

conn.close()