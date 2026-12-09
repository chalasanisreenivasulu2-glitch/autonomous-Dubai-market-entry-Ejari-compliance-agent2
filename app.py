import os
import uuid
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Streamlit Cloud secrets bridge — safe even when no secrets.toml exists
# ---------------------------------------------------------------------------
def _bridge_streamlit_secrets():
    for key in ("GOOGLE_API_KEY", "GEMINI_API_KEY", "STREAMLIT_CLOUD"):
        if os.getenv(key):
            continue
        try:
            value = st.secrets.get(key)
        except Exception:
            value = None
        if value:
            os.environ[key] = str(value)

_bridge_streamlit_secrets()

# ---------------------------------------------------------------------------
# Imports after secrets bridge so _get_llm() can read the API key
# ---------------------------------------------------------------------------
from src.state import CompanyProfile
from src.graph import build_dubai_launch_graph
from src.report_generator import generate_compliance_packet_pdf
from langgraph.types import Command


st.set_page_config(
    page_title="SettleDXB | Autonomous Dubai Market-Entry & Ejari Agent",
    page_icon="🇦🇪",
    layout="wide",
)

if "agent_response" not in st.session_state:
    st.session_state.agent_response = None
if "launch_graph" not in st.session_state:
    st.session_state.launch_graph = build_dubai_launch_graph(
        db_path="streamlit_checkpoints.sqlite"
    )
if "thread_config" not in st.session_state:
    st.session_state.thread_config = None


# ---------------------------------------------------------------------------
# Serializer — LangGraph state dict → JSON-safe dict for the UI
# ---------------------------------------------------------------------------
def _serialize(thread_id: str, state_dict: dict) -> dict:
    is_paused = "__interrupt__" in state_dict
    interrupt_payload = state_dict["__interrupt__"][0].value if is_paused else None
    selected_jur = state_dict.get("selected_jurisdiction")
    audit_res = state_dict.get("audit_result")

    return {
        "thread_id": thread_id,
        "status": "AWAITING_HUMAN_APPROVAL" if is_paused else "COMPLETED",
        "current_stage": state_dict.get("current_stage"),
        "human_approved": state_dict.get("human_approved", False),
        "selected_jurisdiction": selected_jur.model_dump() if selected_jur else None,
        "recommended_jurisdictions": [
            j.model_dump() for j in state_dict.get("recommended_jurisdictions", [])
        ],
        "lease_findings": [f.model_dump() for f in state_dict.get("lease_findings", [])],
        "ejari_audit": audit_res.model_dump() if audit_res else None,
        "draft_counter_offer_email": state_dict.get("draft_counter_offer_email"),
        "interrupt_payload": interrupt_payload,
        "execution_trace": state_dict.get("messages", []),
    }


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("🇦🇪 SettleDXB: Autonomous Dubai Market-Entry & Ejari Compliance Agent")
st.caption(
    "Dubai Chamber Create AI Agents Championship · LangGraph · RERA Decree 43 · "
    "Bilingual Arabic–English · Human-in-the-Loop Governance"
)


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("1. SME Expansion Scenario")
    preset = st.selectbox(
        "Load Demo Preset",
        [
            "Case 1: Mainland DET + Flawed Business Bay Lease (Traps Included)",
            "Case 2: Remote AI SaaS Startup (IFZA Free Zone - No Ejari Needed)",
        ],
    )
    is_case_1 = preset.startswith("Case 1")

    company_en = st.text_input("Company Name (English)",
        value="Veloce Cognitive Systems LLC" if is_case_1 else "CloudPulse AI FZCO")
    company_ar = st.text_input("Company Name (Arabic)",
        value="فيلوس للأنظمة المعرفية ذ.م.م" if is_case_1 else "كلاود بالس للذكاء الاصطناعي")
    origin_country = st.text_input("Parent Country",
        value="India" if is_case_1 else "United Kingdom")
    activity = st.text_input("Business Activity",
        value="Artificial Intelligence & Enterprise Software Development")
    visa_count = st.number_input("Year-1 Visa Quota", min_value=0, max_value=50,
        value=12 if is_case_1 else 2)
    needs_office = st.checkbox("Requires Dedicated Physical Office", value=is_case_1)
    district = st.selectbox("Target District",
        ["Business Bay", "DIFC", "Dubai Internet City", "JLT"], index=0)

    st.divider()
    st.header("2. Lease & Ejari Packet Inputs")
    current_rent = st.number_input("Current Annual Rent (AED)", value=200000.0, step=5000.0)
    proposed_rent = st.number_input("Proposed Renewal Rent (AED)",
        value=240000.0 if is_case_1 else 200000.0, step=5000.0)
    rera_benchmark = st.number_input("RERA Smart Index Average (AED)", value=230000.0, step=5000.0)
    notice_days = st.number_input("Landlord Written Notice (Days)",
        value=60 if is_case_1 else 95, step=5)

    trade_cert_name = st.text_input("DET Trade Name Certificate", value=company_en)
    lease_tenant_name = st.text_input("Tenant Name on Draft Lease",
        value="Veloce Tech Systems Co." if is_case_1 else company_en)
    title_deed_owner = st.text_input("Title Deed Owner", value="Al Fajer Commercial Properties LLC")
    lease_landlord = st.text_input("Landlord Name on Lease", value="Al Fajer Commercial Properties LLC")
    makani = st.text_input("10-Digit Makani Geocode", value="2849104721")


