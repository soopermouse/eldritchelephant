"""PHP-native token stream adapter and conservative expression analysis.

The tokenizer does not execute source. This is not a complete abstract syntax tree:
control-flow, interprocedural data flow and runtime SQL are not inferred.
"""
from __future__ import annotations
import bisect
import json
import re
import shutil
import subprocess
from pathlib import Path

TOKENIZER = Path(__file__).with_name('php_tokens.php')

class LineIndex:
    def __init__(self, text: str):
        self.newlines = [i for i, ch in enumerate(text) if ch == '\n']
    def at(self, offset: int) -> int:
        return bisect.bisect_left(self.newlines, offset) + 1


class PhpTokenizer:
    """A single long-lived PHP worker per scan. Falls back safely if unavailable."""
    def __init__(self):
        self.proc = None
        if shutil.which('php'):
            try:
                self.proc = subprocess.Popen(['php', str(TOKENIZER), '--stream'], stdin=subprocess.PIPE,
                                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                             text=True, encoding='utf-8', bufsize=1)
            except OSError:
                self.proc = None

    def tokenize(self, source: str):
        if self.proc is None or self.proc.poll() is not None: return None
        try:
            self.proc.stdin.write(json.dumps({'source': source}, ensure_ascii=False) + '\n')
            self.proc.stdin.flush()
            val=json.loads(self.proc.stdout.readline())
            if len(val['code']) != len(source) or len(val['symbols']) != len(source): return None
            return val['code'],val['symbols']
        except (OSError, ValueError, KeyError, TypeError, BrokenPipeError):
            self.close()
            return None

    def close(self):
        if self.proc is not None:
            try:
                self.proc.stdin.close()
                self.proc.terminate()
                self.proc.wait(timeout=2)
            except (OSError, subprocess.SubprocessError):
                self.proc.kill()
            try: self.proc.stdout.close()
            except OSError: pass
            self.proc=None


def tokenize(source: str):
    """Standalone compatibility tokenizer (scanner uses one persistent worker)."""
    worker=PhpTokenizer()
    try: return worker.tokenize(source)
    finally: worker.close()

def call_argument(text: str, pos: int) -> str:
    """Get first argument of an opening parenthesis without splitting inside strings."""
    depth = 0; quote = None; i = pos
    while i < len(text):
        c = text[i]
        if quote:
            if c == '\\': i += 2; continue
            if c == quote: quote = None
        else:
            if c in ('"', "'", '`'): quote = c
            elif c in '([{': depth += 1
            elif c in ')]}':
                if depth == 0: return text[pos:i].strip()
                depth -= 1
            elif c == ',' and depth == 0: return text[pos:i].strip()
        i += 1
    return text[pos:].split(';',1)[0].strip()

LITERAL = re.compile(r'''\s*(?:'((?:\\.|[^'\\])*)'|"((?:\\.|[^"\\])*)")''', re.S)

def sql_fragments(expression: str, variables: dict[str,str] | None = None):
    """Statically recover literal SQL fragments; NEVER call it a complete query if dynamic."""
    variables = variables or {}
    expression = expression.strip()
    if re.fullmatch(r'\$[a-zA-Z_]\w*', expression) and expression in variables:
        return variables[expression], False, True
    fragments = []
    spans = []
    for m in LITERAL.finditer(expression):
        fragments.append(m.group(1) if m.group(1) is not None else m.group(2))
        spans.append((m.start(),m.end()))
    if not fragments: return '', True, False
    blank = list(expression)
    for start,end in spans:
        blank[start:end] = [' '] * (end-start)
    rest = ''.join(blank)
    dynamic = bool(re.search(r'[^\s.()+]',rest)) or any(re.search(r'(?<!\\)\$(?:[A-Za-z_]|\{)',f) for f in fragments)
    # Join literals, with a space so JOIN following an interpolated identifier survives.
    return ' '.join(fragments), dynamic, True


def argument_list(text: str, pos: int) -> list[str]:
    parts=[]; start=pos; depth=0; quote=None; i=pos
    while i<len(text):
        ch=text[i]
        if quote:
            if ch=='\\': i+=2; continue
            if ch==quote: quote=None
        elif ch in ('"', "'", '`'): quote=ch
        elif ch in '([{': depth+=1
        elif ch in ')]}':
            if depth==0:
                parts.append(text[start:i].strip()); return parts
            depth-=1
        elif ch==',' and depth==0:
            parts.append(text[start:i].strip());start=i+1
        i+=1
    return parts
