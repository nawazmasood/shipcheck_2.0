"""Light/dark mode switch and a floating scroll-to-top button.

Streamlit has no documented API to change its theme mid-session, so the toggle works like this:
the app reads the theme the browser is currently showing (st.context.theme) and applies a CSS
override *only* when the user's choice differs from it. When they match, Streamlit's native
rendering is used untouched. The choice is kept in the URL (?theme=dark) so it survives a reload."""
from __future__ import annotations

import inspect

import streamlit as st
import streamlit.components.v1 as components

PALETTES = {
    "dark": {"bg": "#0e1117", "bg2": "#262730", "side": "#161b22", "text": "#fafafa", "muted": "#a3a8b8", "border": "#3d4150",
             "code": "#1a1d27", "alert": "rgba(255,255,255,0.07)", "scheme": "dark"},
    "light": {"bg": "#ffffff", "bg2": "#f0f2f6", "side": "#f0f2f6", "text": "#31333f", "muted": "#6b7280", "border": "#d6d9e0",
              "code": "#f6f8fa", "alert": "rgba(0,0,0,0.04)", "scheme": "light"},
}

CSS_TEMPLATE = """
:root{color-scheme:%(scheme)s}
.stApp,[data-testid="stApp"],[data-testid="stAppViewContainer"],[data-testid="stMain"],[data-testid="stHeader"],[data-testid="stBottom"]>div{background-color:%(bg)s!important}
[data-testid="stSidebar"],[data-testid="stSidebar"]>div,[data-testid="stSidebarContent"]{background-color:%(side)s!important}
.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp h5,.stApp h6,.stApp p,.stApp li,.stApp label,.stApp summary,.stApp strong,
.stApp [data-testid="stMarkdownContainer"],.stApp [data-testid="stMetricValue"],.stApp [data-testid="stMetricLabel"],
.stApp [data-testid="stWidgetLabel"],.stApp [data-baseweb="tab"],.stApp [data-testid="stHeadingWithActionElements"] *{color:%(text)s!important}
.stApp [data-testid="stCaptionContainer"],.stApp [data-testid="stCaptionContainer"] *,.stApp small{color:%(muted)s!important}
.stApp input,.stApp textarea,.stApp [data-baseweb="input"]>div,.stApp [data-baseweb="base-input"],.stApp [data-baseweb="select"]>div{
  background-color:%(bg2)s!important;color:%(text)s!important;border-color:%(border)s!important}
.stApp [data-baseweb="select"] *{color:%(text)s!important}
[data-baseweb="popover"],[data-baseweb="popover"]>div,[data-baseweb="menu"],[data-baseweb="popover"] ul{background-color:%(bg2)s!important;color:%(text)s!important}
[data-baseweb="popover"] li,[data-baseweb="popover"] li *{color:%(text)s!important}
.stApp .stButton button[kind="secondary"],.stApp .stDownloadButton button{background-color:%(bg)s!important;color:%(text)s!important;border-color:%(border)s!important}
.stApp .stButton button[kind="tertiary"]{background-color:transparent!important;color:%(text)s!important}
.stApp .stButton button[kind="tertiary"]:hover,.stApp .stButton button[kind="secondary"]:hover{background-color:%(bg2)s!important}
.stApp .stButton button[kind="primary"] p,.stApp .stButton button[kind="primary"] span{color:#ffffff!important}
.stApp [data-testid="stExpander"] details{background-color:%(bg)s!important;border-color:%(border)s!important}
.stApp [data-testid="stExpander"] summary:hover{background-color:%(bg2)s!important}
.stApp [data-baseweb="tab-list"]{border-color:%(border)s!important}
.stApp [data-testid="stCode"],.stApp [data-testid="stCode"] pre,.stApp [data-testid="stCodeBlock"],.stApp [data-testid="stCodeBlock"] pre{background-color:%(code)s!important}
.stApp [data-testid="stCode"] code,.stApp [data-testid="stCodeBlock"] code,.stApp pre code{color:%(text)s!important}
.stApp [data-testid="stTable"] table,.stApp [data-testid="stTable"] th,.stApp [data-testid="stTable"] td{color:%(text)s!important;border-color:%(border)s!important;background-color:transparent!important}
.stApp [data-testid="stTable"] th{background-color:%(bg2)s!important}
.stApp [data-testid="stAlert"],.stApp [data-testid="stAlertContainer"]{background-color:%(alert)s!important}
.stApp [data-testid="stAlert"] *{color:%(text)s!important}
.stApp hr{border-color:%(border)s!important}
table.sc-table th,table.sc-table td{border-color:%(border)s!important}
.stApp [data-testid="stMetric"]{background-color:transparent!important}
"""

