# -*- coding: utf-8 -*-
"""실행 결과를 사람이 읽는 Markdown 리포트로 만든다.

원칙: 잰 값만 쓴다. 실패하면 실패라고 쓰고, 숫자가 없으면 비운다.
"""
from __future__ import annotations

from .runner import RunResult

ACTION_KO = {
    "goto": "이동", "wait_text": "문구 대기", "fill": "입력", "click": "클릭",
    "press": "키 입력", "extract_table": "표 추출", "text": "텍스트 읽기",
    "capture_link": "링크 확인", "assert": "판정", "http_check": "HTTP 확인",
    "screenshot": "스크린샷", "sleep": "대기",
}
CODE_KO = {
    "element_not_found": "요소를 찾지 못함(구조 변경·선택자 불일치)",
    "timeout": "제한 시간 초과(느린 화면·로딩 지연)",
    "login_required": "로그인 화면으로 이동(세션 없음·만료)",
    "assertion_failed": "판정 불일치(값이 기대와 다름)",
    "policy_blocked": "정책 차단(호스트 허용목록·파괴적 동작)",
    "tool_error": "도구 실행 오류",
    "http_error": "HTTP 응답 오류",
    "session_file_not_found": "세션 파일 없음",
    "session_file_invalid": "세션 파일 형식 오류",
    "session_in_repo": "세션 파일이 저장소 안에 있음(거부)",
    "session_injection_failed": "세션 주입 실패(HttpOnly·SameSite 등)",
    "session_source_conflict": "세션 경로를 둘 이상 지정",
}


def _ms(v: int | None) -> str:
    return "-" if v is None else f"{v:,}"


