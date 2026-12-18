from pathlib import Path
import ast
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest


FRONTEND = Path(__file__).parents[2] / "src" / "hr_assistant" / "frontend.py"


def test_numpy_pyarrow_conversion_compatibility():
    import numpy as np
    import pyarrow as pa

    table = pa.table({"values": np.asarray([1, 2, 3], dtype=np.int64)})
    assert table.to_pylist() == [{"values": 1}, {"values": 2}, {"values": 3}]


def test_frontend_status_widgets_do_not_pass_invalid_dot_icon():
    tree = ast.parse(FRONTEND.read_text(encoding="utf-8"))
    status_methods = {"success", "info", "warning", "error", "exception", "toast", "status"}
    icon_values = []
    success_texts = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if not isinstance(node.func.value, ast.Name) or node.func.value.id != "st" or node.func.attr not in status_methods:
            continue
        for keyword in node.keywords:
            if keyword.arg == "icon":
                icon_values.append(ast.literal_eval(keyword.value))
        if node.func.attr == "success" and node.args:
            success_texts.append(ast.literal_eval(node.args[0]))

    assert "Local HR API connected" in success_texts
    assert "●" not in icon_values


@pytest.mark.parametrize(
    ("role", "expected", "forbidden"),
    [
        ("EMPLOYEE", {"Dashboard", "AI HR Assistant", "My Profile", "HR Handbook", "My Leave", "My Payslip"}, {"Team Reports", "Employee Directory"}),
        ("MANAGER", {"Dashboard", "AI HR Assistant", "My Profile", "HR Handbook", "My Leave", "My Payslip", "Team Reports"}, {"Employee Directory"}),
        ("HR_ADMIN", {"Dashboard", "AI HR Assistant", "My Profile", "HR Handbook", "My Leave", "My Payslip", "Employee Directory"}, {"Team Reports"}),
        ("PAYROLL_ADMIN", {"Dashboard", "AI HR Assistant", "My Profile", "HR Handbook", "My Leave", "My Payslip"}, {"Team Reports", "Employee Directory", "Payroll Reports"}),
    ],
)
def test_sidebar_navigation_matches_supported_role_pages(role, expected, forbidden):
    app = AppTest.from_file(str(FRONTEND), default_timeout=20)
    app.session_state["token"] = "synthetic-local-session"
    app.session_state["user"] = {"username": f"demo_{role.lower()}", "role": role}
    app.run()

    assert not app.exception
    navigation = {str(option).split("  ", 1)[-1] for option in app.sidebar.radio[0].options}
    assert expected <= navigation
    assert not forbidden & navigation


def test_assistant_renders_structured_authorized_references_in_expandable_sources():
    app = AppTest.from_file(str(FRONTEND), default_timeout=20)
    app.session_state["token"] = "synthetic-local-session"
    app.session_state["user"] = {"username": "demo_employee", "role": "EMPLOYEE"}
    app.session_state["selected_page"] = "AI HR Assistant"
    app.session_state["messages"] = [{
        "role": "assistant",
        "content": "Policy summary.\n\nSources / References\n- Backend-generated reference text is hidden in the UI body.",
        "sources": [
            {
                "kind": "handbook",
                "document_title": "Synthetic Handbook",
                "document_version": "1.0",
                "chapter_number": "01",
                "chapter_title": "Leave",
                "section_title": "Annual leave",
                "policy_id": "DFS-LV-TEST",
                "page_number": 1,
                "printed_page_number": 1,
                "excerpt": "Synthetic authorized excerpt.",
            },
            {
                "kind": "database",
                "source": "Synthetic HR database",
                "tables": ["leave_balances"],
                "record_period": ["synthetic-period"],
                "scope": "authenticated employee",
            },
        ],
    }]
    app.run()

    assert not app.exception
    labels = {item.label for item in app.expander}
    assert any("Synthetic Handbook v1.0" in label and "DFS-LV-TEST" in label and "PDF p. 1" in label for label in labels)
    assert any("Database reference" in label and "leave_balances" in label for label in labels)
    assert any("Policy summary." in item.value for item in app.markdown)
    assert not any("Backend-generated reference text" in item.value for item in app.markdown)


