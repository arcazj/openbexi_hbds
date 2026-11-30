"""ANTLR entry point, source diagnostics and typed application parameters."""

import json
import math
import re
from dataclasses import dataclass
from datetime import date
from functools import wraps

from antlr4 import CommonTokenStream, InputStream
from antlr4.error.ErrorListener import ErrorListener

from hbds_database import DatabaseError

from .generated.HBDSQueryLexer import HBDSQueryLexer
from .generated.HBDSQueryParser import HBDSQueryParser as Parser


class QueryError(DatabaseError):
    def __init__(self, code, message, status=422, **details):
        super().__init__(code, message, status)
        self.details = details


def public_errors(method):
    @wraps(method)
    def call(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except QueryError:
            raise
        except DatabaseError as exc:
            raise QueryError(exc.code, exc.message, exc.status, **getattr(exc, "details", {})) from exc
        except RecursionError as exc:
            raise QueryError("evaluation_limit", "Query nesting exceeds the evaluation limit") from exc

    return call


def fail(ctx, message, code="query_type_error"):
    token = ctx if hasattr(ctx, "column") else ctx.start
    raise QueryError(code, message, line=token.line, column=token.column)


def located(ctx, operation):
    def run(*args):
        try:
            return operation(*args)
        except QueryError:
            raise
        except DatabaseError as exc:
            raise QueryError(
                exc.code, exc.message, exc.status, line=ctx.start.line, column=ctx.start.column
            ) from exc

    return run


class Diagnostics(ErrorListener):
    def __init__(self):
        self.errors = []

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        self.errors.append({"line": line, "column": column, "message": msg})


def parse(text):
    if not isinstance(text, str) or not text.strip():
        raise QueryError("invalid_query_text", "A nonempty query string is required", 400)
    if len(text) > 131072:
        raise QueryError("evaluation_limit", "The query exceeds 131072 characters", 413)
    errors = Diagnostics()
    lexer = HBDSQueryLexer(InputStream(text))
    lexer.removeErrorListeners()
    lexer.addErrorListener(errors)
    stream = CommonTokenStream(lexer)
    stream.fill()
    lexical = [
        {"line": t.line, "column": t.column, "message": f"Unexpected character {t.text!r}"}
        for t in stream.tokens
        if t.type == lexer.INVALID_CHAR
    ]
    parser = Parser(stream)
    parser.removeErrorListeners()
    parser.addErrorListener(errors)
    try:
        tree = parser.request()
    except RecursionError as exc:
        raise QueryError("evaluation_limit", "Query nesting exceeds the parser limit") from exc
    if lexical or errors.errors:
        diagnostics = lexical + errors.errors
        first = diagnostics[0]
        raise QueryError(
            "lexical_error" if lexical else "syntax_error",
            first["message"],
            line=first["line"],
            column=first["column"],
            diagnostics=diagnostics,
        )
    allowed = (
        Parser.QueryStatementContext,
        Parser.BindStatementContext,
        Parser.ReportStatementContext,
        Parser.PathStatementContext,
    )
    for statement in tree.statement():
        if not isinstance(statement, allowed):
            raise QueryError(
                "read_only_query",
                "This query endpoint is read-only. Use the Edit workspace to change the structure.",
                403,
                line=statement.start.line,
                column=statement.start.column,
            )
    return tree


def unquote(token):
    return token.text[1:-1].replace('""', '"')


def iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Expected YYYY-MM-DD")
    return date.fromisoformat(value)


def parameters(raw):
    if not isinstance(raw, dict):
        raise QueryError("invalid_parameter", "parameters must be an object", 400)
    result = {}
    for name, value in raw.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name):
            raise QueryError("invalid_parameter", f"Invalid parameter name {name!r}")
        key = name.casefold()
        if key in result:
            raise QueryError("invalid_parameter", f"Duplicate parameter {name}")
        if isinstance(value, dict):
            if set(value) != {"type", "value"}:
                raise QueryError("invalid_parameter", f"Expected type and value for {name}")
            kind, value = value["type"], value["value"]
            types = {
                "string": (str,),
                "number": (float, int),
                "integer": (int,),
                "boolean": (bool,),
                "date": (str,),
                "null": (type(None),),
            }
            if not isinstance(kind, str) or type(value) not in types.get(kind, ()):
                raise QueryError("invalid_parameter", f"Invalid {kind} value for {name}")
            if kind == "date":
                try:
                    iso_date(value)
                except ValueError as exc:
                    raise QueryError("invalid_parameter", f"Invalid ISO calendar date for {name}") from exc
        if (
            type(value) not in (str, int, float, bool, type(None))
            or type(value) is float
            and not math.isfinite(value)
        ):
            raise QueryError("invalid_parameter", f"Expected a finite scalar or null for {name}")
        result[key] = value
    return result


@dataclass
class Plan:
    kind: str
    read: object
    # Concrete owners allow a bare attribute name to be resolved on its declaring class.
    owners: object = None
    constant: bool = False
    # Possible directed class pairs for links, even when a population is empty.
    endpoints: object = None


def fixed(kind, value, owners=None):
    return Plan(kind, lambda row: value, owners, True)


MISSING = object()


def key(value):
    """Hashable, type-aware identity for grouping, set operations and DISTINCT."""
    if value is MISSING:
        return ("missing",)
    if isinstance(value, tuple):
        return ("ref", value)
    if type(value) in (int, float):
        return ("number", value)
    return (type(value).__name__, json.dumps(value, ensure_ascii=False, sort_keys=True))
