#!/usr/bin/env python3
"""P4.5 (docs/v2/31, section 8.1; added in review): the web app in use against a privilege matrix, offline.

    python3 scripts/live_app_check.py --ref p3/eligibility-scoring [--matrix 009] [--checkout <the checkout the app runs from>]
                                      [--out <report.json>]

Migration 009 is the only one of the three that removes rights the app in use has today, and that app was never run
against 009. This check reads every statement the app sends to the Data API and compares it with what the signed-in
role may do under the matrix: every relation it reads, every column it names, every direct write column by column,
every function it calls.

Where the statements come from: git, never working files. Each source file of `apps/web` (its unit tests left out) is
read with `git show <commit>:<path>` for the commit the ref names. With --checkout the check also confirms, without
writing anything there, that the checkout the app runs from is at exactly that commit with no change under `apps/web`.

What it understands: supabase-js chains that start with `.from("<relation>")` or `.rpc("<function>")`, the calls
chained on them, calls made later on a variable that holds such a query, the column list of `select(...)` with
embedded relations, the keys of the object given to `insert`, `update` and `upsert`, and the first argument of the
filter and order calls. A name may be a plain string or a string constant of the same file.

It never guesses. Each of these is reported as unreadable and fails the check:
  - a relation, function or column name that is not known without running the code; a spread in a written object;
  - a raw Data API path, another schema, a realtime subscription, a call by a computed name;
  - an occurrence of `.from(` or `.rpc(` that this check places inside a string, or inside a comment that shares its
    line with code: every occurrence in the raw text is accounted for, so nothing the reading of comments and strings
    got wrong can hide a statement;
  - a statement whose lines hold a quote that never closes on its line (an apostrophe in page text, a quote inside a
    regular expression): the brackets around it cannot be followed for certain;
  - a client made with a key other than the publishable one, or any use of a secret key name.

What it does not cover, stated so that nobody reads more into a pass:
  - it judges for the signed-in role. A statement sent while signed out runs as `anon`, which the 009 matrix gives one
    function and nothing else; the owner's look at the app (signed out, then signed in) covers that;
  - a query handed to another function is followed no further than the call;
  - storage calls (`.storage.from(...)`) are listed, not judged: 009 leaves the storage schema untouched, 007 does not
    name it, and what 008 adds there (one policy, the bucket limits) is checked by the 008 gate itself;
  - privileges only: whether a function still has the arguments the app sends is not a question 009 can change.

It contacts nothing and writes nothing but the optional report. Exit code 0: every statement is inside the matrix.
Paths are always meant from the top of the repository, so the check gives the same answer from an exported copy of the
tools that lies inside a checkout.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

from internpilot import privileges, rehearsal

MATRICES = {"009": privileges.TARGET_009, "007": privileges.TARGET_007, "008": privileges.TARGET_008}
ROLE = "authenticated"                 # the app signs in as the owner; every statement of a signed-in page runs as this role
APP_PATH = "apps/web"
NOT_THE_APP = ("apps/web/tests/",)     # its unit tests: never part of what runs
SOURCE = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
REPORT_KIND = "live-app-check"
BUILTIN_FROM = {"Array", "Buffer", "Object", "Set", "Map", "String", "Promise", "Iterator", "ReadableStream",
                "Uint8Array", "Uint16Array", "Uint32Array", "Int8Array", "Int16Array", "Int32Array", "Float32Array",
                "Float64Array", "BigInt64Array", "BigUint64Array", "Observable"}
WRITES = ("insert", "update", "upsert", "delete")
FILTERS = {"eq", "neq", "gt", "gte", "lt", "lte", "like", "ilike", "likeAllOf", "likeAnyOf", "ilikeAllOf", "ilikeAnyOf",
           "is", "in", "contains", "containedBy", "rangeGt", "rangeGte", "rangeLt", "rangeLte", "rangeAdjacent",
           "overlaps", "textSearch", "order", "filter", "not"}
NEUTRAL = {"select", "limit", "range", "single", "maybeSingle", "returns", "throwOnError", "abortSignal", "csv",
           "explain", "overrideTypes", "then", "catch", "finally", "setHeader", "geojson", "rollback", "maxAffected"}
IDENT = re.compile(r"[A-Za-z_$][\w$]*")
CONSTANT = re.compile(r"[A-Z][A-Z0-9_]*")
OCCURRENCE = re.compile(r"\.\s*(from|rpc)\s*\(")
# (pattern, what it is, whether it counts inside a string too)
OTHER_PATHS = (
    (re.compile(r"/rest/v1/|/graphql/v1"), "a raw Data API path", True),
    (re.compile(r"\.\s*schema\s*\("), "another schema", False),
    (re.compile(r"\.\s*channel\s*\(|postgres_changes"), "a realtime subscription", True),
    (re.compile(r"""\[\s*['"`](?:from|rpc)['"`]\s*\]"""), "a call by a computed name", False),
)
MAKERS = re.compile(r"\b(createBrowserClient|createServerClient|createClient)\s*\(")
PUBLIC_KEY = re.compile(r"process\.env\.NEXT_PUBLIC_\w*(?:PUBLISHABLE|ANON)_KEY!?")
SECRET_NAME = re.compile(r"""process\.env(?:\.|\[\s*['"`])(\w*(?:SECRET|SERVICE_ROLE)\w*)""")
COMMENT_LINE = ("//", "/*", "*", "{/*")
HOLE = "\x00"                          # stands for an interpolated value inside a template literal
Check = tuple[str, bool, str]


