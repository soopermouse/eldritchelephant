"""Read-only, evidence-backed repository inventory and architecture mapper.

This is a conservative lexical mapper, NOT a full PHP parser, dynamic tracer, or
behavioral equivalence verifier. All claims are tied to path and line evidence.
"""
from __future__ import annotations

import hashlib
import os
import posixpath
import json
import re
from .parser import LineIndex, PhpTokenizer, tokenize, call_argument, sql_fragments
from .sql_analysis import analyze_sql, OP as SQL_OP
from .function_refs import reference_events, resolve_functions
from .flow import conditional_ranges, is_conditional
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

EXCLUDED = {'.git', '.svn', '.hg', 'node_modules', 'vendor', '.venv', 'venv', '.idea'}
SOURCE_AMBIGUOUS = {'cache', 'var', 'logs', 'dist', 'build'}
MAX_SIZE = 2_000_000
EXTENSIONS = {'.php', '.inc', '.phtml', '.sql', '.js', '.jsx', '.ts', '.tsx', '.html', '.htm', '.twig', '.blade.php', '.json', '.xml', '.yml', '.yaml', '.lock', '.htaccess', '.sh', '.css'}
FRAMEWORKS = {
 'symfony/framework-bundle': ('Symfony', 'framework'), 'symfony/console': ('Symfony Console', 'component'),
 'symfony/http-foundation': ('Symfony HttpFoundation', 'component'), 'symfony/routing': ('Symfony Routing', 'component'),
 'symfony/event-dispatcher': ('Symfony EventDispatcher', 'component'), 'symfony/dependency-injection': ('Symfony DependencyInjection', 'component'),
 'symfony/security-bundle': ('Symfony Security', 'component'), 'laravel/framework': ('Laravel', 'framework'),
 'illuminate/database': ('Illuminate Database', 'component'), 'illuminate/console': ('Illuminate Console', 'component'),
 'illuminate/support': ('Illuminate Support', 'component'), 'illuminate/validation': ('Illuminate Validation', 'component'),
 'zendframework/zendframework': ('Zend Framework', 'framework'), 'zendframework/zend-db': ('Zend DB', 'component'),
 'laminas/laminas-mvc': ('Laminas MVC', 'framework'), 'laminas/laminas-db': ('Laminas DB', 'component'),
 'codeigniter4/framework': ('CodeIgniter', 'framework'), 'cakephp/cakephp': ('CakePHP', 'framework'),
 'yiisoft/yii2': ('Yii', 'framework'), 'slim/slim': ('Slim', 'framework'),
 'doctrine/orm': ('Doctrine ORM', 'component'), 'doctrine/dbal': ('Doctrine DBAL', 'component'),
 'twig/twig': ('Twig', 'component'), 'smarty/smarty': ('Smarty', 'component'),
 'guzzlehttp/guzzle': ('Guzzle', 'component'), 'monolog/monolog': ('Monolog', 'component'),
 'phpunit/phpunit': ('PHPUnit', 'tool'),
}
PREFIXES = {
 'Symfony\\Component\\Console\\': 'Symfony Console', 'Symfony\\Component\\HttpFoundation\\': 'Symfony HttpFoundation',
 'Symfony\\Component\\Routing\\': 'Symfony Routing', 'Symfony\\Component\\EventDispatcher\\': 'Symfony EventDispatcher',
 'Symfony\\Component\\DependencyInjection\\': 'Symfony DependencyInjection',
 'Illuminate\\Database\\': 'Illuminate Database', 'Illuminate\\Console\\': 'Illuminate Console',
 'Illuminate\\Validation\\': 'Illuminate Validation', 'Zend_Db': 'Zend DB',
 'Zend\\Db\\': 'Zend DB', 'Laminas\\Db\\': 'Laminas DB', 'Doctrine\\ORM\\': 'Doctrine ORM',
 'Doctrine\\DBAL\\': 'Doctrine DBAL', 'Twig\\': 'Twig', 'Smarty': 'Smarty',
 'GuzzleHttp\\': 'Guzzle', 'Monolog\\': 'Monolog',
}
JS_LIBS = {'jquery': 'jQuery', 'jquery-ui': 'jQuery UI', 'bootstrap': 'Bootstrap', 'vue': 'Vue', 'react': 'React', 'angular': 'Angular'}
SQL_TABLE = re.compile(r'\b(?:FROM|JOIN|UPDATE|(?:INSERT|REPLACE)\s+INTO|(?:CREATE|ALTER|DROP|TRUNCATE)\s+TABLE(?:\s+IF\s+(?:NOT\s+)?EXISTS)?|REFERENCES)\s+[`"\[]?([a-zA-Z_][\w.]*)', re.I)



def id_for(kind: str, name: str) -> str:
    return kind + ':' + hashlib.sha1(name.encode('utf-8')).hexdigest()[:14]


@dataclass
class Evidence:
    path: str
    line: int
    excerpt: str
    method: str = 'static'


@dataclass
class Node:
    id: str
    kind: str
    label: str
    attributes: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Edge:
    source: str
    target: str
    relationship: str
    confidence: str
    evidence: list[dict[str, Any]] = field(default_factory=list)


