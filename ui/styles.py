from __future__ import annotations

import streamlit as st


def apply_styles() -> None:
    st.markdown(
        """
<style>
:root{--purple:#54206f;--purple2:#7b2fa0;--pink:#c42c6c;--ink:#172033;--muted:#667085;--line:#e5deed;--bg:#fbf9fd;--green:#17875d;--red:#b42318;--amber:#d88915}
html,body,[class*="css"]{font-family:Inter,"Segoe UI",Arial,sans-serif;color:var(--ink)}
.stApp{background:linear-gradient(180deg,#fff 0%,#fbf9fd 42%,#f7f5fb 100%)}
header[data-testid="stHeader"]{background:transparent}
[data-testid="stSidebar"]{background:#fbf8fd;border-right:1px solid var(--line)}
.block-container{max-width:1650px;padding-top:.35rem;padding-bottom:2.2rem}
.brand-title{font-size:2.05rem;font-weight:900;letter-spacing:-.03em;color:var(--purple);text-align:center}.brand-tag{font-size:.92rem;color:#5f6373;text-align:center;margin-top:.1rem}
.role-band{border-radius:12px;padding:.5rem 1rem;text-align:center;font-weight:850;margin:.25rem 0 .45rem;border:1px solid transparent}.role-beneficiary{background:#fdebf3;color:#8e1747;border-color:#f5d4e2}.role-field_worker{background:#edf3fd;color:#244a85;border-color:#d9e5f7}.role-health_official{background:#eaf7ef;color:#17623e;border-color:#d4ebdd}
.app-title{font-size:1.3rem;font-weight:900;color:var(--purple)}.app-sub{color:#6c7280;font-size:.84rem;margin-top:.12rem}.avatar{height:44px;width:44px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#efd9f9,#f9e1ed);color:var(--purple);font-weight:900;border:2px solid #fff;box-shadow:0 3px 14px rgba(70,30,95,.18)}
.nav-radio [data-testid="stRadio"]>div{gap:.6rem}.nav-radio label{border:1px solid #ddd4e7;border-radius:999px;padding:.38rem .8rem;background:#fff}.nav-radio label:has(input:checked){background:#efe4f7;border-color:#8a55a6;color:var(--purple);font-weight:800}
.card,.patient-card,.alert-card,.assistant-card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:1rem;box-shadow:0 8px 24px rgba(57,34,76,.055)}.soft-pink{background:#fff5f8}.soft-blue{background:#f5f8ff}.soft-green{background:#f3fbf7}.soft-amber{background:#fffbf1}.card-title{font-size:.88rem;font-weight:750;color:#3c4050}.big-value{font-size:1.5rem;font-weight:900;color:#1f2738;margin-top:.35rem}.mini-label,.small-note,.patient-meta{font-size:.79rem;color:#757b89}.section-heading{font-size:1.12rem;font-weight:900;color:#3d1d52;margin:1rem 0 .55rem}.vital-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.65rem}.vital-card{background:#fff;border:1px solid var(--line);border-radius:16px;padding:.8rem;min-height:126px}.vital-icon{font-size:1.25rem}.vital-name{font-size:.78rem;color:#5f6676;margin-top:.25rem}.vital-value{font-size:1.32rem;font-weight:900;margin-top:.2rem}.vital-unit{font-size:.72rem;color:#7c8290}.status-chip{display:inline-block;border-radius:999px;padding:.18rem .48rem;background:#f1edf5;color:#57336c;font-size:.68rem;font-weight:800;margin-top:.3rem}
.risk-badge{display:inline-block;padding:.3rem .7rem;border-radius:999px;font-weight:850;font-size:.77rem}.risk-low{background:#e6f7ef;color:#08734a}.risk-moderate{background:#fff3d6;color:#a36200}.risk-high{background:#ffe5e2;color:#bd332c}.risk-critical{background:#b42318;color:#fff}.risk-pending{background:#eef0f4;color:#5f6674}
.patient-head{display:flex;justify-content:space-between;gap:1rem;align-items:center}.patient-name{font-weight:900;font-size:1rem}.patient-card{margin-bottom:.58rem}.alert-card{border-left:5px solid #ef6461;background:#fff8f7;margin-bottom:.45rem}.task-row,.insight-row{display:flex;justify-content:space-between;gap:1rem;border-bottom:1px solid #eee7f2;padding:.62rem 0}.task-row:last-child,.insight-row:last-child{border-bottom:0}.food-chip{display:inline-flex;align-items:center;gap:.3rem;background:#f1f8f2;border:1px solid #d8ebda;border-radius:999px;padding:.45rem .7rem;margin:.2rem;font-weight:750}.empty-state{border:1px dashed #cfc5d7;border-radius:16px;padding:1rem;color:#717887;background:#fff}.emergency-banner{border:2px solid #d94743;border-radius:18px;background:#fff0ef;padding:1rem;margin:.55rem 0;color:#6c1713}.high-banner{border:2px solid #e58b3b;border-radius:18px;background:#fff8ee;padding:1rem;margin:.55rem 0;color:#7b410a}
.assistant-card{background:linear-gradient(145deg,#f8edff,#fff5fa);border-color:#dfcbea}.assistant-title{font-size:1.05rem;font-weight:900;color:#58236e}.assistant-icon{font-size:2.3rem;text-align:center}.map-note{font-size:.78rem;color:#667085}.facility-card{border:1px solid #e2dbe8;border-radius:16px;padding:.85rem;background:#fff;margin:.4rem 0}.facility-title{font-weight:900;color:#2c3343}.warning-friendly{background:#fff3f1;border-left:4px solid #d94743;padding:.65rem .8rem;border-radius:10px}
div[data-testid="stMetric"]{background:#fff;border:1px solid var(--line);padding:.8rem;border-radius:16px;box-shadow:0 5px 18px rgba(70,35,88,.04)}
.stButton>button,.stLinkButton>a{border-radius:11px!important;font-weight:750!important;min-height:2.42rem}.stButton>button[kind="primary"]{background:linear-gradient(135deg,#60217a,#8d3aa9);border:0}.stTabs [data-baseweb="tab-list"]{gap:.35rem;border-bottom:1px solid var(--line)}.stTabs [data-baseweb="tab"]{border-radius:10px 10px 0 0;padding:.55rem .8rem}.stTabs [aria-selected="true"]{background:#f1e7f7;color:var(--purple)}
input,textarea,[data-baseweb="select"]{color:#20283a!important}.stAlert{border-radius:14px}.stDataFrame{border-radius:14px;overflow:hidden}
/* Header logout is visually explicit without changing all primary action buttons. */
button[title="Logout"],button[aria-label="Logout"]{background:#fff1f0!important;color:#b42318!important;border-color:#f5b7b1!important}
@media(max-width:1200px){.vital-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.brand-title{font-size:1.55rem}.app-sub{font-size:.75rem}}
</style>
        """,
        unsafe_allow_html=True,
    )