# ---- reading TypeScript far enough to follow a call chain -----------------------------------------------------------
def lex(text: str) -> tuple[str, bytearray, list[int]]:
    """(code, kind, hazards). `code` is the source with comments blanked out (same length, same lines); strings are
    kept. `kind` says for every position: 0 code, 1 inside a string or the text of a template, 2 inside a comment.
    `hazards` are the lines where a quote never closes on its line. That is not a string in TypeScript, so the quote
    stands in page text or in a regular expression: it is read as an ordinary character, and the line is reported."""
    n = len(text)
    out = list(text)
    kind = bytearray(n)
    hazards: list[int] = []

    def mark(a: int, b: int, value: int) -> None:
        for k in range(a, min(b, n)):
            kind[k] = value

    def template(i: int) -> int:
        start, j = i, i + 1
        while j < n:
            if text[j] == "\\":
                j += 2
            elif text[j] == "`":
                mark(start, j + 1, 1)
                return j + 1
            elif text.startswith("${", j):
                mark(start, j, 1)
                start = j = min(code(j + 2, True) + 1, n)
            else:
                j += 1
        mark(start, n, 1)
        return n

    def code(i: int, in_hole: bool) -> int:
        depth = 0
        while i < n:
            c = text[i]
            if c in "'\"":
                j = i + 1
                while j < n and text[j] != c and text[j] != "\n":
                    j += 2 if text[j] == "\\" else 1
                if j >= n or text[j] != c:
                    hazards.append(text.count("\n", 0, i) + 1)
                    i += 1
                    continue
                mark(i, j + 1, 1)
                i = j + 1
            elif c == "`":
                i = template(i)
            elif text.startswith("//", i):
                j = text.find("\n", i)
                j = n if j < 0 else j
                out[i:j] = " " * (j - i)
                mark(i, j, 2)
                i = j
            elif text.startswith("/*", i):
                j = text.find("*/", i + 2)
                j = n if j < 0 else j + 2
                out[i:j] = [ch if ch == "\n" else " " for ch in text[i:j]]
                mark(i, j, 2)
                i = j
            elif in_hole and c == "{":
                depth += 1
                i += 1
            elif in_hole and c == "}":
                if depth == 0:
                    return i
                depth -= 1
                i += 1
            else:
                i += 1
        return n

    code(0, False)
    return "".join(out), kind, hazards


def strip_comments(text: str) -> str:
    return lex(text)[0]


def skip_string(text: str, i: int) -> int:
    """Index just after the string or template literal that starts at text[i]. A quoted string that does not close on
    its line is not one: ValueError, so that whatever was being followed is reported instead of guessed."""
    quote, i, n = text[i], i + 1, len(text)
    while i < n:
        c = text[i]
        if c == "\\":
            i += 2
        elif c == quote:
            return i + 1
        elif c == "\n" and quote != "`":
            raise ValueError("a quote does not close on its line")
        elif quote == "`" and text.startswith("${", i):
            i = close_of(text, i + 1) + 1
        else:
            i += 1
    raise ValueError("a string is never closed")


