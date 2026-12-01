# -*- coding: utf-8 -*-
"""세션 주입 로직 검증(브라우저 없이)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from webops import session as S  # noqa: E402
from webops.guard import Guard  # noqa: E402
from webops.session import (Cookie, Injector, SessionError, SessionSpec,  # noqa: E402
                            cookies_js, _host_matches, _origin)
from tests.fakes import FakeMCP  # noqa: E402

BASE = "http://127.0.0.1:8811"
ROOT = Path(__file__).resolve().parent.parent


def spec_file(tmp_path, data, mode=0o600):
    p = tmp_path / "cookies.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    p.chmod(mode)
    return p


def test_origin_and_host_matching():
    assert _origin("http://127.0.0.1:8811/admin/orders") == "http://127.0.0.1:8811"
    assert _origin("https://admin.example.co.kr/x") == "https://admin.example.co.kr"
    assert _host_matches("admin.example.co.kr", "example.co.kr")
    assert _host_matches("example.co.kr", ".example.co.kr")
    assert not _host_matches("evil-example.co.kr", "example.co.kr")
    assert _host_matches("127.0.0.1", "")


def test_from_file_reads_cookies_and_hides_values(tmp_path):
    p = spec_file(tmp_path, {"cookies": [
        {"name": "sid", "value": "SECRET-VALUE", "domain": "127.0.0.1", "path": "/"},
        {"name": "rt", "value": "RT-SECRET", "domain": "127.0.0.1", "httpOnly": True},
    ]})
    spec = S.from_file(p)
    assert spec.mode == "cookies"
    assert [c.name for c in spec.cookies] == ["sid", "rt"]
    assert spec.cookies[1].http_only is True
    assert spec.fingerprint and len(spec.fingerprint) == 16
    blob = json.dumps(spec.describe(), ensure_ascii=False)
    assert "SECRET-VALUE" not in blob and "RT-SECRET" not in blob
    assert spec.describe()["http_only_count"] == 1
    assert spec.describe()["cookie_count"] == 2


def test_storage_state_mode(tmp_path):
    p = spec_file(tmp_path, {
        "cookies": [{"name": "sid", "value": "v", "domain": "127.0.0.1"}],
        "origins": [{"origin": BASE, "localStorage": [{"name": "token", "value": "t"}]}],
    })
    spec = S.from_file(p)
    assert spec.mode == "storage_state"
    assert spec.describe()["origins"][0]["local_storage_keys"] == ["token"]


def test_rejects_session_file_inside_repo():
    inside = ROOT / "sessions_unit_test.json"
    with pytest.raises(SessionError) as e:
        S.from_file(inside)
    assert e.value.code == "session_file_not_found"     # 없는 파일이 먼저 걸린다


def test_repo_path_guard(tmp_path):
    inside = ROOT / "cookies_unit_test.json"
    inside.write_text(json.dumps({"cookies": [{"name": "a", "value": "b"}]}), encoding="utf-8")
    try:
        with pytest.raises(SessionError) as e:
            S.from_file(inside)
        assert e.value.code == "session_in_repo"
        # 명시하면 허용한다(예: 고객이 저장소 안 경로를 지정한 경우)
        spec = S.from_file(inside, allow_in_repo=True)
        assert spec.cookies[0].name == "a"
    finally:
        inside.unlink(missing_ok=True)


def test_open_permissions_warn(tmp_path):
    p = spec_file(tmp_path, {"cookies": [{"name": "a", "value": "b"}]}, mode=0o644)
    spec = S.from_file(p)
    assert any("권한" in w for w in spec.warnings)


def test_invalid_values_and_missing_name(tmp_path):
    p = spec_file(tmp_path, {"cookies": [{"name": "a", "value": "x;y"}]})
    with pytest.raises(SessionError) as e:
        S.from_file(p)
    assert e.value.code == "session_file_invalid"
    (tmp_path / "sub").mkdir()
    p2 = spec_file(tmp_path / "sub", {"cookies": [{"name": "", "value": "x"}]})
    with pytest.raises(SessionError):
        S.from_file(p2)


def test_source_conflict(tmp_path):
    p = spec_file(tmp_path, {"cookies": [{"name": "a", "value": "b"}]})
    with pytest.raises(SessionError) as e:
        S.resolve(file=str(p), profile="/tmp/prof", env={})
    assert e.value.code == "session_source_conflict"


def test_env_cookie_string():
    spec = S.resolve(env={"WEBOPS_SESSION_COOKIES": "sid=abc; theme=dark"})
    assert [c.name for c in spec.cookies] == ["sid", "theme"]
    assert spec.source == "env"


def test_cookie_js_never_contains_http_only_cookie():
    js = cookies_js([Cookie(name="sid", value="v1")])
    assert "sid" in js and "SameSite" in js
    assert "HttpOnly" not in js


def _spec(cookies, origins=None):
    return SessionSpec(source="file", mode="cookies", path="/tmp/x.json",
                       cookies=cookies, origins=origins or [])


def test_injector_verifies_and_reports_http_only():
    fake = FakeMCP()
    fake.cookie_result = {"requested": ["sid"], "set": ["sid"], "present": ["sid", "other"]}
    spec = _spec([Cookie(name="sid", value="v", domain="127.0.0.1"),
                  Cookie(name="rt", value="r", domain="127.0.0.1", http_only=True)])
    rep = Injector(fake, spec, Guard(["127.0.0.1"]), base_url=BASE, page_id=1).apply()
    assert rep["verified"] == ["sid"]
    assert rep["http_only_skipped"] == ["rt"]
    assert rep["skipped"][0] == {"name": "rt", "reason": "http_only"}
    assert "HttpOnly" in rep["note"]
    assert fake.navigations == [BASE + "/"]


def test_injector_fails_loudly_when_cookie_not_applied():
    fake = FakeMCP()
    fake.cookie_result = {"requested": ["sid"], "set": ["sid"], "present": []}
    spec = _spec([Cookie(name="sid", value="v", domain="127.0.0.1")])
    with pytest.raises(SessionError) as e:
        Injector(fake, spec, Guard(["127.0.0.1"]), base_url=BASE, page_id=1).apply()
    assert e.value.code == "session_injection_failed"


def test_injector_skips_other_domain_cookies():
    fake = FakeMCP()
    fake.cookie_result = {"requested": ["sid"], "set": ["sid"], "present": ["sid"]}
    spec = _spec([Cookie(name="sid", value="v", domain="127.0.0.1"),
                  Cookie(name="ext", value="v", domain="other.example")])
    rep = Injector(fake, spec, Guard(["127.0.0.1"]), base_url=BASE, page_id=1).apply()
    assert {"name": "ext", "reason": "other_domain", "domain": "other.example"} in rep["skipped"]


def test_injector_sets_local_storage_for_same_origin():
    fake = FakeMCP()
    fake.cookie_result = {"requested": [], "set": [], "present": []}
    spec = _spec([], origins=[{"origin": BASE, "localStorage": [{"name": "token", "value": "t"}]}])
    rep = Injector(fake, spec, Guard(["127.0.0.1"]), base_url=BASE, page_id=1).apply()
    assert rep["local_storage_keys"] == ["k1"]
    assert rep["applied"] is True


def test_profile_spec_applies_without_injection():
    spec = S.from_profile("/tmp/webops-profile-unit")
    rep = Injector(FakeMCP(), spec, Guard(["127.0.0.1"]), base_url=BASE, page_id=1).apply()
    assert rep["mode"] == "profile" and rep["applied"] is True
    assert "프로필" in rep["note"]


def test_guard_rejects_foreign_origin_on_injection():
    from webops.guard import PolicyViolation
    spec = _spec([Cookie(name="sid", value="v")])
    with pytest.raises(PolicyViolation):
        Injector(FakeMCP(), spec, Guard(["other.host"]), base_url=BASE, page_id=1).apply()
