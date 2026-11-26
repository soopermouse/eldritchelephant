"""Regression tests from independent review of v0.4.0."""
import tempfile
import unittest
from pathlib import Path
from mapper.core import Scanner
from mapper.sql_analysis import analyze_sql
from mapper.function_refs import reference_events,resolve_functions


def scan_php(source):
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)
        (p/'index.php').write_text('<?php\n'+source,encoding='utf-8')
        return Scanner(p).scan()

class PhpSqlReviewTests(unittest.TestCase):
    def test_append_static_recovers_join(self):
        r=scan_php('function listFees($db) { $sql="SELECT f.id FROM fees f"; $sql .= " JOIN accounts a ON a.id=f.account_id"; return $db->query($sql); }')
        items=[s for s in r['sql_analysis']['statements'] if s['operations']]
        self.assertEqual(1,len(items))
        self.assertEqual({'fees','accounts'},{t['name'] for t in items[0]['tables']})
        self.assertTrue(items[0]['complete'])
    def test_append_dynamic_is_incomplete(self):
        r=scan_php('function listFees($db,$fragment) { $sql="SELECT * FROM fees"; $sql .= $fragment; return $db->query($sql); }')
        items=[s for s in r['sql_analysis']['statements'] if s['operations']]
        self.assertEqual(1,len(items));self.assertFalse(items[0]['complete'])
        self.assertTrue(items[0]['dynamic'])
    def test_scopes_with_return_type_default_parentheses_and_closure(self):
        r=scan_php('function c(): string { $q="SELECT * FROM hidden_table"; return ""; }\n'
                   'function d($db, $opts=array()): void { $db->query($q); }\n'
                   '$fn = function($db) use ($x): void { $db->query($q); };')
        unresolved=[s for s in r['sql_analysis']['statements'] if s['origin']=='php_unresolved_argument']
        self.assertEqual(2,len(unresolved))
        self.assertNotIn('hidden_table',r['summary']['tables'])
    def test_exec_and_call_procedure_recovery(self):
        r=scan_php('$db->query("EXEC @rc = sp_GetFees 1"); $db->query("EXEC sp_GetFees 1"); $db->query("CALL get_fees(1)");')
        items=[s for s in r['sql_analysis']['statements'] if s['operations']]
        self.assertEqual(3,len(items))
        self.assertEqual(['EXEC','EXEC','CALL'],[x['operations'][0] for x in items])
        self.assertEqual([['sp_GetFees'],['sp_GetFees'],['get_fees']],[x['procedures'] for x in items])

class SqlReviewTests(unittest.TestCase):
    def test_comma_joins(self):
        self.assertEqual(['a','b'],[x['name'] for x in analyze_sql('SELECT * FROM a, b WHERE a.id=b.id')['tables']])
    def test_sqlserver_temp_and_source(self):
        r=analyze_sql('SELECT * INTO #tmp FROM orders')
        self.assertEqual(['#tmp','orders'],[t['name'] for t in r['tables']])
        self.assertTrue(r['tables'][0]['temporary'])
    def test_bracket_qualified_table(self):
        self.assertEqual(['dbo.positions'],[t['name'] for t in analyze_sql('SELECT * FROM [dbo].[positions]')['tables']])
    def test_comment_markers_within_literals(self):
        self.assertEqual(['t1','t2'],[t['name'] for t in analyze_sql("SELECT * FROM t1 WHERE note='--' UNION SELECT * FROM t2")['tables']])
    def test_from_in_sql_functions(self):
        for expr in ['EXTRACT(YEAR FROM created)','SUBSTRING(x FROM n)','TRIM(LEADING x FROM col)']:
            self.assertEqual(['trades'],[t['name'] for t in analyze_sql('SELECT '+expr+' FROM trades')['tables']])
    def test_replace_function_not_dml(self):
        self.assertEqual(['SELECT'],analyze_sql("SELECT REPLACE(name,'x','y') FROM clients")['operations'])

class FunctionReviewTests(unittest.TestCase):
    def test_keywords(self):
        _,calls,_=reference_events('declare(strict_types=1); function ($a) use ($b) {}')
        self.assertEqual([],calls)
    def test_class_method_does_not_satisfy_global_call(self):
        r=scan_php('class Repo { public function save($x) { return 1; } } save(1);')
        declarations=r['function_references']['declarations']
        self.assertIn(('Repo::save','method'),[(d['name'],d['kind']) for d in declarations])
        refs=[x for x in r['function_references']['references'] if x['name']=='save']
        self.assertEqual('unresolved_external_or_builtin',refs[0]['resolution'])
    def test_dynamic_callable_dispatch(self):
        r=scan_php("call_user_func('helper'); call_user_func_array(array($o,'run'),array());")
        dynamic=r['function_references']['dynamic_calls']
        self.assertEqual(2,len(dynamic))
        refs=[x for x in r['function_references']['references'] if x['name']=='helper']
        self.assertEqual('callable_string_candidate',refs[0]['resolution'])

if __name__=='__main__':unittest.main()