def close_of(text: str, i: int) -> int:
    """Index of the bracket that closes the one at text[i] ('(', '[' or '{'); strings inside are skipped."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    stack, n = [pairs[text[i]]], len(text)
    i += 1
    while i < n and stack:
        c = text[i]
        if c in "'\"`":
            i = skip_string(text, i)
            continue
        if c in pairs:
            stack.append(pairs[c])
        elif c in ")]}":
            if c != stack[-1]:
                raise ValueError("unbalanced brackets")
            stack.pop()
            if not stack:
                return i
        i += 1
    raise ValueError("unbalanced brackets")


def split_top(text: str, sep: str = ",") -> list[str]:
    """`text` split at `sep` wherever no bracket or string is open."""
    parts, start, i, n = [], 0, 0, len(text)
    while i < n:
        c = text[i]
        if c in "'\"`":
            i = skip_string(text, i)
            continue
        if c in "([{":
            i = close_of(text, i) + 1
            continue
        if c == sep:
            parts.append(text[start:i])
            start = i + 1
        i += 1
    parts.append(text[start:])
    return [p for p in (x.strip() for x in parts) if p]


def whole_string(arg: str) -> bool:
    try:
        return len(arg) >= 2 and arg[0] in "'\"`" and skip_string(arg, 0) == len(arg)
    except ValueError:
        return False


def literal(arg: str) -> str | None:
    """The value of a plain string literal (no interpolation, no escape, nothing appended), else None."""
    arg = arg.strip()
    return arg[1:-1] if whole_string(arg) and "${" not in arg and "\\" not in arg else None


def static_text(arg: str, constants: dict[str, str] | None = None) -> str | None:
    """What is known of a string argument without running the code: a plain literal's value; a template literal's
    text with every `${...}` replaced by HOLE; or the value of a string constant declared in the same file."""
    arg = arg.strip()
    plain = literal(arg)
    if plain is not None:
        return plain
    if constants and arg in constants:
        return constants[arg]
    if arg[:1] == "`" and whole_string(arg) and "\\" not in arg:
        out, i = [], 1
        while i < len(arg) - 1:
            if arg.startswith("${", i):
                i = close_of(arg, i + 1) + 1
                out.append(HOLE)
            else:
                out.append(arg[i])
                i += 1
        return "".join(out)
    return None


def string_constants(code: str, kind: bytearray) -> dict[str, str]:
    """`const NAME = "..."` at the top level of a file, NAME in capitals and declared once, its value one plain string.
    Anything less certain (declared twice, inside a function, a value put together) is not taken as a constant."""
    out: dict[str, str] = {}
    for m in re.finditer(r"\bconst\s+([A-Za-z_$][\w$]*)\s*(?::\s*string\s*)?=\s*(?=['\"`])", code):
        name = m.group(1)
        if kind[m.start()] or not CONSTANT.fullmatch(name):
            continue
        if len(re.findall(rf"\b(?:const|let|var)\s+{re.escape(name)}\b", code)) != 1:
            continue
        depth = sum((c == "{") - (c == "}") for k, c in enumerate(code[:m.start()]) if c in "{}" and not kind[k])
        try:
            end = skip_string(code, m.end())
        except ValueError:
            continue
        value = literal(code[m.end():end])
        if depth == 0 and value is not None and re.match(r"\s*(?:;|\n|$)", code[end:]):
            out[name] = value
    return out


def object_keys(arg: str) -> tuple[list[str], list[str]]:
    """(keys, problems) of an object literal, or of an array of object literals. A spread, a computed key or
    anything that is not a literal object is a problem: the written columns would not be known."""
    arg = arg.strip()
    if arg.startswith("[") and close_of(arg, 0) == len(arg) - 1:
        keys: list[str] = []
        problems: list[str] = []
        for item in split_top(arg[1:-1]):
            k, p = object_keys(item)
            keys += [x for x in k if x not in keys]
            problems += p
        return keys, problems
    if not (arg.startswith("{") and close_of(arg, 0) == len(arg) - 1):
        return [], [f"not an object literal: {arg[:40]}"]
    keys, problems = [], []
    for item in split_top(arg[1:-1]):
        if item.startswith("..."):
            problems.append(f"spread: {item[:40]}")
            continue
        name = split_top(item, ":")[0]
        text = literal(name)
        if text is None and IDENT.fullmatch(name):
            text = name
        if text is None:
            problems.append(f"key not readable: {name[:40]}")
        else:
            keys.append(text)
    return keys, problems


def parse_select(text: str) -> tuple[list[str], list[tuple[str, list[str]]], list[str]]:
    """(own columns, [(embedded relation, its columns)], problems) of a PostgREST select list."""
    cols: list[str] = []
    embedded: list[tuple[str, list[str]]] = []
    problems: list[str] = []
    for item in split_top(text):
        if item == "*":
            cols.append("*")
            continue
        m = re.fullmatch(r"(?:[\w]+\s*:\s*)?(?:\.\.\.)?(\w+)(?:!\w+)*\s*\((.*)\)", item, re.DOTALL)
        if m:
            sub, deeper, bad = parse_select(m.group(2))
            embedded.append((m.group(1), sub))
            embedded += deeper
            problems += bad
            continue
        m = re.fullmatch(r"(?:\w+\s*:\s*)?(\w+)(?:::\w+)?(?:\s*->>?.*)?", item, re.DOTALL)
        if m:
            cols.append(m.group(1))
        else:
            problems.append(f"select item not readable: {item[:40]}")
    return cols, embedded, problems


@dataclass
class Statement:
    file: str
    line: int
    kind: str                # read | insert | update | upsert | delete | rpc | storage | other | comment | string | file
    target: str                                 # relation, function or bucket ('' when not known); else the source line
    columns: list[str] = field(default_factory=list)           # columns read, filtered or ordered by
    written: list[str] = field(default_factory=list)           # columns written (for a function: argument names)
    embedded: list[tuple[str, list[str]]] = field(default_factory=list)
    returning: bool = False
    interpolated: bool = False                  # a filter holds a value put in at run time (data, never a name)
    calls: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    verdict: list[str] = field(default_factory=list)
    last_line: int = 0

    def where(self) -> str:
        return f"{self.file}:{self.line}"


def chain_after(text: str, i: int) -> tuple[list[tuple[str, str]], int]:
    """The calls chained after index i ('.name(args)' repeated); returns them and the index where the chain ends."""
    calls: list[tuple[str, str]] = []
    n = len(text)
    while True:
        k = i
        while k < n and text[k].isspace():
            k += 1
        if text.startswith("?.", k):
            k += 2
        elif k < n and text[k] == ".":
            k += 1
        else:
            return calls, i
        m = IDENT.match(text, k)
        if not m:
            return calls, i
        k = m.end()
        while k < n and text[k].isspace():
            k += 1
        if k < n and text[k] == "<":                       # a type argument: .returns<Row[]>()
            depth = 0
            while k < n:
                depth += {"<": 1, ">": -1}.get(text[k], 0)
                k += 1
                if depth == 0:
                    break
        if k >= n or text[k] != "(":
            return calls, i
        close = close_of(text, k)
        calls.append((m.group(), text[k + 1:close]))
        i = close + 1


def block_end(text: str, i: int) -> int:
    """Index where the block that contains index i ends (the brace that closes it), or the end of the text."""
    depth, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in "'\"`":
            i = skip_string(text, i)
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth < 0:
                return i
        i += 1
    return n


def _add(names: list[str], name: str) -> None:
    if name not in names:
        names.append(name)


def _column(st: Statement, name: str) -> None:
    """A column named by a filter: `col`, `col->json`, or `relation.col` for an embedded relation."""
    base = name.split("->")[0].strip()
    if "." in base:
        relation, col = base.rsplit(".", 1)
        st.embedded.append((relation, [col]))
    else:
        _add(st.columns, base)


def apply_calls(st: Statement, calls: list[tuple[str, str]], constants: dict[str, str] | None = None) -> None:
    for name, args in calls:
        st.calls.append(name)
        parts = split_top(args)
        if name in WRITES:
            if st.kind in WRITES and st.kind != name:
                st.problems.append(f"two writes in one chain: {st.kind} and {name}")
            st.kind = name
            if name != "delete":
                keys, problems = object_keys(parts[0]) if parts else ([], ["no argument"])
                st.written += [k for k in keys if k not in st.written]
                st.problems += problems
        elif name == "select":
            if st.kind in WRITES:
                st.returning = True
            text = static_text(parts[0], constants) if parts else "*"
            if text is None or HOLE in text:
                st.problems.append(f"select list not a literal: {parts[0][:40]}")
                continue
            cols, embedded, problems = parse_select(text or "*")
            st.columns += [c for c in cols if c not in st.columns]
            st.embedded += embedded
            st.problems += problems
        elif name == "match":
            keys, problems = object_keys(parts[0]) if parts else ([], ["no argument"])
            st.columns += [k for k in keys if k not in st.columns]
            st.problems += problems
        elif name == "or":
            text = static_text(parts[0], constants) if parts else None
            if text is None:
                st.problems.append("or(...) filter not a literal")
                continue
            if len(parts) > 1:
                st.problems.append("or(...) with options: the relation it filters is not followed")
            st.interpolated = st.interpolated or HOLE in text
            for piece in re.split(r"[(),]", text):               # column.operator.value; a value may be interpolated
                col = piece.split(".", 1)[0].strip()
                if "." not in piece or col in ("", "and", "or", "not"):
                    continue
                if HOLE in col or not IDENT.fullmatch(col):
                    st.problems.append("or(...) names a column that is not a literal")
                else:
                    _add(st.columns, col)
        elif name in FILTERS:
            col = static_text(parts[0], constants) if parts else None
            if col is None or HOLE in col:
                st.problems.append(f"{name}(...) column not a literal")
                continue
            if any(re.search(r"\b(?:referencedTable|foreignTable)\b", p) for p in parts[1:]):
                st.problems.append(f"{name}(...) on another relation by option: not followed")
            _column(st, col)
        elif name not in NEUTRAL:
            st.problems.append(f"call not understood: .{name}()")


def one_statement(path: str, code: str, m: re.Match[str], constants: dict[str, str]) -> Statement | None:
    """The statement that starts at one occurrence of `.from(` or `.rpc(` in code (None: a built-in such as
    Array.from). ValueError when its brackets or strings cannot be followed."""
    before = code[:m.start()].rstrip()
    owner_m = re.search(r"([A-Za-z_$][\w$]*)$", before)
    owner = owner_m.group(1) if owner_m else ""
    if m.group(1) == "from" and owner in BUILTIN_FROM:
        return None
    open_at = m.end() - 1
    close = close_of(code, open_at)
    args = split_top(code[open_at + 1:close])
    name = static_text(args[0], constants) if args else None
    if name is not None and (HOLE in name or not name):
        name = None
    line = code.count("\n", 0, m.start()) + 1
    calls, end = chain_after(code, close + 1)
    last = end
    if m.group(1) == "rpc":
        st = Statement(path, line, "rpc", name or "")
        if name is None:
            st.problems.append("function name not a literal")
        if len(args) > 1:
            try:
                st.written = object_keys(args[1])[0]              # argument names: for the report, never judged
            except ValueError:
                st.written = []
        st.calls = [c for c, _ in calls]
    elif owner == "storage":
        st = Statement(path, line, "storage", name or "(not a literal)")
        st.calls = [c for c, _ in calls]
    else:
        st = Statement(path, line, "read", name or "")
        if name is None:
            st.problems.append("relation name not a literal")
        apply_calls(st, calls, constants)
        head = re.search(r"(?:\b(?:let|const|var)\s+)?([A-Za-z_$][\w$]*)\s*=\s*(await\s+)?[\w$.]*$", before)
        if head and not head.group(2) and st.kind == "read":      # a query kept in a variable: calls made on it later count
            var = re.escape(head.group(1))
            last = block_end(code, end)
            for c in re.finditer(rf"\b{var}\s*(?:=\s*{var}\s*)?(?=\??\.)", code[end:last]):
                more, _ = chain_after(code, end + c.end())
                apply_calls(st, more, constants)
        if not st.calls:
            st.problems.append("nothing is called on it here: where the statement continues is not followed")
    st.last_line = code.count("\n", 0, last) + 1
    return st


def statements_of(path: str, source: str) -> list[Statement]:
    """Every occurrence of `.from(` / `.rpc(` and of another way to the Data API in one file, each one accounted for:
    a statement, a built-in, or an entry that says where it stands and why it could not be read."""
    code, kind, hazards = lex(source)
    constants = string_constants(code, kind)
    lines = source.splitlines()
    found: list[Statement] = []

    def line_of(i: int) -> int:
        return source.count("\n", 0, i) + 1

    def aside(i: int, what: str) -> Statement | None:
        """An occurrence the lexer places in a comment or a string: never dropped, always listed."""
        n = line_of(i)
        text = lines[n - 1].strip()
        if kind[i] == 2:
            st = Statement(path, n, "comment", text[:160])
            if not text.startswith(COMMENT_LINE):
                st.problems.append(f"{what} in a comment that shares its line with code: not certain it is a comment")
            return st
        if kind[i] == 1:
            st = Statement(path, n, "string", text[:160])
            st.problems.append(f"{what} inside a string by this check's reading: not certain no statement is sent")
            return st
        return None

    for m in OCCURRENCE.finditer(source):                 # the raw text: nothing the lexer blanked can hide one
        st = aside(m.start(), f".{m.group(1)}(")
        if st is None:
            try:
                st = one_statement(path, code, m, constants)
            except ValueError as e:
                st = Statement(path, line_of(m.start()), "read" if m.group(1) == "from" else "rpc", "")
                st.problems.append(f"could not be followed: {e}")
        if st is not None:
            found.append(st)
    for st in found:
        inside = [h for h in hazards if st.kind not in ("comment", "string") and st.line <= h <= max(st.line, st.last_line)]
        if inside:
            st.problems.append(f"a quote does not close on line {inside[0]}, inside this statement: its brackets are not certain")
    for pattern, what, in_strings in OTHER_PATHS:
        for m in pattern.finditer(source):
            if kind[m.start()] == 1 and in_strings:
                st = Statement(path, line_of(m.start()), "other", lines[line_of(m.start()) - 1].strip()[:160])
                st.problems.append(f"{what}: not a statement this check can read")
            elif kind[m.start()] == 1:
                continue                                   # the words inside a string; a real call next to it is counted above
            else:
                st = aside(m.start(), what)
                if st is None:
                    st = Statement(path, line_of(m.start()), "other", lines[line_of(m.start()) - 1].strip()[:160])
                    st.problems.append(f"{what}: not a statement this check can read")
            found.append(st)
    return found


def client_keys(path: str, source: str) -> list[str]:
    """Reasons this file's clients may not run as the signed-in role with the publishable key (empty: none found)."""
    code, kind, _ = lex(source)
    out: list[str] = []
    for m in SECRET_NAME.finditer(code):
        if kind[m.start()] == 0:
            out.append(f"{path}:{code.count(chr(10), 0, m.start()) + 1}: reads {m.group(1)}")
    for m in MAKERS.finditer(code):
        if kind[m.start()]:
            continue
        try:
            args = split_top(code[m.end():close_of(code, m.end() - 1)])
        except ValueError:
            out.append(f"{path}:{code.count(chr(10), 0, m.start()) + 1}: {m.group(1)}(...) could not be followed")
            continue
        if len(args) >= 2 and not PUBLIC_KEY.fullmatch(args[1]):
            out.append(f"{path}:{code.count(chr(10), 0, m.start()) + 1}: {m.group(1)}(...) with a key that is not the publishable one")
    return out