class Graph:
    def __init__(self) -> None:
        self.nodes: dict[str, Node] = {}
        self.edges: dict[tuple[str, str, str], Edge] = {}
        self.findings: list[dict[str, Any]] = []
        self._evidence_seen: dict[tuple, set[tuple]] = defaultdict(set)
        self._finding_seen: set[tuple] = set()

    def node(self, kind: str, label: str, *, evidence: dict | None = None, **attrs: Any) -> str:
        key = id_for(kind, label)
        if key not in self.nodes:
            self.nodes[key] = Node(key, kind, label)
        self.nodes[key].attributes.update(attrs)
        if evidence:
            sig = (evidence.get("path"), evidence.get("line"), evidence.get("excerpt"))
            k = ("node", key)
            if sig not in self._evidence_seen[k]:
                self._evidence_seen[k].add(sig); self.nodes[key].evidence.append(evidence)
        return key

    def edge(self, a: str, b: str, relationship: str, confidence: str, evidence: dict | None = None) -> None:
        key = a, b, relationship
        if key not in self.edges:
            self.edges[key] = Edge(a, b, relationship, confidence)
        item = self.edges[key]
        if evidence:
            sig = (evidence.get("path"), evidence.get("line"), evidence.get("excerpt"))
            k = ("edge",) + key
            if sig not in self._evidence_seen[k]:
                self._evidence_seen[k].add(sig); item.evidence.append(evidence)
        ranks = {'inferred': 0, 'declared': 1, 'referenced': 2, 'observed': 3}
        if ranks.get(confidence, 0) > ranks.get(item.confidence, 0):
            item.confidence = confidence

    def finding(self, severity: str, code: str, description: str, evidence: dict | None = None) -> None:
        record = {'severity': severity, 'code': code, 'description': description}
        if evidence: record['evidence'] = evidence
        sig = (severity, code, description, str(record.get("evidence")))
        if sig not in self._finding_seen:
            self._finding_seen.add(sig); self.findings.append(record)

    def export(self) -> dict[str, Any]:
        return {'schema_version': '0.1', 'nodes': [asdict(n) for n in sorted(self.nodes.values(), key=lambda x: (x.kind, x.label))],
                'edges': [asdict(e) for e in sorted(self.edges.values(), key=lambda x: (x.relationship, x.source, x.target))],
                'findings': self.findings}


def ev(path: str, lineno: int, content: str) -> dict:
    return asdict(Evidence(path, lineno, content.strip()[:180]))


def line_of(text: str, start: int) -> int:
    return text.count('\n', 0, start) + 1


def safe_str(path: Path) -> str | None:
    try:
        if path.stat().st_size > MAX_SIZE: return None
        return path.read_text(encoding='utf-8', errors='replace')
    except (OSError, PermissionError):
        return None


