#!/usr/bin/env python3
"""로컬 데모 사이트 (표준 라이브러리만).

납품 전 시나리오 검증용으로 쓰는 '고객 관리자 페이지' 모형입니다.
실제 고객 사이트를 건드리지 않고 자동화 시나리오를 리허설하는 것이 목적입니다.

    python3 demosite/serve.py --port 8811

의도적으로 넣은 함정(시나리오·실패 분류 학습용):
  1. 목록의 첫 번째 '조회' 버튼은 display:none 인 중복 버튼이다 → 위치 기반 클릭은 어긋난다.
  2. 표의 행 순서가 매 요청마다 섞인다 → nth-child·인덱스 선택자는 재현되지 않는다.
  3. 배너·공지가 늦게 삽입되어 DOM 위치가 밀린다 → 좌표 기반 클릭이 어긋난다.
  4. `?layout=alt` 로 버튼 순서와 폼·표 위치가 뒤집힌다 → 같은 코드가 한쪽에서만 동작한다.
  5. '삭제' 버튼은 확인 대화상자를 띄우는 파괴적 동작이다 → 가드가 기본 차단한다.
  6. `/admin/protected` 는 세션이 없으면 `/login` 으로 보낸다 → 실패 분류 'login_required'.
  7. `/slow` 는 결과 요소가 2.5초 뒤에 나온다 → 짧은 대기 설정이면 'timeout'.
  8. `/admin/secure/orders` 는 **로그인 세션(쿠키)이 있어야** 열린다. 세션 쿠키는 하나는
     HttpOnly(`aiget_demo_rt`), 하나는 아니다(`aiget_demo_session`) → 페이지 JS 로 넣을 수 있는
     쿠키와 없는 쿠키의 차이를 실측으로 보여준다.
  9. `/flaky` 는 첫 요청에 503 을 주고 다음 요청부터 정상 응답한다 → 재시도가 없으면 'timeout',
     재시도·복구 가드가 있으면 같은 시나리오가 성공한다.

로그인 계정은 코드에 박지 않는다. `--user/--pass` 인자 또는 환경변수 `DEMO_USER`/`DEMO_PASS` 로 받는다
(기본값은 이 데모 전용 값이다).
"""
import argparse
import json
import os
import random
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ORDERS = [
    {"id": "20261130-0001", "customer": "가온상회", "status": "배송중", "amount": 31000, "date": "2026-11-30"},
    {"id": "20261130-0002", "customer": "누리물산", "status": "결제완료", "amount": 128000, "date": "2026-11-30"},
    {"id": "20261129-0007", "customer": "다온테크", "status": "배송완료", "amount": 8500, "date": "2026-11-29"},
    {"id": "20261129-0008", "customer": "라온상사", "status": "취소", "amount": 44000, "date": "2026-11-29"},
    {"id": "20261128-0012", "customer": "마루유통", "status": "배송완료", "amount": 12000, "date": "2026-11-28"},
    {"id": "20261128-0013", "customer": "바른식품", "status": "결제완료", "amount": 66000, "date": "2026-11-28"},
    {"id": "20261127-0003", "customer": "사나래", "status": "배송중", "amount": 23900, "date": "2026-11-27"},
    {"id": "20261127-0004", "customer": "아라상회", "status": "배송완료", "amount": 51000, "date": "2026-11-27"},
    {"id": "20261126-0009", "customer": "자연농원", "status": "결제완료", "amount": 97000, "date": "2026-11-26"},
    {"id": "20261126-0010", "customer": "차오름", "status": "취소", "amount": 15000, "date": "2026-11-26"},
    {"id": "20261125-0005", "customer": "카라반커피", "status": "배송완료", "amount": 34500, "date": "2026-11-25"},
    {"id": "20261125-0006", "customer": "타래공방", "status": "배송중", "amount": 78000, "date": "2026-11-25"},
]

SALES = [
    ("2026-08", 4120000, 318), ("2026-09", 5230000, 402), ("2026-10", 4860000, 377),
    ("2026-11", 6310000, 455),
]
CHANNELS = [
    ("검색", "41.5%", 2610000), ("직접", "23.8%", 1502000),
    ("SNS", "19.3%", 1218000), ("제휴", "15.4%", 980000),
]

