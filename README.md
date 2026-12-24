# Enterprise Agentic Document Intelligence & RAG Lab (`Learn-RAG`)

Welcome to the central R&D hub and **Reference Architecture Portfolio** for building production-grade, multi-tenant **Multimodal Document Intelligence, Hybrid Retrieval, AI Security Guardrails, and Multi-Agent Orchestration** systems.

This repository houses the progressive engineering benchmarks (`01` through `09`) used to stress-test chunking, retrieval, memory, and security strategies—which were then extracted into **4 modular, plug-and-play production repositories**.

---

## 1. End-to-End 4-Repository Production Architecture

```text
[Raw Enterprise PDFs, Borderless Tables, Embedded Charts, Fax Scans, X-Rays]
       │
       ▼
[Repo 1: multimodal-doc-ingest]
   ├── Adaptive Page Triage: Digital layout extraction vs. 300-DPI BYOM Vision OCR
   ├── Y-Axis Inline Chart Splicing & Cross-Page Table Stitcher (removes duplicate headers)
   ├── Ingestion Guardrails: SHA-256 deduplication, PII masking & prompt-injection quarantine
   └── 3-Zone Master Entity Resolution (MPI/MDM) + SQLite WAL concurrent batch runner
       │
       ▼
[Repo 2: adaptive-hybrid-rag]
   ├── Multi-Tenant Catalog: Composite (tenant_id, domain_id, master_id) + doc_type manifests
   ├── 20,000-Token Router: Direct Context Injection (<20k) vs. Hybrid RRF Search (>=20k)
   ├── Row-Atomic Header-Repeating Table Chunker + Contextual Prefixing + Neighbor Expansion
   ├── Two-Stage Hybrid Search (Dense + BM25 + Code Boost RRF -> Reranker) + GraphRAG triples
   └── 4-Layer Stateful Memory: Pinned Entity, Query Rewriting, Rolling Summary & Session Flush
       │
       ▼
[Repo 3: llm-guardrail-gateway]
   ├── Polyglot Rust (Axum) Edge Proxy (<1 ms, ~20 MB RAM) + Python Policy-as-Code Engine
   ├── 6-Layer Security: Secret scanning, Jailbreak filter, XML sandboxing & Dollar Grounding
   ├── Dynamic Role-to-Group ABAC/RBAC: Admins update permissions without re-indexing chunks
   └── Role-Scoped SHA-256 Query Cache: Prevents cross-role data leaks at \$0 repeat cost
       │
       ▼
[Repo 4: mcp-domain-agents]
   ├── Extensible JSON-RPC 2.0 MCP Server with @register_mcp_tool plugin auto-discovery
   ├── Progressive Skill Disclosure: Hot-swappable Domain Packs (Healthcare HIPAA & Finance AP)
   └── Declarative Multi-Agent Supervisor (configs/agents.json) with strict JSON handoffs
```

---

## 2. Modular Production Repositories