class Scanner:
    def __init__(self, root: Path, max_files: int = 15000, config: dict | None = None):
        self.root = root.resolve()
        self.max_files = max_files
        self.graph = Graph()
        # Only retain package manifests; source content is processed as a stream.
        self.files: dict[str, str] = {}
        self.discovered_paths: set[str] = set()
        self.referenced_tables: set[str] = set()
        self.declared_packages: dict[str, str] = {}
        self.stats = Counter()
        self.class_declarations: dict[str, str] = {}
        self.pending_symbols: list[tuple[str, str, str, dict]] = []
        self.config = config or {}
        self.sql_dialect = self.config.get('sql_dialect', 'auto')
        self.include_paths = [str(p).strip("/") for p in self.config.get("include_paths", [])]
        self.db_wrappers = {str(x).lower() for x in (self.config.get("database_wrappers") or self.config.get("database_functions", []))}
        self.procedure_prefixes = tuple(str(x).lower() for x in (self.config.get("procedure_prefixes") or self.config.get("stored_procedure_prefixes", [])))
        self.parser_stats = Counter()
        self.sql_statements = []
        self.function_declarations = []
        self.function_references = []
        self.dynamic_function_references = []
        self.method_references = []
        self._tokenizer = None
        self.wrapper_labels = {str(x).lower(): str(x) for x in (self.config.get("database_wrappers") or self.config.get("database_functions", []))}

    def scan(self) -> dict[str, Any]:
        if not self.root.is_dir(): raise ValueError('Input must be a directory')
        project = self.graph.node('application', self.root.name)
        source_paths: list[Path] = []
        for base, dirs, files in os.walk(self.root, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDED and not (Path(base)/d).is_symlink())
            for name in sorted(files):
                path = Path(base)/name
                if path.is_symlink(): continue
                rel = path.relative_to(self.root).as_posix()
                if path.suffix.lower() not in EXTENSIONS and name not in {'composer.json','composer.lock','package.json','.htaccess','Dockerfile'}: continue
                if len(source_paths) >= self.max_files:
                    self.graph.finding('warning','FILE_LIMIT',f'Maximum file count ({self.max_files}) reached'); break
                source_paths.append(path)
            if len(source_paths) >= self.max_files: break
        self.discovered_paths = {p.relative_to(self.root).as_posix() for p in source_paths}
        ambiguous = sorted({part for rel in self.discovered_paths for part in Path(rel).parts[:-1] if part in SOURCE_AMBIGUOUS})
        for part in ambiguous:
            self.graph.finding('info','AMBIGUOUS_SOURCE_FOLDER',f'Scanning source under a folder named {part!r}; no silent exclusion')
        self._tokenizer = PhpTokenizer()
        for file in source_paths:
            rel = file.relative_to(self.root).as_posix(); ext=file.suffix.lower()
            txt = safe_str(file)
            if txt is None:
                self.graph.finding('info','FILE_SKIPPED',f'Unreadable or over-size file: {rel}'); continue
            if rel in {'composer.json','composer.lock','package.json'}: self.files[rel] = txt
            fnode = self.graph.node('file',rel,extension=ext)
            self.graph.edge(project,fnode,'contains','observed')
            self.stats['files'] += 1
            if ext in ('.php','.phtml','.inc'):
                self._php(rel,txt,fnode)
                if '<?' not in txt: self._web(rel,txt,fnode) if '<script' in txt.lower() else None
            elif ext in ('.html','.htm','.twig'):
                self._web(rel,txt,fnode)
                if re.search(r'<\?(?:php|=|\s)',txt,re.I): self._php(rel,txt,fnode,embedded=True)
            elif ext=='.sql': self._sql(rel,txt,fnode)
            elif ext in ('.js','.jsx','.ts','.tsx'): self._web(rel,txt,fnode)
        self._tokenizer.close()
        self._metadata()
        self._resolve_includes()
        self._resolve_symbols()
        return self._report()

    @staticmethod
    def _php_regions(text: str, embedded: bool) -> str:
        if not embedded: return text
        chars = [' ' if c!='\n' else '\n' for c in text]
        for m in re.finditer(r'<\?(?:php|=|\s)(.*?)\?>|<\?(?:php|=|\s)(.*)\Z',text,re.I|re.S):
            a,b=m.span(); chars[a:b]=list(text[a:b])
        return ''.join(chars)

    @staticmethod
    def _mask_comments(code: str) -> str:
        # Lexically blank comments while retaining strings and source offsets.
        result=list(code); i=0; n=len(code); state='code'
        while i<n:
            c=code[i]; nxt=code[i+1] if i+1<n else ''
            if state=='code':
                if c in ('"',"'",'`'): state=c; i+=1; continue
                if c=='/' and nxt in ('/','*'):
                    if nxt=='/':
                        j=code.find('\n',i); j=n if j<0 else j
                    else:
                        j=code.find('*/',i+2);j=n if j<0 else j+2
                    for k in range(i,j):
                        if code[k]!='\n': result[k]=' '
                    i=j;continue
                if c=='#' and nxt!='[':
                    j=code.find('\n',i);j=n if j<0 else j
                    for k in range(i,j): result[k]=' '
                    i=j;continue
            else:
                if c=='\\': i+=2;continue
                if c==state: state='code'
            i+=1
        return ''.join(result)

    @staticmethod
    def _mask_strings(code: str) -> str:
        chars=list(code);i=0
        while i<len(code):
            if code[i] in ('"',"'",'`'):
                quote=code[i];j=i+1
                while j<len(code):
                    if code[j]=='\\': j+=2;continue
                    if code[j]==quote: j+=1;break
                    j+=1
                for k in range(i,min(j,len(code))):
                    if code[k]!='\n':chars[k]=' '
                i=j;continue
            i+=1
        return ''.join(chars)

    def _php(self, rel: str, txt: str, file_id: str, embedded: bool = False) -> None:
        self.stats['php_files'] += 1
        tokenized=self._tokenizer.tokenize(txt) if self._tokenizer is not None else tokenize(txt)
        if tokenized:
            code,symbols=tokenized
            self.parser_stats["php_native_tokenized"] += 1
        else:
            code=self._mask_comments(self._php_regions(txt,embedded or '<?' in txt))
            symbols=self._mask_strings(code)
            self.parser_stats["lexical_fallback"] += 1
        lines=LineIndex(txt)
        line=lambda offset: lines.at(offset)
        if rel.startswith(('bin/','scripts/','cli/')) or re.search(r'\$argv\b|PHP_SAPI|Symfony\\Component\\Console',symbols):
            e=ev(rel,1, 'CLI path: '+rel if rel.startswith(('bin/','scripts/','cli/')) else 'CLI source reference')
            entry=self.graph.node('entrypoint','CLI: '+rel,evidence=e)
            self.graph.edge(entry,file_id,'executes','inferred',e)
        # Standalone directly-addressed PHP/HTML+PHP files are possible HTTP entry points.
        if (embedded and not rel.endswith('.inc')) or (not rel.endswith('.inc') and '<?' in txt and re.search(r'<(?:html|body|div|head|form|table)\b',txt,re.I)) or rel.startswith('public/') or rel in ('index.php','web/app.php') or re.search(r'\$_(?:GET|POST|REQUEST|FILES|COOKIE|SERVER)\s*\[', symbols):
            e=ev(rel,1,'Directly addressable PHP page / request handling')
            entry=self.graph.node('entrypoint','HTTP candidate: '+rel,evidence=e)
            self.graph.edge(entry,file_id,'executes','inferred',e)
        ns_match=re.search(r'\bnamespace\s+([\w\\]+)\s*;',symbols)
        namespace=ns_match.group(1) if ns_match else ''
        if ns_match:
            e=ev(rel,line(ns_match.start()),ns_match.group(0))
            n=self.graph.node('namespace',namespace,evidence=e)
            self.graph.edge(file_id,n,'declares','referenced',e)
        imports={}
        function_imports={}
        for match in re.finditer(r'\buse\s+([^;{}]+\{[^}]+\}|[^;{}]+)\s*;',symbols):
            statement=match.group(1).strip()
            if statement.startswith('function '):
                for component in statement[9:].split(','):
                    parts=re.split(r'\s+as\s+',component.strip(),flags=re.I)
                    target=parts[0].strip().lstrip('\\')
                    if target: function_imports[parts[1].strip() if len(parts)>1 else target.rsplit('\\',1)[-1]]=target
                continue
            if statement.startswith('const '): continue
            if '{' in statement:
                prefix, members=statement.split('{',1); prefix=prefix.rstrip('\\ ')
                entries=[prefix+'\\'+part.strip() for part in members.rstrip('} ').split(',')]
            else: entries=[s.strip() for s in statement.split(',')]
            for item in entries:
                bits=re.split(r'\s+as\s+',item,flags=re.I)
                canonical=bits[0].strip().lstrip('\\'); alias=bits[1].strip() if len(bits)>1 else canonical.rsplit('\\',1)[-1]
                if not canonical: continue
                imports[alias]=canonical
                e=ev(rel,line(match.start()),match.group(0))
                n=self.graph.node('symbol',canonical)
                self.graph.edge(file_id,n,'imports','referenced',e)
                self._classify_symbol(file_id,canonical,e)
        for match in re.finditer(r'\b(class|interface|trait)\s+(\w+)\s*((?:extends\s+[\\\w]+\s*)?(?:implements\s+[\\\w\s,]+)?)',symbols):
            kind,name,tail=match.groups()
            full=(namespace+'\\'+name) if namespace else name
            e=ev(rel,line(match.start()),match.group(0))
            node=self.graph.node(kind,full,evidence=e)
            self.class_declarations[full]=node
            self.graph.edge(file_id,node,'declares','referenced',e)
            ext=re.search(r'\bextends\s+([\\\w]+)',tail)
            if ext:self.pending_symbols.append((node,self._expand(ext.group(1),imports,namespace),'extends',e))
            impl=re.search(r'\bimplements\s+([\\\w\s,]+)',tail)
            if impl:
                for sym in impl.group(1).split(','):
                    if sym.strip():self.pending_symbols.append((node,self._expand(sym.strip(),imports,namespace),'implements',e))
        for match in re.finditer(r'\bnew\s+([\\\w]+)',symbols):
            fullname=self._expand(match.group(1),imports,namespace)
            e=ev(rel,line(match.start()),match.group(0))
            n=self.graph.node('symbol',fullname)
            self.graph.edge(file_id,n,'instantiates','referenced',e)
            self.pending_symbols.append((file_id,fullname,'depends_on_class',e))
            self._classify_symbol(file_id,fullname,e)
        # Structured function index, with call-site evidence and unresolved dynamic calls.
        declarations, calls, dynamic_calls = reference_events(symbols,source=txt)
        for item in declarations:
            name=item['name']; e=ev(rel,line(item['offset']),name)
            n=self.graph.node('function',rel+'::'+name,evidence=e)
            self.graph.edge(file_id,n,'declares_function','declared',e)
            self.function_declarations.append({'name':name,'path':rel,'line':e['line'],'kind':item.get('kind','function'), 'namespace': namespace})
        for item in calls:
            name=item['name']; e=ev(rel,line(item['offset']),name)
            n=self.graph.node('function_reference',name)
            self.graph.edge(file_id,n,'references_function','referenced',e)
            self.function_references.append({'name':name,'path':rel,'line':e['line'], 'namespace':namespace, 'function_imports':function_imports, **({'resolution':item['resolution']} if 'resolution' in item else {})})
        for item in dynamic_calls:
            e=ev(rel,line(item['offset']),item['expression'])
            self.dynamic_function_references.append({'expression':item['expression'],'path':rel,'line':e['line']})
        # Index explicitly written member calls separately from plain function names.
        # Receiver type is not inferred from variable names; class-qualified static
        # calls are potential candidates, not proofs of runtime dispatch.
        from .function_refs import _blocks as _lexical_blocks
        class_ranges, _ = _lexical_blocks(symbols)
        for match in re.finditer(r'(?P<receiver>\$[A-Za-z_]\w*|[\\A-Za-z_]\w*(?:\\\w+)*)\s*(?:->|\?->|::)\s*(?P<method>[A-Za-z_]\w*)\s*\(', symbols):
            receiver=match.group('receiver')
            containing=[(end-start,name) for start,end,name in class_ranges if start < match.start() < end]
            containing_class=min(containing)[1] if containing else None
            self.method_references.append({'path':rel,'line':line(match.start()),
                                           'receiver':receiver,'method':match.group('method'),
                                           'resolution':'dynamic_receiver' if receiver.startswith('$') else 'static_class_candidate',
                                           'namespace':namespace,'class_imports':imports,'containing_class':containing_class})
        for match in re.finditer(r'\b(require_once|include_once|require|include)',symbols,re.I):
            remaining=txt[match.end():].lstrip()
            arg=call_argument(remaining,1) if remaining.startswith('(') else remaining.split(';',1)[0].strip()
            e=ev(rel,line(match.start()),match.group(0))
            n=self.graph.node('include_expression',arg)
            self.graph.edge(file_id,n,'includes_expression','referenced',e)
            if self._include_literal(rel,arg) is None and not re.match(r'\s*\$_SERVER\s*\[\s*[\"\']DOCUMENT_ROOT',arg,re.I):
                self.graph.finding('info','DYNAMIC_INCLUDE','Include path needs manual/runtime resolution',e)
        for match in re.finditer(r'\b(?:mysql_\w+|mysqli_\w+|pg_\w+|PDO|sqlite_\w+)\s*\(',symbols,re.I):
            name=match.group(0).split('(')[0]
            e=ev(rel,line(match.start()),match.group(0))
            n=self.graph.node('database_api',name)
            self.graph.edge(file_id,n,'uses_database_api','referenced',e)
            if name.lower().startswith('mysql_'):
                self.graph.finding('high','REMOVED_MYSQL_API','Legacy mysql_* API is not available in PHP 7+',e)
        # Token-masked code avoids matching words inside strings, comments and HTML.
        # Track assignments and append operations in source order; lexical function scopes
        # come from balanced token-masked delimiters, not signature regexes.
        events = []
        for m in re.finditer(r'(?<![\w$])\$[A-Za-z_]\w*\s*(?:\.=|=(?!=))', symbols):
            events.append((m.start(), 'assign', m))
        call_re = re.compile(r'(?:\$[A-Za-z_]\w*(?:\s*->\s*[A-Za-z_]\w*)*\s*->\s*(?:query|prepare|exec|execute)|\b(?:mysql_query|mysqli_query|pg_query|mssql_query|sybase_query|odbc_exec|oci_parse|oci_execute|oci_[a-z_]+|[A-Za-z_]\w*Query|[A-Za-z_]\w*Exec)\s*)\(',re.I)
        for m in call_re.finditer(symbols): events.append((m.start(),'call',m))
        for wrapper in self.db_wrappers:
            wrapper_re = re.compile(r'(?<![\w$])'+re.escape(wrapper)+r'\s*\(',re.I)
            for m in wrapper_re.finditer(symbols): events.append((m.start(),'call',m))
        from .function_refs import _blocks
        _, function_ranges = _blocks(symbols)
        # Resolve source-order events to their innermost lexical function in
        # one forward sweep, avoiding O(functions * SQL events) on large files.
        function_ranges.sort(key=lambda pair:(pair[0],-pair[1]))
        scope_cursor=0
        scope_stack=[]
        def sql_scope(offset):
            nonlocal scope_cursor
            while scope_stack and scope_stack[-1][1] <= offset:
                scope_stack.pop()
            while scope_cursor < len(function_ranges) and function_ranges[scope_cursor][0] <= offset:
                pair=function_ranges[scope_cursor]
                scope_cursor+=1
                while scope_stack and scope_stack[-1][1] <= pair[0]:scope_stack.pop()
                scope_stack.append(pair)
            return scope_stack[-1][0] if scope_stack and offset<scope_stack[-1][1] else -1
        branches = conditional_ranges(symbols)
        scoped_vars = {}
        seen_calls=set()
        for pos, kind, m in sorted(events,key=lambda item:item[0]):
            if kind=='call':
                if pos in seen_calls: continue
                seen_calls.add(pos)
            vars_sql=scoped_vars.setdefault(sql_scope(pos),{})
            if kind == 'assign':
                name=re.match(r'\$[A-Za-z_]\w*',m.group(0)).group(0)
                expr=txt[m.end():].split(';',1)[0]
                previous=vars_sql.get(name)
                conditional=is_conditional(pos, branches)
                values={key: value[0] for key,value in vars_sql.items()}
                sql,dynamic,recognized=sql_fragments(expr,values)
                append='.=' in m.group(0)
                if append:
                    if previous:
                        sql=previous[0]+(' '+sql if sql else '')
                        dynamic=dynamic or previous[1] or not recognized
                        recognized=True
                    else:
                        dynamic=True  # no base assignment is provable
                if conditional:
                    # Keep all statically seen candidate fragments, but never
                    # assert which branch executed or how many loop iterations.
                    if previous and sql and not append:
                        sql=previous[0]+' '+sql
                    elif previous and not sql:
                        sql=previous[0]
                    dynamic=True
                if recognized and sql:
                    vars_sql[name]=(sql,dynamic)
                elif conditional and previous:
                    vars_sql[name]=(previous[0],True)
                else:vars_sql.pop(name,None)
                continue
            name=m.group(0).split('(')[0].strip()
            method=re.search(r'([A-Za-z_]\w*)\s*$',name).group(1).lower()
            if method not in {'query','prepare','exec','execute','mysql_query','mysqli_query','pg_query','mssql_query','sybase_query','odbc_exec','oci_parse','oci_execute'} and not (method in self.db_wrappers or any(method.startswith(p) for p in self.procedure_prefixes)) and not method.startswith('oci_'):
                continue
            evidence=ev(rel,line(pos),m.group(0))
            api=self.graph.node('database_api',name)
            self.graph.edge(file_id,api,'uses_database_api','referenced',evidence)
            arg=call_argument(txt,m.end())
            if method in {'odbc_exec','oci_parse'}:
                from .parser import argument_list
                args=argument_list(txt,m.end())
                if len(args)>1: arg=args[1]
            lookup={key:value[0] for key,value in vars_sql.items()}
            sql,dynamic,recognized=sql_fragments(arg,lookup)
            variable=arg.strip()
            if variable in vars_sql:dynamic=dynamic or vars_sql[variable][1]
            if recognized and sql and SQL_OP.search(sql):
                self._sql(rel,sql,file_id,start_line=line(pos),dynamic=dynamic,origin="php_argument")
            if dynamic or not recognized:
                self.graph.finding('warning','DYNAMIC_SQL','SQL argument cannot be statically resolved completely',evidence)
                self.sql_statements.append({'path':rel,'line':line(pos),'origin':'php_unresolved_argument',
                    'operations':[],'tables':[],'procedures':[], 'dynamic':True,'complete':False,
                    'confidence':'unknown','argument_excerpt':arg[:180]})
            if method in self.db_wrappers or any(method.startswith(p) for p in self.procedure_prefixes):
                self.graph.edge(file_id,self.graph.node('database_wrapper',self.wrapper_labels.get(method,method)),'calls_database_wrapper','referenced',evidence)
            if method in {'oci_execute','execute'} and not recognized:
                self.graph.finding('info','SQL_EXECUTE_UNKNOWN','Execution SQL must be correlated with a prepared statement',evidence)
        # Wrapper calls are emitted once above. Extract the static first argument
        # as a potential stored procedure name; never duplicate the wrapper node.
        for wrapper in self.db_wrappers:
            for m in re.finditer(r'(?<![\w$])'+re.escape(wrapper)+r'\s*\(',symbols,re.I):
                e=ev(rel,line(m.start()),m.group(0))
                arg=call_argument(txt,m.end())
                lit=re.match(r"[\s]*['\"]([A-Za-z_][\w.]*)['\"]",arg)
                if lit:
                    proc=lit.group(1)
                    self.graph.edge(file_id,self.graph.node('stored_procedure',proc),'calls_stored_procedure','referenced',e)
        # No inferred procedure from $sp_variables or from arbitrary code strings.
        if self.procedure_prefixes:
            masked_words = re.compile(r'(?<![\w$])([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\b')
            for m in masked_words.finditer(symbols):
                name=m.group(1)
                if any(name.lower().startswith(prefix) for prefix in self.procedure_prefixes):
                    # A procedure is referenced only when called or explicitly named
                    # in a configured DB-wrapper argument (handled above).
                    after=symbols[m.end():].lstrip()
                    if not after.startswith('('): continue
                    e=ev(rel,line(m.start()),name)
                    self.graph.edge(file_id,self.graph.node('stored_procedure',name),'references_stored_procedure','referenced',e)
        for match in re.finditer(r'(?:Route::(?:get|post|put|delete)|@Route\s*\(|\#\[Route\s*\()\s*[\'\"]([^\'\"]+)',code):
            e=ev(rel,line(match.start()),match.group(0))
            n=self.graph.node('route',match.group(1),evidence=e)
            self.graph.edge(n,file_id,'handled_by','referenced',e)
        for match in re.finditer(r'\b(?:curl_init|SoapClient|file_get_contents)\s*\(\s*[\'\"](https?://[^\'\"]+)',code):
            e=ev(rel,line(match.start()),match.group(0));n=self.graph.node('external_endpoint',match.group(1),evidence=e)
            self.graph.edge(file_id,n,'calls_endpoint','referenced',e)

    @staticmethod
    def _expand(symbol: str, imports: dict[str,str], namespace: str) -> str:
        if symbol.startswith('\\'):return symbol.lstrip('\\')
        first,sep,rest=symbol.partition('\\')
        if first in imports:return imports[first]+(sep+rest if sep else '')
        return (namespace+'\\' if namespace else '')+symbol

    def _resolve_symbols(self) -> None:
        for src,name,relation,e in self.pending_symbols:
            dest=self.class_declarations.get(name)
            if dest:self.graph.edge(src,dest,relation,'referenced',e)
            else:
                symbol=self.graph.node('symbol',name)
                self.graph.edge(src,symbol,relation,'referenced',e)

    @staticmethod
    def _include_literal(rel: str, expression: str) -> str | None:
        expr=expression.strip()
        # Strip balanced outer parentheses without truncating a quoted filename.
        while expr.startswith('(') and expr.endswith(')'):
            expr=expr[1:-1].strip()
        token_pattern = re.compile(r"\s*('(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"|__DIR__|__FILE__|dirname\s*\(\s*__FILE__\s*\)|\.)\s*",re.I)
        parts=[]; i=0;expect_value=True
        while i<len(expr):
            match=token_pattern.match(expr,i)
            if not match:return None
            token=match.group(1);i=match.end()
            if expect_value:
                if token=='.':return None
                if token.startswith(("'",'"')):parts.append(token[1:-1])
                elif token=='__DIR__':parts.append(posixpath.dirname(rel))
                elif token=='__FILE__':parts.append(rel)
                elif re.fullmatch(r'dirname\s*\(\s*__FILE__\s*\)',token,re.I):parts.append(posixpath.dirname(rel))
                else:return None
            elif token!='.':return None
            expect_value=not expect_value
        if expect_value or not parts:return None
        combined=''.join(parts)
        if not (expr.startswith('__DIR__') or expr.startswith('dirname(') or expr.startswith('__FILE__')):
            combined=posixpath.join(posixpath.dirname(rel),combined)
        return posixpath.normpath(combined)

    def _classify_symbol(self, file_id: str, symbol: str, evidence: dict) -> None:
        for prefix, component in PREFIXES.items():
            if symbol.startswith(prefix):
                n = self.graph.node('component', component, detection='source_reference')
                self.graph.edge(file_id, n, 'uses_component', 'referenced', evidence)

    def _sql(self, rel: str, txt: str, file_id: str, start_line: int = 1,
             dynamic: bool = False, origin: str = 'sql_file') -> None:
        result = analyze_sql(txt,dynamic=dynamic,dialect=self.sql_dialect)
        self.sql_statements.append({'path':rel,'line':start_line,'origin':origin,**result})
        for table in result['tables']:
            name=table['name']
            e=ev(rel,start_line+line_of(txt,table['offset'])-1,name)
            node=self.graph.node('table',name,evidence=e)
            self.graph.edge(file_id,node,'references_table','referenced',e)
            self.referenced_tables.add(name)
        for op in result['operations']:
            e=ev(rel,start_line,op)
            n=self.graph.node('sql_operation',op)
            self.graph.edge(file_id,n,'uses_sql_operation','referenced',e)
        for name in result['procedures']:
            e=ev(rel,start_line,name)
            n=self.graph.node('stored_procedure',name,evidence=e)
            self.graph.edge(file_id,n,'calls_stored_procedure','referenced',e)

    def _web(self, rel: str, txt: str, file_id: str) -> None:
        for match in re.finditer(r'(?:src\s*=\s*[\'\"]([^\'\"]+\.js(?:\?[^\'\"]*)?)|(?:import|require)\s*\(?\s*[\'\"]([^\'\"]+)[\'\"])', txt, re.I):
            name = match.group(1) or match.group(2)
            e = ev(rel, line_of(txt, match.start()), match.group(0))
            n = self.graph.node('script', name, evidence=e)
            self.graph.edge(file_id, n, 'loads_script', 'referenced', e)
            for token, label in JS_LIBS.items():
                if token in name.lower():
                    c = self.graph.node('frontend_component', label)
                    self.graph.edge(n, c, 'uses_component', 'inferred', e)
        for match in re.finditer(r'\$\(|jQuery\s*\(', txt):
            e = ev(rel, line_of(txt, match.start()), match.group(0))
            n = self.graph.node('frontend_component', 'jQuery')
            self.graph.edge(file_id, n, 'references', 'referenced', e)

    def _metadata(self) -> None:
        if 'composer.json' in self.files:
            try:
                comp = json.loads(self.files['composer.json'])
                for dep_kind in ('require', 'require-dev'):
                    for name, version in comp.get(dep_kind, {}).items():
                        if name == 'php':
                            self.graph.node('runtime_requirement', 'PHP ' + str(version), evidence=ev('composer.json', 1, str(version)))
                            continue
                        if name.startswith('ext-'):
                            self.graph.node('extension', name, requirement=version)
                            continue
                        self.declared_packages[name] = version
                        e = ev('composer.json', self._match_line('composer.json', name), name + ': ' + str(version))
                        n = self.graph.node('package', name, requirement=version, dependency_kind=dep_kind, evidence=e)
                        self.graph.edge(self.graph.node('file', 'composer.json'), n, 'declares_dependency', 'declared', e)
                        if name in FRAMEWORKS:
                            label, cat = FRAMEWORKS[name]
                            c = self.graph.node(cat, label, declared_version=version)
                            self.graph.edge(n, c, 'provides', 'declared', e)
            except (ValueError, AttributeError, TypeError):
                self.graph.finding('warning', 'INVALID_COMPOSER', 'Could not parse composer.json')
        if 'composer.lock' in self.files:
            try:
                lock = json.loads(self.files['composer.lock'])
                for pkg in lock.get('packages', []) + lock.get('packages-dev', []):
                    name = pkg.get('name'); version = pkg.get('version')
                    if name:
                        n = self.graph.node('package', name, locked_version=version)
                        e = ev('composer.lock', self._match_line('composer.lock', '"name": "' + name), str(version))
                        self.graph.edge(self.graph.node('file', 'composer.lock'), n, 'locks_dependency', 'declared', e)
            except (ValueError, TypeError, AttributeError):
                self.graph.finding('warning', 'INVALID_LOCK', 'Could not parse composer.lock')
        if 'package.json' in self.files:
            try:
                pkg = json.loads(self.files['package.json'])
                for name, version in {**pkg.get('dependencies', {}), **pkg.get('devDependencies', {})}.items():
                    n = self.graph.node('frontend_component', name, declared_version=version)
                    self.graph.edge(self.graph.node('file', 'package.json'), n, 'declares_dependency', 'declared', ev('package.json', self._match_line('package.json', name), name))
            except (ValueError, TypeError):
                self.graph.finding('warning', 'INVALID_PACKAGE_JSON', 'Could not parse package.json')

    def _match_line(self, rel: str, needle: str) -> int:
        return next((i for i, line in enumerate(self.files.get(rel, '').splitlines(), 1) if needle in line), 1)

    def _resolve_includes(self) -> None:
        for (source,target,relation),edge in list(self.graph.edges.items()):
            if relation != 'includes_expression': continue
            path=self.graph.nodes[source].label
            expression=self.graph.nodes[target].label
            candidate=self._include_literal(path,expression)
            alternatives=[candidate] if candidate else []
            # PHP include resolution may use the entry script directory, include_path or CWD.
            normalized=expression.strip()
            while normalized.startswith('(') and normalized.endswith(')'):
                normalized=normalized[1:-1].strip()
            literal=re.fullmatch(r"\s*['\"]([^'\"]+)['\"]\s*",normalized)
            if literal:
                val=literal.group(1).lstrip('/')
                alternatives.extend([posixpath.normpath(posixpath.join(base,val)) for base in self.include_paths])
                alternatives.append(posixpath.normpath(val))
            doc=re.match(r"\s*\$_SERVER\s*\[\s*['\"]DOCUMENT_ROOT['\"]\s*\]\s*\.\s*['\"]/?([^'\"]+)['\"]",normalized,re.I)
            if doc:
                root=str(self.config.get('document_root', '.')).strip('/')
                alternatives.insert(0,posixpath.normpath(posixpath.join(root,doc.group(1))))
            match=next((x for x in alternatives if x in self.discovered_paths),None)
            evidence=edge.evidence[0] if edge.evidence else None
            if match:
                self.graph.edge(source,self.graph.node('file',match),'includes_file','referenced',evidence)
            elif alternatives:
                self.graph.finding('info','INCLUDE_NOT_FOUND',f'Include target not found; tried {alternatives}',evidence)

    def _resolve_method_references(self) -> list[dict]:
        known=defaultdict(list)
        for decl in self.function_declarations:
            if decl.get('kind') == 'method':
                full=(decl.get('namespace','')+'\\'+decl['name']).lstrip('\\').casefold()
                known[full].append(decl)
        output=[]
        for ref in self.method_references:
            item=dict(ref)
            receiver=ref['receiver']
            cls=None
            if receiver.lower() in {'self','static','$this'} and ref.get('containing_class'):
                cls=ref['containing_class']
                if ref['namespace']:cls=ref['namespace']+'\\'+cls
            elif not receiver.startswith('$') and receiver.lower()!='parent':
                first,sep,tail=receiver.lstrip('\\').partition('\\')
                cls=ref.get('class_imports',{}).get(first)
                if cls:cls+=('\\'+tail if tail else '')
                else:
                    cls=receiver.lstrip('\\')
                    if not receiver.startswith('\\') and ref['namespace']:
                        cls=ref['namespace']+'\\'+cls
            if cls:
                choices=known.get((cls+'::'+ref['method']).casefold(),[])
                item['candidates']=[{'path':d['path'],'line':d['line']} for d in choices]
                item['resolution']='unique_static_candidate' if len(choices)==1 else 'ambiguous' if len(choices)>1 else 'unresolved_static_method'
            else:
                item['candidates']=[]
            output.append(item)
        return output

    def _report(self) -> dict[str, Any]:
        graph = self.graph.export()
        counts = dict(sorted(Counter(n['kind'] for n in graph['nodes']).items()))
        detected = sorted([n['label'] for n in graph['nodes'] if n['kind'] in ('framework', 'component', 'frontend_component')])
        names = ['Modern PHP 8.x', 'C# / ASP.NET Core', 'Java / Spring Boot', 'Python / Django', 'Python / FastAPI', 'Mendix (low-code)']
        options = [{'target': name, 'fit_signal': None, 'status': 'NOT_EVALUATED',
                    'reason': 'Requires functional-flow coverage, complete dependency constraints and target-specific feasibility rules.'}
                   for name in names]
        return {'project': self.root.name, 'scan_mode': 'read_only_static', 'limitations': [
                'PHP-native tokenization is not a complete AST; control flow and runtime behavior remain unproven.',
                'SQL mapping uses static literals; dynamic queries and generated SQL are incomplete.',
                'Framework detection distinguishes declarations and source references; not proof of runtime activation.',
                'Target catalogue is unranked: no migration feasibility decision or generator is implemented.'],
                'parser': {'mode': 'php_native_tokens_with_lexical_fallback', 'counts': dict(self.parser_stats), 'ast_complete': False},
                'summary': {'scanned_files': self.stats['files'], 'php_files': self.stats['php_files'], 'node_kinds': counts,
                            'detected_components': detected, 'tables': sorted(self.referenced_tables)},
                'graph': graph, 'migration_options': options,
                'sql_analysis': {'statements': self.sql_statements,
                                 'unresolved': [s for s in self.sql_statements if s['dynamic']]},
                'function_references': {'declarations': self.function_declarations,
                                        'references': resolve_functions(self.function_declarations,self.function_references),
                                        'dynamic_calls': self.dynamic_function_references,
                                        'method_references': self._resolve_method_references()}}
