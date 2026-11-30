"""Correlated HBDS rows, predicates, grouping and projection."""

from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from operator import eq, ge, gt, le, lt, ne

from hbds_database import primitive_types
from hbds_typed_graph import ENTITY_TYPES, virtual_id
from hbds_workspace import reference, sum_entries

from .expressions import ATTRIBUTE_KINDS, field_name
from .generated.HBDSQueryParser import HBDSQueryParser as P
from .language import MISSING, QueryError, fail, iso_date, key, located, unquote

MAX_ROWS = 100000
COMPARE = {"=": eq, "!=": ne, "<": lt, "<=": le, ">": gt, ">=": ge}


@dataclass
class Cell:
    kind: str
    read: object
    # Atomic row expressions required outside aggregates.
    terms: frozenset = frozenset()
    aggregate: bool = False


def unknown(value):
    return value is MISSING or primitive(value) is None


def primitive(value):
    if (
        isinstance(value, dict)
        and value.get("encoding") == "hbds-value-v1"
        and value.get("domain") in ("null", "boolean", "string")
    ):
        return value["value"]
    return value


def expression_key(ctx):
    """Fold language names and bindings while preserving quoted HBDS labels."""
    if not hasattr(ctx, "getChildren"):
        return ctx.getText() if ctx.symbol.type == P.TEXT else ctx.getText().casefold()
    return tuple(expression_key(child) for child in ctx.getChildren())


def scalar_kind(value):
    return {bool: "boolean", int: "number", float: "number", str: "string", type(None): "null"}.get(
        type(value), "value"
    )


def numeric(value):
    if type(value) in (int, float):
        return Decimal(str(value)), None
    if isinstance(value, dict) and value.get("encoding") == "hbds-value-v1":
        domain = value.get("domain")
        if domain in ("integer", "float"):
            return Decimal(value["value"]), (domain, value.get("unit"))
        if domain == "rational":
            return Fraction(int(value["numerator"]), int(value["denominator"])), (domain, value.get("unit"))
    raise ValueError("Expected an ordered numeric value")


def compare(ctx, op, left, right):
    left, right = primitive(left), primitive(right)
    if unknown(left) or unknown(right):
        return None
    if isinstance(left, tuple) or isinstance(right, tuple):
        if not (
            isinstance(left, tuple) and isinstance(right, tuple) and left[0] == right[0] and op in ("=", "!=")
        ):
            fail(ctx, "References support equality within one TAD kind")
    elif type(left) in (int, float, dict) or type(right) in (int, float, dict):
        try:
            left, a = numeric(left)
            right, b = numeric(right)
        except (ValueError, TypeError, KeyError):
            fail(ctx, "Comparison requires compatible scalar values")
        if a != b:
            fail(ctx, "Numeric domains and units must agree")
    elif type(left) != type(right) or type(left) not in (bool, str):
        fail(ctx, "Comparison requires compatible scalar values")
    return COMPARE[op](left, right)


def aggregate_value(ctx, name, values):
    if not values:
        return None
    try:
        if name == "SUM":
            total = located(ctx, sum_entries)([{"state": "known", "value": v} for v in values], {})
            if isinstance(total, dict):
                return total
            answer = Decimal(total)
            return int(answer) if answer == int(answer) else float(answer)
        numbers = [numeric(v) for v in values]
    except QueryError:
        raise
    except (ValueError, TypeError, KeyError):
        fail(ctx, name + " requires compatible numeric values")
    domains = {d for _, d in numbers}
    if len(domains) != 1:
        fail(ctx, "Aggregate requires matching numeric domains and units")
    ordered = sorted(n for n, _ in numbers)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        answer = ordered[mid]
    elif isinstance(ordered[mid], Decimal):
        a, b = ordered[mid - 1 : mid + 1]
        precision = max(a.adjusted(), b.adjusted()) - min(a.as_tuple().exponent, b.as_tuple().exponent) + 3
        if precision > 10000:
            fail(ctx, "Median exceeds the numeric digit budget", "evaluation_limit")
        with localcontext() as context:
            context.prec = max(3, precision)
            answer = (a + b) / 2
    else:
        answer = (ordered[mid - 1] + ordered[mid]) / 2
    spec = numbers[0][1]
    if spec:
        domain, unit = spec
        if domain == "rational":
            result = {
                "domain": domain,
                "numerator": str(answer.numerator),
                "denominator": str(answer.denominator),
            }
        else:
            result = {
                "domain": "float" if domain == "integer" and answer != int(answer) else domain,
                "value": str(answer),
            }
        result["encoding"] = "hbds-value-v1"
        if unit is not None:
            result["unit"] = unit
        return result
    return int(answer) if answer == int(answer) else float(answer)


