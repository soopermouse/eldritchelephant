"""Deterministic synthetic repository scaling test (not production validation)."""
import argparse
import json
import tempfile
import time
from pathlib import Path
from mapper.core import Scanner

p=argparse.ArgumentParser()
p.add_argument('--files',type=int,default=2000)
a=p.parse_args()
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    template='<?php function read_{i}($db) {{ $sql="SELECT * FROM orders_{i}"; if ($flag) {{ $sql .= " JOIN accounts ON 1=1"; }} return $db->query($sql); }}'
    for i in range(a.files):
        (root/f'file_{i:05d}.php').write_text(template.format(i=i),encoding='utf-8')
    start=time.perf_counter()
    result=Scanner(root,max_files=a.files).scan()
    elapsed=time.perf_counter()-start
    print(json.dumps({'synthetic_files':a.files,'seconds':round(elapsed,3),
                      'files_per_second':round(a.files/elapsed,1),
                      'scanned_files':result['summary']['scanned_files'],
                      'sql_statements':len(result['sql_analysis']['statements'])},indent=2))
