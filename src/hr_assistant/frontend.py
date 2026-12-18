"""Streamlit UI for the Deccan HR Assistant; all business data stays behind FastAPI."""

from __future__ import annotations

import html
import os
from typing import Any
from urllib.parse import quote_plus

import requests
import streamlit as st


API = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
REQUEST_TIMEOUT = (5, 120)

st.set_page_config(
    page_title="Deccan Enterprise HR",
    page_icon="🏢",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root {
      --deccan-navy: #101b33;
      --deccan-navy-soft: #1b2a49;
      --deccan-blue: #3268e8;
      --deccan-blue-dark: #2456cb;
      --deccan-blue-soft: #edf3ff;
      --deccan-teal: #148a84;
      --deccan-teal-soft: #e7f6f2;
      --deccan-ink: #16243a;
      --deccan-muted: #66758b;
      --deccan-line: #e4eaf2;
      --deccan-canvas: #f5f7fb;
      --deccan-white: #ffffff;
    }
    html, body, [class*="css"], [data-testid="stAppViewContainer"] {
      font-family: Inter, "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
      color: var(--deccan-ink);
    }
    .stApp { background: var(--deccan-canvas); }
    [data-testid="stHeader"] { background: rgba(245,247,251,.88); }
    [data-testid="stMainBlockContainer"] {
      max-width: 1460px;
      padding-top: 2.1rem;
      padding-bottom: 3rem;
    }
    [data-testid="stSidebar"] {
      background: linear-gradient(180deg, #101b33 0%, #14213d 100%);
      border-right: 1px solid #263552;
    }
    [data-testid="stSidebar"] > div:first-child { padding: 1.25rem .85rem 1rem; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
      color: #c4cee0;
    }
    [data-testid="stSidebar"] [data-testid="stRadio"] > label { color: #91a0ba; }
    [data-testid="stSidebar"] [role="radio"] {
      border-radius: .72rem;
      padding: .38rem .5rem;
      transition: background .15s ease, color .15s ease;
    }
    [data-testid="stSidebar"] [role="radio"]:hover { background: rgba(255,255,255,.08); }
    [data-testid="stSidebar"] [role="radio"][aria-checked="true"] {
      background: #243657;
      box-shadow: inset 3px 0 0 #73a0ff;
    }
    [data-testid="stSidebar"] [role="radio"][aria-checked="true"] p { color: #fff !important; font-weight: 700; }
    [data-testid="stSidebar"] hr { border-color: #2b3a56; }
    [data-testid="stSidebar"] div.stButton > button {
      border-color: #3a4a68;
      color: #e5ebf5;
      background: transparent;
    }
    [data-testid="stSidebar"] div.stButton > button:hover {
      border-color: #8299c0;
      color: #fff;
      background: rgba(255,255,255,.06);
    }
    .deccan-brand {
      display: flex; align-items: center; gap: .7rem;
      padding: .3rem .35rem 1.5rem;
    }
    .deccan-mark {
      width: 2.55rem; height: 2.55rem; border-radius: .8rem;
      display: grid; place-items: center; color: #fff; font-weight: 800;
      background: linear-gradient(145deg, #4f83f1, #2855bd);
      box-shadow: 0 5px 14px rgba(32,83,190,.35); letter-spacing: -.05em;
    }
    .deccan-brand-name { color: #fff; font-weight: 750; font-size: .98rem; letter-spacing: -.02em; }
    .deccan-brand-sub { color: #9aa9c2; font-size: .72rem; margin-top: .08rem; }
    .eyebrow {
      text-transform: uppercase; letter-spacing: .12em; font-size: .69rem;
      font-weight: 750; color: var(--deccan-blue);
    }
    .page-heading { margin: 0 0 1.5rem; }
    .page-title { color: var(--deccan-navy); font-weight: 760; letter-spacing: -.04em; margin: .28rem 0 .35rem; }
    .page-subtitle { color: var(--deccan-muted); margin: 0; max-width: 58rem; line-height: 1.55; }
    .hero {
      background: var(--deccan-white); border: 1px solid var(--deccan-line); border-radius: 1.15rem;
      padding: clamp(1.25rem, 3vw, 2.15rem); box-shadow: 0 8px 28px rgba(18,35,64,.045);
    }
    .hero h1 { color: var(--deccan-navy); letter-spacing: -.05em; margin: .32rem 0 .55rem; font-weight: 760; }
    .hero p { color: var(--deccan-muted); margin: 0; max-width: 58rem; }
    .dashboard-hero {
      position: relative; overflow: hidden; color: white;
      background: linear-gradient(115deg, #14264b 0%, #1b3c77 60%, #2863be 100%);
      border: 0; border-radius: 1.2rem; padding: clamp(1.4rem, 3vw, 2.25rem);
      box-shadow: 0 15px 34px rgba(25,59,118,.16);
    }
    .dashboard-hero:after {
      content: ""; position: absolute; width: 19rem; height: 19rem; border-radius: 50%;
      border: 1px solid rgba(255,255,255,.12); right: -4rem; top: -10rem;
      box-shadow: 0 0 0 2rem rgba(255,255,255,.035), 0 0 0 4rem rgba(255,255,255,.025);
      pointer-events: none;
    }
    .dashboard-hero .eyebrow { color: #b5ceff; }
    .dashboard-hero h1 { color: white; font-size: clamp(1.85rem,3vw,2.65rem); }
    .dashboard-hero p { color: #d5e0f5; }
    .role-chip {
      display: inline-flex; align-items: center; border-radius: 99px;
      padding: .3rem .7rem; background: var(--deccan-teal-soft); color: #08756d;
      font-size: .75rem; font-weight: 750; letter-spacing: .03em;
    }
    .dashboard-hero .role-chip { background: rgba(255,255,255,.14); color: #fff; border: 1px solid rgba(255,255,255,.2); }
    .soft-note { color: var(--deccan-muted); font-size: .86rem; line-height: 1.5; }
    .section-heading { margin: 1.65rem 0 .25rem; }
    .section-heading h3 { color: var(--deccan-navy); letter-spacing: -.025em; margin-bottom: .2rem; }
    .section-heading p { color: var(--deccan-muted); margin-top: 0; }
    div[data-testid="stVerticalBlockBorderWrapper"] {
      background: #fff; border-color: var(--deccan-line) !important;
      border-radius: 1rem; box-shadow: 0 5px 20px rgba(18,35,64,.035);
      transition: border-color .16s ease, box-shadow .16s ease, transform .16s ease;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:hover { border-color: #d3ddec !important; box-shadow: 0 9px 26px rgba(18,35,64,.065); }
    div.stButton > button {
      border-radius: .68rem; border: 1px solid #dbe3ef;
      color: var(--deccan-navy); font-weight: 650; min-height: 2.7rem;
      transition: border-color .15s ease, background .15s ease, transform .15s ease, box-shadow .15s ease;
    }
    div.stButton > button:hover { border-color: #9db8f4; color: var(--deccan-blue-dark); transform: translateY(-1px); }
    div.stButton > button[kind="primary"] {
      background: var(--deccan-blue); border-color: var(--deccan-blue); color: white;
      box-shadow: 0 4px 11px rgba(50,104,232,.2);
    }
    div.stButton > button[kind="primary"]:hover { background: var(--deccan-blue-dark); border-color: var(--deccan-blue-dark); color: white; }
    [data-testid="stTextInput"] input, [data-testid="stSelectbox"] [data-baseweb="select"] > div,
    [data-testid="stChatInput"] textarea {
      border-radius: .72rem !important; border-color: #dbe3ef !important; background: white;
    }
    [data-testid="stTextInput"] input:focus, [data-testid="stChatInput"] textarea:focus {
      border-color: #7da0ef !important; box-shadow: 0 0 0 3px rgba(50,104,232,.12) !important;
    }
    [data-testid="stChatMessage"] {
      background: #fff; border: 1px solid var(--deccan-line); border-radius: 1rem;
      padding: .85rem 1rem; margin-bottom: .8rem; box-shadow: 0 3px 12px rgba(18,35,64,.025);
    }
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) { background: #edf3ff; border-color: #d9e5ff; }
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) { border-left: 3px solid #4c7be1; }
    [data-testid="stExpander"] { background: #fff; border-color: var(--deccan-line); border-radius: .8rem; }
    [data-testid="stDataFrame"] { border: 1px solid var(--deccan-line); border-radius: .85rem; overflow: hidden; background: white; }
    .identity-card { padding: .85rem; background: rgba(255,255,255,.07); border-radius: .85rem; border: 1px solid #334361; }
    .identity-name { color: #fff; font-weight: 700; overflow-wrap: anywhere; }
    .identity-role { color: #b5c1d6; font-size: .77rem; margin-top: .15rem; }
    .profile-banner { background: linear-gradient(110deg,#fff,#f2f6ff); border: 1px solid var(--deccan-line); border-radius: 1rem; padding: 1.25rem 1.4rem; }
    .profile-banner h2 { margin: .15rem 0 .25rem; color: var(--deccan-navy); letter-spacing: -.035em; }
    .profile-id { color: var(--deccan-muted); font-size: .88rem; }
    .profile-value { color: var(--deccan-ink); font-weight: 650; overflow-wrap: anywhere; }
    .payroll-highlight { background: linear-gradient(115deg,#15274a,#2458ae); border-radius: 1rem; padding: 1.25rem 1.4rem; color: white; }
    .payroll-highlight .label { color: #c8d8f6; font-size: .8rem; }
    .payroll-highlight .value { color: white; font-size: clamp(1.7rem,3vw,2.3rem); font-weight: 760; letter-spacing: -.04em; }
    .payroll-highlight .period { color: #d8e3f6; font-size: .86rem; margin-top: .2rem; }
    .directory-note { background: #eef4ff; border: 1px solid #dce7fb; border-radius: .8rem; padding: .8rem 1rem; color: #36517f; }
    @media (max-width: 760px) {
      [data-testid="stMainBlockContainer"] { padding: 1.15rem .9rem 2rem; }
      .hero, .dashboard-hero { padding: 1.1rem; }
      .page-title { font-size: 1.8rem !important; }
      .profile-banner { padding: 1rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _clear_session(*, preserve_navigation: bool = False) -> None:
    keys = ("token", "user", "messages", "selected_page", "pending_question", "profile_cache",
            "handbook_policy_id", "handbook_query_to_run")
    for key in keys:
        if preserve_navigation and key == "selected_page":
            continue
        st.session_state.pop(key, None)


def _expired_session() -> None:
    # A request can expire after the sidebar radio was instantiated. Keep its
    # widget key until the login screen reruns; login resets it before remount.
    _clear_session(preserve_navigation=True)
    st.warning("Your session is no longer valid. Please sign in again.")
    st.rerun()


def _safe_api_error(response: requests.Response) -> str:
    if response.status_code == 401:
        _expired_session()
    if response.status_code == 403:
        return "Access denied. Your account is not authorized for this request."
    if response.status_code == 404:
        return "This feature is not available in the current application."
    if response.status_code == 503:
        return "The assistant is temporarily unavailable. Check the local API and model configuration."
    return "The request could not be completed. Please try again."


def _api_get(path: str, *, authenticated: bool = False) -> dict[str, Any] | None:
    headers = {"X-Demo-User": st.session_state.get("token", "")} if authenticated else {}
    try:
        response = requests.get(f"{API}{path}", headers=headers, timeout=REQUEST_TIMEOUT)
    except requests.RequestException:
        st.error("Could not reach the local HR service. Check that the API is running.")
        return None
    if not response.ok:
        st.error(_safe_api_error(response))
        return None
    try:
        return response.json()
    except ValueError:
        st.error("The HR service returned an unreadable response.")
        return None


def _api_chat(question: str) -> dict[str, Any] | None:
    try:
        response = requests.post(
            f"{API}/chat",
            headers={"X-Demo-User": st.session_state.get("token", "")},
            json={"question": question},
            timeout=REQUEST_TIMEOUT,
        )
    except requests.Timeout:
        return {"answer": "The request took too long. Please try again.", "sources": [], "error": True}
    except requests.RequestException:
        return {"answer": "Could not reach the local HR service. Check that the API is running.", "sources": [], "error": True}
    if not response.ok:
        if response.status_code == 401:
            _expired_session()
        return {"answer": _safe_api_error(response), "sources": [], "error": True}
    try:
        payload = response.json()
    except ValueError:
        return {"answer": "The HR service returned an unreadable response.", "sources": [], "error": True}
    return {
        "answer": str(payload.get("answer") or "I could not verify an answer from authorized sources."),
        "sources": payload.get("sources") if isinstance(payload.get("sources"), list) else [],
        "error": False,
    }


def _nav_for_role(role: str) -> list[tuple[str, str]]:
    pages = [
        ("Dashboard", "⌂"),
        ("AI HR Assistant", "✦"),
        ("My Profile", "◉"),
        ("HR Handbook", "▤"),
    ]
    if role in {"EMPLOYEE", "MANAGER", "HR_ADMIN", "PAYROLL_ADMIN"}:
        pages.append(("My Leave", "◷"))
    if role in {"EMPLOYEE", "MANAGER", "PAYROLL_ADMIN", "HR_ADMIN"}:
        pages.append(("My Payslip", "▣"))
    if role == "MANAGER":
        pages.append(("Team Reports", "▥"))
    if role == "HR_ADMIN":
        pages.append(("Employee Directory", "⌕"))
    return pages


def _render_login() -> None:
    st.markdown(
        """
        <div class="hero">
          <div class="eyebrow">People operations workspace</div>
          <h1>Welcome to Deccan Enterprise HR</h1>
          <p>Ask policy questions, review your permitted HR information, and find answers grounded in the employee handbook.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.write("")
    left, right = st.columns([1.15, .85], gap="large")
    with left:
        st.subheader("Sign in to your workspace")
        st.warning("Development demo mode. Persona selection is not production authentication.")
        st.caption("Choose a database-backed local demo persona. Your role is resolved by the API, not selected as a permission.")
        if _api_get("/health") is not None:
            st.success("Local HR API connected")
        personas_payload = _api_get("/auth/demo/personas")
        personas = personas_payload.get("personas", []) if personas_payload else []
        if not personas:
            st.info("The local API is unavailable or has no active demo identities.")
            return
        choices = {
            f"{item.get('username', 'User')}  ·  {item.get('role', 'Role')}": item.get("username", "")
            for item in personas
        }
        selected = st.selectbox("Demo identity", list(choices), label_visibility="collapsed")
        if st.button("Continue securely", type="primary", use_container_width=True):
            try:
                response = requests.post(
                    f"{API}/auth/demo", json={"username": choices[selected]}, timeout=REQUEST_TIMEOUT
                )
            except requests.RequestException:
                st.error("Could not reach the local HR service. Check that the API is running.")
                return
            if not response.ok:
                st.error(_safe_api_error(response))
                return
            try:
                payload = response.json()
                st.session_state.token = payload["token"]
                st.session_state.user = payload["user"]
                st.session_state.messages = []
                st.session_state.selected_page = "Dashboard"
                st.rerun()
            except (KeyError, ValueError):
                st.error("The HR service returned an invalid sign-in response.")
    with right:
        with st.container(border=True):
            st.markdown("#### Built for clear, grounded answers")
            st.markdown("- Handbook answers include source references.\n- Personal data is requested through the authorized API.\n- Access follows the role attached to your demo identity.")
            st.caption("Local demonstration mode · synthetic HR data")


def _render_sidebar(user: dict[str, Any]) -> str:
    role = str(user.get("role", ""))
    st.sidebar.markdown(
        '<div class="deccan-brand"><div class="deccan-mark">D</div><div><div class="deccan-brand-name">Deccan Enterprise</div><div class="deccan-brand-sub">People workspace</div></div></div>',
        unsafe_allow_html=True,
    )
    st.sidebar.markdown('<div class="eyebrow">Workspace</div>', unsafe_allow_html=True)
    nav = _nav_for_role(role)
    page_names = [name for name, _ in nav]
    if st.session_state.get("selected_page") not in page_names:
        st.session_state.selected_page = "Dashboard"
    labels = {name: f"{icon}  {name}" for name, icon in nav}
    selected = st.sidebar.radio(
        "Navigation",
        page_names,
        format_func=lambda item: labels[item],
        label_visibility="collapsed",
        key="selected_page",
    )
    st.sidebar.divider()
    username = html.escape(str(user.get("username", "Authenticated user")))
    safe_role = html.escape(role.replace("_", " "))
    st.sidebar.markdown(
        f'<div class="identity-card"><div class="identity-name">{username}</div><div class="identity-role">{safe_role}</div></div>',
        unsafe_allow_html=True,
    )
    st.sidebar.caption("Local demo authentication")
    st.sidebar.button("Sign out", use_container_width=True, on_click=_clear_session)
    return selected


def _page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="page-heading"><div class="eyebrow">Deccan Enterprise · People workspace</div>'
        f'<h1 class="page-title">{html.escape(title)}</h1>'
        f'<p class="page-subtitle">{html.escape(subtitle)}</p></div>',
        unsafe_allow_html=True,
    )


def _section_heading(title: str, description: str | None = None) -> None:
    safe_title = html.escape(title)
    description_html = f"<p>{html.escape(description)}</p>" if description else ""
    st.markdown(
        f'<div class="section-heading"><h3>{safe_title}</h3>{description_html}</div>',
        unsafe_allow_html=True,
    )


def _pretty_label(value: str) -> str:
    return " ".join(part.capitalize() for part in value.replace("_", " ").split())


def _display_value(value: Any) -> str:
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def _field_card(label: str, value: Any, *, caption: str | None = None) -> None:
    with st.container(border=True):
        st.caption(html.escape(label))
        st.markdown(f'<div class="profile-value">{html.escape(_display_value(value))}</div>', unsafe_allow_html=True)
        if caption:
            st.caption(html.escape(caption))


def _queue_question(question: str) -> None:
    """Streamlit callback: runs before the sidebar radio is recreated."""
    st.session_state.pending_question = question
    st.session_state.selected_page = "AI HR Assistant"


def _navigate(page: str) -> None:
    """Set a page from a widget callback before navigation widgets instantiate."""
    st.session_state.selected_page = page


def _dashboard(user: dict[str, Any]) -> None:
    role = str(user.get("role", ""))
    username = html.escape(str(user.get("username", "there")).split(".")[0].replace("_", " ").title())
    st.markdown(
        f'<div class="dashboard-hero"><div class="eyebrow">Your workspace</div>'
        f'<h1>Welcome back, {username}</h1>'
        f'<p>Your authorized HR services and handbook assistant are ready when you are.</p>'
        f'<div style="margin-top:1.1rem"><span class="role-chip">{html.escape(role.replace("_", " "))}</span></div></div>',
        unsafe_allow_html=True,
    )
    st.write("")
    _section_heading("Quick access", "Choose a workspace to continue with your existing role-authorized services.")
    if role == "MANAGER":
        cards = [
            ("Ask HR Assistant", "Get a policy answer or ask about your own records.", "AI HR Assistant", "What is the annual leave policy?"),
            ("My leave", "Review your own leave balance through the authorized assistant.", "My Leave", "What is my current leave balance?"),
            ("Team reports", "Review permitted direct-report training or pending leave information.", "Team Reports", "Show my direct reports training status."),
            ("My payslip", "Open your own payslip summary.", "My Payslip", "What is my latest payslip?"),
        ]
    elif role == "HR_ADMIN":
        cards = [
            ("Ask HR Assistant", "Use existing HR-authorized read operations.", "AI HR Assistant", "What is the annual leave policy?"),
            ("Employee directory", "Search the safe directory fields exposed by the API.", "Employee Directory", ""),
            ("HR Handbook", "Find policy sections with verified citations.", "HR Handbook", "What is the annual leave policy?"),
            ("My payslip", "Open your own payslip summary.", "My Payslip", "What is my latest payslip?"),
        ]
    elif role == "PAYROLL_ADMIN":
        cards = [
            ("Ask HR Assistant", "Get handbook answers and your own authorized HR information.", "AI HR Assistant", "What is the payroll policy?"),
            ("My payslip", "Review your own payslip. Cross-employee payslips are unavailable without an assignment source.", "My Payslip", "What is my latest payslip?"),
            ("My leave", "Review your own leave information.", "My Leave", "What is my current leave balance?"),
            ("HR Handbook", "Find policy sections with verified citations.", "HR Handbook", "What is the payroll policy?"),
        ]
    else:
        cards = [
            ("Ask HR Assistant", "Get policy answers grounded in the employee handbook.", "AI HR Assistant", "What is the annual leave policy?"),
            ("My leave", "Review your own leave balance through the authorized assistant.", "My Leave", "What is my current leave balance?"),
            ("My payslip", "Review your own payslip summary.", "My Payslip", "What is my latest payslip?"),
            ("HR Handbook", "Find policy sections with verified citations.", "HR Handbook", "What is the annual leave policy?"),
        ]
    columns = st.columns(2, gap="medium")
    for index, (title, description, page, question) in enumerate(cards):
        with columns[index % 2]:
            with st.container(border=True):
                st.markdown(f"#### {title}")
                st.caption(description)
                st.button(
                    "Open directory" if title == "Employee directory" else "Open",
                    key=f"dashboard_{index}",
                    use_container_width=True,
                    on_click=_navigate,
                    args=(page,),
                )
    st.caption("Dashboard shortcuts open the corresponding authorized workspace pages.")


def _answer_body(answer: str) -> str:
    marker = "\n\nSources / References\n"
    return answer.split(marker, 1)[0].strip()


def _render_sources(sources: list[dict[str, Any]]) -> None:
    if not sources:
        return
    st.markdown("**References**")
    for index, source in enumerate(sources, start=1):
        if source.get("kind") == "handbook":
            title = str(source.get("document_title", "Employee Handbook"))
            version = str(source.get("document_version", ""))
            chapter = str(source.get("chapter_number", ""))
            chapter_title = str(source.get("chapter_title", ""))
            section = str(source.get("section_title", ""))
            policy = str(source.get("policy_id", ""))
            page = source.get("page_number", "")
            printed = source.get("printed_page_number")
            label = f"{title} v{version} · Chapter {chapter} {chapter_title} · {section} · {policy} · PDF p. {page}"
            if printed:
                label += f" (printed p. {printed})"
            with st.expander(label, expanded=False):
                excerpt = source.get("excerpt")
                if excerpt:
                    st.markdown(str(excerpt))
        elif source.get("kind") == "database":
            tables = source.get("tables") if isinstance(source.get("tables"), list) else []
            periods = source.get("record_period") if isinstance(source.get("record_period"), list) else []
            scope = str(source.get("scope", "authorized scope"))
            table_label = ", ".join(str(table) for table in tables) or "Not specified"
            period_label = ", ".join(str(period) for period in periods) or "Not specified"
            with st.expander(f"Database reference {index} · {table_label}", expanded=False):
                st.caption(f"Source: {source.get('source', 'HR database')}\n\nReporting period: {period_label}\n\nAccess scope: {scope}")


def _display_message(message: dict[str, Any]) -> None:
    with st.chat_message(message.get("role", "assistant")):
        if message.get("role") == "assistant":
            st.markdown(_answer_body(str(message.get("content", ""))))
            _render_sources(message.get("sources", []))
        else:
            st.markdown(str(message.get("content", "")))


def _send_question(question: str) -> None:
    messages = st.session_state.setdefault("messages", [])
    messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Checking authorized handbook and HR sources…"):
            result = _api_chat(question)
        if result is None:
            result = {"answer": "The assistant could not complete this request.", "sources": [], "error": True}
        if result.get("error"):
            st.warning(result["answer"])
        else:
            st.markdown(_answer_body(result["answer"]))
        _render_sources(result.get("sources", []))
    messages.append({"role": "assistant", "content": result["answer"], "sources": result.get("sources", [])})


def _chat_page(title: str = "AI HR Assistant", subtitle: str = "Answers are grounded in sources your authenticated role can access.", suggested: list[str] | None = None) -> None:
    _page_header(title, subtitle)
    st.caption("Your conversation stays grounded in authorized handbook and HR sources.")
    messages = st.session_state.setdefault("messages", [])
    if not messages:
        with st.chat_message("assistant"):
            st.markdown("Welcome. Ask a handbook question or request information that your authenticated role is authorized to access.")
    for message in messages:
        _display_message(message)

    if suggested:
        st.caption("SUGGESTED QUESTIONS")
        columns = st.columns(min(2, len(suggested)))
        for index, question in enumerate(suggested):
            if columns[index % len(columns)].button(question, key=f"suggestion_{index}"):
                st.session_state.pending_question = question
                st.rerun()

    pending = st.session_state.pop("pending_question", None)
    typed = st.chat_input("Ask about a policy or your authorized HR information")
    question = pending or typed
    if question:
        _send_question(question)
        st.rerun()


def _profile_page(user: dict[str, Any]) -> None:
    _page_header("My Profile", "Your profile is loaded from the authenticated profile endpoint.")
    if "profile_cache" not in st.session_state:
        st.session_state.profile_cache = _api_get("/profile", authenticated=True)
    profile = st.session_state.profile_cache
    if not profile:
        st.info("Profile details are unavailable right now.")
        return
    name = profile.get("employee_name") or profile.get("name") or user.get("username", "Authenticated user")
    employee_id = profile.get("employee_id")
    st.markdown(
        f'<div class="profile-banner"><div class="eyebrow">Authenticated profile</div>'
        f'<h2>{html.escape(str(name))}</h2>'
        f'<div class="profile-id">{("Employee ID · " + html.escape(str(employee_id))) if employee_id else "Your role-authorized profile details"}</div></div>',
        unsafe_allow_html=True,
    )
    sections = (
        ("Employment details", ("employee_id", "department", "department_name", "designation", "job_title", "employment_type", "employment_status", "hire_date", "joining_date", "manager_id", "manager_name", "role")),
        ("Profile information", ()),
    )
    remaining = {key: value for key, value in profile.items() if value is not None and key not in {"employee_id", "employee_name", "name"}}
    for title, keys in sections:
        selected = [(key, profile[key]) for key in keys if key in profile and profile[key] is not None]
        if title == "Profile information":
            selected.extend((key, value) for key, value in remaining.items() if key not in keys)
        if not selected:
            continue
        _section_heading(title)
        columns = st.columns(3, gap="medium")
        for index, (key, value) in enumerate(selected):
            with columns[index % 3]:
                _field_card(_pretty_label(str(key)), value)


def _operation_page(page: str, role: str) -> None:
    if page == "My Leave":
        _leave_page(role)
    elif page == "My Payslip":
        _payslip_page()
    elif page == "Team Reports" and role == "MANAGER":
        _chat_page("Team Reports", "Requests are limited to authorized direct-report operations.", ["Show leave balances for my direct reports.", "Show my direct reports training status.", "Show pending leave applications for my direct reports."])
    elif page == "Employee Directory" and role == "HR_ADMIN":
        _page_header("Employee Directory", "Search the safe directory fields provided by the existing authorized API operation.")
        with st.container(border=True):
            _section_heading("Find an employee", "Search the directory using the existing HR Admin read operation.")
            name = st.text_input("Search by name", placeholder="Enter a name")
            st.button("Search directory", type="primary", disabled=not name.strip(),
                      on_click=_queue_question if name.strip() else None,
                      args=(f"Find the employee directory entry for {name.strip()}",) if name.strip() else ())
            st.markdown('<div class="directory-note">Results include only directory fields authorized by the database access rules and open in the AI HR Assistant.</div>', unsafe_allow_html=True)
    elif page == "HR Handbook":
        _handbook_page()
    else:
        _chat_page()


def _leave_page(role: str) -> None:
    _page_header("My Leave", "Your authenticated account's own leave balances and permitted history.")
    payload = _api_get("/leave/balances", authenticated=True)
    balances = payload.get("records", []) if payload else []
    _section_heading("Leave balances", "Current balances returned for your authenticated account.")
    if balances:
        columns = st.columns(min(3, max(1, len(balances))), gap="medium")
        for index, row in enumerate(balances):
            with columns[index % len(columns)]:
                with st.container(border=True):
                    leave_type = row.get("leave_type") or row.get("leave_category") or "Leave balance"
                    st.markdown(f"#### {html.escape(str(leave_type))}")
                    balance_fields = [(key, value) for key, value in row.items()
                                      if key not in {"employee_id", "leave_type", "leave_category", "as_of_date"} and value is not None]
                    for key, value in balance_fields:
                        st.caption(_pretty_label(str(key)))
                        st.markdown(f"**{html.escape(_display_value(value))}**")
        dates = sorted({str(row.get("as_of_date")) for row in balances if row.get("as_of_date")})
        if dates:
            st.caption("Balance reported as of " + ", ".join(dates))
    elif payload is not None:
        st.info("No leave balances are available for this account.")
    if role != "PAYROLL_ADMIN":
        _section_heading("Leave history", "Your permitted leave applications and recorded status.")
        history = _api_get("/leave/history", authenticated=True)
        records = history.get("records", []) if history else []
        if records:
            st.dataframe(records, use_container_width=True, hide_index=True)
        elif history is not None:
            st.info("No leave history is available for this account.")


def _payslip_page() -> None:
    _page_header("My Payslip", "The latest payslip available to your authenticated account.")
    payload = _api_get("/payslip", authenticated=True)
    record = payload.get("record") if payload else None
    if not record:
        if payload is not None:
            st.info("No payslip is available for this account.")
        return
    period = record.get("pay_period") or record.get("period")
    net_key = next((key for key in record if key.lower() in {"net_pay", "net_salary", "take_home_pay"}), None)
    if net_key and record.get(net_key) is not None:
        period_text = f"Pay period · {html.escape(str(period))}" if period else "Latest available pay period"
        st.markdown(
            f'<div class="payroll-highlight"><div class="label">Net pay</div>'
            f'<div class="value">{html.escape(_display_value(record[net_key]))}</div>'
            f'<div class="period">{period_text}</div></div>',
            unsafe_allow_html=True,
        )
    groups = (
        ("Pay details", {"pay_period", "period", "paid_days", "payment_date", "payment_status", "status"}),
        ("Earnings", {"gross_pay", "gross_earnings", "basic_salary", "allowances", "earnings"}),
        ("Deductions", {"total_deductions", "deductions", "tax", "tax_deduction", "provident_fund"}),
    )
    shown = {"employee_id", net_key}
    for title, keys in groups:
        fields = [(key, value) for key, value in record.items() if key.lower() in keys and value is not None and key not in shown]
        if not fields:
            continue
        shown.update(key for key, _ in fields)
        _section_heading(title)
        columns = st.columns(min(3, len(fields)), gap="medium")
        for index, (key, value) in enumerate(fields):
            with columns[index % len(columns)]:
                _field_card(_pretty_label(str(key)), value)
    other_fields = [(key, value) for key, value in record.items()
                    if key not in shown and value is not None]
    if other_fields:
        _section_heading("Payment summary")
        columns = st.columns(min(3, len(other_fields)), gap="medium")
        for index, (key, value) in enumerate(other_fields):
            with columns[index % len(columns)]:
                _field_card(_pretty_label(str(key)), value)
    st.caption("The payroll table does not store a currency code; amounts are shown without an assumed currency symbol.")


def _handbook_page() -> None:
    _page_header("HR Handbook", "Browse and search handbook content available to your role.")
    with st.container(border=True):
        _section_heading("Find a policy", "Search authorized handbook sections or browse the policy catalog.")
        query = st.text_input("Search authorized handbook content", key="handbook_query", placeholder="Try a policy name, topic or policy ID")
        if st.button("Search handbook", key="handbook_search", type="primary", disabled=not query.strip()):
            st.session_state.handbook_query_to_run = query.strip()
        search_query = st.session_state.pop("handbook_query_to_run", None)
        if search_query:
            result = _api_get("/handbook/search?q=" + quote_plus(search_query), authenticated=True)
            _display_handbook_results(result)
    catalog = _api_get("/handbook/catalog", authenticated=True)
    if not catalog:
        st.info("Authorized handbook navigation is unavailable right now.")
        return
    _section_heading("Browse the handbook", f"{catalog.get('title', 'Employee Handbook')} · Version {catalog.get('version', 'unknown')}")
    sections = catalog.get("sections", [])
    if sections:
        chapter_values = list(dict.fromkeys((str(item["chapter_no"]), item["chapter_title"])
                                             for item in sections))
        selected_chapter = st.selectbox("Chapter", chapter_values,
                                        format_func=lambda item: f"Chapter {item[0]} · {item[1]}")
        chapter_sections = [item for item in sections if str(item["chapter_no"]) == selected_chapter[0]]
        selected_policy = st.selectbox(
            "Policy or section",
            chapter_sections,
            format_func=lambda item: f"{item['section_title']} · {item['policy_id']}",
        )
        if st.button("Read selected policy", key="handbook_read_policy"):
            st.session_state.handbook_policy_id = selected_policy["policy_id"]
        if st.session_state.get("handbook_policy_id"):
            result = _api_get("/handbook/search?policy_id=" + quote_plus(st.session_state.handbook_policy_id), authenticated=True)
            _display_handbook_results(result)
    else:
        st.info("No handbook sections are available to this role.")


def _display_handbook_results(payload: dict[str, Any] | None) -> None:
    if payload is None:
        return
    results = payload.get("results", [])
    if not results:
        st.info("No authorized handbook evidence matched that request.")
        return
    for index, item in enumerate(results, start=1):
        metadata = item.get("metadata", {})
        label = (f"Chapter {metadata.get('chapter_number')} · {metadata.get('section_title')} · "
                 f"{metadata.get('policy_id')} · PDF p. {metadata.get('page_number')}")
        with st.container(border=True):
            st.caption(f"HANDBOOK RESULT {index}")
            st.markdown(f"#### {html.escape(str(metadata.get('section_title') or 'Policy section'))}")
            st.markdown(f'<div class="soft-note">{html.escape(label)}</div>', unsafe_allow_html=True)
            st.write("")
            st.write(str(item.get("text", "")))
            st.caption(
                f"{metadata.get('document_title')} v{metadata.get('document_version')} · "
                f"Printed p. {metadata.get('printed_page_number') or 'not available'}"
            )


def main() -> None:
    if "token" not in st.session_state or "user" not in st.session_state:
        _render_login()
        return

    user = st.session_state.user
    role = str(user.get("role", ""))
    page = _render_sidebar(user)
    if page == "Dashboard":
        _dashboard(user)
    elif page == "AI HR Assistant":
        suggested = {
            "EMPLOYEE": ["What is the annual leave policy?", "What is my current leave balance?"],
            "MANAGER": ["Show my direct reports training status.", "What is my current leave balance?"],
            "HR_ADMIN": ["What is the annual leave policy?", "What is the payroll policy?"],
            "PAYROLL_ADMIN": ["What is my latest payslip?", "What is the payroll policy?"],
        }.get(role, ["What is the annual leave policy?"])
        _chat_page(suggested=suggested)
    elif page == "My Profile":
        _profile_page(user)
    else:
        _operation_page(page, role)


main()
