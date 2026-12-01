"""UDDL 1.1 Chapter 6 Query language: tokenizer, recursive-descent parser for the EBNF of §6.1,
and the main semantic constraints of §6.2 (entity/characteristic resolution, enum use, joins).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .engine import Finding, rule
from .helpers import all_chars, get_rolename, get_type

KEYWORDS = {"select", "distinct", "all", "some", "any", "exists", "not", "in", "and", "or", "as", "from", "where",
            "by", "join", "on", "order", "asc", "desc"}
_TOKEN = re.compile(r"\s*(?:(?P<id>[A-Za-z_][A-Za-z_0-9]*)|(?P<op><>|!=|<=|>=|=|<|>)|(?P<p>[,().{}:*]))")


class QueryError(Exception):
    def __init__(self, msg_ko: str, msg_en: str, pos: int):
        super().__init__(msg_en)
        self.ko, self.en, self.pos = msg_ko, msg_en, pos


@dataclass
class Tok:
    kind: str  # kw | id | op | p | eof
    text: str
    pos: int


def tokenize(src: str) -> list[Tok]:
    toks: list[Tok] = []
    i = 0
    while i < len(src):
        if src[i].isspace():
            i += 1
            continue
        m = _TOKEN.match(src, i)
        if not m or m.end() == i:
            raise QueryError(f"{i}번째 문자 '{src[i]}'를 해석할 수 없습니다.", f"Unexpected character {src[i]!r} at {i}.", i)
        start = m.start(m.lastgroup)
        text = m.group(m.lastgroup)
        if m.lastgroup == "id":
            if text.lower() in KEYWORDS and text in (text.upper(), text.lower()):
                toks.append(Tok("kw", text.lower(), start))
            elif text.lower() in KEYWORDS:
                raise QueryError(f"키워드 '{text}'는 전부 대문자 또는 전부 소문자여야 합니다.",
                                 f"Keyword {text!r} must be all upper- or all lower-case.", start)
            else:
                toks.append(Tok("id", text, start))
        else:
            toks.append(Tok("op" if m.lastgroup == "op" else "p", text, start))
        i = m.end()
    toks.append(Tok("eof", "", len(src)))
    return toks


@dataclass
class Ref:
    entity: str | None
    char: str
    pos: int


@dataclass
class Stmt:
    projections: list = field(default_factory=list)  # ("*",) | ("wild", ent) | ("ref", Ref, alias)
    entities: list = field(default_factory=list)  # (type_name, alias, pos)
    joins: list = field(default_factory=list)  # list[(Ref, entity_ref|None)]
    refs: list = field(default_factory=list)  # Refs in where clause predicates
    enums: list = field(default_factory=list)  # (type, label, pos)
    subqueries: list = field(default_factory=list)
    order_refs: list = field(default_factory=list)


class Parser:
    def __init__(self, src: str):
        self.toks = tokenize(src)
        self.i = 0

    @property
    def t(self) -> Tok:
        return self.toks[self.i]

    def kw(self, *words) -> bool:
        return self.t.kind == "kw" and self.t.text in words

    def expect_kw(self, word: str):
        if not self.kw(word):
            raise QueryError(f"'{word.upper()}'가 필요합니다 (위치 {self.t.pos}, '{self.t.text}').",
                             f"Expected {word.upper()} at {self.t.pos}, got {self.t.text!r}.", self.t.pos)
        self.i += 1

    def p(self, text: str) -> bool:
        return self.t.kind in ("p", "op") and self.t.text == text

    def expect_p(self, text: str):
        if not self.p(text):
            raise QueryError(f"'{text}'가 필요합니다 (위치 {self.t.pos}).", f"Expected {text!r} at {self.t.pos}.", self.t.pos)
        self.i += 1

    def ident(self) -> Tok:
        if self.t.kind != "id":
            raise QueryError(f"identifier가 필요합니다 (위치 {self.t.pos}, '{self.t.text}').",
                             f"Identifier expected at {self.t.pos}.", self.t.pos)
        tok = self.t
        self.i += 1
        return tok

    # query_specification = query_statement
    def parse(self) -> Stmt:
        st = self.statement()
        if self.t.kind != "eof":
            raise QueryError(f"Query 끝 이후에 불필요한 토큰 '{self.t.text}'가 있습니다.",
                             f"Unexpected token {self.t.text!r} at {self.t.pos}.", self.t.pos)
        return st

    def statement(self) -> Stmt:
        st = Stmt()
        self.expect_kw("select")
        if self.kw("distinct", "all"):
            self.i += 1
        # projected_characteristic_list
        if self.p("*"):
            self.i += 1
            st.projections.append(("*",))
        else:
            while True:
                pos = self.t.pos
                first = self.ident().text
                if self.p("."):
                    self.i += 1
                    if self.p("*"):
                        self.i += 1
                        st.projections.append(("wild", first, pos))
                    else:
                        ch = self.ident().text
                        alias = self._alias()
                        st.projections.append(("ref", Ref(first, ch, pos), alias))
                else:
                    alias = self._alias()
                    st.projections.append(("ref", Ref(None, first, pos), alias))
                if self.p(","):
                    self.i += 1
                    continue
                break
        # from_clause
        self.expect_kw("from")
        st.entities.append(self._selected_entity())
        while self.kw("join"):
            self.i += 1
            st.entities.append(self._selected_entity())
            self.expect_kw("on")
            while True:
                ref = self._char_ref()
                target = None
                if self.p("="):
                    self.i += 1
                    target = self.ident().text
                st.joins.append((ref, target))
                if self.kw("and"):
                    self.i += 1
                    continue
                break
        if self.kw("where"):
            self.i += 1
            self.bool_expr(st)
        if self.kw("order"):
            self.i += 1
            self.expect_kw("by")
            while True:
                st.order_refs.append(self._char_ref())
                if self.kw("asc", "desc"):
                    self.i += 1
                if self.p(","):
                    self.i += 1
                    continue
                break
        return st

    def _alias(self):
        if self.kw("as"):
            self.i += 1
            return self.ident().text
        if self.t.kind == "id":
            return self.ident().text
        return None

    def _selected_entity(self):
        tok = self.ident()
        return (tok.text, self._alias(), tok.pos)

    def _char_ref(self) -> Ref:
        pos = self.t.pos
        a = self.ident().text
        if self.p("."):
            self.i += 1
            b = self.ident().text
            return Ref(a, b, pos)
        return Ref(None, a, pos)

    def bool_expr(self, st):
        self.bool_term(st)
        while self.kw("or"):
            self.i += 1
            self.bool_term(st)

    def bool_term(self, st):
        self.bool_factor(st)
        while self.kw("and"):
            self.i += 1
            self.bool_factor(st)

    def bool_factor(self, st):
        if self.kw("not"):
            self.i += 1
        self.predicate(st)

    def predicate(self, st):
        if self.kw("exists"):
            self.i += 1
            st.subqueries.append(self.subquery())
            return
        if self.p("("):
            # either parenthesised boolean expression or a subquery predicate_term
            if self.toks[self.i + 1].kind == "kw" and self.toks[self.i + 1].text == "select":
                st.subqueries.append(self.subquery())
                self._predicate_rest(st)
                return
            self.i += 1
            self.bool_expr(st)
            self.expect_p(")")
            return
        self.term(st)
        self._predicate_rest(st)

    def _predicate_rest(self, st):
        if self.kw("not", "in"):
            if self.kw("not"):
                self.i += 1
            self.expect_kw("in")
            self.logical_set(st)
            return
        if self.t.kind == "op":
            self.i += 1
            if self.kw("all", "some", "any"):
                self.i += 1
                st.subqueries.append(self.subquery())
                return
            if self.p("(") and self.toks[self.i + 1].text == "select":
                st.subqueries.append(self.subquery())
                return
            self.term(st)
            return
        raise QueryError(f"비교 연산자 또는 IN이 필요합니다 (위치 {self.t.pos}).",
                         f"Comparison operator or IN expected at {self.t.pos}.", self.t.pos)

    def term(self, st):
        if self.p("{"):
            self.i += 1
            tp = self.ident()
            self.expect_p(":")
            lbl = self.ident()
            self.expect_p("}")
            st.enums.append((tp.text, lbl.text, tp.pos))
            return
        if self.p("("):
            st.subqueries.append(self.subquery())
            return
        st.refs.append(self._char_ref())

    def logical_set(self, st):
        if self.p("{"):
            self.i += 1
            tp = self.ident()
            self.expect_p(":")
            while True:
                lbl = self.ident()
                st.enums.append((tp.text, lbl.text, lbl.pos))
                if self.p(","):
                    self.i += 1
                    continue
                break
            self.expect_p("}")
            return
        self.expect_p("(")
        if self.kw("select"):
            self.i -= 1
            st.subqueries.append(self.subquery())
            return
        while True:
            if self.p("("):
                st.subqueries.append(self.subquery())
            else:
                st.refs.append(self._char_ref())
            if self.p(","):
                self.i += 1
                continue
            break
        self.expect_p(")")

    def subquery(self) -> Stmt:
        self.expect_p("(")
        st = self.statement()
        if st.order_refs:
            raise QueryError("subquery에는 ORDER BY를 쓸 수 없습니다.", "A subquery must not have ORDER BY.", self.t.pos)
        self.expect_p(")")
        return st


def parse_query(src: str) -> Stmt:
    return Parser(src).parse()


# ----------------------------------------------------------------------------------------
# semantic checks
# ----------------------------------------------------------------------------------------

def _level_entities(ws, level: str):
    return [e for e in ws.of_kind(f"{level}.Entity")]


def check_query(ws, spec: str, level: str) -> list[dict]:
    """Return list of {ko, en, pos, severity} problems for a query spec at ``level``."""
    problems: list[dict] = []
    try:
        st = parse_query(spec or "")
    except QueryError as e:
        return [{"ko": "문법 오류: " + e.ko, "en": "Syntax error: " + e.en, "pos": e.pos, "severity": "error"}]
    ents = _level_entities(ws, level)
    by_name: dict[str, list] = {}
    for e in ents:
        by_name.setdefault(e.name.lower(), []).append(e)

    def check_stmt(st: Stmt, outer: dict):
        scope: dict[str, object] = {}
        for name, alias, pos in st.entities:
            hits = by_name.get(name.lower(), [])
            if len(hits) != 1:
                problems.append({"ko": f"'{name}'과(와) name이 일치하는 {level} Entity가 {len(hits)}개입니다 (정확히 1개 필요).",
                                 "en": f"{len(hits)} {level} Entities named {name!r} (exactly one required).",
                                 "pos": pos, "severity": "error"})
                continue
            scope[name.lower()] = hits[0]
            if alias:
                scope[alias.lower()] = hits[0]
        full = dict(outer)
        full.update(scope)
        sel = list(dict.fromkeys(scope.values()))

        def chars_of(e):
            return {(get_rolename(ws, c) or "").lower(): c for c in all_chars(ws, e)}

        def resolve(ref: Ref, allow_outer=True):
            pool = full if allow_outer else scope
            if ref.entity:
                ent = pool.get(ref.entity.lower())
                if ent is None:
                    problems.append({"ko": f"'{ref.entity}'은(는) FROM/JOIN에 선택된 Entity나 별칭이 아닙니다.",
                                     "en": f"{ref.entity!r} is not a selected entity or alias.", "pos": ref.pos,
                                     "severity": "error"})
                    return None
                c = chars_of(ent).get(ref.char.lower())
                if c is None:
                    problems.append({"ko": f"'{ent.name}'에 rolename '{ref.char}'인 Characteristic이 없습니다.",
                                     "en": f"{ent.name!r} has no characteristic {ref.char!r}.", "pos": ref.pos,
                                     "severity": "error"})
                return c
            hits = []
            for e in (list(dict.fromkeys(pool.values()))):
                c = chars_of(e).get(ref.char.lower())
                if c is not None:
                    hits.append(c)
            if len(hits) != 1:
                problems.append({"ko": f"Characteristic '{ref.char}'이(가) 선택된 Entity들 중 {len(hits)}곳에 있습니다 (정확히 1개 필요 – "
                                       "Entity.Characteristic 형태로 한정하세요).",
                                 "en": f"Characteristic {ref.char!r} matches {len(hits)} selected entities.",
                                 "pos": ref.pos, "severity": "error"})
                return None
            return hits[0]

        for pr in st.projections:
            if pr[0] == "wild" and pr[1].lower() not in scope:
                problems.append({"ko": f"'{pr[1]}.*'의 '{pr[1]}'이(가) 선택된 Entity가 아닙니다.",
                                 "en": f"{pr[1]!r} is not a selected entity.", "pos": pr[2], "severity": "error"})
            elif pr[0] == "ref":
                resolve(pr[1], allow_outer=False)
        for ref, target in st.joins:
            c = resolve(ref, allow_outer=False)
            if c is not None:
                t = get_type(ws, c)
                if t is None or t not in sel:
                    problems.append({"ko": f"JOIN 조건 '{ref.char}'의 type이 선택된 Entity가 아닙니다 "
                                           "(조인은 Association/Entity Characteristic으로만 가능).",
                                     "en": f"Join characteristic {ref.char!r} is not typed by a selected entity.",
                                     "pos": ref.pos, "severity": "error"})
            if target and target.lower() not in scope:
                problems.append({"ko": f"'{target}'은(는) 선택된 Entity가 아닙니다.", "en": f"{target!r} is not selected.",
                                 "pos": ref.pos, "severity": "error"})
        for ref in st.refs:
            resolve(ref)
        if level == "conceptual" and st.enums:
            problems.append({"ko": "Conceptual Query에는 Enumerated 리터럴({Type:Label})을 쓸 수 없습니다.",
                             "en": "Enumeration literals are not allowed in conceptual queries.",
                             "pos": st.enums[0][2], "severity": "error"})
        for tp, lbl, pos in st.enums:
            enums = [e for e in ws.of_kind("logical.Enumerated") if e.name.lower() == tp.lower()]
            if len(enums) != 1:
                problems.append({"ko": f"Enumerated '{tp}'를 찾을 수 없습니다.", "en": f"Enumerated {tp!r} not found.",
                                 "pos": pos, "severity": "error"})
            elif not any(l.name.lower() == lbl.lower() for l in enums[0].children("label")):
                problems.append({"ko": f"'{tp}'에 label '{lbl}'이(가) 없습니다.", "en": f"{tp!r} has no label {lbl!r}.",
                                 "pos": pos, "severity": "error"})
        for sq in st.subqueries:
            check_stmt(sq, full)

    check_stmt(st, {})
    return problems


@rule("Q.querySpecification", "Q01", "conceptual.Query", "error", "query", "UDDL 1.1 §6.1 (EBNF), §6.2",
      "Query specification이 문법 또는 제약에 맞지 않습니다", "Query specification violates the grammar or constraints")
def q_conceptual(ctx, el):
    return _q(ctx, el, "conceptual")


def _q(ctx, el, level):
    probs = check_query(ctx.ws, el.attrs.get("specification", ""), level)
    return [Finding(p["ko"], p["en"]) for p in probs]


rule("Q.querySpecificationLogical", "Q02", "logical.Query", "error", "query", "UDDL 1.1 §6.1 (EBNF), §6.2",
     "Query specification이 문법 또는 제약에 맞지 않습니다", "Query specification violates the grammar or constraints")(
    lambda ctx, el: _q(ctx, el, "logical"))
rule("Q.querySpecificationPlatform", "Q03", "platform.Query", "error", "query", "UDDL 1.1 §6.1 (EBNF), §6.2",
     "Query specification이 문법 또는 제약에 맞지 않습니다", "Query specification violates the grammar or constraints")(
    lambda ctx, el: _q(ctx, el, "platform"))
