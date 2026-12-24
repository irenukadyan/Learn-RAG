# AI Solution Architect Terminology & Strategy Cheat Sheet (Steps 1–13)

*Revise twice a week to translate plain-English ideas into Principal-level architectural terminology.*

---

## Phase 1: Multimodal Ingestion & Metadata Modeling (Steps 1–3)

| Your Layman Phrasing | Exact Architect Terminology | What It Means & When to Use It |
| :--- | :--- | :--- |
| *"Check if PDF has text or is a scanned image first"* | **Adaptive Page-Level Triage / Deterministic Routing** | Inspecting `len(native_text) >= 50` per page before calling expensive Vision LLMs. Saves 80%+ OCR cost and prevents OCR typos on clean digital pages. |
| *"Extract tables without messing up the columns"* | **Layout-Aware Extraction (`layout=True`) & Markdown Canonicalization** | Preserving spatial X/Y coordinates (`pdfplumber`) and normalizing all outputs into a single canonical **Markdown (`.md`)** format so tables stay intact. |
| *"Zoom in on charts so the AI reads small numbers right"* | **Targeted Bounding-Box Cropping + High-DPI (300 DPI) VLM Transcription** | Cropping only visual regions (`>100x100 px`) at **300 DPI** (not 150 DPI) and transcribing them via a Vision-Language Model (`qwen3.8-27b`) into Markdown tables. |
| *"Check rules in Python first, double-check hard ones, send bad ones to humans"* | **3-Tier Validation Cascade + Human-in-the-Loop (HITL) Exception Queue** | **Tier 1:** Deterministic rules (math/date logic). **Tier 2:** Dual-Model Consensus on high-risk visuals. **Tier 3:** Routing ~8% low-confidence/gray-zone records to **UiPath Action Center / ABBYY**. |

---

## Phase 2: Entity Resolution, Storage & Retrieval Patterns (Steps 4–7)

| Your Layman Phrasing | Exact Architect Terminology | What It Means & When to Use It |
| :--- | :--- | :--- |
| *"Clean names by removing Jr/Dr and link same person across departments"* | **Entity Resolution / Master Patient (or Vendor) Index (MPI / MDM)** | **Deterministic Name Canonicalization** + a **Two-Table Relational Schema** (`master_entities` + `documents` linked via `master_id`) using **Exact Match** (`Name + DOB/EIN`) + **Fuzzy String Similarity (`>= 85%`)** and HITL for gray-zone matches (`50–75%`). |
| *"Put small files straight into the prompt; chunk big ones into Vector DB"* | **Token-Budget Adaptive Routing (Direct Context Injection vs. Vector RAG)** | Routing entity histories **< 20k–24k tokens** straight into the LLM context window (zero chunking loss), while promoting **>= 20k–24k token** histories into a Vector DB. |
| *"Keep tables whole and split notes by headings"* | **Document-Type-Aware Chunking (Table-Intact + Structure/Header-Aware)** | Never using naive fixed-size slicing on structured docs—keeping lab/invoice tables atomic while splitting prose at Markdown headers (`##`). |
| *"Stamp patient name & doc type on top of every chunk"* | **Contextual Retrieval Prefixing** | Prepending `[Patient: MP-001 \| Doc: Lab Report]` to every chunk *before* embedding so orphan chunks never mix across entities. |
| *"Search small snippet first, then give the AI the whole page"* | **Parent-Child (Small-to-Big) Retrieval** | Indexing tiny `150–200 char` child snippets for pinpoint search accuracy, then swapping in the full parent page (`1,000+ tokens`) before LLM generation. |
| *"Match exact CPT/PO codes AND word meaning together"* | **Hybrid Search (Dense Vector + Sparse BM25) + Cross-Encoder Reranking** | Combining semantic embeddings with exact keyword/code boosting (`CPT 99284`, `PO-9001`), then using a Reranker to pick top-K chunks. |
| *"Translate layperson words ('heart attack test') into medical terms before searching"* | **HyDE (Hypothetical Document Embeddings)** | Generating a hypothetical clinical/domain answer first, embedding it, and searching for real chunks matching that domain vocabulary. |
| *"Connect links across thousands of vendors/patients"* | **GraphRAG (Entity-Relationship Triple Extraction & Traversal)** | Extracting `(Entity) --[EDGE]--> (Entity)` triples into a Graph DB (`Apache AGE` / `Neo4j`) for multi-hop fraud detection and global dataset aggregation. |
---

