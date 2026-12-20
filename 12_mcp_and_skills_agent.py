import os
import json
import sqlite3
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.environ.get("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# ==============================================================================
# 1. DYNAMIC AGENT SKILLS REGISTRY (Loaded ON-DEMAND to save system prompt tokens)
# ==============================================================================
SKILLS_CATALOG = {
    "billing_audit_skill": """
[SKILL LOADED: CMS-1500 & Hospital Billing Compliance Rules]
1. Observation vs. Inpatient Rule: If the Clinical Note documents 'OBSERVATION' status, billing Inpatient E/M codes (99221-99223, 99231-99233) on CMS-1500 is a compliance violation.
2. Emergency Dept Rule: CPT 99281-99285 requires documented ED triage/physician evaluation. Direct observation admissions cannot bill ED visit codes.
3. Duplicate Lab Rule: Every billed lab CPT code (e.g., 84484 Troponin) must match a distinct final result and collection timestamp on the Lab Report.
4. Output Format: Present findings as a Markdown table with columns | CPT Code | Issue | Evidence |.
""",
    "clinical_summary_skill": """
[SKILL LOADED: Clinical Handoff & Lab Trend Protocol]
1. Always highlight abnormal lab flags ('H' or 'L') with exact values and reference ranges.
2. Cross-reference discharge medications against active diagnoses (e.g., Diabetes, Hypertension).
3. Keep summary concise (under 150 words) using bullet points for attending physicians.
"""
}

# ==============================================================================
# 2. SIMULATED MCP SERVER (Exposes Standardized Resources & Tools)
# ==============================================================================
class MockEHRMCPServer:
    """Simulates a federated MCP Server governing access to SQLite & S3 Markdown files."""

    def list_tools(self) -> list[dict]:
        """MCP 'tools/list' endpoint: Agent discovers available tools dynamically."""
        return [
            {
                "type": "function",
                "function": {
                    "name": "load_skill",
                    "description": "Load domain-specific rules BEFORE answering. Available skills: 'billing_audit_skill', 'clinical_summary_skill'.",
                    "parameters": {
                        "type": "object",
                        "properties": {"skill_name": {"type": "string", "enum": ["billing_audit_skill", "clinical_summary_skill"]}},
                        "required": ["skill_name"]
                    }
                }
            },
            {
                "type": "function",
                "function": {
                    "name": "mcp_read_patient_resource",
                    "description": "MCP Resource URI reader: Fetches all Markdown documents for a patient master_id (e.g., 'MP-001').",
                    "parameters": {
                        "type": "object",
                        "properties": {"master_id": {"type": "string"}},
                        "required": ["master_id"]
                    }
                }
            }
        ]

    def call_tool(self, name: str, args: dict) -> str:
        """MCP 'tools/call' endpoint: Executes requested skill or resource fetch."""
        if name == "load_skill":
            skill = SKILLS_CATALOG.get(args["skill_name"], "Skill not found.")
            print(f"   [Dynamic Skill Loaded]: {args['skill_name']} (+{len(skill)//4} tokens injected)")
            return skill

        if name == "mcp_read_patient_resource":
            mid = args["master_id"]
            conn = sqlite3.connect("storage/metadata.db")
            cursor = conn.cursor()
            cursor.execute("SELECT filename, doc_type, md_path FROM documents WHERE master_id = ?", (mid,))
            rows = cursor.fetchall()
            conn.close()
            print(f"   [MCP Resource Fetched]: ehr://patients/{mid}/records ({len(rows)} files)")
            return "\n\n".join(f"=== {fn} ({dt}) ===\n{Path(mp).read_text(encoding='utf-8')}" for fn, dt, mp in rows)

        return "Unknown MCP tool."

# ==============================================================================
# 3. MCP CLIENT AGENT (Discovers Tools + Loads Skills Dynamically)
# ==============================================================================
def run_mcp_skill_agent(user_query: str):
    mcp = MockEHRMCPServer()
    discovered_tools = mcp.list_tools()  # Dynamic tool discovery!

    print(f"\nUSER QUERY: {user_query}")
    messages = [
        {
            "role": "system",
            "content": "You are an MCP-enabled Healthcare Agent. Always call 'load_skill' for the relevant domain playbook AND 'mcp_read_patient_resource' before writing your final answer."
        },
        {"role": "user", "content": user_query}
    ]

    for step in range(1, 5):
        resp = requests.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
            json={
                "model": "qwen/qwen3.8-27b",
                "messages": messages,
                "tools": discovered_tools,
                "tool_choice": "auto",
                "temperature": 0,
                "max_tokens": 700
            }
        )
        msg = resp.json()["choices"][0]["message"]
        messages.append(msg)

        if not msg.get("tool_calls"):
            print(f"\n[FINAL MCP + SKILL ANSWER]:\n{msg['content']}")
            return

        for tc in msg["tool_calls"]:
            fn_name = tc["function"]["name"]
            fn_args = json.loads(tc["function"]["arguments"])
            result = mcp.call_tool(fn_name, fn_args)
            messages.append({"role": "tool", "tool_call_id": tc["id"], "name": fn_name, "content": result})

if __name__ == "__main__":
    run_mcp_skill_agent("Audit MP-001's billing and CMS-1500 claim against her clinical records.")