| Repository | Focus Area | Key Engineering Highlights |
| :--- | :--- | :--- |
| **[`multimodal-doc-ingest`](https://github.com/irenukadyan/multimodal-doc-ingest)** | **Multimodal Ingestion & MDM** | Adaptive PDF/VLM triage, 300-DPI inline chart crops, cross-page table stitching, SHA-256 deduplication, indirect injection quarantine & 3-zone Master Entity Index (`ME-001`). |
| **[`adaptive-hybrid-rag`](https://github.com/irenukadyan/adaptive-hybrid-rag)** | **Retrieval, GraphRAG & Memory** | 20k-token Direct-vs-RAG router, row-atomic header-repeating table chunking, Reciprocal Rank Fusion (`k=60`), GraphRAG triples, unified `pgvector` + ParadeDB BM25 schema & 4-layer memory. |
| **[`llm-guardrail-gateway`](https://github.com/irenukadyan/llm-guardrail-gateway)** | **Edge Security & Role Cache** | Polyglot **Rust (`Axum`)** + **Python** 6-layer guardrail proxy, hot-swappable HIPAA/PCI policy packs, `<untrusted_document>` XML sandboxing, dynamic RBAC/ABAC & role-scoped caching. |
| **[`mcp-domain-agents`](https://github.com/irenukadyan/mcp-domain-agents)** | **Agentic & MCP Orchestration** | JSON-RPC 2.0 MCP server with `@register_mcp_tool` plugin registry, paginated resource URIs, on-demand Markdown skill playbooks & Supervisor JSON inter-agent handoffs. |

---

## 3. Architectural Decision Records (ADRs) — What We Chose, Alternatives Rejected, and Why It Wins

Every engineering choice across the 4 repositories was validated empirically in this lab against real enterprise failure modes:

| ADR # & Step | What We Chose | Alternatives Rejected | Why Our Choice Wins |
| :--- | :--- | :--- | :--- |
| **ADR-01: PDF & Visual Extraction** | **Adaptive Page Triage** (`layout=True` native text + **300-DPI Y-axis inline chart crops** + **Cross-Page Table Stitching**) | Full-page VLM OCR on every PDF; 72-DPI full-page screenshots; appending chart text at page bottoms | Full-page VLM OCR on digital PDFs is **10x–50x slower/costlier** and introduces OCR typos into clean digits; 72-DPI blurs small chart values (`8.3` vs `9.3`); Y-axis splicing + cross-page stitching preserves exact reading order and table headers. |
| **ADR-02: Identity & Deduplication** | **SHA-256 Content Hashing** + **3-Zone Master Entity Resolution (MPI/MDM)** (`>=85%` auto-link, `50–85%` HITL gray zone) | Exact-ID joins only (`MRN` / `SSN`); blind fuzzy auto-merging (`>50%`) | Exact-ID joins fail across departments with missing DOBs or reordered names (`MIRANDA, MADELINE` vs `Madeline J. Miranda`); blind fuzzy matching risks merging two different people's records. |
| **ADR-03: Document Chunking** | **Row-Atomic Table Splitting** (repeating column headers) + **Contextual Prefixing** (`[Entity \| File \| DocType]`) + **`+/-1` Neighbor Expansion** | Naive fixed-size character/token chunking (`500 chars`) | Fixed-size slicing cuts CPT/product codes away from dollar amounts (`NOT FOUND` failures) and strips entity ownership, causing cross-patient/vendor bleed. |
| **ADR-04: Retrieval Routing** | **20,000-Token Adaptive Router** (Direct Context `<20k tokens` vs. Hybrid RAG `>=20k tokens` / follow-ups) | Indexing 100% of files into Vector RAG; dumping entire 50-page histories into every prompt | Histories under 20k tokens fit cleanly inside modern LLM windows with zero chunking loss; histories `>=20k` tokens switch to Hybrid RAG to prevent latency spikes and HTTP 429 TPM rate limits. |
| **ADR-05: Search & Ranking** | **Two-Stage Hybrid Retrieval** (Dense Semantic + Sparse BM25 + Exact Code Boost fused via **Reciprocal Rank Fusion `k=60`** -> Stage-2 Reranker) | Pure Dense Vector Search; pure BM25 keyword search | Pure vector search misses exact alphanumeric codes (`CPT 83036`, `PO-9001`, `ICD-10`); pure keyword search misses semantic synonyms. RRF (`k=60`) normalizes both rank distributions without fragile score tuning. |
| **ADR-06: Conversational Memory** | **4-Layer Stateful Memory** (Pinned Entity State + Fast-Model Query Rewriting + Per-Turn Context Pruning + Dual-Write Rolling Summary with Session-End Flush) | Passing raw chat history + full documents on every turn | Raw chat history fails pronoun resolution (*"that test"*, *"her"*) on follow-up turns and burns 10x more tokens per turn, triggering HTTP 429 rate limits. |
| **ADR-07: Access Control (RBAC)** | **Dynamic Role-to-Group Indirection (`role_doc_permissions`)** in Policy-as-Code JSON | Stamping mutable `allowed_roles` lists directly onto millions of vector chunks | Storing user roles on chunks forces slow, expensive re-indexing every time an admin adds or revokes a role; resolving `user_role -> allowed_doc_types` at runtime takes `<0.1 ms` with zero re-indexing. |
| **ADR-08: Edge Security & Cache** | **Polyglot Rust (`Axum`) + Python 6-Layer Gateway** + **Two-Tier Guardrails** (Code `<1 ms` first, LLM Judge second) + **Role-Scoped SHA-256 Cache** | Running an LLM safety classifier on every request; global un-scoped semantic cache | Running an LLM judge synchronously on every call adds 300+ ms latency; global caches leak restricted physician/controller answers to junior roles. |
| **ADR-09: Multi-Agent Orchestration** | **JSON-RPC 2.0 MCP Server** + **Progressive Markdown Skills (`skills/*.md`)** + **Strict JSON Inter-Agent Handoffs** | Hardcoded monolithic agent prompts; free-text prose handoffs between agents | Loading all rules upfront bloats system prompts, and prose handoffs truncate numbers during multi-step audits. |

---

## 4. Progressive R&D Benchmarks Inside This Lab (`Learn-RAG`)

* `01_chunking_strategies.py` — Fixed-size vs. Table-Intact vs. Header-Aware chunking benchmark.
* `02_hybrid_rrf_rerank.py` — Dense Vector vs. Sparse BM25 vs. Reciprocal Rank Fusion (`k=60`).
* `03_adaptive_token_router.py` — Direct Context Injection vs. Hybrid RAG threshold routing (`20k tokens`).
* `04_multimodal_vlm_triage.py` — Page-level digital vs. 300-DPI Vision OCR routing & chart extraction.
* `05_master_entity_resolution.py` — Fuzzy + exact key entity linking with HITL gray-zone protection.
* `06_conversational_memory.py` — 4-layer stateful memory with query rewriting & rolling summaries.
* `07_guardrails_rbac_cache.py` — 6-layer security pipeline, XML sandboxing & role-scoped caching.
* `08_mcp_supervisor_agents.py` — JSON-RPC MCP tools, progressive skills & JSON inter-agent handoffs.
* `09_graphrag_knowledge_graph.py` — Entity-relationship triple extraction & multi-hop traversal.

---

## 5. Quickstart (Running the Lab Benchmarks)

```bash
# 1. Activate virtual environment & configure API key
cp .env.example .env

# 2. Run any progressive benchmark script
python 01_chunking_strategies.py
python 07_guardrails_rbac_cache.py
```
---

## 6. Enterprise Production Hardening Roadmap (Local MVP vs. Multi-Tenant SaaS)

All 5 modular repositories ship with zero-dependency local defaults (SQLite WAL, JSON indexes, header-based RBAC) so any team can clone, test, and benchmark the architecture in minutes. Before deploying to a multi-user enterprise cloud or commercial SaaS environment, apply these four targeted upgrades:

| Pillar | Current Local / Single-Node Mode | Enterprise Cloud Production Upgrade |
| :--- | :--- | :--- |
| **1. Cryptographic Auth** | Reads `x-tenant-id` and `x-user-role` headers directly for rapid testing. | Verify signed **JWT / OAuth2 tokens** (Okta, Auth0, Azure AD) inside the Rust `Axum` / FastAPI middleware so callers cannot spoof roles. |
| **2. Distributed Data & Embeddings** | SQLite (WAL mode) + JSON indexes + zero-DLL TF-cosine similarity. | Point storage adapters to **PostgreSQL 17 + `pgvector` (HNSW) + ParadeDB Rust BM25 + Redis** (`infra/schema.sql`) with dense neural embeddings (`bge-large` / `text-embedding-3-small`). |
| **3. Interactive HITL & Alerting** | Flags ambiguous MPI matches (`50–85%`), ungrounded outputs, and `dlq_errors.jsonl` in SQLite. | Wire an **HITL Approval Queue UI** in `ai-platform-studio` (`Approve / Merge / Reject` with audit trails) plus Slack/PagerDuty webhooks for DLQ alerts. |
| **4. Deep Guardrails & Telemetry** | Regex + optional LLM judge (`openai/gpt-oss-safeguard-20b`) + stdout logs. | Add **Base64/Unicode homoglyph normalization** before regex filters, **Microsoft Presidio NER** for unstructured PII (names/addresses), and **OpenTelemetry / Langfuse** tracing. |