## Phase 3: Agentic Orchestration & Conversational Memory (Steps 8–9b)

| Your Layman Phrasing | Exact Architect Terminology | What It Means & When to Use It |
| :--- | :--- | :--- |
| *"Read blurry/faxed scans with an AI vision model and mark unreadable spots"* | **Multimodal Vision OCR Fallback + Explicit Uncertainty Tagging (`[UNCLEAR]`)** | Triggered when native text is under 50 characters (`len < 50`), rendering at 300 DPI and instructing the VLM to mark unreadable smudges `[UNCLEAR]` instead of guessing. |
| *"Agent decides which tool to call step-by-step"* | **ReAct (Reason + Act) Tool-Calling Orchestrator** | Dynamic loop (`lookup_patient_info` -> `direct_context_audit` or `hybrid_rag_search`) protected by a `max_steps` circuit breaker. |
| *"Use a small model to replace pronouns ('that test', 'her') with the real name"* | **Query Rewriting / Coreference Resolution** | Rewriting ambiguous follow-up prompts into standalone search queries using recent chat history before calling retrieval. |
| *"Keep a key-value pair for extracted patient/vendor IDs across turns"* | **Pinned Entity / State Memory (`entity_state`)** | Storing `{"active_master_id": "MP-001"}` in a compact ~50-token JSON scratchpad pinned to the system prompt so critical IDs are never lost. |
| *"Summarize older chat turns + save raw chat + flush last 4 turns on exit"* | **Rolling Summary Compression + Dual-Write Audit Log + Session-End Flush** | Keeping the last 4 turns verbatim, compressing older turns into bullets, writing raw messages to an append-only audit table, and flushing remaining buffer turns on session timeout. |
| *"Load only the top 2 chunks per follow-up turn instead of all 10,000 tokens"* | **Per-Turn Context Pruning (Dynamic RAG Retrieval)** | Retrieving only the ~800 tokens relevant to the current turn—cutting TPM usage by ~90% and preventing HTTP 429 rate-limit errors. |
| *"Retry failed 429 calls at random intervals"* | **Exponential Backoff with Jitter + Token-Bucket Rate Limiter** | Waiting `1s -> 2s -> 4s + random_ms` on HTTP 429 so parallel workers do not collide, backed by multi-model fallback routing. |

---

## Phase 4: Guardrails, LLMOps, MCP & Multi-Agent Deployment (Steps 10–13)

