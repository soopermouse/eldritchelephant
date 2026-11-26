"""Conservative control-dependence for PHP lexical SQL recovery.

No branch is assumed to execute. Mutations in conditional/loop blocks can
contribute candidate evidence, but never claim that a complete SQL query was
statically recovered from such mutations.
"""
from __future__ import annotations
import bisect
import re

CONTROL = re.compile(r'\b(?:if|elseif|else|switch|for|foreach|while|do|try|catch|finally)\b', re.I)


def conditional_ranges(symbols: str) -> list[tuple[int, int]]:
    """Find control-dependent brace bodies in masked PHP tokens, O(n)."""
    stack = []
    pairs = {}
    for i, c in enumerate(symbols):
        if c == '{':
            stack.append(i)
        elif c == '}' and stack:
            pairs[stack.pop()] = i + 1
    ranges = []
    for m in CONTROL.finditer(symbols):
        # Avoid matching method names such as $obj->for() or function names.
        if m.start() and (symbols[m.start()-1].isalnum() or symbols[m.start()-1] == '_'):
            continue
        pos = m.end()
        if symbols[pos:].lstrip().startswith('('):
            pos = symbols.find('(', pos)
            depth = 0
            for i in range(pos, len(symbols)):
                if symbols[i] == '(': depth += 1
                elif symbols[i] == ')':
                    depth -= 1
                    if depth == 0:
                        pos = i + 1
                        break
        while pos < len(symbols) and symbols[pos].isspace(): pos += 1
        if pos in pairs:
            ranges.append((pos, pairs[pos]))
        elif pos < len(symbols):
            # Single-statement branch, conservatively ending at next semicolon.
            end = symbols.find(';', pos)
            if end >= 0: ranges.append((pos, end + 1))
    # Merge overlapping/nested control regions; querying remains logarithmic.
    merged=[]
    for a,b in sorted(ranges):
        if merged and a <= merged[-1][1]:
            merged[-1]=(merged[-1][0], max(b,merged[-1][1]))
        else: merged.append((a,b))
    return merged


def is_conditional(offset: int, ranges: list[tuple[int, int]]) -> bool:
    # Small files usually have few branches; avoid sorting/scanning per event.
    i = bisect.bisect_right(ranges, (offset, float('inf'))) - 1
    return i >= 0 and offset < ranges[i][1]
