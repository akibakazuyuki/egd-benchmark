"""簡単なWeb画面（標準ライブラリのWSGI）。

起動：PYTHONPATH=src python3 -m leave.web  → http://127.0.0.1:8000/
"""
from __future__ import annotations

import html
from datetime import date
from urllib.parse import parse_qs

from .service import LeaveError, LeaveService
from .store import Employee, Store

UNIT_LABELS = [("day", "1日"), ("am", "半日（午前）"), ("pm", "半日（午後）"), ("period", "期間")]


def create_app(service: LeaveService):
    def app(environ, start_response):
        method = environ.get("REQUEST_METHOD", "GET")
        path = environ.get("PATH_INFO", "/")
        if path == "/" and method == "GET":
            return _respond(start_response, "200 OK", _page(service))
        if path == "/apply" and method == "POST":
            form = _read_form(environ)
            try:
                req = _apply(service, form)
            except LeaveError as e:
                msg = f'<p class="error">エラー：{html.escape(str(e))}</p>'
                return _respond(start_response, "400 Bad Request", _page(service, msg, form))
            msg = (f'<p class="ok">申請を受け付けました：{html.escape(req.employee_id)} '
                   f'{req.start.isoformat()}'
                   + (f'〜{req.end.isoformat()}' if req.unit == "period" else "")
                   + f'（{dict(UNIT_LABELS)[req.unit]}、{req.days:.1f}日）</p>')
            return _respond(start_response, "200 OK", _page(service, msg))
        return _respond(start_response, "404 Not Found", "<p>ページがありません</p>")
    return app


def _apply(service: LeaveService, form: dict):
    emp = form.get("employee_id", "").strip()
    unit = form.get("unit", "day").strip() or "day"
    start = _parse_date(form.get("start", ""), "開始日")
    if unit == "period":
        end = _parse_date(form.get("end", ""), "終了日")
        return service.apply(emp, start, end=end)
    return service.apply(emp, start, unit=unit)


def _parse_date(text: str, label: str) -> date:
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise LeaveError(f"{label}をYYYY-MM-DDで入力してください") from None


def _read_form(environ) -> dict:
    try:
        size = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        size = 0
    body = environ["wsgi.input"].read(size).decode("utf-8", "replace") if size else ""
    return {k: v[0] for k, v in parse_qs(body).items()}


def _respond(start_response, status: str, body: str):
    data = body.encode("utf-8")
    start_response(status, [("Content-Type", "text/html; charset=utf-8"),
                            ("Content-Length", str(len(data)))])
    return [data]


def _page(service: LeaveService, message: str = "", form: dict | None = None) -> str:
    form = form or {}
    e = html.escape
    rows = "".join(
        f"<tr><td>{e(emp.id)}</td><td>{e(emp.name)}</td><td>{emp.balance:.1f}</td></tr>"
        for emp in service.store.all())
    options = "".join(
        f'<option value="{e(emp.id)}"{" selected" if form.get("employee_id") == emp.id else ""}>'
        f'{e(emp.id)} {e(emp.name)}</option>' for emp in service.store.all())
    units = "".join(
        f'<label><input type="radio" name="unit" value="{v}"'
        f'{" checked" if form.get("unit", "day") == v else ""}> {label}</label> '
        for v, label in UNIT_LABELS)
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><title>有給休暇の申請</title>
<style>body{{font-family:sans-serif;max-width:40em;margin:2em auto}}
.error{{color:#b00}}.ok{{color:#060}}td,th{{border:1px solid #ccc;padding:.2em .6em}}</style>
</head><body>
<h1>有給休暇の申請</h1>
{message}
<form method="post" action="/apply">
<p>従業員：<select name="employee_id">{options}</select></p>
<p>単位：{units}</p>
<p>日付（期間は開始日）：<input type="date" name="start" value="{e(form.get('start', ''))}" required></p>
<p>終了日（期間のときだけ）：<input type="date" name="end" value="{e(form.get('end', ''))}"></p>
<p><button type="submit">申請する</button></p>
</form>
<h2>残日数</h2>
<table><tr><th>従業員ID</th><th>氏名</th><th>残日数</th></tr>{rows}</table>
<p>今日：{service.today.isoformat()}</p>
</body></html>"""


def main(host: str = "127.0.0.1", port: int = 8000) -> None:
    from wsgiref.simple_server import make_server
    store = Store()
    store.add(Employee("E001", "佐藤", 5.0))
    store.add(Employee("E002", "鈴木", 10.0))
    with make_server(host, port, create_app(LeaveService(store))) as httpd:
        print(f"http://{host}:{port}/")
        httpd.serve_forever()


if __name__ == "__main__":
    main()
