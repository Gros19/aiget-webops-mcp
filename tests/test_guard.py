# -*- coding: utf-8 -*-
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from webops.guard import Guard, PolicyViolation, is_login_wall  # noqa: E402


def test_host_allowlist_blocks_other_host():
    g = Guard(["127.0.0.1"])
    g.check_url("http://127.0.0.1:8811/admin/orders")
    with pytest.raises(PolicyViolation) as e:
        g.check_url("https://mail.google.com/mail/u/0")
    assert "url_host_not_allowed" in str(e.value)


def test_file_and_javascript_schemes_blocked_by_default():
    g = Guard(["127.0.0.1"])
    for url in ("file:///etc/passwd", "javascript:alert(1)", "data:text/html,hi"):
        with pytest.raises(PolicyViolation):
            g.check_url(url)


def test_file_allowed_when_scenario_asks():
    g = Guard(["127.0.0.1"], allow_file=True)
    g.check_url("file:///tmp/page.html")


def test_destructive_click_blocked_by_default():
    g = Guard(["127.0.0.1"])
    with pytest.raises(PolicyViolation) as e:
        g.check_action("click", 'button "삭제"', confirmed=False)
    assert "destructive_action_blocked" in str(e.value)


def test_destructive_click_needs_both_flag_and_confirm():
    with pytest.raises(PolicyViolation):
        Guard(["h"], allow_destructive=False).check_action("click", 'button "결제"', confirmed=True)
    with pytest.raises(PolicyViolation):
        Guard(["h"], allow_destructive=True).check_action("click", 'button "결제"', confirmed=False)
    Guard(["h"], allow_destructive=True).check_action("click", 'button "결제"', confirmed=True)


def test_normal_click_allowed():
    g = Guard(["127.0.0.1"])
    g.check_action("click", 'button "조회"', confirmed=False)
    g.check_action("fill", 'textbox "삭제 사유"', confirmed=False)
    assert g.violations == []


def test_blocked_path_fragment():
    g = Guard(["127.0.0.1"], blocked_path_fragments=["/billing/"])
    with pytest.raises(PolicyViolation):
        g.check_url("http://127.0.0.1/billing/pay")


def test_login_wall_detection():
    assert is_login_wall("http://x/login?next=/admin", "")
    assert is_login_wall("http://x/home", "비밀번호를 입력하세요\n로그인")
    assert not is_login_wall("http://x/admin/orders", "주문 관리")
