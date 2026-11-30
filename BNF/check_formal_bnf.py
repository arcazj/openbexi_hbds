"""Recognize the parser productions in HBDSQuery.bnf on an ANTLR token stream."""

import re
from collections import defaultdict
from functools import lru_cache


def read_productions(path):
    productions = defaultdict(list)
    syntax = path.read_text(encoding="utf-8").split("# Lexical rules.")[0]
    for line in map(str.strip, syntax.splitlines()):
        if not line or line.startswith("#"):
            continue
        if "::=" in line:
            lhs, rhs = map(str.strip, line.split("::=", 1))
        elif line.startswith("|"):
            rhs = line[1:]
        else:
            raise ValueError(f"Unrecognized BNF line: {line}")
        for alternative in rhs.split("|"):
            symbols = tuple(re.findall(r'"[^"]*"|<[\w-]+>|[A-Z_]+|ε', alternative))
            if not symbols or "".join(symbols) != "".join(alternative.split()):
                raise ValueError(f"Unrecognized BNF alternative: {alternative}")
            productions[lhs].append(() if symbols == ("ε",) else symbols)
    for alternatives in productions.values():
        for symbols in alternatives:
            for symbol in symbols:
                if symbol.startswith("<") and symbol not in productions:
                    raise ValueError(f"Undefined BNF production: {symbol}")
    return productions


def accepts(productions, token_stream, lexer):
    token_stream.fill()
    tokens = []
    for token in token_stream.tokens:
        if token.type == -1:
            tokens.append("EOF")
            continue
        name = lexer.symbolicNames[token.type]
        tokens.append(name if name in {"NAME", "VAR", "UINT", "NUMBER", "TEXT", "INVALID_CHAR"}
                      else '"' + token.text.upper() + '"')

    # Each recursive production consumes a terminal before re-entering itself.
    @lru_cache(maxsize=None)
    def ends_at(symbol, start):
        if symbol not in productions:
            return {start + 1} if start < len(tokens) and tokens[start] == symbol else set()
        ends = set()
        for alternative in productions[symbol]:
            positions = {start}
            for child in alternative:
                positions = {end for pos in positions for end in ends_at(child, pos)}
                if not positions:
                    break
            ends.update(positions)
        return ends

    try:
        return len(tokens) in ends_at("<request>", 0)
    finally:
        ends_at.cache_clear()
