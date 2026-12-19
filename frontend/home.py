import streamlit as st

import config
from ai import groq_client

PERF = {"Auto (local Lighthouse, else PageSpeed Insights)": "auto", "Local Lighthouse (needs Node)": "lighthouse",
        "PageSpeed Insights (Google, public URLs only)": "pagespeed", "Skip performance": "off"}
CUSTOM = "Custom model id..."


@st.cache_data(ttl=3600, show_spinner=False)
def _groq_models(_key_marker: str):
    return groq_client.list_models()


def _groq_enabled() -> bool:
    return bool(config.GROQ_API_KEY) and (config.LLM_PROVIDER or "auto").lower() in ("auto", "groq")


def render_home(default_url: str = ""):
    st.title("🚢 ShipCheck")
    st.caption("Test. Understand. Fix. Ship.")
    url = st.text_input("Website URL", value=default_url, placeholder="https://your-site.com")
    c1, c2, c3 = st.columns(3)
    language = c1.radio("Explanation language", ["English", "اردو (Urdu)"], horizontal=True)
    perf = c2.selectbox("Performance engine", list(PERF))
    use_ai = c3.checkbox("AI explanations", value=True)

    ai_model = None
    if use_ai and _groq_enabled():
        models = list(_groq_models(config.GROQ_API_KEY[-6:]))
        if config.GROQ_MODEL not in models:
            models.insert(0, config.GROQ_MODEL)
        options = models + [CUSTOM]
        m1, m2 = st.columns(2)
        choice = m1.selectbox("AI model (Groq)", options, index=options.index(config.GROQ_MODEL),
                              help="Any chat model available to your Groq API key. Choose 'Custom' to type a model id.")
        ai_model = choice
        if choice == CUSTOM:
            ai_model = m2.text_input("Custom Groq model id", placeholder="e.g. llama-3.3-70b-versatile").strip() or None
    elif use_ai:
        st.caption("AI model selection appears when a GROQ_API_KEY is configured; otherwise Ollama or built-in explanations are used.")

    auth = st.checkbox("I own this website or have permission to test it.")
    go = st.button("Start scan", type="primary", disabled=not (url and auth))
    return {"go": go, "url": url, "language": "ur" if language.startswith("ا") else "en",
            "performance": PERF[perf], "use_ai": use_ai, "ai_model": ai_model, "auth": auth}
