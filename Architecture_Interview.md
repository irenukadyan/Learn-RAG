# System Architecture & Design Trade-Offs: Mock Interview Q&A

This document captures all 11 core architectural questions, design trade-offs, failure modes, and systems decisions across our 4-repository Enterprise Document Intelligence & Agentic AI Platform:
1. **[`multimodal-doc-ingest`](https://github.com/irenukadyan/multimodal-doc-ingest)** — Multimodal PDF/VLM Ingestion & Master Entity Resolution (MPI/MDM)
2. **[`adaptive-hybrid-rag`](https://github.com/irenukadyan/adaptive-hybrid-rag)** — Token-Budget Adaptive Router, Hybrid RRF Search, GraphRAG & 4-Layer Memory
3. **[`llm-guardrail-gateway`](https://github.com/irenukadyan/llm-guardrail-gateway)** — Polyglot Rust (`Axum`) + Python 6-Layer Security Proxy & Role-Scoped Cache
4. **[`mcp-domain-agents`](https://github.com/irenukadyan/mcp-domain-agents)** — Extensible JSON-RPC MCP Server, Progressive Skills & Multi-Agent Supervisor

---

## Topic 1: Multimodal Ingestion & Master Entity Resolution (`multimodal-doc-ingest`)

### Q1. Why not pass every PDF straight through a Vision-Language Model (VLM) for end-to-end OCR?
* **Architecture Choice:** Page-level adaptive triage (`>= 50` non-whitespace characters and `>= 65%` alphanumeric readability) routing clean digital pages to `layout=True` text extraction and embedded visuals (`> 100x100 px`) to **300-DPI bounding-box crops** spliced inline at their exact Y-coordinate.
* **Trade-Offs & Why It Wins:**
  * **Cost & Latency:** Running 300-DPI VLM OCR on clean digital pages is **10x–50x slower and costlier**.
  * **Numeric Fidelity:** Probabilistic VLM OCR occasionally misreads clean digital digits (e.g., `8.3` as `9.3`), whereas native PDF coordinate extraction is 100% deterministic.
  * **High-DPI Chart Precision:** Standard 72-DPI full-page renders blur small chart labels; cropping only the visual region at **300 DPI** recovers exact numbers while keeping token usage minimal.

### Q2. How do you handle tables split across page boundaries without breaking line items or blowing up worker RAM?
* **Architecture Choice:** Post-extraction `_stitch_cross_page_tables` boundary merger paired with per-page `page.flush_cache()` memory cleanup.
* **Trade-Offs & Why It Wins:**
  * Naive page breaks (`---`) slice multi-page itemized bills or lab panels in half and leave repeating column headers inside the middle of the table.
  * Our stitcher detects when Page N ends on a table row and Page N+1 begins on a table row, strips the duplicate column header from Page N+1, and joins the rows into one atomic Markdown table.
  * Calling `page.flush_cache()` after each page releases `pdfminer` layout trees immediately, keeping memory flat on 50+ page PDFs.

### Q3. How do you resolve entities across departments when external IDs differ and dates of birth are missing?
* **Architecture Choice:** SHA-256 content-hash deduplication (`$0` cost on duplicate files) followed by a **3-Zone Master Entity Index (MPI/MDM)** under a SQLite WAL thread lock.
* **Trade-Offs & Why It Wins:**
  * **Zone 1 — Auto-Link (`>= 85%` normalized token similarity, or `>= 80%` + exact secondary key such as DOB/Tax EIN):** Links noisy variations automatically (`MIRANDA, MADELINE` -> `Madeline J. Miranda`).
  * **Zone 2 — HITL Gray Zone (`50%–85%` without exact key):** Routes ambiguous matches (`M. MIRANDA` vs. `Madeline Miranda`) to Human-in-the-Loop review, preventing false merges that would corrupt two people's medical or financial records.
  * **Zone 3 — New Entity (below `50%` similarity):** Mints a new canonical `ME-001` ID under a thread-safe database lock.

---

## Topic 2: Retrieval, Chunking & Conversational Memory (`adaptive-hybrid-rag`)

### Q4. Why build a 20,000-token Direct-vs-RAG router instead of embedding 100% of documents into a vector database?
* **Architecture Choice:** Dynamic **20,000-Token Adaptive Router** (`Direct Context Injection` under 20k tokens vs. `Hybrid RRF Search` at `>= 20k` tokens or during pruned follow-up turns).
* **Trade-Offs & Why It Wins:**
  * When an entity's authorized document history is under 20,000 tokens (~5–10 pages), injecting the full canonical Markdown directly into the prompt eliminates chunking loss and lets the reasoning model spot cross-document contradictions in a single pass.
  * Once an entity's history exceeds **20,000 tokens** (e.g., 50-page clinical charts or multi-year vendor histories), the router automatically switches to Hybrid RRF Search to prevent latency spikes and HTTP 429 TPM rate limits.

### Q5. How did you prevent chunking from breaking financial tables and CPT/product codes?
* **Architecture Choice:** **Row-Atomic Table Splitting + Header Repetition**, **Contextual Retrieval Prefixing**, and **`+/-1` Neighbor Window Expansion**.
* **Trade-Offs & Why It Wins:**
  * Naive fixed-size chunking (`500 chars`) slices CPT/product codes away from dollar charges (`NOT FOUND` errors) and strips entity ownership.
  * **Row-Atomic Splitting** breaks large tables strictly between rows and repeats the column header line at the top of every continuation chunk.
  * **Contextual Prefixing** stamps `[Entity: ME-001 | File: P001_BILL.md | DocType: itemized_bill]` onto every chunk, and **`+/-1` Neighbor Expansion** pulls adjacent chunks from the same file so totals and headers stay intact.

### Q6. Why use Reciprocal Rank Fusion (`RRF, k=60`) instead of weighted linear score addition (`0.7 * vector + 0.3 * bm25`)?
* **Architecture Choice:** Two-stage retrieval combining Dense Semantic Cosine + Sparse BM25 + Exact Domain Code Boost fused via **Reciprocal Rank Fusion (`k=60`)**, followed by Stage-2 reranking.
* **Trade-Offs & Why It Wins:**
  * Cosine similarity scores (`0.0–1.0`) and BM25 lexical scores (`0.0–25.0+`) live on completely different numerical scales that shift across queries.
  * RRF fuses independent rank positions via `score = 1 / (60 + rank_dense) + 1 / (60 + rank_bm25)`, normalizing both signals cleanly without fragile weight tuning—while exact code boosts guarantee high recall on `CPT`, `ICD-10`, `PO-`, and `INV-` identifiers.

### Q7. How does your conversational memory prevent pronoun failures and token bloat on multi-turn chats?
* **Architecture Choice:** **4-Layer Stateful Memory** (Pinned Entity State + Fast-Model Query Rewriting + Per-Turn Context Pruning + Dual-Write Rolling Summary with Session-End Flush).
* **Trade-Offs & Why It Wins:**
  * **Pinned Entity State** locks `active_master_id` (~50 tokens) across long sessions.
  * **Query Rewriting** uses a fast model (`openai/gpt-oss-20b`) to resolve pronouns (*"that test"*, *"her"*) into standalone search queries before retrieval.
  * **Per-Turn Context Pruning** retrieves only top-pruned chunks on follow-up turns (cutting TPM usage by ~90%), while **Dual-Write Rolling Summary** writes raw turns to SQL audit logs and flushes trailing buffer turns on session close.

---

## Topic 3: Edge Security, Dynamic RBAC & Caching (`llm-guardrail-gateway`)

### Q8. Why did you choose a polyglot Rust (`Axum`) + Python architecture for the gateway?
* **Architecture Choice:** **Rust (`Axum` + `Tokio`)** edge reverse proxy paired with a **Python Policy-as-Code** 6-layer guardrail middleware (`policies/*.json`).
* **Trade-Offs & Why It Wins:**
  * Stateless network perimeter tasks—extracting `x-tenant-id` / `x-user-role` headers, scanning for leaked API secrets (`gsk_...`, `sk-...`) via compiled regex, and serving role-scoped cache hits—are CPU and I/O bound.
  * Rust handles these in **< 1 ms latency and ~20 MB RAM** without GIL contention or GC pauses, while Python manages hot-swappable JSON policy packs (HIPAA vs. PCI/SOX) and LLM orchestration.

### Q9. How do you update user role permissions without re-indexing millions of vector chunks?
* **Architecture Choice:** **Dynamic Role-to-Group Indirection (`role_doc_permissions`)** in Policy-as-Code JSON / Postgres RLS.
* **Trade-Offs & Why It Wins:**
  * Storing mutable `allowed_roles` lists inside millions of vector chunks forces slow, expensive metadata re-indexing every time an admin adds or revokes a role.
  * Instead, vector chunks and graph edges store *only* their immutable `doc_type` (`clinical_note`, `itemized_bill`), and the gateway resolves `user_role -> allowed_doc_types` at query time in `< 0.1 ms`. Permission changes take effect globally on the very next query.

### Q10. How do you prevent cross-role data leaks in your semantic/query cache and defend against indirect prompt injections?
* **Architecture Choice:** Cryptographic **Role-Scoped Cache Keys** + **`<untrusted_document>` XML Sandboxing** + **Two-Tier Guardrails**.
* **Trade-Offs & Why It Wins:**
  * **Role-Scoped Cache:** Keys hash `SHA256(domain | tenant_id | user_role | entity_id | normalized_query)` and invalidate automatically on new document ingestion—preventing a receptionist from ever hitting a cached response generated for a physician.
  * **XML Sandboxing:** Wraps all retrieved PDF text inside `<untrusted_document>` tags with explicit system-prompt isolation so hidden instructions inside external PDFs cannot hijack agent behavior.
  * **Two-Tier Guardrails:** Deterministic regex/RBAC/dollar-grounding checks run synchronously in `< 1 ms` at `$0` cost, reserving LLM judges (`openai/gpt-oss-safeguard-20b`) for optional semantic escalation.

---

## Topic 4: Multi-Agent & MCP Orchestration (`mcp-domain-agents`)

### Q11. Why use JSON-RPC MCP with paginated URIs and progressive Markdown skills instead of loading all tools and rules into one giant prompt?
* **Architecture Choice:** Extensible **JSON-RPC 2.0 MCP Server** (`@register_mcp_tool` plugin discovery + paginated URIs `domain://entities/{id}/docs?offset=0&limit=5`), **Progressive Skill Disclosure** (`skills/*.md`), and **Strict JSON Inter-Agent Handoffs** (`configs/agents.json`).
* **Trade-Offs & Why It Wins:**
