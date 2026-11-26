import argparse
import json
import sys
from pathlib import Path
from .core import Scanner
from .export import write_outputs

def main(argv=None):
    p = argparse.ArgumentParser(description='Read-only PHP repository architecture mapper')
    p.add_argument('source', type=Path, help='Local checkout or unpacked repository directory')
    p.add_argument('-o', '--output', type=Path, default=Path('map-output'))
    p.add_argument('--max-files', type=int, default=15000)
    p.add_argument('--sql-dialect', choices=['auto','mysql','mariadb','sqlserver','postgresql','sqlite','oracle'], help='SQL comment and syntax dialect; overrides config')
    p.add_argument('--config', type=Path, help='JSON configuration for database wrappers, procedure prefixes and include paths')
    args = p.parse_args(argv)
    config = {}
    if args.config:
        try:
            config = json.loads(args.config.read_text(encoding='utf-8'))
            if not isinstance(config, dict): raise ValueError('Expected an object')
        except (OSError, ValueError) as ex:
            p.error('Invalid configuration: ' + str(ex))
    if args.sql_dialect: config['sql_dialect'] = args.sql_dialect
    if args.max_files < 1: p.error('--max-files must be positive')
    if not args.source.is_dir(): p.error('Source directory not found')
    source = args.source.resolve()
    out = args.output.resolve()
    if out == source or source in out.parents:
        p.error('Output must be outside the scanned source directory to prevent recursive scans')
    result = Scanner(source, max_files=args.max_files, config=config).scan()
    write_outputs(result, out)
    print(json.dumps({'source': str(source), 'output': str(out), 'files': result['summary']['scanned_files'],
                      'nodes': len(result['graph']['nodes']), 'edges': len(result['graph']['edges']),
                      'options': [o['target'] for o in result['migration_options']]}, indent=2))
    return 0

if __name__ == '__main__': sys.exit(main())
