"""Conservative evidence-oriented static SQL analysis; SQL is never executed."""
from __future__ import annotations
import re

OP = re.compile(r'\b(SELECT|INSERT|REPLACE|UPDATE|DELETE|MERGE|CREATE|ALTER|DROP|TRUNCATE|WITH|EXEC(?:UTE)?|CALL)\b',re.I)
CTE = re.compile(r'(?:\bWITH\b|,)\s*([A-Za-z_]\w*)\s+AS\s*\(',re.I)
PROCEDURE = re.compile(r'\b(?:EXEC(?:UTE)?|CALL)\s+(?:@[A-Za-z_]\w*\s*=\s*)?((?:\[[^\]]+\]|[`"]?\w+[`"]?)(?:\s*\.\s*(?:\[[^\]]+\]|[`"]?\w+[`"]?))*)',re.I)
IDENT = r'(?:\[[^\]]+\]|`[^`]+`|"[^"]+"|\#[A-Za-z_]\w*|[A-Za-z_]\w*)(?:\s*\.\s*(?:\[[^\]]+\]|`[^`]+`|"[^"]+"|[A-Za-z_]\w*))*'
TABLE = re.compile(r'\b(FROM|JOIN|UPDATE|INTO|REFERENCES|(?:CREATE|ALTER|DROP|TRUNCATE)\s+TABLE(?:\s+IF\s+(?:NOT\s+)?EXISTS)?|DELETE\s+FROM)\s+('+IDENT+r')',re.I)
COMMA_TABLE = re.compile(r'\s*,\s*('+IDENT+r')',re.I)

def _mask(sql: str, dialect: str = 'auto') -> str:
    """Mask strings/comments together; preserve character positions and line boundaries."""
    out=list(sql); i=0; n=len(sql)
    def blank(a,b):
        for k in range(a,b):
            if sql[k] not in '\r\n':out[k]=' '
    while i<n:
        c=sql[i]
        if c=="'":
            start=i;i+=1
            while i<n:
                if sql[i]=='\\':i+=2;continue
                if sql[i]=="'":
                    if i+1<n and sql[i+1]=="'":i+=2;continue
                    i+=1;break
                i+=1
            blank(start,min(i,n));continue
        # PostgreSQL dollar-quoted literal bodies may contain SQL-looking text.
        # A matching closing delimiter is required; unmatched delimiters are
        # left as text rather than guessed to be a literal.
        if c=='$' and dialect.lower() in {'auto','postgresql'}:
            tag=re.match(r'\$[A-Za-z_][A-Za-z_0-9]*\$|\$\$',sql[i:])
            if tag:
                delimiter=tag.group(0)
                end=sql.find(delimiter,i+len(delimiter))
                if end>=0:
                    end+=len(delimiter)
                    blank(i,end);i=end;continue
        if sql.startswith('/*',i):
            end=sql.find('*/',i+2);end=n if end<0 else end+2
            blank(i,end);i=end;continue
        if sql.startswith('--',i) or (c=='#' and (dialect.lower()=='mysql' or not (i+1<n and (sql[i+1].isalnum() or sql[i+1]=='_')))):
            end=sql.find('\n',i);end=n if end<0 else end
            blank(i,end);i=end;continue
        i+=1
    return ''.join(out)

def _normal_name(value: str) -> str:
    return '.'.join(piece.strip().strip('`"[]') for piece in re.split(r'\s*\.\s*',value))

def _depths(text: str) -> list[int]:
    depth=0; result=[]
    for c in text:
        result.append(depth)
        if c=='(':depth+=1
        elif c==')':depth=max(0,depth-1)
    return result

def analyze_sql(sql: str, *, dynamic: bool = False, dialect: str = 'auto') -> dict:
    """Return conservative structured references; offsets refer to original SQL."""
    if dialect.lower() not in {'auto','mysql','mariadb','sqlserver','postgresql','sqlite','oracle'}:
        raise ValueError('Unsupported SQL dialect: '+dialect)
    clean=_mask(sql,'mysql' if dialect.lower()=='mariadb' else dialect)
    # T-SQL batch separators are not SQL operations, but must be statement boundaries.
    clean=re.sub(r'(?im)^\s*GO\s*(?:--[^\n]*)?$',lambda m:' '*len(m.group()),clean)
    clean=re.sub(r'\bON\s+DUPLICATE\s+KEY\s+UPDATE\b[^;]*',lambda m:' '*len(m.group()),clean,flags=re.I)
    depths=_depths(clean)
    ctes={m.group(1).lower() for m in CTE.finditer(clean)}
    operations=[]
    for m in OP.finditer(clean):
        op=m.group(1).upper()
        if op in {'REPLACE','INSERT'}:
            # DML starts the statement (or is REPLACE INTO); not SQL string functions.
            tail=clean[m.end():].lstrip()
            before=clean[:m.start()].rstrip()
            if op=='REPLACE' and (tail.startswith('(') or not (not before or before[-1] in ';(' or tail.upper().startswith('INTO '))):continue
            if op=='INSERT' and tail.startswith('('):continue
        if op not in operations:operations.append(op)
    tables=[];seen=set()
    def add(identifier,access,offset):
        name=_normal_name(identifier)
        if not name or name.lower() in ctes or name.startswith('$') or name.lower() in ('select','where','set'):return
        key=name.lower()
        if key not in seen:
            seen.add(key);tables.append({'name':name,'access':access,'offset':offset,'temporary':name.startswith('#')})
    for m in TABLE.finditer(clean):
        keyword=m.group(1).upper()
        # EXTRACT(YEAR FROM ...), SUBSTRING(... FROM ...), TRIM(... FROM ...)
        if keyword=='FROM' and depths[m.start()]>0:
            enclosing=clean[:m.start()]
            opens=[]
            for j,ch in enumerate(enclosing):
                if ch=='(':opens.append(j)
                elif ch==')' and opens:opens.pop()
            if opens and re.search(r'\b(?:EXTRACT|SUBSTRING|TRIM)\s*$',enclosing[:opens[-1]],re.I):continue
        # An INTO target is a table only in INSERT/REPLACE or SELECT ... INTO;
        # procedural SELECT ... INTO variables is not necessarily a table.
        if keyword=='INTO' and dialect.lower() in {'oracle','postgresql'} and m.group(2).startswith('#'):
            continue
        add(m.group(2),keyword,m.start(2))
        if keyword=='FROM':
            # FROM a, b, c; stop at clauses or joins, not commas in subqueries.
            cursor=m.end(); base=depths[m.start()]
            while True:
                comma=COMMA_TABLE.match(clean,cursor)
                if not comma or depths[comma.start()]!=base:break
                add(comma.group(1),'FROM',comma.start(1));cursor=comma.end()
    procedures=[]
    for m in PROCEDURE.finditer(clean):
        name=_normal_name(m.group(1))
        if name not in procedures:procedures.append(name)
    return {'operations':operations,'tables':tables,'procedures':procedures,
            'dialect':dialect.lower(), 'analysis_scope':'static_lexical',
            'dynamic':bool(dynamic),'complete':not dynamic,
            'confidence':'partial' if dynamic else 'literal_static'}