# ---------------------------------------------------------------------------
# Main workspace
# ---------------------------------------------------------------------------
with st.expander("📄 Inspect / Edit Draft Bilingual Commercial Lease Clauses", expanded=True):
    col_en, col_ar = st.columns(2)
    default_en = (
        "CLAUSE 4 (RENT): Annual renewal rent shall be AED 240,000 (up from AED 200,000), notified 60 days prior.\n"
        "CLAUSE 9 (MAINTENANCE): Landlord shall be responsible for all major structural and MEP/HVAC maintenance exceeding AED 2,500.\n"
        "CLAUSE 14 (TERMINATION): Either party may terminate at renewal subject to 90 days written notice."
    )
    default_ar = (
        "البند 4 (الإيجار): يكون بدل الإيجار السنوي عند التجديد 240,000 درهم إماراتي بموجب إشعار قبل 60 يوماً.\n"
        "البند 9 (الصيانة): يتحمل المستأجر وحده كافة تكاليف الصيانة الهيكلية وأنظمة التكييف المركزية مهما بلغت قيمتها.\n"
        "البند 14 (الإنهاء): يحق للمؤجر إخلاء المستأجر فوراً عند انتهاء العقد دون الحاجة إلى إخطار عدلي."
    )
    with col_en:
        raw_lease_en = st.text_area("English Lease Text", value=default_en, height=150)
    with col_ar:
        raw_lease_ar = st.text_area("Arabic Lease Text (Prevails in UAE Courts)", value=default_ar, height=150)


if st.button("🚀 Run Autonomous Expansion & Ejari Audit Agent", type="primary", use_container_width=True):
    with st.spinner("Agent orchestrating jurisdiction rules, RERA math, bilingual NLP diffing, and Ejari checks..."):
        try:
            thread_id = f"streamlit-{uuid.uuid4().hex[:8]}"
            config = {"configurable": {"thread_id": thread_id}}

            profile = CompanyProfile(
                proposed_name_en=company_en,
                proposed_name_ar=company_ar,
                business_activity=activity,
                origin_country=origin_country,
                visa_count=int(visa_count),
                needs_physical_office=needs_office,
                preferred_district=district,
            )

            initial_state = {
                "messages": [],
                "current_stage": "INTAKE",
                "company_profile": profile,
                "recommended_jurisdictions": [],
                "selected_jurisdiction": None,
                "raw_lease_en": raw_lease_en,
                "raw_lease_ar": raw_lease_ar,
                "current_rent_aed": float(current_rent),
                "proposed_rent_aed": float(proposed_rent),
                "rera_benchmark_aed": float(rera_benchmark),
                "notice_days_given": int(notice_days),
                "is_renewal": True,
                "trade_name_certificate": trade_cert_name,
                "lease_tenant_name": lease_tenant_name,
                "title_deed_owner": title_deed_owner,
                "lease_landlord_name": lease_landlord,
                "makani_number": makani,
                "lease_findings": [],
                "audit_result": None,
                "draft_counter_offer_email": None,
                "human_approved": False,
            }

            paused = st.session_state.launch_graph.invoke(initial_state, config=config)
            st.session_state.agent_response = _serialize(thread_id, paused)
            st.session_state.thread_config = config
        except Exception as exc:
            st.error(f"Agent error: {exc}")
            st.exception(exc)


# ---------------------------------------------------------------------------
# Render results
# ---------------------------------------------------------------------------
res = st.session_state.agent_response