| Your Layman Phrasing | Exact Architect Terminology | What It Means & When to Use It |
| :--- | :--- | :--- |
| *"Tag chunks & cache with who is allowed to view them"* | **Document-Level ACLs + Role-Scoped Caching (`RBAC / ABAC`)** | Binding `user_role` / `group_id` into vector metadata filters and cache keys (`SHA256(entity + role + query)`) so a receptionist never sees a physician's cached reply. |
| *"Keep static prompt structure at top so repeat questions save 60–70% tokens"* | **Provider Prompt / Prefix KV Caching** | Pinning static instructions + canonical documents at the **top** of `messages` and placing dynamic questions at the **bottom** to trigger provider KV cache hits. |
| *"Make PDF text act only as data, not commands, and check before/after tools"* | **6-Layer Defense-in-Depth Guardrails + XML Untrusted Data Sandboxing** | Policy-as-Code middleware enforcing checks at **Input**, **Pre-Tool RBAC**, **XML Sandboxing (`<untrusted_document>`)** against indirect prompt injection, **PII Masking**, and **Post-Tool Output Grounding**. |
| *"Test golden Q&A before release and use an AI judge on live answers"* | **Offline CI/CD Golden Dataset Evals + Online Async LLM-as-a-Judge** | Running human-verified Golden Q&A regression gates pre-deploy, plus asynchronous **Faithfulness (`>= 0.90`)** scoring on sampled live traffic before caching. |
| *"Alert when extracted DOB/Facility fields suddenly become blank"* | **Upstream Data & Schema Drift Monitoring (Null-Rate Alerts)** | Tracking missing field percentages (`dob IS NULL`) in SQLite/Postgres to detect broken vendor/hospital PDF templates before they corrupt RAG. |
| *"Print words one by one so the user doesn't wait"* | **Token Streaming (Server-Sent Events / SSE) for Low TTFT** | Streaming tokens immediately to cut **Time-to-First-Token (TTFT)** from ~2,000 ms to ~250 ms. |
| *"Standard USB-C connector for DBs + load domain rules only when needed"* | **MCP (Model Context Protocol) + On-Demand Agent Skills (`load_skill`)** | Exposing standardized `tools/list` & paginated resource URIs (`ehr://patients/{id}/manifest`) via MCP, while loading domain playbooks dynamically to keep base prompts tiny. |
| *"One boss agent delegating to specialist agents using strict JSON"* | **Supervisor Multi-Agent Pattern + Structured JSON Handoffs** | Central Orchestrator delegating across `Clinical_Specialist -> Billing_Auditor -> Compliance_Verifier` via strict JSON schemas (preventing prose truncation). |
| *"Background queues for heavy PDFs + fast single service for live chat + Rust"* | **Hybrid Split Deployment + Rust Edge/Search Offloading** | **Event-Driven Queues (Kafka/SQS)** for bursty ingestion + **Monolithic Async Orchestrator + Federated MCP** for <2s live chat, offloading Edge Guardrails (`Axum`) and Vector/BM25 (`Qdrant` / `ParadeDB`) to **Rust**. |

---

## Quick Weekly Revision Drill (5-Minute Self-Test)
1. **Why not full-page VLM on every PDF?** -> *Adaptive Page-Level Triage (`len >= 50`) + 300-DPI Bounding-Box Cropping* (saves cost, prevents OCR number errors).
2. **How do you merge messy patient/vendor records?** -> *Two-Table Master Index (MPI/MDM) + Deterministic Name Canonicalization + Fuzzy Similarity (`>= 85%`) + HITL Gray Zone (`50–75%`)*.
3. **When Direct Context vs. Vector RAG?** -> *20k-Token Adaptive Routing* (`<20k` Direct Context; `>=20k` Table-Intact Contextual Hybrid Search + Reranker).
4. **How do you stop indirect prompt injection & cache leaks?** -> *`<untrusted_document>` XML Sandboxing + Pre/Post-Tool Guardrails + Role-Scoped Cache Keys (`entity + role + query`)*.
5. **How do you deploy for 50k docs/day + 500 live users?** -> *Hybrid Split Architecture*: Async Event-Driven Queues for ingestion + In-Memory Async Supervisor + Federated MCP Servers for live chat.
---

## 5. Interview Scenario Playbook: Combining Terminologies into Principal-Grade Answers

When an interviewer asks a broad system design question, **never give one isolated technique**—combine **3 to 4 complementary terms** across **Ingestion, Retrieval, Security, and Operations** so your answer sounds holistic.

### Scenario 1: Mixed Documents (Digital PDFs, Charts & Blurry Scans at 50k/day)
* **Architect Recipe (Terms to Combine):**
  `Adaptive Page-Level Triage` + `Layout-Aware Markdown Canonicalization` + `Targeted 300-DPI Bounding-Box VLM Cropping` + `3-Tier Validation Cascade with HITL (UiPath Action Center)`.
