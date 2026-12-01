# -*- coding: utf-8 -*-
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from webops.snapshot import Snapshot, page_id_from  # noqa: E402
from tests.fakes import SNAPSHOT_ADMIN  # noqa: E402


@pytest.fixture()
def snap():
    return Snapshot(SNAPSHOT_ADMIN)


def test_parses_tree_and_attributes(snap):
    assert snap.title == "주문 관리 · aiget 데모"
    assert snap.url.endswith("/admin/orders")
    assert len(snap.nodes) == 16
    combo = snap.by_uid["1_18"]
    assert combo.role == "combobox"
    assert combo.attrs["value"] == "전체"
    assert combo.attrs["haspopup"] == "menu"
    # 부모·자식
    assert combo.parent.uid == "1_10"
    assert [c.uid for c in combo.children] == ["1_19", "1_20"]


def test_text_node_without_role(snap):
    node = snap.by_uid["1_27"]
    assert node.role == ""
    assert node.name == "총 1건"
    assert node.label() == 'text "총 1건"'


def test_find_by_role_and_name(snap):
    hits = snap.find("button", "조회", exact=True)
    assert [h.uid for h in hits] == ["1_24"]
    # 부분 일치
    assert [h.uid for h in snap.find("button", "초기")] == ["1_25"]
    # 없는 이름
    assert snap.pick("button", "저장") is None


def test_alias_and_index(snap):
    assert [h.uid for h in snap.find("input", "주문번호")] == ["1_16"]
    assert [h.uid for h in snap.find("select", "상태")] == ["1_18"]
    buttons = snap.find("button")
    assert [b.uid for b in buttons] == ["1_24", "1_25", "1_41"]
    assert snap.pick("button", None, index=1).uid == "1_25"
    assert snap.pick("button", None, index=9) is None


def test_regex_and_exact_flag(snap):
    assert [h.uid for h in snap.find("button", "^조", regex=True)] == ["1_24"]
    assert snap.find("button", "조", exact=True) == []


def test_to_dict_roundtrip(snap):
    d = snap.to_dict()
    assert d["role"] == "RootWebArea"
    assert any(c["role"] == "form" for c in d["children"])


def test_page_id_from_list_pages():
    assert page_id_from("## Pages\n1: about:blank [selected]") == 1
    assert page_id_from("## Pages\n2: 주문 관리\n3: 리포트 [selected]") == 2
    assert page_id_from("no pages") is None