def truth_and(values):
    return False if False in values else None if None in values else True


def truth_or(values):
    return True if True in values else None if None in values else False


def wire(value):
    if value is MISSING:
        return {"state": "missing"}
    if isinstance(value, tuple):
        return reference(value)
    return value


class Report:
    def __init__(self, compiler, ctx):
        self.c = compiler
        self.ws = compiler.ws
        self.ctx = ctx
        self.sources = []
        self.row_names = []
        self.group_keys = {expression_key(g) for g in ctx.scalarValue()}
        for source in ctx.rowSource():
            name = source.VAR().getText().casefold()
            if name in self.c.bindings:
                fail(source, "Repeated binding " + name)
            plan = self.c.visit(source.expression())
            if plan.kind not in ENTITY_TYPES:
                fail(source, "FROM requires a TAD selection")
            self.sources.append((name, plan))
            self.row_names.append(name)
            self.c.bindings[name] = plan
        self.where = self.predicate(ctx.rowFilter, aggregates=False) if ctx.rowFilter else None
        self.groups = [self.scalar(g) for g in ctx.scalarValue()]
        self.columns = {}
        for projection in ctx.projection():
            cell = self.measure(projection.measure())
            value = projection.measure().scalarValue()
            if projection.fieldName():
                name = field_name(projection.fieldName())
            elif isinstance(value, P.RowBindingContext):
                name = (
                    value.attribute.text[1:-1].replace('""', '"')
                    if value.attribute
                    else value.VAR().getText()[1:]
                )
            else:
                name = projection.measure().getText()
            if name in self.columns:
                fail(projection, "Duplicate column " + name)
            self.columns[name] = cell
        self.having = self.predicate(ctx.groupFilter, aggregates=True) if ctx.groupFilter else None
        self.grouped = bool(
            self.groups
            or any(c.aggregate for c in self.columns.values())
            or self.having
            and self.having.aggregate
        )
        if self.having and not self.grouped:
            fail(ctx.groupFilter, "HAVING requires grouping or an aggregate")
        if self.grouped:
            bare = {
                s.VAR().getText().casefold()
                for s in ctx.scalarValue()
                if isinstance(s, P.RowBindingContext) and not s.attribute
            }
            for cell in list(self.columns.values()) + ([self.having] if self.having else []):
                for text, var in cell.terms:
                    if var not in bare:
                        fail(ctx, "Ungrouped row expression " + text)
        self.sort = []
        for s in ctx.sortKey():
            field = field_name(s.fieldName())
            if field not in self.columns:
                fail(s, "ORDER BY requires a projected column: " + field)
            self.sort.append((field, bool(s.DESC())))
        self.limit = int(ctx.UINT().getText()) if ctx.LIMIT() else None

    def scalar(self, ctx):
        cell = self.scalar_expression(ctx)
        if expression_key(ctx) in self.group_keys:
            cell.terms = frozenset()
        return cell

    def scalar_expression(self, ctx):
        if isinstance(ctx, P.RowLiteralContext):
            v = self.c.literal(ctx.literal())
            return Cell(scalar_kind(v), lambda row, group: v)
        if isinstance(ctx, (P.RowBindingContext, P.DeclaredValueContext)):
            var = ctx.VAR().getText().casefold()
            plan = self.c.variable(ctx)
            if plan.kind == "values":
                fail(ctx, "A report scalar cannot read a value list")
            terms = frozenset({(ctx.getText(), var)}) if var in self.row_names else frozenset()

            def bound(row):
                value = plan.read(row)
                if plan.kind in ENTITY_TYPES:
                    return self.c.exactly(ctx, value, var)
                return value

            if isinstance(ctx, P.RowBindingContext) and not ctx.attribute:
                return Cell(plan.kind, lambda row, group: bound(row), terms)
            if plan.kind != "object":
                fail(ctx, "Attribute values require an object binding")
            if isinstance(ctx, P.DeclaredValueContext):
                target = ctx.target()
                declaration = self.c.visit(target)
                if declaration.kind not in ATTRIBUTE_KINDS:
                    fail(ctx, "VALUE requires an attribute declaration")
                if target.VAR():
                    name = target.VAR().getText().casefold()
                    if name in self.row_names:
                        terms |= {(ctx.getText(), name)}

                def get_id(row):
                    item = self.c.exactly(ctx, declaration.read(row), "VALUE declaration")
                    identity = self.ws.describe(item)["declarationId"]
                    self.c.check_attribute_owner(ctx, identity, plan.owners)
                    return identity

                aid = get_id({}) if declaration.constant else None
            else:
                name = unquote(ctx.attribute)
                decl = self.c.exactly(ctx, self.c.attribute_declarations(ctx.attribute, name, plan.owners), name)
                aid = decl[1]

            def value(row, group):
                ref = bound(row)
                original = aid if aid is not None else get_id(row)
                attr = self.ws.entities.get(("objectAttribute", virtual_id("oa:", ref[1], original)), {})
                return attr.get("value", MISSING)

            domains = (
                (primitive_types(self.ws.attrs[aid][1].get("type")) or set()) - {"null"} if aid else set()
            )
            if "number" in domains:
                domains.discard("integer")
            dtype = next(iter(domains)) if len(domains) == 1 else "value"
            return Cell(dtype, value, terms)
        if isinstance(ctx, P.DisplayLabelContext):
            inner = self.scalar(ctx.scalarValue())
            if inner.kind not in ENTITY_TYPES:
                fail(ctx, "LABEL requires a TAD reference")
            return Cell("string", lambda row, group: self.ws.labels[inner.read(row, group)[:2]], inner.terms)
        left, right = [self.scalar(v) for v in ctx.scalarValue()]
        for v in (left, right):
            if v.kind not in ("string", "date", "null", "value"):
                fail(ctx, "DAYS_BETWEEN requires calendar dates")

        def days(row, group):
            a, b = left.read(row, group), right.read(row, group)
            if unknown(a) or unknown(b):
                return None
            try:
                return (iso_date(primitive(b)) - iso_date(primitive(a))).days
            except ValueError:
                fail(ctx, "DAYS_BETWEEN requires valid ISO calendar dates")

        return Cell("number", days, left.terms | right.terms)

    def measure(self, ctx, aggregates=True):
        name = ctx.start.text.upper()
        if not (ctx.COUNT() or ctx.SUM() or ctx.MEDIAN()):
            return self.scalar(ctx.scalarValue())
        if not aggregates:
            fail(ctx, "WHERE does not allow aggregates")
        inner = self.scalar(ctx.scalarValue()) if ctx.scalarValue() else None
        if name in ("SUM", "MEDIAN") and inner.kind not in (
            "number",
            "integer",
            "float",
            "value",
            "null",
            "rational",
            "complex",
            "quaternion",
            "octonion",
            "gaussianComplex",
        ):
            fail(ctx, name + " requires numeric inputs")

        def read(row, group):
            if inner is None:
                return len(group)
            vals = [inner.read(r, None) for r in group]
            vals = [v for v in vals if not unknown(v)]
            if name == "COUNT":
                return len({key(v) for v in vals}) if ctx.DISTINCT() else len(vals)
            return aggregate_value(ctx, name, vals)

        return Cell("number", read, aggregate=True)

    def predicate(self, ctx, aggregates):
        if isinstance(ctx, (P.PredicateContext, P.ConjunctionContext)):
            subs = ctx.conjunction() if isinstance(ctx, P.PredicateContext) else ctx.predicateTerm()
            cells = [self.predicate(p, aggregates) for p in subs]
            combine = truth_or if isinstance(ctx, P.PredicateContext) else truth_and
            return Cell(
                "boolean",
                lambda r, g: combine([c.read(r, g) for c in cells]),
                frozenset().union(*(c.terms for c in cells)),
                any(c.aggregate for c in cells),
            )
        if ctx.predicate():
            return self.predicate(ctx.predicate(), aggregates)
        if ctx.predicateTerm():
            cell = self.predicate(ctx.predicateTerm(), aggregates)

            def negate(r, g):
                v = cell.read(r, g)
                return None if v is None else not v

            return Cell("boolean", negate, cell.terms, cell.aggregate)
        cells = [self.measure(m, aggregates) for m in ctx.measure()]
        if not ctx.IS():
            kinds = {("number" if c.kind in ("integer", "float") else c.kind) for c in cells} - {
                "null",
                "value",
                "scalar",
            }
            if len(kinds) > 1:
                fail(ctx, "Incompatible comparison types: " + ", ".join(sorted(kinds)))
            if kinds & ENTITY_TYPES and (ctx.BETWEEN() or ctx.comparison().getText() not in ("=", "!=")):
                fail(ctx, "References support equality comparisons")

        def test(r, g):
            args = [c.read(r, g) for c in cells]
            if ctx.IS():
                matched = args[0] is MISSING if ctx.MISSING() else primitive(args[0]) is None
                return matched != bool(ctx.NOT())
            if ctx.BETWEEN():
                return truth_and([compare(ctx, ">=", args[0], args[1]), compare(ctx, "<=", args[0], args[2])])
            return compare(ctx, ctx.comparison().getText(), *args)

        return Cell(
            "boolean", test, frozenset().union(*(c.terms for c in cells)), any(c.aggregate for c in cells)
        )

    def run(self, env, offset, size):
        rows = [env]
        for name, plan in self.sources:
            expanded = []
            for row in rows:
                for item in plan.read(row):
                    expanded.append({**row, name: [item]})
                    if len(expanded) > MAX_ROWS:
                        fail(self.ctx, "Correlated row limit exceeded", "evaluation_limit")
            rows = expanded
        if self.where:
            rows = [r for r in rows if self.where.read(r, None) is True]
        if self.groups:
            buckets = {}
            for row in rows:
                group = tuple(key(c.read(row, None)) for c in self.groups)
                buckets.setdefault(group, []).append(row)
            groups = list(buckets.values())
        else:
            groups = [rows] if self.grouped else ([r] for r in rows)
        result, seen = [], {}
        for group in groups:
            row = group[0] if group else env
            if self.having and self.having.read(row, group) is not True:
                continue
            projected = {k: c.read(row, group) for k, c in self.columns.items()}
            sources = {r[n][0] for r in group for n in self.row_names}
            if self.ctx.DISTINCT():
                identity = tuple(key(v) for v in projected.values())
                if identity in seen:
                    seen[identity].update(sources)
                    continue
                seen[identity] = sources
            result.append((projected, sources))
        for field, reverse in reversed(self.sort):
            present = [r for r in result if not unknown(r[0][field])]
            absent = [r for r in result if unknown(r[0][field])]

            def sort_value(pair, field=field):
                value = primitive(pair[0][field])
                return numeric(value)[0] if isinstance(value, dict) else value

            try:
                result = sorted(present, key=sort_value, reverse=reverse) + absent
            except (ValueError, TypeError):
                fail(self.ctx, "ORDER BY requires comparable values")
        if self.limit is not None:
            result = result[: self.limit]
        page = result[offset : offset + size]
        return {
            "type": "table",
            "columns": [{"name": n, "type": c.kind} for n, c in self.columns.items()],
            "total": len(result),
            "offset": offset,
            "rows": [{k: wire(v) for k, v in r.items()} for r, _ in page],
            "sources": [[reference(v) for v in sorted(refs)] for _, refs in page],
        }