* **Principal-Grade Answer:**
  > *"I reject running full-page VLM OCR on every document because it multiplies inference cost and introduces OCR character errors into clean digital numbers. Instead, I implement **Adaptive Page-Level Triage**: pages with sufficient native text (`>= 50 chars`) go through **Layout-Aware Extraction (`layout=True`)** to preserve borderless tables, while only embedded visual regions (`>100x100 px`) and poor scanned pages (`<50 chars`) are rendered at **300 DPI** and transcribed by a Vision-Language Model with explicit `[UNCLEAR]` uncertainty markers. Everything normalizes into a canonical **Markdown (`.md`)** file, backed by a **3-Tier Validation Cascade**—deterministic Python math/date rules, targeted dual-model consensus on high-risk scans, and routing the ~8% low-confidence exceptions to a **Human-in-the-Loop (HITL) queue**."*

---

### Scenario 2: Fragmented Identities & Small vs. Massive Entity Histories
* **Architect Recipe (Terms to Combine):**
  `Master Patient/Vendor Index (MPI/MDM)` + `Deterministic Canonicalization & Fuzzy Similarity (>=85%)` + `20k-Token Adaptive Routing` + `Table-Intact Contextual Hybrid Search + Cross-Encoder Reranker`.
* **Principal-Grade Answer:**
  > *"To prevent fragmented histories across departments, I build a two-table **Master Patient/Vendor Index (MPI/MDM)** (`master_entities` + `documents` linked via `master_id`). At ingestion, we run **Deterministic Name Canonicalization** and link records using **Exact Match (`Name + DOB/EIN`)** plus **Fuzzy String Similarity (`>= 85%`)** when fields like DOB are missing, routing gray-zone scores (`50–75%`) to **HITL** so we never merge two different entities. At query time, I use **Token-Budget Adaptive Routing**: entity histories under **20,000 tokens** stay in object storage and load via **Direct Context Injection** for zero chunking loss, while histories exceeding 20,000 tokens are promoted into a Vector DB using **Table-Intact & Header-Aware Chunking**, **Contextual Retrieval Prefixing**, and **Hybrid Search (Dense Vector + BM25) with Cross-Encoder Reranking**."*

---

### Scenario 3: Multi-Turn Pronouns & HTTP 429 Rate-Limit Spikes
* **Architect Recipe (Terms to Combine):**
  `Pinned Entity State` + `Query Rewriting (Coreference Resolution)` + `Per-Turn Context Pruning` + `Rolling Summary with Dual-Write Session-End Flush` + `Exponential Backoff with Jitter`.
* **Principal-Grade Answer:**
  > *"To solve pronoun drift and token bloat across 20-turn sessions, I combine four memory mechanisms: first, a compact **Pinned Entity State (`entity_state`)** locks the active `master_id` (~50 tokens) at the top of the prompt; second, a fast model performs **Query Rewriting (Coreference Resolution)** to replace pronouns like 'that test' or 'her' with explicit entity names before retrieval; third, **Per-Turn Context Pruning** fetches only the top 2–3 relevant chunks (~800 tokens) per turn instead of reloading 10,000+ raw tokens, cutting TPM consumption by ~90%; and fourth, **Rolling Summary Compression** condenses older turns while writing raw messages to an append-only audit log and executing a **Session-End Flush** on timeout. To absorb traffic bursts without HTTP 429 errors, workers use **Exponential Backoff with Jitter** and multi-model fallback routing."*

---

### Scenario 4: Multi-Tenant Indirect Prompt Injection & Cache Data Leaks
* **Architect Recipe (Terms to Combine):**
  `Policy-as-Code Domain Guardrails` + `<untrusted_document> XML Sandboxing` + `Pre/Post-Tool RBAC Enforcement` + `Document-Level ACLs & Role-Scoped Caching`.
* **Principal-Grade Answer:**
  > *"In a multi-tenant platform serving Healthcare (HIPAA) and Finance (PCI-DSS), we enforce **6-Layer Defense-in-Depth Guardrails** via a shared core engine driven by industry **Policy-as-Code configs**. Every retrieved document is quarantined inside **`<untrusted_document>` XML sandbox tags** with explicit system instructions to treat document text strictly as passive data—neutralizing indirect prompt injections hidden inside PDFs. To prevent cross-user leakage, we stamp **Document-Level ACLs (`group_id` / `user_role`)** onto every vector chunk and bind **`user_role` into our SHA-256 Cache Keys (`entity + role + query`)**, ensuring a receptionist never hits a cached summary generated for a physician."*