POSTS: dict[str, dict] = {}
_counter = {"n": 0}

#: 로그인 계정(데모 전용 기본값). 배포 시 --user/--pass 또는 DEMO_USER/DEMO_PASS 로 바꾼다.
CREDS = {"user": os.environ.get("DEMO_USER", "aiget-demo"),
         "pass": os.environ.get("DEMO_PASS", "demo-only-pass")}

#: 발급된 세션 토큰 → {user, exp}. 메모리 저장(서버 재시작 시 소멸).
SESSIONS: dict[str, dict] = {}

#: /flaky 요청 카운터(key 별)
FLAKY: dict[str, int] = {}

SESSION_COOKIE = "aiget_demo_session"
REFRESH_COOKIE = "aiget_demo_rt"
SESSION_TTL = 8 * 3600

_nav_tail = (' · <a href="/admin/secure/orders">권한 필요 주문 조회</a> · '
             '<a href="/login">로그인</a>')


def set_credentials(user: str, password: str) -> None:
    CREDS["user"] = user
    CREDS["pass"] = password


def _won(v):
    return f"{v:,}원"


NAV = ('<nav><a href="/">홈</a> · <a href="/admin/orders">주문 관리</a> · '
       '<a href="/blog/new">글쓰기</a> · <a href="/report">리포트</a>' + _nav_tail + '</nav>')

