"""Query static SQL and PHP function-reference reports from an existing scan.

Run: python -m mapper.inspect path/to/output --function doWork
     python -m mapper.inspect path/to/output --table orders
     python -m mapper.inspect path/to/output --unresolved
"""
import argparse
import json
from pathlib import Path


def inspect(directory: Path, function: str | None = None, table: str | None = None,
            unresolved: bool = False) -> dict:
    sql=json.loads((directory/'sql_analysis.json').read_text(encoding='utf-8'))
    refs=json.loads((directory/'function_references.json').read_text(encoding='utf-8'))
    if function:
        target=function.lower()
        return {'function':function,
                'declarations':[x for x in refs['declarations'] if x['name'].lower()==target],
                'call_sites':[x for x in refs['references'] if x['name'].lower()==target]}
    if table:
        target=table.lower()
        return {'table':table,'references':[x for x in sql['statements'] if any(t['name'].lower()==target for t in x['tables'])]}
    if unresolved:
        return {'unresolved_sql':sql.get('unresolved',[]),
                'unresolved_functions':[x for x in refs['references'] if x['resolution']!='unique_static_candidate'],
                'dynamic_function_calls':refs.get('dynamic_calls',[])}
    return {'sql_statements':len(sql.get('statements',[])),
            'function_declarations':len(refs.get('declarations',[])),
            'function_references':len(refs.get('references',[])),
            'dynamic_function_calls':len(refs.get('dynamic_calls',[]))}


def main(argv=None):
    p=argparse.ArgumentParser(description='Query static SQL and PHP function-reference reports')
    p.add_argument('output',type=Path)
    g=p.add_mutually_exclusive_group()
    g.add_argument('--function')
    g.add_argument('--table')
    g.add_argument('--unresolved',action='store_true')
    args=p.parse_args(argv)
    try: value=inspect(args.output,args.function,args.table,args.unresolved)
    except (OSError,KeyError,ValueError) as ex:p.error('Cannot read analyzer output: '+str(ex))
    print(json.dumps(value,indent=2,ensure_ascii=False))
    return 0
if __name__=='__main__':raise SystemExit(main())
