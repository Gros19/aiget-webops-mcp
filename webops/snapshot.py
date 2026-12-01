# -*- coding: utf-8 -*-
"""접근성 트리 스냅샷(take_snapshot)을 구조로 바꾸는 파서.

take_snapshot 은 아래 형식의 평문을 돌려준다(들여쓰기 2칸 = 깊이 1).

    ## Latest page snapshot
    uid=1_0 RootWebArea "주문 관리 · aiget 데모" url="http://127.0.0.1:8811/admin/orders"
      uid=1_1 heading "주문 관리" level="1"
      uid=1_18 combobox "상태" expandable haspopup="menu" value="전체"
        uid=1_19 option "전체" selected
      uid=1_27 "총 12건"

역할(role)이 생략된 텍스트 노드(`uid=1_27 "총 12건"`)도 있어서 role 은 선택 항목이다.

왜 이 파서가 필요한가
  좌표·CSS 위치가 아니라 **역할과 이름**으로 요소를 지목하기 위해서다. 페이지 구조가
  조금 바뀌어도(배너 삽입, 버튼 순서 변경) 역할·이름은 그대로라 시나리오가 살아남는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_LINE = re.compile(
    r"^(?P<indent> *)uid=(?P<uid>\S+)"
    r"(?:\s+(?P<role>[A-Za-z][A-Za-z0-9_-]*)(?![=]))?"
    r'(?:\s+"(?P<name>(?:[^"\\]|\\.)*)")?'
    r"(?P<rest>.*)$"
)
_KV = re.compile(r'([A-Za-z][\w-]*)=(?:"((?:[^"\\]|\\.)*)"|(\S+))')
_FLAG = re.compile(r"(?<![=\w])([A-Za-z][\w-]*)(?![=\w])")

#: 이름으로 지목할 때 관용적으로 쓰는 역할 별칭
ROLE_ALIASES = {
    "input": {"textbox", "searchbox"},
    "select": {"combobox", "listbox"},
    "dropdown": {"combobox"},
    "text": {""},
}


@dataclass
class Node:
    uid: str
    role: str
    name: str
    depth: int
    attrs: dict = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)
    parent: "Node | None" = None

    @property
    def url(self) -> str:
        return self.attrs.get("url", "")

    def label(self) -> str:
        parts = [self.role or "text"]
        if self.name:
            parts.append(f'"{self.name}"')
        return " ".join(parts)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def text(self) -> str:
        if self.name:
            return self.name
        return " ".join(c.name for c in self.children if c.name)

    def to_dict(self) -> dict:
        d = {"role": self.role, "name": self.name, "uid": self.uid}
        if self.attrs:
            d["attrs"] = self.attrs
        if self.children:
            d["children"] = [c.to_dict() for c in self.children]
        return d


class Snapshot:
    """파싱된 접근성 스냅샷."""

    def __init__(self, text: str):
        self.text = text
        self.nodes: list[Node] = []
        self.root: Node | None = None
        self.by_uid: dict[str, Node] = {}
        self._parse()

    # ------------------------------------------------------------- 파싱
    def _parse(self) -> None:
        stack: list[Node] = []
        for raw in self.text.splitlines():
            line = raw.rstrip()
            if not line or line.startswith("##"):
                continue
            m = _LINE.match(line)
            if not m:
                continue
            depth = len(m.group("indent")) // 2
            rest = m.group("rest") or ""
            node = Node(
                uid=m.group("uid"),
                role=(m.group("role") or "").strip(),
                name=_unescape(m.group("name") or ""),
                depth=depth,
                attrs=_parse_attrs(rest),
            )
            while stack and stack[-1].depth >= depth:
                stack.pop()
            if stack:
                node.parent = stack[-1]
                stack[-1].children.append(node)
            elif self.root is None:
                self.root = node
            stack.append(node)
            self.nodes.append(node)
            self.by_uid[node.uid] = node

    # ------------------------------------------------------------- 조회
    @property
    def title(self) -> str:
        return self.root.name if self.root else ""

    @property
    def url(self) -> str:
        return self.root.url if self.root else ""

    def find(
        self,
        role: str | None = None,
        name: str | None = None,
        *,
        exact: bool = False,
        regex: bool = False,
        index: int | None = None,
    ) -> list[Node]:
        roles = None
        if role:
            role = role.strip().lower()
            roles = ROLE_ALIASES.get(role, {role})
        matcher = None
        if name is not None:
            if regex:
                pat = re.compile(name)
                matcher = lambda s, p=pat: bool(p.search(s))  # noqa: E731
            elif exact:
                matcher = lambda s, n=name: s == n  # noqa: E731
            else:
                matcher = lambda s, n=name: n.casefold() in s.casefold()  # noqa: E731
        hits = []
        for n in self.nodes:
            if roles is not None and (n.role or "").lower() not in roles:
                continue
            if matcher is not None and not matcher(n.name or ""):
                continue
            hits.append(n)
        if index is None:
            return hits
        return hits[index:index + 1]

    def pick(
        self,
        role: str | None = None,
        name: str | None = None,
        *,
        exact: bool = False,
        regex: bool = False,
        index: int = 0,
    ) -> Node | None:
        """조건에 맞는 요소 하나를 고른다. 없으면 None."""
        hits = self.find(role, name, exact=exact, regex=regex)
        if not hits:
            return None
        if index < len(hits):
            return hits[index]
        return None

    def tight(self) -> str:
        """uid 없이 역할·이름만 남긴 요약(리포트·프롬프트용)."""
        return "\n".join(f"{'  ' * n.depth}{n.label()}" for n in self.nodes)

    def to_dict(self) -> dict | None:
        return self.root.to_dict() if self.root else None


def _unescape(s: str) -> str:
    return s.replace('\\"', '"').replace("\\\\", "\\")


def _parse_attrs(rest: str) -> dict:
    attrs: dict = {}
    if not rest.strip():
        return attrs
    for m in _KV.finditer(rest):
        key = m.group(1)
        val = m.group(2) if m.group(2) is not None else m.group(3)
        attrs[key] = _unescape(val) if val is not None else ""
    stripped = _KV.sub(" ", rest)
    for m in _FLAG.finditer(stripped):
        attrs.setdefault(m.group(1), "true")
    return attrs


def page_id_from(text: str) -> int | None:
    """list_pages / navigate_page 응답(`1: 제목 [selected]`)에서 pageId 를 뽑는다."""
    m = re.search(r"(?m)^\s*(\d+):\s", text)
    return int(m.group(1)) if m else None