HEAD = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>__TITLE__</title>
<style>
 body{font-family:system-ui,sans-serif;margin:24px;max-width:960px}
 table{border-collapse:collapse;width:100%;margin-top:12px}
 th,td{border:1px solid #ccc;padding:6px 8px;font-size:14px;text-align:left}
 th{background:#f2f2f2}
 .hidden-dup{display:none}
 #banner{margin-top:12px;padding:8px;background:#eef;display:none}
 textarea{width:100%;height:120px}
 #session-user{padding:6px 8px;background:#eef7ee;border:1px solid #cde}
</style></head><body>
__NAV__
"""


def _search_form(reverse: bool = False) -> str:
    search = '<button type="button" id="search" onclick="doSearch()">조회</button>'
    reset = '<button type="button" onclick="doReset()">초기화</button>'
    buttons = f"{reset}\n    {search}" if reverse else f"{search}\n    {reset}"
    return f"""<form id="f" onsubmit="return false">
  <p>
    <button type="button" class="hidden-dup" onclick="void 0">조회</button>
    <label for="q">주문번호</label>
    <input id="q" aria-label="주문번호" placeholder="20261130-0001">
    <label for="status">상태</label>
    <select id="status" aria-label="상태">
      <option value="">전체</option><option value="결제완료">결제완료</option>
      <option value="배송중">배송중</option><option value="배송완료">배송완료</option>
      <option value="취소">취소</option>
    </select>
    {buttons}
  </p>
</form>"""


def _table_block(rows_html: str) -> str:
    return f"""<p id="summary" role="status">총 12건</p>
<table id="orders">
 <caption>주문 목록</caption>
 <thead><tr><th>주문번호</th><th>고객</th><th>상태</th><th>금액</th><th>일자</th><th>작업</th></tr></thead>
 <tbody>
 {rows_html}
 </tbody>
</table>"""


def _rows_html(seed: int) -> str:
    items = list(ORDERS)
    random.Random(seed).shuffle(items)
    out = []
    for o in items:
        out.append(
            f'<tr><td><a href="/admin/orders/{o["id"]}">{o["id"]}</a></td>'
            f'<td>{o["customer"]}</td><td>{o["status"]}</td>'
            f'<td>{_won(o["amount"])}</td><td>{o["date"]}</td>'
            f'<td><button type="button" onclick="del(\'{o["id"]}\')">삭제</button></td></tr>'
        )
    return "\n ".join(out)


SCRIPT = """<script>
 const ALL = __DATA__;
 function render(list){
   const tb=document.querySelector('#orders tbody');
   tb.innerHTML=list.map(o=>`<tr>
     <td><a href="/admin/orders/${o.id}">${o.id}</a></td><td>${o.customer}</td>
     <td>${o.status}</td><td>${o.amount.toLocaleString('ko-KR')}원</td><td>${o.date}</td>
     <td><button type="button" onclick="del('${o.id}')">삭제</button></td></tr>`).join('');
   document.getElementById('summary').textContent='총 '+list.length+'건';
 }
 function doSearch(){
   const q=document.getElementById('q').value.trim();
   const st=document.getElementById('status').value;
   render(ALL.filter(o=>(!q||o.id.includes(q))&&(!st||o.status===st)));
 }
 function doReset(){document.getElementById('q').value='';document.getElementById('status').value='';render(ALL);}
 function del(id){ if(confirm(id+' 주문을 삭제할까요?')) { alert('삭제 요청 접수'); } }
 window.addEventListener('load',()=>{ setTimeout(()=>{
   const b=document.createElement('div');b.textContent='공지: 12월 1일 배송 지연';b.id='late';
   b.setAttribute('role','note');
   document.body.insertBefore(b,document.querySelector('#f')||document.body.firstChild);
 },350); });
</script>"""


def orders_html(seed: int = 1, layout: str = "std", user: str = "") -> str:
    rows = _rows_html(seed)
    form = _search_form(reverse=(layout == "alt"))
    table = _table_block(rows)
    banner = '<div id="banner">이벤트 배너 — DOM이 늦게 삽입됩니다</div>'
    if layout == "alt":
        body = f"{table}\n{banner}\n<div class=\"wrap\">{form}</div>"
    else:
        body = f"{banner}\n{form}\n{table}"
    data = json.dumps(ORDERS, ensure_ascii=False)
    html = HEAD.replace("__TITLE__", "주문 관리 · aiget 데모").replace("__NAV__", NAV)
    who = (f'<p id="session-user" role="status">로그인 사용자: {user} · '
           f'<a href="/logout">로그아웃</a></p>\n') if user else ""
    return html + f"<h1>주문 관리</h1>\n{who}{body}\n" + SCRIPT.replace("__DATA__", data) + "</body></html>"


BLOG_NEW = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>글쓰기 · aiget 데모</title>
<style>body{font-family:system-ui,sans-serif;margin:24px;max-width:760px}
textarea{width:100%;height:120px}</style></head><body>
<nav><a href="/">홈</a> · <a href="/admin/orders">주문 관리</a> · <a href="/blog/new">글쓰기</a> · <a href="/report">리포트</a></nav>
<h1>글쓰기</h1>
<p><label for="title">제목</label><br><input id="title" aria-label="제목" style="width:100%"></p>
<p><label for="body">본문</label><br><textarea id="body" aria-label="본문"></textarea></p>
<p><button type="button" id="publish" onclick="publish()">발행</button>
<button type="button" onclick="document.getElementById('title').value='';document.getElementById('body').value=''">지우기</button></p>
<div id="result" role="status" aria-live="polite"></div>
<script>
async function publish(){
  const title=document.getElementById('title').value.trim();
  const body=document.getElementById('body').value.trim();
  const out=document.getElementById('result');
  if(!title){out.textContent='제목을 입력하세요';return;}
  const r=await fetch('/api/posts',{method:'POST',headers:{'content-type':'application/json'},
    body:JSON.stringify({title,body})});
  const j=await r.json();
  out.innerHTML='발행 완료 · <a id="pub-link" href="'+j.url+'">공개 URL 보기</a>';
}
</script></body></html>"""

REPORT_TMPL = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>리포트 · aiget 데모</title>
<style>body{font-family:system-ui,sans-serif;margin:24px;max-width:900px}
table{border-collapse:collapse;margin:8px 0 24px}th,td{border:1px solid #ccc;padding:6px 10px}
th{background:#f2f2f2}</style></head><body>
<nav><a href="/">홈</a> · <a href="/admin/orders">주문 관리</a> · <a href="/blog/new">글쓰기</a> · <a href="/report">리포트</a></nav>
<h1>월간 리포트</h1>
<h2>월별 매출</h2>
<table id="sales"><thead><tr><th>월</th><th>매출</th><th>주문수</th></tr></thead><tbody>
__SALES__
</tbody></table>
<h2>채널별 성과</h2>
<table id="channels"><thead><tr><th>채널</th><th>전환율</th><th>매출</th></tr></thead><tbody>
__CHANNELS__
</tbody></table>
<p id="note">집계 기준: 2026-11-30 마감, 부가세 제외</p>
</body></html>"""

LOGIN = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>로그인</title>
<style>body{font-family:system-ui,sans-serif;margin:40px;max-width:420px}
.error{color:#a00}</style></head><body>
<h1>로그인</h1>
<p>관리자 페이지는 로그인이 필요합니다.</p>
<form method="post" action="/login">
  <input type="hidden" name="next" value="__NEXT__">
  <p><label for="uid">아이디</label><br><input id="uid" name="uid" aria-label="아이디" autocomplete="username"></p>
  <p><label for="pw">비밀번호</label><br><input id="pw" name="pw" type="password" aria-label="비밀번호" autocomplete="current-password"></p>
  <p><button type="submit">로그인</button></p>
  <p id="login-error" role="alert" class="error">__ERROR__</p>
</form>
</body></html>"""

SLOW = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>지연 페이지</title></head><body>
<h1>정산 집계</h1>
<p id="state" role="status">집계 중입니다…</p>
<div id="result"></div>
<script>
setTimeout(()=>{ document.getElementById('state').textContent='집계 완료';
  document.getElementById('result').innerHTML='<table id="settle"><tr><th>구분</th><th>건수</th></tr>'+
  '<tr><td>정상</td><td>128</td></tr><tr><td>보류</td><td>4</td></tr></table>'; }, __DELAY__);
</script></body></html>"""

FLAKY_BUSY = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>일시 오류</title></head><body>
<h1>정산 집계</h1>
<p id="state" role="status">일시 오류(503) — 잠시 후 다시 요청하세요</p>
</body></html>"""

FLAKY_OK = """<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>정산 집계</title></head><body>
<h1>정산 집계</h1>
<p id="state" role="status">집계 완료</p>
<table id="settle"><thead><tr><th>구분</th><th>건수</th></tr></thead><tbody>
<tr><td>정상</td><td>128</td></tr><tr><td>보류</td><td>4</td></tr>
</tbody></table>
</body></html>"""


def report_html():
    sales = "".join(f"<tr><td>{m}</td><td>{_won(v)}</td><td>{c}</td></tr>" for m, v, c in SALES)
    ch = "".join(f"<tr><td>{n}</td><td>{r}</td><td>{_won(v)}</td></tr>" for n, r, v in CHANNELS)
    return REPORT_TMPL.replace("__SALES__", sales).replace("__CHANNELS__", ch)


def login_html(next_path: str = "/admin/secure/orders", error: str = "") -> str:
    safe_next = next_path if next_path.startswith("/") else "/admin/secure/orders"
    return LOGIN.replace("__NEXT__", safe_next).replace("__ERROR__", error)


# ------------------------------------------------------------------ 세션
def make_session(user: str) -> tuple[str, str]:
    token = secrets.token_urlsafe(18)
    SESSIONS[token] = {"user": user, "exp": time.time() + SESSION_TTL}
    return token, secrets.token_urlsafe(12)


def valid_session(token: str | None) -> dict | None:
    s = SESSIONS.get(token or "")
    if not s or s["exp"] < time.time():
        return None
    return s


def session_cookies(token: str, refresh: str) -> list[str]:
    """세션 쿠키 2종. 첫 번째는 JS 로 읽을 수 있고, 두 번째(HttpOnly)는 읽을 수 없다."""
    return [
        f"{SESSION_COOKIE}={token}; Path=/; Max-Age={SESSION_TTL}; SameSite=Lax",
        f"{REFRESH_COOKIE}={refresh}; Path=/; Max-Age={30 * 24 * 3600}; HttpOnly; SameSite=Lax",
    ]


class Handler(BaseHTTPRequestHandler):
    server_version = "aiget-demo/1.1"

    def log_message(self, *a):
        pass

    # ---------------------------------------------------------------- 응답
    def _send(self, code, body, ctype="text/html; charset=utf-8", extra=None, cookies=None):
        raw = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        for c in (cookies or []):
            self.send_header("Set-Cookie", c)
        self.end_headers()
        self.wfile.write(raw)

    def _cookies(self) -> dict:
        raw = self.headers.get("Cookie") or ""
        out = {}
        for part in raw.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                out[k.strip()] = v.strip()
        return out

    def _session(self) -> dict | None:
        return valid_session(self._cookies().get(SESSION_COOKIE))

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        u = urlparse(self.path)
        p, q = u.path, parse_qs(u.query)
        if p == "/":
            links = "".join(f'<li><a href="{h}">{t}</a></li>' for h, t in [
                ("/admin/orders", "관리자 주문 조회"), ("/admin/orders?layout=alt", "관리자 주문 조회(구조 변경본)"),
                ("/admin/secure/orders", "권한 필요 주문 조회(로그인)"),
                ("/blog/new", "글 발행"), ("/report", "표 추출 리포트"),
                ("/admin/protected", "권한 필요 페이지"), ("/slow", "지연 페이지"),
                ("/flaky?key=demo", "일시 오류 페이지")])
            self._send(200, f"<!doctype html><html lang='ko'><meta charset='utf-8'>"
                            f"<title>aiget 데모</title><h1>aiget 웹 자동화 데모</h1><ul>{links}</ul></html>")
        elif p == "/admin/orders":
            layout = (q.get("layout") or ["std"])[0]
            seed = int((q.get("seed") or ["1"])[0])
            self._send(200, orders_html(seed=seed, layout=layout))
        elif p == "/admin/secure/orders":
            sess = self._session()
            if not sess:
                self._send(302, "", extra={"Location": "/login?next=/admin/secure/orders"})
                return
            layout = (q.get("layout") or ["std"])[0]
            seed = int((q.get("seed") or ["1"])[0])
            self._send(200, orders_html(seed=seed, layout=layout, user=sess["user"]))
        elif p == "/api/session":
            sess = self._session()
            self._send(200, json.dumps({"authenticated": bool(sess),
                                        "user": (sess or {}).get("user")},
                                       ensure_ascii=False), "application/json; charset=utf-8")
        elif p == "/logout":
            self._send(303, "", extra={"Location": "/login"},
                       cookies=[f"{SESSION_COOKIE}=; Path=/; Max-Age=0",
                                f"{REFRESH_COOKIE}=; Path=/; Max-Age=0; HttpOnly"])
        elif p == "/admin/protected":
            self._send(302, "", extra={"Location": "/login?next=/admin/protected"})
        elif p.startswith("/admin/orders/"):
            oid = p.rsplit("/", 1)[-1]
            o = next((x for x in ORDERS if x["id"] == oid), None)
            if not o:
                self._send(404, "<h1>404 주문 없음</h1>")
                return
            self._send(200, f"<!doctype html><html lang='ko'><meta charset='utf-8'>"
                            f"<title>{oid}</title><h1>주문 {oid}</h1>"
                            f"<dl><dt>고객</dt><dd>{o['customer']}</dd><dt>상태</dt><dd>{o['status']}</dd>"
                            f"<dt>금액</dt><dd>{_won(o['amount'])}</dd><dt>일자</dt><dd>{o['date']}</dd></dl>")
        elif p == "/blog/new":
            self._send(200, BLOG_NEW)
        elif p.startswith("/blog/"):
            slug = p.rsplit("/", 1)[-1]
            post = POSTS.get(slug)
            if not post:
                self._send(404, "<h1>404 글 없음</h1>")
                return
            self._send(200, f"<!doctype html><html lang='ko'><meta charset='utf-8'>"
                            f"<title>{post['title']}</title><h1>{post['title']}</h1><p>{post['body']}</p>")
        elif p == "/report":
            self._send(200, report_html())
        elif p == "/login":
            nxt = (q.get("next") or ["/admin/secure/orders"])[0]
            self._send(200, login_html(nxt))
        elif p == "/slow":
            delay = int((q.get("delay") or ["2500"])[0])
            self._send(200, SLOW.replace("__DELAY__", str(delay)))
        elif p == "/flaky":
            key = (q.get("key") or ["default"])[0]
            fail = int((q.get("fail") or ["1"])[0])
            always = (q.get("always") or ["0"])[0] == "1"
            n = FLAKY.get(key, 0) + 1
            FLAKY[key] = n
            if always or n <= fail:
                self._send(503, FLAKY_BUSY)
            else:
                self._send(200, FLAKY_OK)
        elif p == "/healthz":
            self._send(200, "ok", "text/plain; charset=utf-8")
        else:
            self._send(404, "<h1>404</h1>")

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("content-length") or 0)
        raw = self.rfile.read(n) if n else b""
        if u.path == "/api/posts":
            try:
                data = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                self._send(400, json.dumps({"error": "bad json"}), "application/json")
                return
            _counter["n"] += 1
            slug = f"post-{_counter['n']:04d}"
            POSTS[slug] = {"title": data.get("title", ""), "body": data.get("body", "")}
            self._send(201, json.dumps({"slug": slug, "url": f"/blog/{slug}"}, ensure_ascii=False),
                       "application/json; charset=utf-8")
            return

        if u.path in ("/login", "/api/session"):
            as_json = u.path == "/api/session" or "application/json" in (self.headers.get("Content-Type") or "")
            if as_json:
                try:
                    data = json.loads(raw.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    self._send(400, json.dumps({"ok": False, "error": "bad json"}),
                               "application/json; charset=utf-8")
                    return
                uid, pw = data.get("user") or data.get("uid") or "", data.get("password") or data.get("pw") or ""
                nxt = data.get("next") or "/admin/secure/orders"
                error_body = "application/json; charset=utf-8"
                ok_payload = lambda usr: json.dumps({"ok": True, "user": usr}, ensure_ascii=False)
                bad_payload = json.dumps({"ok": False, "error": "아이디 또는 비밀번호가 다르다"},
                                         ensure_ascii=False)
            else:
                form = {k: v[0] for k, v in parse_qs(raw.decode("utf-8")).items()}
                uid, pw = form.get("uid", ""), form.get("pw", "")
                nxt = form.get("next") or "/admin/secure/orders"
                error_body = "text/html; charset=utf-8"
                ok_payload = None
                bad_payload = None

            if uid == CREDS["user"] and pw == CREDS["pass"]:
                token, refresh = make_session(uid)
                ck = session_cookies(token, refresh)
                if as_json:
                    self._send(200, ok_payload(uid), error_body, cookies=ck)
                else:
                    self._send(303, "", extra={"Location": nxt if nxt.startswith("/") else "/admin/secure/orders"},
                               cookies=ck)
            else:
                if as_json:
                    self._send(401, bad_payload, error_body)
                else:
                    self._send(401, login_html(nxt, "아이디 또는 비밀번호가 다르다."), error_body)
            return

        self._send(404, "{}", "application/json")


def make_server(host="127.0.0.1", port=8811):
    return ThreadingHTTPServer((host, port), Handler)


def serve_in_thread(host="127.0.0.1", port=0):
    """테스트·E2E 용: 백그라운드 스레드로 띄우고 (server, base_url) 반환."""
    srv = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://{host}:{srv.server_address[1]}"


def main():
    global CREDS
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8811)
    ap.add_argument("--user", default=CREDS["user"], help="데모 로그인 계정(기본: 환경변수 DEMO_USER)")
    ap.add_argument("--pass", dest="password", default=CREDS["pass"],
                    help="데모 로그인 비밀번호(기본: 환경변수 DEMO_PASS)")
    a = ap.parse_args()
    set_credentials(a.user, a.password)
    srv = make_server(a.host, a.port)
    print(f"데모 사이트: http://{a.host}:{a.port}  (Ctrl+C 로 종료)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
