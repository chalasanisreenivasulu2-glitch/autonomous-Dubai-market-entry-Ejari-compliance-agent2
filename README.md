SettleDXB — Autonomous Dubai Market-Entry & Ejari Compliance AgentDubai Chamber Create AI Agents Championship — Best Business AI Agent TrackAn autonomous, stateful B2B agent that compresses Dubai market entry from weeks to ~42 seconds: jurisdiction selection, RERA-compliant bilingual lease redlining, and Ejari pre-submission reconciliation — with mandatory human-in-the-loop governance.The ProblemInternational SMEs expanding into Dubai routinely hit a regulatory trap that no single vendor solves end-to-end:Chicken-and-egg licensing. A Dubai Mainland (DET) license requires an Ejari-registered commercial office. Ejari registration fails if the DET trade name, Title Deed, and lease tenant name don't match — even by a single character.Arabic-over-English legal asymmetry. Under UAE law, the Arabic lease text prevails in Dubai Rental Disputes Center proceedings. Founders sign bilingual contracts where hidden maintenance liabilities or unilateral eviction terms appear only in Arabic.Unlawful renewal escalations. Landlords propose rent hikes that breach Dubai Decree No. 43 of 2013 (RERA rent slabs) or Law No. 33 of 2008 (mandatory 90-day notice), and tenants don't have the legal vocabulary to push back.Existing tools address one slice: lease-reader tools don't touch licensing; company formation agents don't analyze lease clauses; legal counsel is expensive and slow. No tool unifies all three.The SolutionSettleDXB is a stateful LangGraph agent with a deterministic regulatory engine and a human-in-the-loop gate. It:Ingests the SME's company profile and draft bilingual commercial lease (plus optional DET Trade Name Certificate PDF).Selects the optimal Dubai jurisdiction (DET Mainland, IFZA, DMCC, DIFC) based on activity, visa quota, and physical-office requirements.Runs deterministic RERA math — Decree 43 slab caps and 90-day notice checks — in pure Python (zero hallucination risk).Diffs the Arabic and English lease clauses with Gemini, surfacing Arabic-over-English legal discrepancies as CRITICAL findings.Reconciles Ejari cross-document consistency (tenant name, Title Deed owner, 10-digit Makani geocode, metric m² area).Pauses at a Human-in-the-Loop gate (interrupt()) so a compliance officer reviews every finding before any external counter-offer email or license filing is dispatched.Generates a downloadable bilingual compliance packet PDF with the redline schedule, counter-offer notice, and audit trail.Every thread's state is checkpointed to SQLite, so the audit trail survives server restarts.Architecture[ User Upload: DET Certificate PDF + Draft Bilingual Lease PDF ]
                              │
                              ▼
             ┌────────────────────────────────┐
             │   PyMuPDF (fitz) UTF-8 Ingest  │
             │  ≥25% Arabic Unicode Splitter  │
             └────────────────┬───────────────┘
                              │
                              ▼
      ┌───────────────────────────────────────────────┐
      │         LangGraph Stateful Orchestrator       │
      │          (SQLiteSaver Checkpointing)          │
      └───────────────────────┬───────────────────────┘
                              │
        ┌─────────────────────┼─────────────────────┐
        ▼                     ▼                     ▼
┌───────────────┐   ┌───────────────────┐   ┌───────────────┐
│  Jurisdiction │   │   RERA & EN/AR    │   │     Ejari     │
│   Strategist  │   │   Legal Auditor   │   │  Reconciler   │
│               │   │                   │   │               │
│ jurisdictions │   │  rera_index.json  │   │ Title Deed /  │
│     .json     │   │  Decree 43 Python │   │ Makani / m² / │
│               │   │  Gemini 2.5 Pro   │   │  DET Name     │
└───────┬───────┘   └─────────┬─────────┘   └───────┬───────┘
        └─────────────────────┼─────────────────────┘
                              │
                              ▼
             ┌────────────────────────────────┐
             │ Mandatory HITL interrupt() Gate│
             │  (Pauses if <92% confidence or │
             │   before finalizing packet)    │
             └────────────────┬───────────────┘
                              │  Human Approve / Edit
                              ▼
             ┌────────────────────────────────┐
             │  2-Page Bilingual PDF Packet   │
             │ Redline Schedule + Counter-Offer│
             └────────────────────────────────┘
