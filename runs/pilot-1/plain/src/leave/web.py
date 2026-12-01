"""簡単なWeb画面（標準ライブラリのみ）。

    PYTHONPATH=src python3 -m leave.web --port 8000

データはメモリ上のみで、再起動すると消える。認証はない。
"""
import argparse
from datetime import date
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from urllib.parse import parse_qs, urlencode

from .service import LeaveError, LeaveService
from .store import Employee, Store

UNIT_LABELS = {"day": "1日", "am": "半日（午前）", "pm": "半日（午後）", "range": "期間"}


def render_page(store: Store, today: date, message: str = "", error: str = "") -> str:
    options = "".join(
        f'<option value="{escape(e.id)}">{escape(e.id)} {escape(e.name)}</option>'
        for e in store.employees())
    rows = "".join(
        f"<tr><td>{escape(e.id)}</td><td>{escape(e.name)}</td><td>{e.balance:g}</td></tr>"
        for e in store.employees())
    reqs = "".join(
        f"<tr><td>{escape(r.employee_id)}</td><td>{r.start}</td><td>{r.end}</td>"
        f"<td>{UNIT_LABELS['range' if r.start != r.end else r.unit]}</td><td>{r.days:g}</td></tr>"
        for r in store.requests())
    unit_opts = "".join(f'<option value="{k}">{v}</option>' for k, v in UNIT_LABELS.items())
    notice = ""
    if message:
        notice = f'<p class="ok" role="status">{escape(message)}</p>'
    if error:
        notice = f'<p class="err" role="alert">{escape(error)}</p>'
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8"><title>有給休暇の申請</title>
<style>body{{font-family:sans-serif;max-width:40em;margin:1em auto;padding:0 1em}}
.ok{{color:#060}}.err{{color:#b00}}table{{border-collapse:collapse}}td,th{{border:1px solid #999;padding:.2em .6em}}
label{{display:block;margin:.4em 0}}</style></head><body>
<h1>有給休暇の申請</h1><p>今日：{today}</p>{notice}
<form method="post" action="/apply">
<label>従業員 <select name="employee">{options}</select></label>
<label>単位 <select name="unit">{unit_opts}</select></label>
<label>日付（期間は開始日） <input type="date" name="start" required></label>
<label>終了日（期間のときのみ） <input type="date" name="end"></label>
<button type="submit">申請する</button></form>
<h2>残日数</h2><table><tr><th>ID</th><th>氏名</th><th>残日数</th></tr>{rows}</table>
<h2>申請一覧</h2><table><tr><th>ID</th><th>開始</th><th>終了</th><th>単位</th><th>日数</th></tr>{reqs}</table>
</body></html>"""


def handle_apply(service: LeaveService, form: dict) -> str:
    """フォーム値で申請する。成功メッセージを返し、失敗はLeaveError。"""
    def field(name):
        return (form.get(name) or [""])[0].strip()

    unit = field("unit") or "day"
    if unit not in UNIT_LABELS:
        raise LeaveError("申請の単位が不正です")
    try:
        start = date.fromisoformat(field("start"))
        end = date.fromisoformat(field("end")) if unit == "range" and field("end") else None
    except ValueError:
        raise LeaveError("日付の形式が正しくありません") from None
    if unit == "range" and end is None:
        raise LeaveError("期間の申請には終了日を指定してください")
    req = service.apply(field("employee"), start, end=end,
                        unit="day" if unit == "range" else unit)
    return f"{req.start}〜{req.end}（{req.days:g}日）を申請しました"


def make_handler(store: Store, today_fn=None):
    lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        def _service(self):
            return LeaveService(store, today=today_fn() if today_fn else None)

        def _send(self, status, body="", headers=None):
            data = body.encode("utf-8")
            self.send_response(status)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            if body:
                self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path, _, query = self.path.partition("?")
            if path != "/":
                return self._send(404, "<p>Not Found</p>")
            q = parse_qs(query)
            svc = self._service()
            with lock:
                body = render_page(store, svc.today,
                                   message=(q.get("msg") or [""])[0],
                                   error=(q.get("error") or [""])[0])
            self._send(200, body)

        def do_POST(self):
            if self.path != "/apply":
                return self._send(404, "<p>Not Found</p>")
            length = int(self.headers.get("Content-Length") or 0)
            form = parse_qs(self.rfile.read(length).decode("utf-8"))
            svc = self._service()
            try:
                with lock:
                    msg = handle_apply(svc, form)
                location = "/?" + urlencode({"msg": msg})
            except LeaveError as e:
                location = "/?" + urlencode({"error": str(e)})
            self._send(303, headers={"Location": location})

        def log_message(self, *args):
            pass

    return Handler


def demo_store() -> Store:
    store = Store()
    store.add(Employee("E001", "佐藤", 10.0))
    store.add(Employee("E002", "鈴木", 5.0))
    store.add(Employee("E003", "高橋", 0.5))
    return store


def main(argv=None):
    p = argparse.ArgumentParser(description="有給休暇の申請画面")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(demo_store()))
    print(f"http://{args.host}:{args.port}/")
    server.serve_forever()


if __name__ == "__main__":
    main()