# ---- judging a statement against the matrix -------------------------------------------------------------------------
def known_columns() -> dict[str, set[str]]:
    """Columns per relation in the recorded 001-006 inventory (agents/src/internpilot/data/baseline_001_006_2026.json)."""
    out: dict[str, set[str]] = {}
    for row in json.loads(rehearsal.EXPECTED_BASELINE.read_text(encoding="utf-8"))["catalogue"]["columns"]:
        out.setdefault(str(row[0]), set()).add(str(row[1]))
    return out


def signatures(matrix: dict[str, Any]) -> dict[str, set[str]]:
    """Every function signature the matrix or the recorded inventory knows, by name."""
    out: dict[str, set[str]] = {}
    for sig in [s for sigs in matrix["functions"].values() for s in sigs] + list(privileges.BASELINE_FUNCTIONS):
        out.setdefault(sig.split("(", 1)[0], set()).add(sig)
    return out


def judge(st: Statement, matrix: dict[str, Any], columns: dict[str, set[str]]) -> None:
    """Fill st.verdict with every reason the statement is outside the matrix (empty: inside)."""
    readable = {t for t, privs in matrix["tables"].get(ROLE, {}).items() if "SELECT" in privs}
    table_privs = matrix["tables"].get(ROLE, {})
    grants: dict[tuple[str, str], set[str]] = {}
    for table, column, role, priv in matrix["columns"]:
        if role == ROLE:
            grants.setdefault((table, priv), set()).add(column)
    functions = {f.split("(", 1)[0] for f in matrix["functions"].get(ROLE, [])}
    v = st.verdict
    v += [f"unreadable: {p}" for p in st.problems]
    if st.kind in ("storage", "other", "comment", "string"):
        return
    if st.kind == "rpc":
        if st.target and st.target not in functions:
            v.append(f"{ROLE} may not execute {st.target}()")
        elif st.target and len(signatures(matrix).get(st.target, ())) > 1:
            v.append(f"unreadable: more than one function is named {st.target}: which one is called is not known")
        return
    if not st.target:
        return

    def check_columns(relation: str, names: list[str]) -> None:
        have = columns.get(relation)
        if have is None:
            return                                # a relation outside the recorded inventory: its columns are not checked
        v.extend(f"{relation} has no column {c}" for c in names if c != "*" and c not in have)

    # an upsert reads the columns it resolves the conflict on; a filter or a returned row reads too
    needs_read = st.kind in ("read", "upsert") or st.returning or bool(st.columns)
    if needs_read and st.target not in readable:
        v.append(f"{ROLE} may not read {st.target}")
    check_columns(st.target, st.columns)
    for relation, cols in st.embedded:
        if relation not in readable:
            v.append(f"{ROLE} may not read {relation} (embedded)")
        check_columns(relation, cols)
    for priv in {"insert": ("INSERT",), "update": ("UPDATE",), "upsert": ("INSERT", "UPDATE"), "delete": ("DELETE",)}.get(st.kind, ()):
        if priv in table_privs.get(st.target, []):
            continue
        if priv == "DELETE":
            v.append(f"{ROLE} may not delete from {st.target}")
            continue
        allowed = grants.get((st.target, priv), set())
        outside = [c for c in st.written if c not in allowed]
        if not allowed:
            v.append(f"{ROLE} may not {priv.lower()} {st.target}")
        elif outside:
            v.append(f"{ROLE} may not {priv.lower()} {st.target} ({', '.join(outside)})")
    check_columns(st.target, st.written if st.kind in WRITES else [])


