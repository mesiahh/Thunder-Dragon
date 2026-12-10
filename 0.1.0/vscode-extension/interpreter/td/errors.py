"""Diagnostics for Thunder Dragon: error codes, mentor messages and formatting.

Every diagnostic has a code (TD-xxxx), a one-line message, and - in the
foundation realm - a "mentor" line that explains the rule in beginner terms.
"""
from __future__ import annotations

import textwrap

# code -> (title, long explanation used by `td explain`)
CATALOGUE = {
    # ---- syntax ----
    "TD-S001": ("Unexpected symbol",
                "The parser found something it did not expect at this point. Check for a missing "
                "operator, an extra symbol, or two statements written on the same line."),
    "TD-S002": ("Missing parentheses or braces",
                "Thunder Dragon requires parentheses around conditions and braces around every body:\n"
                "    sense (x > 0) { ... }\n    cultivate (n > 0) { ... }\n"
                "Braces are mandatory even for a single statement. This prevents the kind of bug where "
                "a line looks like it is inside an if-statement but is not."),
    "TD-S003": ("Unterminated text or comment",
                "A text literal (\"...\"), rune ('a') or block comment (~* ... *~) was opened but never closed. "
                "Text literals must end on the same line they start."),
    "TD-S004": ("Semicolons are not used",
                "Thunder Dragon ends each statement at the end of the line, so semicolons are not needed. "
                "Put each statement on its own line."),
    "TD-S005": ("Symbol from another language",
                "Some symbols from C, Java or Python have Thunder Dragon equivalents:\n"
                "    //  ->  ~~   (comment)\n    /* */ -> ~* *~ (block comment)\n"
                "    &&  ->  and\n    ||  ->  or\n    !   ->  not"),
    "TD-S006": ("Statement outside awaken",
                "At the top level of a file you may only declare dao constants, arts (functions) and the awaken "
                "block. Ordinary statements belong inside awaken { ... } or inside an art."),
    "TD-S007": ("Invalid number",
                "Whole numbers must fit in 64 bits (up to 9223372036854775807). Real numbers need digits after "
                "the decimal point, for example 2.0 rather than 2."),
    # ---- realm ----
    "TD-R001": ("Realm not available",
                "Every Thunder Dragon file states its realm on the first line. This prototype implements the "
                "Foundation realm, so foundation-level programs begin with:\n    realm foundation\n"
                "The higher realms (qi_gathering, bone_tempering, profound_heaven) are specified in the language "
                "design document and will be implemented in later phases. nine_heavens is reserved."),
    "TD-R002": ("Feature from a higher realm",
                "Realms unlock features in stages so that beginners meet the core of the language first. "
                "This feature belongs to a higher realm than the file declares. Either remove it or raise the realm "
                "line (once that realm is implemented)."),
    # ---- static errors ----
    "TD-E101": ("Unknown name",
                "The name has not been declared. Declare variables with seal or flow before using them, and check "
                "the spelling: names are case-sensitive."),
    "TD-E102": ("Name already declared",
                "A name can be declared only once in the same art. Thunder Dragon also forbids re-declaring a name "
                "inside a nested block of the same art, because two variables with one name are easy to confuse."),
    "TD-E103": ("Type mismatch",
                "Every value has a type (Int, Real, Bool, Rune, Scroll, List<T>) and operations must use matching "
                "types. Thunder Dragon never converts types silently."),
    "TD-E104": ("Sealed value cannot change",
                "seal creates a value that stays fixed after it is declared; dao creates a constant fixed before the "
                "program runs. Only flow variables can be changed. Parameters and loop variables are sealed too."),
    "TD-E105": ("Condition is not Bool",
                "sense and cultivate need a yang/yin (Bool) condition. Unlike C, numbers are not treated as true or "
                "false: compare explicitly, for example  sense (count != 0) { ... }"),
    "TD-E106": ("Int and Real mixed",
                "Int and Real are different types and are never mixed automatically, so precision is never lost by "
                "accident. Convert explicitly: n.to_real() turns an Int into a Real; r.round() or r.floor() turns a "
                "Real into an Int."),
    "TD-E107": ("Wrong arguments",
                "The call does not match the art's parameters: check how many arguments it needs, their types, and "
                "the spelling of any named arguments."),
    "TD-E108": ("Missing bestow",
                "An art with a return type (-> Type) must bestow a value on every path. If a sense block bestows, "
                "make sure the otherwise path bestows as well, or add a bestow at the end."),
    "TD-E109": ("Misplaced bestow",
                "bestow returns from an art. An art without a return type uses a bare bestow; an art with a return "
                "type must bestow a value. The awaken block is not an art and cannot bestow."),
    "TD-E110": ("Loop control outside a loop",
                "breakthrough (leave the loop) and persist (skip to the next cycle) may only appear inside "
                "cultivate or circulate."),
    "TD-E111": ("dao needs a constant",
                "A dao constant is fixed before the program runs, so its value must be built only from literals, "
                "other dao constants and operators - not from variables or art calls. Use seal for values computed "
                "while the program runs."),
    "TD-E112": ("awaken block",
                "A program needs exactly one awaken { ... } block: it is where execution starts."),
    "TD-E113": ("Type of an empty list",
                "An empty list [] has no elements to infer a type from. Write the type explicitly, for example:\n"
                "    flow names: List<Scroll> = []"),
    "TD-E114": ("Chained comparison",
                "a < b < c is not allowed because in C it compiles but means something different. Write it as:\n"
                "    a < b and b < c"),
    "TD-E115": ("Unknown member",
                "The value has no property or art with this name. Properties are read without parentheses "
                "(text.size); arts are called with parentheses (list.sum())."),
    "TD-E116": ("Value not used",
                "This line computes a value but does nothing with it. Did you mean to store it (seal x = ...), "
                "print it (proclaim(...)), or assign with = instead of comparing with == ?"),
    "TD-W301": ("Naming convention",
                "Thunder Dragon convention: variables and arts in snake_case, dao constants in UPPER_SNAKE_CASE, "
                "types in PascalCase. This is a warning only."),
    # ---- runtime deviations ----
    "TD-D201": ("Division by zero",
                "Dividing by zero has no answer, so the program stops (a qi deviation). Check the divisor first with "
                "sense (d != 0) { ... }."),
    "TD-D202": ("Index out of range",
                "Lists and scrolls are indexed from 0 to size - 1. Check the index before using it."),
    "TD-D203": ("Integer overflow",
                "The result does not fit in a 64-bit Int. Thunder Dragon stops rather than wrapping around silently "
                "as C does."),
    "TD-D205": ("Recursion too deep",
                "An art called itself (directly or indirectly) too many times. Make sure every recursive art has a "
                "case that stops."),
    "TD-D206": ("Invalid operation",
                "The operation cannot be performed on these values (for example, a negative exponent for Int)."),
}