def render(r: RunResult, recipe: dict | None = None) -> str:
    ok = r.status == "ok"
    lines: list[str] = []
    lines.append(f"# {r.title or r.recipe_id} — 실행 리포트")
    lines.append("")
    lines.append(f"- 시나리오 ID: `{r.recipe_id}`")
    lines.append(f"- 실행 시각: {r.started_at}")
    lines.append(f"- 대상: {r.base_url}")
    lines.append(f"- 결과: **{'성공' if ok else '실패'}** · 총 소요 **{_ms(r.total_ms)}ms** "
                 f"· 단계 {len(r.steps)}개 · MCP 호출 {r.mcp.get('calls', 0)}회")
    if r.page.get("url"):
        lines.append(f"- 최종 페이지: {r.page.get('title', '')} — {r.page.get('url', '')}")
    lines.append(f"- 시도: {len(r.attempts) or 1}회" + (" · **재시도로 복구**" if r.recovered else ""))
    if r.session:
        s = r.session
        lines.append(f"- 세션: {s.get('mode')} ({s.get('source')}) · 쿠키 {s.get('cookie_count', 0)}개 중 "
                     f"검증 {len(s.get('verified') or [])}개 · HttpOnly {s.get('http_only_count', 0)}개")
    lines.append("")

    # 1) 요약표
    lines.append("## 1. 단계 요약")
    lines.append("")
    lines.append("| # | 동작 | 대상 | 소요(ms) | 결과 |")
    lines.append("|---|---|---|---:|---|")
    for s in r.steps:
        mark = "✅" if s.status == "ok" else ("⛔" if s.status == "blocked" else "❌")
        target = (s.target or "").replace("|", "/")
        lines.append(f"| {s.idx} | {ACTION_KO.get(s.action, s.action)} | {target} | {s.ms} | {mark} {s.detail[:80]} |")
    lines.append("")

    # 2) 추출 결과
    if r.tables:
        lines.append("## 2. 추출 결과")
        lines.append("")
        for name, rows in r.tables.items():
            body = rows[1:] if rows else []
            lines.append(f"### `{name}` — {len(body)}행 × {len(rows[0]) if rows else 0}열")
            lines.append("")
            head = rows[:4] if rows else []
            if head:
                lines.append("| " + " | ".join(head[0]) + " |")
                lines.append("|" + "---|" * len(head[0]))
                for row in head[1:]:
                    lines.append("| " + " | ".join(row) + " |")
                if len(rows) > 4:
                    lines.append(f"| … (이하 {len(rows) - 4}행 생략) |" + " |" * (len(rows[0]) - 1))
                lines.append("")
            lines.append(f"- 파일: `{name}.csv` (UTF-8 BOM, Excel 호환) · `{name}.json`")
            lines.append("")

    # 3) 판정
    if r.assertions:
        lines.append("## 3. 판정")
        lines.append("")
        lines.append("| 종류 | 대상 | 기대 | 관측 | 결과 |")
        lines.append("|---|---|---|---|---|")
        for a in r.assertions:
            obs = str(a.get("observed"))
            if len(obs) > 60:
                obs = obs[:57] + "…"
            lines.append(f"| {a['kind']} | {a.get('name', '')} | {a.get('expected')} | "
                         f"{obs} | {'✅' if a['ok'] else '❌'} |")
        lines.append("")

    # 4) 증빙
    if r.evidence:
        lines.append("## 4. 증빙(스크린샷)")
        lines.append("")
        lines.append("| # | 라벨 | 파일 | 크기(B) | SHA-256 앞 16자 |")
        lines.append("|---|---|---|---:|---|")
        for i, e in enumerate(r.evidence, start=1):
            lines.append(f"| {i} | {e['label']} | `{e['file']}` | {e['bytes']:,} | `{e['sha256'][:16]}` |")
        lines.append("")

    # 5) 실패
    lines.append("## 5. 실패 · 차단")
    lines.append("")
    if r.failures:
        lines.append("| 코드 | 단계 | 내용 |")
        lines.append("|---|---|---|")
        for f in r.failures:
            msg = str(f.get("message", "")).replace("|", "/")[:220]
            lines.append(f"| `{f.get('code')}` | {f.get('step', '-')} | "
                         f"{CODE_KO.get(f.get('code'), '')} — {msg} |")
    else:
        lines.append("없음.")
    lines.append("")

    # 5-1) 재시도 · 세션
    if len(r.attempts) > 1:
        lines.append("## 5-1. 재시도 기록")
        lines.append("")
        lines.append("| 시도 | 결과 | 소요(ms) | 단계 성공/전체 | 실패 분류 | 다음 동작 |")
        lines.append("|---|---|---:|---|---|---|")
        for a in r.attempts:
            lines.append(f"| {a['attempt']} | {'✅' if a['status'] == 'ok' else '❌'} | {a['total_ms']:,} | "
                         f"{a.get('steps_ok', 0)}/{a.get('steps', 0)} | "
                         f"{', '.join(a.get('codes') or []) or '-'} | {a.get('retry_decision', '-')} |")
        lines.append("")
    if r.session and r.session.get("cookies"):
        lines.append("## 5-2. 세션 주입 상세(값 제외)")
        lines.append("")
        lines.append("| 쿠키 | domain | HttpOnly | 주입 |")
        lines.append("|---|---|---|---|")
        skipped = {s["name"]: s["reason"] for s in (r.session.get("skipped") or [])}
        verified = set(r.session.get("verified") or [])
        for c in r.session["cookies"]:
            state = "검증됨" if c["name"] in verified else skipped.get(c["name"], "-")
            lines.append(f"| `{c['name']}` | {c.get('domain') or '-'} | "
                         f"{'예' if c.get('http_only') else '아니오'} | {state} |")
        lines.append("")
        if r.session.get("note"):
            lines.append(f"> {r.session['note']}")
            lines.append("")

    # 6) 환경
    lines.append("## 6. 실행 환경")
    lines.append("")
    srv = r.mcp.get("server") or {}
    lines.append(f"- chrome-devtools-mcp: `{srv.get('name', '')}` {srv.get('version', '')} "
                 f"(프로토콜 {r.mcp.get('protocol', '') or '-'})")
    st = r.mcp.get("server_startup") or {}
    if st.get("charged"):
        lines.append(f"- 서버 기동(이 시나리오가 부담) {st.get('spawn_s', 0)}s · initialize {st.get('init_s', 0)}s "
                     f"· tools/list {st.get('tools_list_s', 0)}s")
    elif st.get("reused"):
        lines.append("- 서버 기동: **재사용**(같은 프로세스에서 앞선 시나리오가 이미 기동) · 고정비 0ms")
    lines.append(f"- viewport {r.env.get('viewport')} · 격리 프로필 {r.env.get('isolated_profile')}")
    if r.env.get("allowed_patterns"):
        lines.append(f"- 허용 URL 패턴: `{', '.join(r.env['allowed_patterns'])}`")
    if r.env.get("blocked_patterns"):
        lines.append(f"- 차단 URL 패턴: `{', '.join(r.env['blocked_patterns'])}`")
    pol = r.mcp.get("stdout_pollution") or {}
    if pol.get("count"):
        lines.append(f"- **stdout 오염 {pol['count']}줄**(LOG-01) — 예: `{pol.get('first', '')[:80]}`"
                     " · 서버 로그는 stderr 로 보내야 한다")
    else:
        lines.append("- stdout 청결: 비-JSON 줄 0(LOG-01)")
    lines.append(f"- 파괴적 동작 허용: {r.env.get('allow_destructive')}")
    per_tool = (r.mcp.get("by_tool") or {})
    lines.append("")

    # 7) 재현
    lines.append("## 7. 재현 명령")
    lines.append("")
    lines.append("```bash")
    lines.append(f"python3 -m webops run {r.recipe_file or 'recipes/' + r.recipe_id + '.json'} "
                 f"--base-url {r.base_url} --out runs/{r.recipe_id}")
    lines.append("```")
    lines.append("")
    lines.append("> 이 리포트의 숫자는 위 실행 1회의 실측값이다. 네트워크·장비·페이지 상태에 따라 달라진다.")
    return "\n".join(lines)
