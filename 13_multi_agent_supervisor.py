import os
import json
import sqlite3
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

def call_llm(system_prompt: str, user_prompt: str, model: str = "llama-3.3-70b-versatile", max_tokens: int = 600) -> str:
    resp = requests.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            "temperature": 0,
            "max_tokens": max_tokens
        }
    )
    return resp.json()["choices"][0]["message"]["content"].strip()

def fetch_docs_by_category(master_id: str, doc_types: list[str]) -> str:
    conn = sqlite3.connect("storage/metadata.db")
    cursor = conn.cursor()
    placeholders = ",".join("?" for _ in doc_types)
    cursor.execute(
        f"SELECT filename, doc_type, md_path FROM documents WHERE master_id = ? AND doc_type IN ({placeholders})",
        [master_id] + doc_types
    )
    rows = cursor.fetchall()
    conn.close()
    return "\n\n".join(f"=== {fn} ({dt}) ===\n{Path(mp).read_text(encoding='utf-8')}" for fn, dt, mp in rows)

# ==============================================================================
# SPECIALIZED SUB-AGENTS (Separation of Concerns & Least-Privilege Context)
# ==============================================================================
def clinical_specialist_agent(master_id: str) -> str:
    """Sub-Agent 1: Sees ONLY clinical/lab/radiology records (zero billing bias)."""
    print("  [1/3] Clinical_Specialist Agent analyzing medical records...")
    clinical_docs = fetch_docs_by_category(master_id, ["clinical_note", "discharge_summary", "lab_report", "radiology_report"])
    sys_msg = "You are a Board-Certified Clinical Specialist. Summarize ONLY verified admission status (Inpatient vs Observation), diagnoses, lab draws (with dates), and imaging performed. Be concise."
    return call_llm(sys_msg, clinical_docs, model="qwen/qwen3.8-27b", max_tokens=450)

def billing_auditor_agent(master_id: str, clinical_summary: str) -> str:
    """Sub-Agent 2: Compares verified clinical facts against financial/claim docs."""
    print("  [2/3] Billing_Auditor Agent cross-checking CPT codes against clinical summary...")
    billing_docs = fetch_docs_by_category(master_id, ["itemized_bill", "cms1500_claim"])
    sys_msg = "You are a Medical Billing Auditor. Compare the verified Clinical Summary against the Itemized Bill and CMS-1500 Claim. List every mismatched or unsupported CPT code."
    user_msg = f"VERIFIED CLINICAL SUMMARY:\n{clinical_summary}\n\nFINANCIAL RECORDS:\n{billing_docs}"
    return call_llm(sys_msg, user_msg, model="qwen/qwen3.8-27b", max_tokens=600)

def compliance_verifier_agent(audit_findings: str) -> str:
    """Sub-Agent 3: Final Compliance Gatekeeper deciding HITL escalation."""
    print("  [3/3] Compliance_Verifier Agent determining final disposition...")
    sys_msg = """You are a Healthcare Compliance Officer. Review the Billing Audit findings and return a structured executive verdict with:
1. Final Disposition: [APPROVE_CLAIM | FLAG_FOR_HITL_REVIEW | REJECT_OVERBILLING]
2. Total Disputed Amount ($)
3. Top 3 Actionable Next Steps for the Coding Team."""
    return call_llm(sys_msg, audit_findings, model="qwen/qwen3.8-27b", max_tokens=350)

# ==============================================================================
# SUPERVISOR ORCHESTRATOR (Coordinates Sub-Agents & Synthesizes Final Report)
# ==============================================================================
def run_supervisor_workflow(master_id: str):
    print(f"\n=== SUPERVISOR ORCHESTRATOR STARTED FOR {master_id} ===")
    clinical_summary = clinical_specialist_agent(master_id)
    audit_findings = billing_auditor_agent(master_id, clinical_summary)
    final_verdict = compliance_verifier_agent(audit_findings)

    print("\n" + "=" * 65)
    print("EXECUTIVE MULTI-AGENT AUDIT REPORT")
    print("=" * 65)
    print(f"\n--- CLINICAL SPECIALIST SUMMARY ---\n{clinical_summary}")
    print(f"\n--- BILLING AUDITOR FINDINGS ---\n{audit_findings}")
    print(f"\n--- COMPLIANCE VERIFIER VERDICT ---\n{final_verdict}")

if __name__ == "__main__":
    run_supervisor_workflow("MP-001")