class Diagnostic:
    def __init__(self, code, message, line, col=1, end_col=None, mentor=None, severity="error"):
        self.code = code
        self.message = message
        self.line = line
        self.col = col
        self.end_col = end_col if end_col is not None else col + 1
        self.mentor = mentor
        self.severity = severity
        self.extra = {}

    def to_json(self):
        d = {"code": self.code, "severity": self.severity, "line": self.line, "col": self.col,
             "endCol": self.end_col, "message": self.message, "mentor": self.mentor or ""}
        d.update(self.extra)
        return d


class TDError(Exception):
    """A compile-time error (lexer, parser or checker)."""

    def __init__(self, code, message, line, col=1, end_col=None, mentor=None):
        super().__init__(message)
        self.diag = Diagnostic(code, message, line, col, end_col, mentor)


class TDDeviation(Exception):
    """A run-time failure: qi deviation."""

    def __init__(self, code, message, line, mentor=None):
        super().__init__(message)
        self.diag = Diagnostic(code, message, line, 1, 2, mentor, "deviation")


def _wrap(text, indent):
    lines = []
    for para in text.split("\n"):
        wrapped = textwrap.wrap(para, 66) or [""]
        lines.extend(wrapped)
    return ("\n" + " " * indent).join(lines)


def format_diag(d: Diagnostic, source: str | None = None, mentor_on: bool = True) -> str:
    label = {"error": "error", "warning": "warning", "deviation": "qi deviation"}[d.severity]
    out = [f"{label}[{d.code}] line {d.line}: {d.message}"]
    if source is not None and d.line >= 1:
        src_lines = source.split("\n")
        if d.line <= len(src_lines):
            text = src_lines[d.line - 1].rstrip("\r").replace("\t", "    ")
            num = str(d.line)
            out.append(f"  {num} | {text}")
            if d.severity != "deviation":
                width = max(1, min(d.end_col, len(text) + 1) - d.col)
                out.append(f"  {' ' * len(num)} | {' ' * (d.col - 1)}{'^' * width}")
    if mentor_on and d.mentor:
        out.append("  mentor: " + _wrap(d.mentor, 10))
    return "\n".join(out)


def explain(code: str) -> str:
    code = code.upper()
    if not code.startswith("TD-"):
        code = "TD-" + code
    if code not in CATALOGUE:
        return f"Unknown code {code}. Codes look like TD-E104 or TD-S002."
    title, text = CATALOGUE[code]
    return f"{code}: {title}\n\n{text}"
