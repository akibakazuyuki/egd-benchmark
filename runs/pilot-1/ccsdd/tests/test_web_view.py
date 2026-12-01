"""申請画面の表示。要件 7.1, 7.4, 7.6。"""
from datetime import date

from leave.service import LeaveService
from leave.store import Employee, Store
from leave.web import create_app, sample_store
from webutil import call

TODAY = date(2026, 12, 1)


def make():
    store = Store()
    store.add(Employee("E001", "佐藤", 5.0))
    store.add(Employee("E002", "<鈴木>", 2.5))
    return store, create_app(store, today=TODAY)


def test_root_shows_form_fields():  # 7.1, 7.6
    _, app = make()
    status, headers, body = call(app)
    assert status == 200
    assert headers["Content-Type"].startswith("text/html")
    assert 'action="/apply"' in body and 'method="post"' in body
    assert 'name="employee"' in body
    for v in ("day", "am", "pm", "period"):
        assert f'value="{v}"' in body
    assert 'name="start"' in body and 'name="end"' in body and 'type="date"' in body
    assert "password" not in body.lower()


def test_root_shows_first_employee_balance_and_empty_list():  # 7.4
    _, app = make()
    _, _, body = call(app)
    assert "佐藤" in body
    assert "残日数" in body and "5日" in body
    assert "申請はまだありません" in body


def test_selected_employee_shown_with_records():  # 7.4
    store, app = make()
    LeaveService(store, today=TODAY).apply("E002", date(2026, 12, 3), unit="am")
    _, _, body = call(app, query="employee=E002")
    assert "2日" in body  # 2.5 - 0.5
    assert "2026-12-03" in body and "午前" in body
    assert "&lt;鈴木&gt;" in body and "<鈴木>" not in body  # HTMLエスケープ


def test_unknown_employee_falls_back_to_first():
    _, app = make()
    status, _, body = call(app, query="employee=E999")
    assert status == 200
    assert 'value="E001" selected' in body


def test_unknown_path_404():
    _, app = make()
    assert call(app, path="/nope")[0] == 404


def test_sample_store_has_three_employees():
    store = sample_store()
    assert [(e.id, e.name, e.balance) for e in store.employees()] == [
        ("E001", "佐藤", 10.0), ("E002", "鈴木", 5.0), ("E003", "高橋", 0.5),
    ]
