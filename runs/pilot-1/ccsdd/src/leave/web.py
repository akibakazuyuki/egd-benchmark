"""画面：有給休暇の申請用の簡単なWeb画面（標準ライブラリの WSGI）。

起動：python -m leave.web  （http://127.0.0.1:8000/）
業務規則は LeaveService に任せ、ここでは入力の変換と表示だけを行う。
"""
from __future__ import annotations

from datetime import date
from html import escape
from typing import Callable, Iterable
from urllib.parse import parse_qs

from .service import LeaveError, LeaveService
from .store import Employee, LeaveRecord, Store

UNIT_LABELS = {"day": "1日", "am": "半日（午前）", "pm": "半日（午後）", "period": "期間"}

StartResponse = Callable[[str, list[tuple[str, str]]], object]


def sample_store() -> Store:
    """画面用のサンプル従業員。"""
    store = Store()
    store.add(Employee("E001", "佐藤", 10.0))
    store.add(Employee("E002", "鈴木", 5.0))
    store.add(Employee("E003", "高橋", 0.5))
    return store


def _days(value: float) -> str:
    return f"{value:g}日"


def _record_row(r: LeaveRecord) -> str:
    period = r.start.isoformat() if r.start == r.end else f"{r.start.isoformat()} 〜 {r.end.isoformat()}"
    return (
        f"<tr><td>{escape(UNIT_LABELS[r.unit])}</td><td>{escape(period)}</td>"
        f"<td>{escape(_days(r.amount))}</td></tr>"
    )


def _page(store: Store, employee: Employee | None, message: str = "", error: bool = False) -> str:
    options = "".join(
        f'<option value="{escape(e.id)}"{" selected" if employee and e.id == employee.id else ""}>'
        f"{escape(e.id)} {escape(e.name)}</option>"
        for e in store.employees()
    )
    units = "".join(
        f'<label><input type="radio" name="unit" value="{u}"{" checked" if u == "day" else ""}> {label}</label> '
        for u, label in UNIT_LABELS.items()
    )
    notice = ""
    if message:
        cls = "error" if error else "ok"
        notice = f'<p class="{cls}" role="{"alert" if error else "status"}">{escape(message)}</p>'
    summary = ""
    if employee is not None:
        records = store.records_of(employee.id)
        rows = "".join(_record_row(r) for r in records) or '<tr><td colspan="3">申請はまだありません</td></tr>'
        summary = (
            f"<h2>{escape(employee.name)} さん（{escape(employee.id)}）</h2>"
            f'<p>残日数：<strong id="balance">{escape(_days(employee.balance))}</strong></p>'
            "<table><thead><tr><th>単位</th><th>日付</th><th>消費日数</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>有給休暇の申請</title>
<style>
body {{ font-family: sans-serif; max-width: 40rem; margin: 1rem auto; padding: 0 1rem; }}
.ok {{ color: #075; }} .error {{ color: #b00; }}
table {{ border-collapse: collapse; }} td, th {{ border: 1px solid #ccc; padding: .25rem .5rem; }}
fieldset {{ margin-bottom: .5rem; }}
</style></head><body>
<h1>有給休暇の申請</h1>
{notice}
<form method="get" action="/">
<label>従業員 <select name="employee">{options}</select></label>
<button type="submit">表示</button>
</form>
{summary}
<h2>申請する</h2>
<form method="post" action="/apply">
<input type="hidden" name="employee" value="{escape(employee.id) if employee else ""}">
<fieldset><legend>単位</legend>{units}</fieldset>
<p><label>日付（期間の場合は開始日） <input type="date" name="start" required></label></p>
<p><label>終了日（期間の場合のみ） <input type="date" name="end"></label></p>
<button type="submit">申請</button>
</form>
</body></html>"""


class InputError(Exception):
    """画面の入力形式の誤り（日付の形式不正・未入力）。"""


def _parse_date(value: str | None, label: str) -> date:
    if not value:
        raise InputError(f"{label}を入力してください")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InputError(f"{label}の形式が正しくありません（YYYY-MM-DD）: {value}") from None


def _read_form(environ) -> dict[str, str]:
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    raw = environ["wsgi.input"].read(length).decode("utf-8", errors="replace") if length > 0 else ""
    return {k: v[0] for k, v in parse_qs(raw, keep_blank_values=True).items()}


def create_app(store: Store, today: date | None = None):
    """WSGIアプリを返す。today を渡すとその日付を「今日」として扱う（テスト用）。"""

    def respond(start_response: StartResponse, status: str, body: str) -> Iterable[bytes]:
        data = body.encode("utf-8")
        start_response(
            status,
            [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(data)))],
        )
        return [data]

    def select_employee(employee_id: str | None) -> Employee | None:
        employees = store.employees()
        found = store.find(employee_id) if employee_id else None
        return found or (employees[0] if employees else None)

    def handle_apply(environ, start_response: StartResponse) -> Iterable[bytes]:
        form = _read_form(environ)
        employee_id = form.get("employee", "")
        unit = form.get("unit", "day")
        shown = select_employee(employee_id)
        try:
            start = _parse_date(form.get("start"), "日付（開始日）")
            if unit == "period":
                end: date | None = _parse_date(form.get("end"), "終了日")
                service_unit = "day"
            else:
                end = None
                service_unit = unit
        except InputError as e:
            return respond(start_response, "400 Bad Request", _page(store, shown, str(e), error=True))
        service = LeaveService(store, today=today if today is not None else date.today())
        try:
            service.apply(employee_id, start, end=end, unit=service_unit)
        except LeaveError as e:
            return respond(
                start_response,
                "422 Unprocessable Entity",
                _page(store, shown, f"申請できませんでした：{e}", error=True),
            )
        employee = store.get(employee_id)
        message = f"申請しました。残日数は {_days(employee.balance)} です。"
        return respond(start_response, "200 OK", _page(store, employee, message))

    def app(environ, start_response: StartResponse) -> Iterable[bytes]:
        method = environ.get("REQUEST_METHOD", "GET")
        path = environ.get("PATH_INFO", "/") or "/"
        if path == "/":
            if method != "GET":
                return respond(start_response, "405 Method Not Allowed", "<p>405</p>")
            query = parse_qs(environ.get("QUERY_STRING", ""))
            employee = select_employee(query.get("employee", [None])[0])
            return respond(start_response, "200 OK", _page(store, employee))
        if path == "/apply":
            if method != "POST":
                return respond(start_response, "405 Method Not Allowed", "<p>405</p>")
            return handle_apply(environ, start_response)
        return respond(start_response, "404 Not Found", "<p>ページが見つかりません</p>")

    return app


def main(host: str = "127.0.0.1", port: int = 8000) -> None:
    from wsgiref.simple_server import make_server

    with make_server(host, port, create_app(sample_store())) as server:
        print(f"http://{host}:{port}/ で起動しました（Ctrl+C で終了）")
        server.serve_forever()


if __name__ == "__main__":
    main()