# ---- git: the only place statements are read from -------------------------------------------------------------------
def git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False,
                       env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} failed: {(r.stderr or r.stdout).strip()[:200]}")
    return r.stdout


def top_of(folder: Path) -> Path:
    """The top folder of the git checkout that holds `folder`. Every path this check gives git is then meant from the
    top of the repository, wherever the command was started (an exported copy of the tools may lie inside one)."""
    return Path(git(folder, "rev-parse", "--show-toplevel").strip())


def files_at(repo: Path, commit: str, path: str = APP_PATH) -> dict[str, str]:
    names = [n for n in git(repo, "ls-tree", "-r", "--full-tree", "--name-only", commit, "--", path).splitlines()
             if n.endswith(SOURCE) and not n.startswith(NOT_THE_APP)]
    return {n: git(repo, "show", f"{commit}:{n}") for n in names}


def checkout_state(checkout: Path, commit: str, path: str = APP_PATH) -> list[Check]:
    """The checkout the app runs from is at this commit and has no change under apps/web. Read-only: git is told not
    to take optional locks, so not even the index is refreshed."""
    top = top_of(checkout)
    head = git(top, "rev-parse", "HEAD").strip()
    dirty = [line for line in git(top, "status", "--porcelain", "--", path).splitlines() if line.strip()]
    return [("the folder named is the top of a git checkout, not a folder inside one", top.resolve() == checkout.resolve(), ""),
            ("the checkout the app runs from is at the commit that was checked", head == commit, head[:12]),
            (f"it has no changed or untracked file under {path}: the app in use is exactly what git holds", not dirty,
             f"{len(dirty)} file(s)" + (": " + "; ".join(line[3:].strip() for line in dirty[:3]) if dirty else ""))]