def _fake_get(url, **_kwargs):
    if "/profile" in url:
        payload = {"employee_id": "SYN001", "employee_name": "Synthetic Employee",
                   "department": "People", "designation": "Analyst", "employment_status": "Active"}
    elif "/handbook/catalog" in url:
        payload = {
            "title": "Synthetic Handbook", "version": "1.0",
            "sections": [{"chapter_no": "01", "chapter_title": "Leave", "section_no": "1",
                          "policy_id": "DFS-LV-TEST", "section_title": "Annual leave",
                          "printed_page_number": 1}],
        }
    elif "/handbook/search" in url:
        payload = {"results": []}
    elif "/leave/balances" in url:
        payload = {"records": [{"leave_type": "Annual", "available_days": 1, "as_of_date": "test"}]}
    elif "/leave/history" in url:
        payload = {"records": []}
    elif "/payslip" in url:
        payload = {"record": {"pay_period": "synthetic-period", "net_pay": 1}}
    else:
        payload = {}
    return SimpleNamespace(ok=True, status_code=200, json=lambda: payload)


@pytest.mark.parametrize(
    ("role", "pages"),
    [
        ("EMPLOYEE", ["Dashboard", "AI HR Assistant", "My Profile", "HR Handbook", "My Leave", "My Payslip"]),
        ("MANAGER", ["Dashboard", "AI HR Assistant", "My Profile", "HR Handbook", "My Leave", "My Payslip", "Team Reports"]),
        ("HR_ADMIN", ["Dashboard", "AI HR Assistant", "My Profile", "HR Handbook", "My Leave", "My Payslip", "Employee Directory"]),
        ("PAYROLL_ADMIN", ["Dashboard", "AI HR Assistant", "My Profile", "HR Handbook", "My Leave", "My Payslip"]),
    ],
)
def test_all_role_pages_render_with_existing_api_payload_shapes(monkeypatch, role, pages):
    import requests

    monkeypatch.setattr(requests, "get", _fake_get)
    app = AppTest.from_file(str(FRONTEND), default_timeout=30)
    app.session_state["token"] = f"synthetic-{role.lower()}"
    app.session_state["user"] = {"username": f"demo_{role.lower()}", "role": role}
    app.session_state["selected_page"] = "Dashboard"
    app.run()
    assert not app.exception

    for page in pages:
        app.sidebar.radio[0].set_value(page)
        app.run()
        assert not app.exception, f"{role} page {page} failed to render"


@pytest.mark.parametrize(
    ("role", "destinations"),
    [
        ("EMPLOYEE", ["AI HR Assistant", "My Leave", "My Payslip", "HR Handbook"]),
        ("MANAGER", ["AI HR Assistant", "My Leave", "Team Reports", "My Payslip"]),
        ("HR_ADMIN", ["AI HR Assistant", "Employee Directory", "HR Handbook", "My Payslip"]),
        ("PAYROLL_ADMIN", ["AI HR Assistant", "My Payslip", "My Leave", "HR Handbook"]),
    ],
)
def test_all_dashboard_quick_access_buttons_navigate_without_state_errors(monkeypatch, role, destinations):
    import requests

    monkeypatch.setattr(requests, "get", _fake_get)
    app = AppTest.from_file(str(FRONTEND), default_timeout=30)
    app.session_state["token"] = f"synthetic-{role.lower()}"
    app.session_state["user"] = {"username": f"demo_{role.lower()}", "role": role}
    app.session_state["selected_page"] = "Dashboard"
    app.run()
    assert not app.exception

    for index, destination in enumerate(destinations):
        button = next(button for button in app.button if button.key == f"dashboard_{index}")
        button.click()
        app.run()
        assert not app.exception
        assert app.session_state["selected_page"] == destination
        app.sidebar.radio[0].set_value("Dashboard")
        app.run()
