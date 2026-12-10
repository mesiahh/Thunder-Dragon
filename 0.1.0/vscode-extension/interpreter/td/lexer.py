"""Lexer: turns Thunder Dragon source text into tokens."""
from __future__ import annotations

from .errors import TDError
from .realms import KEYWORDS

INT_MAX = 2 ** 63 - 1

OPERATORS = [
    "~>", "->", "=>", "**", "==", "!=", "<=", ">=", "+=", "-=", "*=", "/=", "%=", "?.",
    "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", "[", "]", "{", "}", ",", ":", ".", "?", "_",
]
# A newline after one of these does not end the statement (line continuation).
CONTINUE_AFTER_OPS = {"+", "-", "*", "/", "%", "**", "==", "!=", "<", ">", "<=", ">=", "=", "+=", "-=",
                      "*=", "/=", "%=", "->", "=>", ",", ".", "~>", "?."}
CONTINUE_AFTER_KW = {"and", "or", "not", "to", "until", "by", "otherwise", "into", "through"}


class Token:
    __slots__ = ("kind", "value", "line", "col", "end_col")

    def __init__(self, kind, value, line, col, end_col):
        self.kind = kind      # INT REAL STRING RUNE IDENT KW OP NEWLINE EOF
        self.value = value
        self.line = line
        self.col = col
        self.end_col = end_col

    def is_op(self, *ops):
        return self.kind == "OP" and self.value in ops

    def is_kw(self, *kws):
        return self.kind == "KW" and self.value in kws

    def __repr__(self):
        return f"Token({self.kind},{self.value!r},{self.line}:{self.col})"


class StringPart:
    """A piece of an interpolated string: literal text or an embedded expression."""
    __slots__ = ("text", "is_expr", "line", "col")

    def __init__(self, text, is_expr, line, col):
        self.text, self.is_expr, self.line, self.col = text, is_expr, line, col


ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "'": "'", "0": "\0"}


