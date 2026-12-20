"""Theme toggle and scroll-to-top button."""
import pytest
from streamlit.testing.v1 import AppTest

from frontend import theme

APP = "/home/claude/shipcheck/app.py"


def style_blocks(at):
    return [m.value for m in at.markdown if "color-scheme" in m.value]


def run(monkeypatch, native="light", **state):
    monkeypatch.setattr(theme, "native_theme", lambda: native)
    at = AppTest.from_file(APP, default_timeout=60)
    for k, v in state.items():
        at.session_state[k] = v
    return at.run()


def test_css_for_both_modes():
    d, l = theme.theme_css("dark"), theme.theme_css("light")
    assert "color-scheme:dark" in d and "#0e1117" in d and "#fafafa" in d
    assert "color-scheme:light" in l and "#ffffff" in l and "#31333f" in l
    assert "%(" not in d and "%(" not in l                      # every placeholder was filled
    assert theme.theme_css("anything") == l


def test_no_override_when_choice_matches_native_theme(monkeypatch):
    at = run(monkeypatch, native="light")
    assert not at.exception and style_blocks(at) == []
    at = run(monkeypatch, native="dark", theme_mode="dark", dark_toggle=True)
    assert not at.exception and style_blocks(at) == []


def test_override_injected_when_choice_differs(monkeypatch):
    at = run(monkeypatch, native="light", theme_mode="dark", dark_toggle=True)
    assert not at.exception and len(style_blocks(at)) == 1 and "#0e1117" in style_blocks(at)[0]
    at = run(monkeypatch, native="dark", theme_mode="light", dark_toggle=False)
    assert not at.exception and "color-scheme:light" in style_blocks(at)[0]


def test_toggle_switches_mode_and_remembers_in_url(monkeypatch):
    at = run(monkeypatch, native="light")
    tog = at.sidebar.toggle[0]
    assert tog.label.endswith("Dark mode") and tog.value is False
    tog.set_value(True).run()
    assert not at.exception and at.session_state["theme_mode"] == "dark" and at.query_params["theme"] == ["dark"] or at.query_params.get("theme") == "dark"
    assert len(style_blocks(at)) == 1
    at.sidebar.toggle[0].set_value(False).run()
    assert at.session_state["theme_mode"] == "light" and style_blocks(at) == []


def test_theme_from_url_param(monkeypatch):
    monkeypatch.setattr(theme, "native_theme", lambda: "light")
    at = AppTest.from_file(APP, default_timeout=60)
    at.query_params["theme"] = "dark"
    at.run()
    assert at.session_state["theme_mode"] == "dark" and at.sidebar.toggle[0].value is True and len(style_blocks(at)) == 1


def test_native_theme_is_safe_when_unavailable():
    assert theme.native_theme() in ("light", "dark")


def test_scroll_button_markup_is_bottom_left_link_to_top_anchor(monkeypatch):
    at = run(monkeypatch)
    assert not at.exception
    md = " ".join(m.value for m in at.markdown)
    assert 'id="sc-top"' in md                                            # target at the top of the page
    assert 'href="#sc-top"' in md and 'id="sc-top-btn"' in md             # plain link: works without JavaScript
    assert "left:20px" in md and "bottom:20px" in md and "right:" not in md.split("a#sc-top-btn")[1].split("}")[0]


def test_scroll_script_hides_at_top_but_stays_visible_when_unsure():
    js = theme.SCROLL_JS
    assert "sc-top-btn" in js and "scrollTo({top: 0" in js and "setInterval(tick" in js and "__scTopInstalled" in js
    assert "keep it visible" in js and "> 300" in js and "stMain" in js


def test_page_runs_enhancer_script(monkeypatch):
    at = run(monkeypatch)
    assert any("sc-top-btn" in str(e.value) for e in at.get("html"))


def test_scroll_button_falls_back_to_component_on_old_streamlit(monkeypatch):
    calls = {}
    monkeypatch.setattr(theme.inspect, "signature", lambda f: type("S", (), {"parameters": {"body": 1}})())
    monkeypatch.setattr(theme.components, "html", lambda js, height=0: calls.update(js=js, height=height))
    theme.scroll_to_top_button()
    assert "sc-top-btn" in calls["js"] and calls["height"] == 0