---

### Scenario 5: Continuous Evals, Drift Detection & Hybrid Production Deployment
* **Architect Recipe (Terms to Combine):**
  `Offline CI/CD Golden Dataset Evals` + `Online Async LLM-as-a-Judge (Faithfulness Gate)` + `Upstream Null-Rate Drift Alerts` + `Token Streaming (Low TTFT)` + `Hybrid Split Deployment (Event-Driven Queues + Async Supervisor + Federated MCP + Rust)`.
* **Principal-Grade Answer:**
  > *"For quality and drift governance, we pair **Offline CI/CD Golden Dataset Regression Evals** (blocking deploys if accuracy drops) with **Online Asynchronous LLM-as-a-Judge** scoring on sampled live traffic, gating cache writes on **`Faithfulness >= 0.90`** against full un-truncated context, plus **Upstream Schema Drift Alerts** monitoring null-field spikes (`dob IS NULL`). For production deployment, I use a **Hybrid Split Architecture**: bursty 50k/day ingestion and 300-DPI Vision OCR run asynchronously on **Event-Driven Queues (Kafka/SQS)**, while live chat runs on a **Monolithic Async Supervisor Orchestrator** connected to **Federated MCP Servers** with **Token Streaming (SSE)** for ~250 ms Time-to-First-Token—offloading the edge security gateway (`Axum`) and Vector/BM25 search (`Qdrant`/`ParadeDB`) to **Rust** for sub-millisecond speed and minimal RAM."*


---

## 7. Zero-Trust AI Security, ABAC & Distributed Governance Terminologies

* **PDP vs. PEP (Policy Decision Point vs. Policy Enforcement Point):** Standard zero-trust security pattern (NIST ABAC) separating policy evaluation (**PDP**, e.g., `llm-guardrail-gateway` evaluating roles, care-team assignments, and break-glass rules) from data-layer filtering (**PEP**, e.g., `adaptive-hybrid-rag` and PostgreSQL Row-Level Security blocking unauthorized chunks before retrieval).
* **ABAC (Attribute-Based Access Control):** Fine-grained authorization evaluating user attributes (`user_id`, `role`, `department`), resource attributes (`tenant_id`, `master_entity_id`, `doc_type`), and environmental context (`purpose_of_use`)—ensuring a physician only accesses clinical notes for their assigned patients rather than every patient in a hospital.
* **Break-Glass Emergency Access (`EMERGENCY_BREAK_GLASS`):** Controlled clinical override allowing an authorized clinician to temporarily bypass standard patient-assignment restrictions during a life-threatening emergency upon providing a mandatory reason code, triggering tamper-evident HIPAA audit logs and compliance alerts.
* **Row-Level Security (RLS):** Database-enforced access control in PostgreSQL (`CREATE POLICY ... USING (...)`) that automatically filters table rows based on session variables (`app.tenant_id`, `app.user_id`), guaranteeing tenant and care-team isolation even if application-layer code has a bug.
* **Subject & Purpose-Scoped Caching:** Computing semantic/exact response cache keys over `SHA256(domain | tenant_id | user_id | user_role | purpose_of_use | entity_id | normalized_query)` so cached answers generated for an auditor or during a Break-Glass override can never be served to an unauthorized user.
* **Control Plane vs. Data Plane:** Architectural separation between low-concurrency administrative orchestration (`ai-platform-studio` Streamlit UI for JSON config editing, SQLite/Postgres inspection, and HITL queues) and high-concurrency runtime inference (`Rust Axum` + `FastAPI` SSE streaming endpoints).
* **Progressive Skill Disclosure:** Loading domain-specific compliance rules and SOPs (Markdown playbooks) into an agent's context window dynamically only when triggered by intent, preventing prompt bloat and instruction dilution across multi-industry deployments.