SCROLL_JS = """
<script>
(function () {
  const doc = window.parent.document;                            // top-level page (st.html) or parent of the iframe fallback
  if (doc.getElementById('sc-scroll-top')) return;               // already installed (survives Streamlit reruns)
  const scrollers = () => [doc.querySelector('[data-testid="stMain"]'), doc.querySelector('section.main'),
                           doc.querySelector('[data-testid="stAppViewContainer"]'), doc.scrollingElement].filter(Boolean);
  const btn = doc.createElement('button');
  btn.id = 'sc-scroll-top'; btn.type = 'button'; btn.title = 'Back to top'; btn.setAttribute('aria-label', 'Scroll to top');
  btn.innerHTML = '&#8593;';
  Object.assign(btn.style, {position: 'fixed', right: '24px', bottom: '24px', width: '46px', height: '46px', borderRadius: '50%',
    border: 'none', background: '#2563eb', color: '#ffffff', fontSize: '22px', lineHeight: '46px', textAlign: 'center', padding: '0',
    cursor: 'pointer', boxShadow: '0 4px 14px rgba(0,0,0,0.35)', zIndex: '999999', opacity: '0', pointerEvents: 'none',
    transition: 'opacity .2s ease, transform .2s ease'});
  btn.addEventListener('mouseenter', () => { btn.style.transform = 'scale(1.1)'; });
  btn.addEventListener('mouseleave', () => { btn.style.transform = 'scale(1)'; });
  btn.addEventListener('click', () => scrollers().forEach(el => el.scrollTo({top: 0, behavior: 'smooth'})));
  doc.body.appendChild(btn);
  const update = () => {
    const y = Math.max(0, ...scrollers().map(el => el.scrollTop || 0));
    const show = y > 300;
    btn.style.opacity = show ? '1' : '0';
    btn.style.pointerEvents = show ? 'auto' : 'none';
  };
  doc.addEventListener('scroll', update, true);                  // capture: catches scrolling of any inner container
})();
</script>
"""


def native_theme() -> str:
    """The theme Streamlit is currently rendering in the browser ('light' or 'dark')."""
    try:
        t = st.context.theme.type
        return t if t in ("light", "dark") else "light"
    except Exception:
        return "light"


def init_theme() -> None:
    ss = st.session_state
    if "theme_mode" not in ss:
        q = st.query_params.get("theme")
        ss["theme_mode"] = q if q in ("light", "dark") else native_theme()
    ss.setdefault("dark_toggle", ss["theme_mode"] == "dark")


def _on_toggle() -> None:
    mode = "dark" if st.session_state["dark_toggle"] else "light"
    st.session_state["theme_mode"] = mode
    try:
        st.query_params["theme"] = mode
    except Exception:
        pass


def render_toggle(container=None) -> None:
    (container or st).toggle("🌙 Dark mode", key="dark_toggle", on_change=_on_toggle, help="Switch between light and dark appearance")


def theme_css(mode: str) -> str:
    return CSS_TEMPLATE % PALETTES["dark" if mode == "dark" else "light"]


def apply_theme() -> None:
    """Inject the override only when the chosen mode differs from what Streamlit is already showing."""
    mode = st.session_state.get("theme_mode", native_theme())
    if mode != native_theme():
        st.markdown(f"<style>{theme_css(mode)}</style>", unsafe_allow_html=True)


def scroll_to_top_button() -> None:
    """Newer Streamlit runs the script in the page itself (st.html); older versions fall back to a zero-height iframe component."""
    if "unsafe_allow_javascript" in inspect.signature(st.html).parameters:
        st.html(SCROLL_JS, unsafe_allow_javascript=True)
    else:
        components.html(SCROLL_JS, height=0)
