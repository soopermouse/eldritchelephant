"""Conservative PHP function/method references and cross-file resolution."""
from __future__ import annotations
import re

KEYWORDS={'if','elseif','while','for','foreach','switch','catch','function','fn','new','array',
'isset','empty','echo','eval','print','include','require','require_once','include_once',
'match','return','unset','list','exit','die','declare','use'}
FALLBACK_BUILTINS={'strlen','count','array_map','array_keys','array_values','array_merge','in_array',
'explode','implode','trim','ltrim','rtrim','sprintf','printf','substr','strpos','str_replace',
'preg_match','preg_replace','is_array','is_string','is_null','is_numeric','intval','floatval',
'json_encode','json_decode','header','session_start','getenv','define','defined',
'class_exists','function_exists','file_exists','dirname','basename','realpath','time','date',
'number_format','htmlspecialchars','htmlentities','strtolower','strtoupper','ucfirst',
'ucwords','compact','extract','print_r','var_dump','array_filter',
'array_reduce','array_column','array_unique','array_search','array_shift','array_push',
'array_pop','array_slice','array_reverse','array_sum','array_key_exists','str_contains',
'str_starts_with','str_ends_with','preg_split','preg_replace_callback','json_last_error',
'json_last_error_msg','filter_var','filter_input','get_class','method_exists',
'property_exists','is_callable','call_user_func','call_user_func_array'}
DECL = re.compile(r'\bfunction\s+&?\s*([A-Za-z_]\w*)\s*\(',re.I)
CALL = re.compile(r'(?<![\w$\\])([\\]?[A-Za-z_]\w*(?:\\[A-Za-z_]\w*)*)\s*\(',re.I)
DYNAMIC = re.compile(r'\$[A-Za-z_]\w*\s*\(|(?:->|::)\s*\$[A-Za-z_]\w*\s*\(')
CLASS = re.compile(r'\b(?:class|trait|interface)\s+([A-Za-z_]\w*)\b',re.I)

def _balanced_end(s: str, opening: int, left='(', right=')') -> int:
    depth=0
    for i in range(opening,len(s)):
        if s[i]==left:depth+=1
        elif s[i]==right:
            depth-=1
            if depth==0:return i+1
    return len(s)

def _blocks(symbols: str):
    """Balanced named/anonymous functions and classes, with linear delimiter matching.

    Uses the token-masked stream; strings and comments have been masked by the
    caller. This is lexical evidence, not full PHP AST semantics.
    """
    opens = {}; stack=[]
    for i, c in enumerate(symbols):
        if c in '({': stack.append((c,i))
        elif c in ')}' and stack:
            matching = '(' if c==')' else '{'
            if stack[-1][0] == matching:
                _, pos=stack.pop()
                opens[pos]=i+1
    classes=[]; functions=[]
    for m in CLASS.finditer(symbols):
        start=symbols.find('{',m.end())
        if start in opens and ';' not in symbols[m.end():start]:
            classes.append((m.start(),opens[start],m.group(1)))
    for m in re.finditer(r'\bfunction\s*&?\s*(?:[A-Za-z_]\w*\s*)?\(',symbols,re.I):
        paren=symbols.find('(',m.start()); end=opens.get(paren)
        if not end: continue
        brace=symbols.find('{',end)
        if brace not in opens or ';' in symbols[end:brace]:continue
        functions.append((m.start(),opens[brace]))
    return classes,functions

def reference_events(symbols: str, *, exclude_builtins: bool = True, source: str | None = None):
    declarations=[]
    classes,_=_blocks(symbols)
    for m in DECL.finditer(symbols):
        enclosing=[(end-start,name) for start,end,name in classes if start<m.start()<end]
        cls=min(enclosing)[1] if enclosing else None
        declarations.append({'name':(cls+'::' if cls else '')+m.group(1),'offset':m.start(1),'kind':'method' if cls else 'function'})
    calls=[]
    for m in CALL.finditer(symbols):
        name=m.group(1)
        if name.lower() in KEYWORDS or (exclude_builtins and name.lower() in FALLBACK_BUILTINS):continue
        prefix=symbols[max(0,m.start()-24):m.start()]
        if re.search(r'\b(?:function|new|fn)\s*&?\s*$',prefix,re.I):continue
        if re.search(r'(?:->|\?->|::)\s*$',prefix):continue
        calls.append({'name':name,'offset':m.start(1)})
    dynamic=[{'expression':m.group().strip(),'offset':m.start()} for m in DYNAMIC.finditer(symbols)]
    for m in re.finditer(r'\b(call_user_func(?:_array)?)\s*\(',symbols,re.I):
        dynamic.append({'expression':m.group(1),'offset':m.start(),'kind':'callable_dispatch'})
        if source is not None:
            arg=re.match(r"\s*(['\"])([A-Za-z_][\\\w]*)\1",source[m.end():])
            if arg:calls.append({'name':arg.group(2),'offset':m.start(),'resolution':'callable_string_candidate'})
    return declarations,calls,sorted(dynamic,key=lambda d:d['offset'])

def resolve_functions(declarations: list[dict], references: list[dict]):
    """Conservative, namespace-aware resolution, without inventing runtime dispatch.

    PHP unqualified names search the current namespace, then global functions.
    Fully qualified names do not fall back; explicit function imports take priority.
    Methods are never candidates for bare calls. Inheritance/traits are not guessed.
    """
    by_name = {}
    for d in declarations:
        if d.get('kind', 'function') != 'function':
            continue
        full = (d.get('namespace', '') + '\\' + d['name']).strip('\\')
        by_name.setdefault(full.casefold(), []).append(d)
    result = []
    for ref in references:
        raw = ref['name']
        namespace = ref.get('namespace', '').strip('\\')
        imports = ref.get('function_imports', {})
        if raw.startswith('\\'):
            options = [raw.lstrip('\\')]
        else:
            first, _, rest = raw.partition('\\')
            imported = next((target for alias, target in imports.items() if alias.casefold() == first.casefold()), None)
            if imported:
                options = [imported + ('\\' + rest if rest else '')]
            elif '\\' in raw:
                options = [(namespace + '\\' if namespace else '') + raw]
            else:
                options = [(namespace + '\\' if namespace else '') + raw]
                if namespace:
                    options.append(raw)
        choices = []
        for candidate in options:
            choices = by_name.get(candidate.casefold(), [])
            if choices:
                break
        result.append({**ref,
                       'resolution': ref.get('resolution') or (
                           'unique_static_candidate' if len(choices) == 1 else
                           'ambiguous' if len(choices) > 1 else 'unresolved_external_or_builtin'),
                       'candidates': [{'path': d['path'], 'line': d['line']} for d in choices]})
    return result
