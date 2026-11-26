import json
import tempfile
import unittest
from pathlib import Path
from mapper.core import Scanner
from mapper.sql_analysis import analyze_sql
from mapper.function_refs import reference_events
from mapper.export import write_outputs

class SqlAndFunctionUtilitiesTests(unittest.TestCase):
    def test_sql_cte_not_table_and_real_join_is(self):
        r=analyze_sql('WITH tmp AS (SELECT * FROM real_orders) SELECT * FROM tmp JOIN customers c ON c.id=tmp.id')
        self.assertEqual({'real_orders','customers'},{t['name'] for t in r['tables']})
        self.assertNotIn('tmp',{t['name'] for t in r['tables']})

    def test_sql_update_noise_and_procedure(self):
        r=analyze_sql('INSERT INTO orders (id) VALUES (1) ON DUPLICATE KEY UPDATE counter=counter+1; EXEC sp_Reconcile')
        self.assertEqual(['orders'],[t['name'] for t in r['tables']])
        self.assertIn('sp_Reconcile',r['procedures'])

    def test_sql_dynamic_is_explicit(self):
        self.assertFalse(analyze_sql('SELECT * FROM customers',dynamic=True)['complete'])

    def test_dynamic_and_builtin_function_calls(self):
        decl,calls,dynamic=reference_events('function makeIt() {} makeIt(); strlen("abc"); $callback();')
        self.assertEqual(['makeIt'],[x['name'] for x in decl])
        self.assertEqual(['makeIt'],[x['name'] for x in calls])
        self.assertEqual(1,len(dynamic))

    def test_cross_file_resolution_and_json_exports(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/'a.php').write_text('<?php function doWork() { return 1; }',encoding='utf8')
            (root/'b.php').write_text('<?php doWork(); $cb(); $db->query("SELECT * FROM orders");',encoding='utf8')
            res=Scanner(root).scan()
            entries=[x for x in res['function_references']['references'] if x['name']=='doWork']
            self.assertEqual(1,len(entries))
            self.assertEqual('unique_static_candidate',entries[0]['resolution'])
            self.assertEqual('a.php',entries[0]['candidates'][0]['path'])
            self.assertEqual(1,len(res['function_references']['dynamic_calls']))
            self.assertIn('orders',res['summary']['tables'])
            out=root.parent/'scan-output-independent'
            try:
                write_outputs(res,out)
                self.assertTrue((out/'function_references.json').is_file())
                self.assertTrue((out/'sql_analysis.json').is_file())
                self.assertTrue(json.loads((out/'sql_analysis.json').read_text())['statements'])
            finally:
                import shutil
                shutil.rmtree(out,ignore_errors=True)

    def test_duplicate_declaration_is_ambiguous(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ['a.php','b.php']:(root/name).write_text('<?php function duplicate() {}')
            (root/'caller.php').write_text('<?php duplicate();')
            res=Scanner(root).scan()
            refs=[x for x in res['function_references']['references'] if x['name']=='duplicate']
            self.assertEqual('ambiguous',refs[0]['resolution'])

if __name__=='__main__':unittest.main()

class UnresolvedSqlTests(unittest.TestCase):
    def test_unresolved_call_reported_even_without_literals(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'index.php').write_text('<?php $db->query($unknown);',encoding='utf-8')
            res=Scanner(p).scan()
            self.assertTrue(res['sql_analysis']['unresolved'])
            self.assertEqual('php_unresolved_argument',res['sql_analysis']['unresolved'][0]['origin'])