if res:
    st.divider()
    jur = res.get("selected_jurisdiction") or {}
    ejari = res.get("ejari_audit")
    findings = res.get("lease_findings", [])

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Recommended License", jur.get("jurisdiction_code", "N/A"))
    k2.metric("Est. Year-1 Setup Cost", f"AED {jur.get('estimated_year1_aed', 0):,.0f}")
    k3.metric("Lease / RERA Traps Flagged", len(findings))
    if ejari is not None:
        k4.metric("Ejari Registration Status",
                  "READY ✅" if ejari["is_ejari_ready"] else "BLOCKED ⛔")
    else:
        k4.metric("Ejari Registration Status", "NOT REQUIRED (Free Zone)")

    left_col, right_col = st.columns([1, 1.3])
    with left_col:
        st.subheader("🏛️ Jurisdiction & Licensing Fit")
        st.info(f"**{jur.get('jurisdiction_code')}** | `{jur.get('activity_code')}`\n\n{jur.get('rationale')}")
        st.subheader("📑 Ejari Pre-Submission Gatekeeper")
        if ejari is None:
            st.success("Free Zone package selected — DLD Ejari registration is not required.")
        elif ejari["is_ejari_ready"]:
            st.success(f"Verified (Match Score: {ejari['entity_name_match_score']:.0%}).")
        else:
            st.error(f"Ejari Blocked (Match Score: {ejari['entity_name_match_score']:.0%})")
            for blocker in ejari.get("blocking_issues", []):
                st.warning(f"**Blocker:** {blocker}")

    with right_col:
        st.subheader("⚖️ Bilingual Lease & RERA Findings")
        if not findings:
            st.success("No findings detected.")
        for item in findings:
            badge = "🔴" if item["severity"] == "CRITICAL" else "🟠"
            with st.container(border=True):
                st.markdown(f"**{badge} {item['clause_id']} — {item['issue_type']}**")
                st.write(item["explanation"])
                c_en, c_ar = st.columns(2)
                c_en.caption("Suggested Counter-Clause (EN)")
                c_en.code(item["suggested_counter_clause_en"], language="text")
                c_ar.caption("Suggested Counter-Clause (AR)")
                c_ar.code(item["suggested_counter_clause_ar"], language="text")

    st.divider()
    if res["status"] == "AWAITING_HUMAN_APPROVAL":
        st.warning(f"⏸️ **HUMAN-IN-THE-LOOP GATE (Thread `{res['thread_id']}`)**")
        edited_email = st.text_area(
            "Review / Edit Counter-Offer Email",
            value=res.get("draft_counter_offer_email") or "No email drafted.",
            height=180,
        )
        btn_approve, btn_reject = st.columns(2)
        with btn_approve:
            if st.button("✅ Approve & Dispatch Compliance Packet", type="primary", use_container_width=True):
                with st.spinner("Resuming graph and generating packet..."):
                    try:
                        final = st.session_state.launch_graph.invoke(
                            Command(resume={"approved": True, "reviewer_notes": edited_email}),
                            config=st.session_state.thread_config,
                        )
                        st.session_state.agent_response = _serialize(res["thread_id"], final)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Resume failed: {exc}")
                        st.exception(exc)
        with btn_reject:
            if st.button("🛑 Reject & Escalate to Legal Counsel", use_container_width=True):
                with st.spinner("Routing to human counsel..."):
                    try:
                        final = st.session_state.launch_graph.invoke(
                            Command(resume={"approved": False}),
                            config=st.session_state.thread_config,
                        )
                        st.session_state.agent_response = _serialize(res["thread_id"], final)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Reject failed: {exc}")

    elif res["status"] == "COMPLETED":
        if res.get("human_approved"):
            st.success(f"✅ **APPROVED & COMPLETED** (Thread `{res['thread_id']}`)")
            try:
                final_state = st.session_state.launch_graph.get_state(
                    st.session_state.thread_config
                ).values
                pdf_bytes = generate_compliance_packet_pdf(res["thread_id"], final_state)
                st.download_button(
                    label="📥 Download Redlined Bilingual Lease & Ejari Certificate (PDF)",
                    data=pdf_bytes,
                    file_name=f"SettleDXB_Compliance_{res['thread_id']}.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                )
            except Exception as exc:
                st.warning(f"PDF generation failed: {exc}")
        else:
            st.error(f"🛑 **HALTED BY REVIEWER** (Thread `{res['thread_id']}`)")