def tokenize(src: str, line_offset: int = 0, col_offset: int = 0) -> list[Token]:
    toks: list[Token] = []
    i, line, col = 0, 1 + line_offset, 1 + col_offset
    depth = 0  # depth of ( and [ : newlines inside are ignored
    n = len(src)

    def err(code, msg, l, c, ec=None, mentor=None):
        raise TDError(code, msg, l, c, ec, mentor)

    def add(kind, value, l, c, ec):
        toks.append(Token(kind, value, l, c, ec))

    while i < n:
        ch = src[i]
        # ---- newlines ----
        if ch == "\n":
            if depth == 0:
                prev = toks[-1] if toks else None
                cont = prev is not None and ((prev.kind == "OP" and prev.value in CONTINUE_AFTER_OPS)
                                             or (prev.kind == "KW" and prev.value in CONTINUE_AFTER_KW))
                if prev is not None and prev.kind != "NEWLINE" and not cont:
                    add("NEWLINE", "\n", line, col, col + 1)
            i += 1; line += 1; col = 1
            continue
        if ch in " \t\r":
            i += 1; col += 1
            continue
        # ---- comments ----
        if src.startswith("~~", i):
            while i < n and src[i] != "\n":
                i += 1; col += 1
            continue
        if src.startswith("~*", i):
            start_l, start_c = line, col
            nest = 0
            while i < n:
                if src.startswith("~*", i):
                    nest += 1; i += 2; col += 2
                elif src.startswith("*~", i):
                    nest -= 1; i += 2; col += 2
                    if nest == 0:
                        break
                elif src[i] == "\n":
                    i += 1; line += 1; col = 1
                else:
                    i += 1; col += 1
            if nest != 0:
                err("TD-S003", "this block comment is never closed.", start_l, start_c, start_c + 2,
                    "block comments start with ~* and end with *~ .")
            continue
        if src.startswith("//", i) or src.startswith("/*", i):
            err("TD-S005", f"'{src[i:i+2]}' is not a Thunder Dragon comment.", line, col, col + 2,
                "comments start with ~~ (one line) or ~* ... *~ (several lines).")
        # ---- numbers ----
        if ch.isdigit():
            start, sc = i, col
            while i < n and (src[i].isdigit() or src[i] == "_"):
                i += 1
            is_real = False
            if i < n and src[i] == "." and i + 1 < n and src[i + 1].isdigit():
                is_real = True
                i += 1
                while i < n and (src[i].isdigit() or src[i] == "_"):
                    i += 1
            if i < n and src[i] in "eE" and (i + 1 < n and (src[i + 1].isdigit() or
                                                             (src[i + 1] in "+-" and i + 2 < n and src[i + 2].isdigit()))):
                is_real = True
                i += 2
                while i < n and src[i].isdigit():
                    i += 1
            text = src[start:i].replace("_", "")
            col += i - start
            if is_real:
                add("REAL", float(text), line, sc, col)
            else:
                v = int(text)
                if v > INT_MAX:
                    err("TD-S007", "this whole number is too large for Int.", line, sc, col,
                        "the largest Int is 9223372036854775807.")
                add("INT", v, line, sc, col)
            continue
        # ---- identifiers / keywords ----
        if ch.isalpha() or ch == "_" and i + 1 < n and (src[i + 1].isalnum() or src[i + 1] == "_"):
            start, sc = i, col
            while i < n and (src[i].isalnum() or src[i] == "_"):
                i += 1
            word = src[start:i]
            col += i - start
            add("KW" if word in KEYWORDS else "IDENT", word, line, sc, col)
            continue
        # ---- text (Scroll) literals with interpolation ----
        if ch == '"':
            sl, sc = line, col
            i += 1; col += 1
            parts: list[StringPart] = []
            buf = []
            while True:
                if i >= n or src[i] == "\n":
                    err("TD-S003", "this text is never closed.", sl, sc, sc + 1,
                        'text starts and ends with " on the same line.')
                c = src[i]
                if c == '"':
                    i += 1; col += 1
                    break
                if c == "\\":
                    if i + 1 < n and src[i + 1] in ESCAPES:
                        buf.append(ESCAPES[src[i + 1]]); i += 2; col += 2
                        continue
                    err("TD-S001", "unknown escape in text.", line, col, col + 2,
                        'escapes are \\n, \\t, \\", \\\\ ; for a literal brace write {{ or }}.')
                if c == "{":
                    if src.startswith("{{", i):
                        buf.append("{"); i += 2; col += 2
                        continue
                    if buf:
                        parts.append(StringPart("".join(buf), False, line, col)); buf = []
                    i += 1; col += 1
                    ecol, estart = col, i
                    level, in_q = 1, False
                    while i < n and src[i] != "\n":
                        cc = src[i]
                        if in_q:
                            if cc == "\\":
                                i += 1; col += 1
                            elif cc == '"':
                                in_q = False
                        elif cc == '"':
                            in_q = True
                        elif cc == "{":
                            level += 1
                        elif cc == "}":
                            level -= 1
                            if level == 0:
                                break
                        i += 1; col += 1
                    if i >= n or src[i] != "}":
                        err("TD-S003", "an interpolation { ... } inside text is never closed.", line, ecol - 1, ecol,
                            'write "Total: {total}" with a closing brace.')
                    expr_src = src[estart:i]
                    if not expr_src.strip():
                        err("TD-S001", "empty { } inside text.", line, ecol - 1, ecol + 1,
                            "put an expression inside the braces, or write {{ }} for literal braces.")
                    parts.append(StringPart(expr_src, True, line, ecol))
                    i += 1; col += 1
                    continue
                if c == "}":
                    if src.startswith("}}", i):
                        buf.append("}"); i += 2; col += 2
                        continue
                    err("TD-S001", "a single } inside text.", line, col, col + 1, "write }} for a literal brace.")
                buf.append(c); i += 1; col += 1
            if buf or not parts:
                parts.append(StringPart("".join(buf), False, line, col))
            add("STRING", parts, sl, sc, col)
            continue
        # ---- rune literal ----
        if ch == "'":
            sc = col
            if i + 1 < n and src[i + 1] == "\\" and i + 3 < n and src[i + 3] == "'" and src[i + 2] in ESCAPES:
                add("RUNE", ESCAPES[src[i + 2]], line, sc, sc + 4); i += 4; col += 4
                continue
            if i + 2 < n and src[i + 2] == "'" and src[i + 1] not in "\n'":
                add("RUNE", src[i + 1], line, sc, sc + 3); i += 3; col += 3
                continue
            err("TD-S003", "a rune holds exactly one character, like 'a'.", line, sc, sc + 1,
                "use double quotes for text: \"hello\".")
        # ---- foreign symbols ----
        if ch == ";":
            err("TD-S004", "semicolons are not used in Thunder Dragon.", line, col, col + 1,
                "a statement ends at the end of its line. Remove the ';'.")
        if src.startswith("&&", i) or src.startswith("||", i):
            word = "and" if ch == "&" else "or"
            err("TD-S005", f"'{src[i:i+2]}' is written '{word}' in Thunder Dragon.", line, col, col + 2,
                f"logical operators are words: and, or, not. Write: a {word} b")
        if ch == "!" and not src.startswith("!=", i):
            err("TD-S005", "'!' is written 'not' in Thunder Dragon.", line, col, col + 1,
                "write: not finished   instead of   !finished")
        if ch == "~" and not src.startswith("~>", i):
            err("TD-S001", "a single '~' has no meaning.", line, col, col + 1,
                "~~ starts a comment and ~* ... *~ is a block comment.")
        # ---- operators ----
        for op in OPERATORS:
            if src.startswith(op, i):
                if op in ("(", "["):
                    depth += 1
                elif op in (")", "]"):
                    depth = max(0, depth - 1)
                add("OP", op, line, col, col + len(op))
                i += len(op); col += len(op)
                break
        else:
            err("TD-S001", f"unexpected character '{ch}'.", line, col, col + 1,
                "this character is not part of Thunder Dragon syntax.")
    if toks and toks[-1].kind != "NEWLINE":
        add("NEWLINE", "\n", line, col, col + 1)
    add("EOF", None, line, col, col + 1)
    return toks