def run_check(repo: Path, ref: str, matrix_name: str, checkout: Path | None = None) -> dict[str, Any]:
    repo = top_of(repo)
    commit = git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}").strip()
    sources = files_at(repo, commit)
    matrix, columns = MATRICES[matrix_name], known_columns()
    statements: list[Statement] = []
    keys: list[str] = []
    for name, text in sorted(sources.items()):
        statements += statements_of(name, text)
        keys += client_keys(name, text)
    for st in statements:
        judge(st, matrix, columns)
    data = [s for s in statements if s.kind in ("read", "rpc", *WRITES)]
    writes = [s for s in data if s.kind in WRITES]
    # every relation the signed-in role must be able to SELECT from: plain reads, embedded relations, and a write that
    # filters, returns rows or resolves a conflict
    reads = sorted({s.target for s in data if s.target and (s.kind == "read" or (s.kind in WRITES and (
        s.returning or s.columns or s.kind == "upsert")))} | {r for s in data for r, _ in s.embedded})
    calls = sorted({s.target for s in data if s.kind == "rpc" and s.target})
    asides = [s for s in statements if s.kind in ("comment", "string")]
    unchecked = sorted({r for r in reads + [s.target for s in writes] if r and r not in columns})

    def bad(kind: str) -> list[str]:
        return [f"{s.where()}: {v}" for s in statements for v in s.verdict if kind in v]

    write_bad = bad("may not insert") + bad("may not update") + bad("may not delete")
    checks: list[Check] = [
        (f"statements were read from git only: {len(sources)} source files of {APP_PATH} at the commit of {ref}", bool(sources),
         commit[:12]),
        ("every statement could be read for certain (no dynamic name, no spread, no other path to the Data API)",
         not bad("unreadable"), "; ".join(bad("unreadable")[:3])),
        ("every occurrence of .from( and .rpc( in the source is accounted for: a statement, a built-in, or a comment line",
         not any(s.verdict for s in asides), f"{len(data)} statement(s), {len(asides)} in comment lines"),
        ("the app's clients are made with the publishable key only, and no secret key name is read", not keys, "; ".join(keys[:3])),
        (f"every relation the app reads is readable for {ROLE} under the {matrix_name} matrix", not bad("may not read"),
         "; ".join(bad("may not read")[:3]) or f"{len(reads)} relation(s)"),
        ("every column the app names exists in the recorded 001-006 inventory", not bad("has no column"),
         "; ".join(bad("has no column")[:3]) or (f"not column-checked (added after 006): {', '.join(unchecked)}" if unchecked else "")),
        ("every direct write stays inside the column grants", not write_bad, "; ".join(write_bad[:3]) or f"{len(writes)} write(s)"),
        (f"every function the app calls is executable for {ROLE} under the {matrix_name} matrix", not bad("may not execute"),
         "; ".join(bad("may not execute")[:3]) or f"{len(calls)} function(s)"),
    ]
    if checkout is not None:
        checks += checkout_state(checkout, commit)
    return {"kind": REPORT_KIND, "ref": ref, "commit": commit, "matrix": matrix_name, "role": ROLE, "files": len(sources),
            "checkout": str(checkout.resolve()) if checkout is not None else None,
            "relations_read": reads, "functions_called": calls,
            "writes": [{"where": s.where(), "kind": s.kind, "relation": s.target, "columns": s.written, "returning": s.returning}
                       for s in writes],
            "storage_calls": [{"where": s.where(), "bucket": s.target, "calls": s.calls} for s in statements if s.kind == "storage"],
            "interpolated_filters": [s.where() for s in data if s.interpolated],
            "not_statements": [{"where": s.where(), "kind": s.kind, "line": s.target} for s in asides],
            "statements": [{"where": s.where(), "kind": s.kind, "target": s.target, "columns": s.columns, "written": s.written,
                            "embedded": s.embedded, "returning": s.returning, "calls": s.calls, "outside": s.verdict}
                           for s in statements if s.kind not in ("comment", "string")],
            "checks": [{"check": n, "ok": ok, "detail": d} for n, ok, d in checks],
            "passed": sum(1 for _, ok, _ in checks if ok), "failed": sum(1 for _, ok, _ in checks if not ok)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ref", required=True, help="the branch or commit the app in use runs from, as git names it")
    ap.add_argument("--matrix", default="009", choices=sorted(MATRICES), help="the privilege matrix to compare with")
    ap.add_argument("--repo", default=str(ROOT), help="a folder of the repository to read git objects from (default: the one "
                    "these tools lie in)")
    ap.add_argument("--checkout", help="the checkout the app runs from: confirm it is at that commit, unchanged under apps/web")
    ap.add_argument("--out", help="write the full report as JSON")
    a = ap.parse_args(argv)
    try:
        report = run_check(Path(a.repo), a.ref, a.matrix, Path(a.checkout) if a.checkout else None)
    except (RuntimeError, ValueError) as e:
        print(f"REFUSED: {e}")
        return 2
    print(f"# live app check — {a.ref} at {report['commit'][:12]}, matrix {a.matrix}, role {ROLE}")
    for c in report["checks"]:
        print(f"  [{'PASS' if c['ok'] else 'FAIL'}] {c['check']}" + (f" — {c['detail']}" if c["detail"] else ""))
    print(f"  reads: {len(report['relations_read'])} relations; direct writes: {len(report['writes'])}; functions: "
          f"{len(report['functions_called'])}; storage calls (listed, not judged): {len(report['storage_calls'])}; "
          f"filters with a value put in at run time: {len(report['interpolated_filters'])}")
    for w in report["writes"]:
        print(f"    write: {w['kind']} {w['relation']} ({', '.join(w['columns'])})" + (" returning" if w["returning"] else ""))
    for s in report["not_statements"]:
        print(f"    not a statement ({s['kind']}): {s['where']}: {s['line'][:100]}")
    if a.out:
        Path(a.out).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(f"## summary: {report['passed']} passed, {report['failed']} failed")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