Core Technical PrinciplesZero-Hallucination Statutory Math: All DET fee schedules and RERA Decree No. 43 rent-cap slabs live in externalized JSON rule tables (jurisdictions.json, rera_index.json) executed strictly in Python.Unicode Arabic Table-Splitting Fix: Mixed EN/AR lease tables are separated using a ≥25% Arabic Unicode character-density threshold (\u0600–\u06FF) and structured insert_htmlbox blocks.Durable Audit Trail: Every workflow run is isolated by an ephemeral thread_id and persisted via SQLite checkpointing.Tech StackLayerTechnologyAgent OrchestrationLangGraph (StateGraph, interrupt(), SqliteSaver)LLM (Structured Output)Google Gemini 2.5 ProPDF Ingestion & ExportPyMuPDF (fitz) with RTL Arabic supportBackend APIFastAPI + PydanticFrontend UIStreamlit (settledxb-demo.streamlit.app)Rule TablesExternalized JSON (jurisdictions.json, rera_index.json)Testingpytest (15 synthetic Dubai SME benchmark scenarios)Project Structuredubai-marketentry-agent/
├── app/                     # FastAPI backend, LangGraph workflow & Streamlit UI
├── data/
│   ├── jurisdictions.json   # DET Mainland, IFZA, DMCC, DIFC rules
│   ├── rera_index.json      # RERA Decree No. 43 rent-cap slabs
│   └── synthetic_cases/     # Synthetic DET & bilingual commercial lease PDFs
├── tests/                   # pytest suite & benchmark cases
├── video_build/             # Automated Playwright recording & video assembly scripts
├── requirements.txt
└── README.md
Quick Start (Local Development)1. Clone the repositorygit clone https://github.com/<your-username>/dubai-marketentry-agent.git
cd dubai-marketentry-agent
2. Create a virtual environment & install dependenciespython -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate

pip install -r requirements.txt
3. Configure environment variablesCreate a .env file in the project root:GOOGLE_API_KEY=your_gemini_api_key_here
4. Run the Streamlit demostreamlit run streamlit_app.py
5. Run the FastAPI server (optional)uvicorn main:app --reload --port 8000
Interactive Swagger API docs will be available at http://localhost:8000/docs.6. Run the benchmark & unit testspytest
Prototype Performance & BenchmarksMetricResultNotesEnd-to-End Runtime~42 secondsPrototype target vs. ~6-hour manual review baselineEstimated Cost / Audit~AED 0.15 ($0.04 USD)Prototype estimate including inference & computeRERA Math Accuracy100%Deterministic Python rule engine ($n = 15$ synthetic cases)Clause Detection Recall96%EN/AR legal parity audit ($n = 15$ synthetic cases)Zero-Edit Approval Rate88%Approved at HITL gate without manual text changesData Privacy, Security & LimitationsPrivacy: Isolated, TLS-encrypted ephemeral session memory (thread_id) with SQLite checkpointing for audit-trail persistence. Zero customer documents are used for foundation model training.Current Limitations:Covers Dubai commercial leases and select jurisdictions (DET Mainland, IFZA, DMCC, DIFC) only. Non-Dubai emirates and residential leases escalate to human counsel.Optimized for digital bilingual PDFs; handwritten or degraded scans require OCR/human review.Provides automated compliance checks and draft clauses — not formal legal representation before the Dubai Rental Disputes Center (RDC).Uses synthetic demo PDFs and encoded public JSON rule tables; live Dubai REST / DLD Smart Rental Index API integration is planned post-prototype.RoadmapQ1 2027 (Semi-Finals): Live SME & Operations/PRO pilots, multi-tenant authentication, and Arabic OCR for scanned legacy leases.Q2 2027 (Grand Finale — 6 May 2027): Dubai incorporation and Dubai REST / DLD Smart Rental Index API integration.H2 2027 – 2028: Modular rule-pack expansion to Abu Dhabi (ADDED/ADGM) and Riyadh (MISA/Ejar).Links & ContactLive Interactive Prototype: https://autonomous-dubai-market-entry-ejari-compliance-agent2-of3ackzo.streamlit.app Author: Chalasani Sreenivasulu Contact: chalasanisreenivasulu2@gmail.com