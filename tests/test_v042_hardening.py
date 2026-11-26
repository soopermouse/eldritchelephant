"""Adversarial tests: conservative branches, qualified PHP symbols, SQL dialects."""
import tempfile
import unittest
from pathlib import Path
from mapper.core import Scanner
from mapper.sql_analysis import analyze_sql


def scan(files, config=None):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        for name, body in files.items():
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text('<?php\n'+body, encoding='utf-8')
        return Scanner(root, config=config).scan()

class BranchSqlTests(unittest.TestCase):
    def statements(self,code):
        return scan({'app.php':code})['sql_analysis']['statements']

    def test_if_append_never_certifies_complete(self):
        sql=self.statements('$sql="SELECT * FROM fees"; if ($flag) { $sql .= " JOIN accounts ON 1=1"; } $db->query($sql);')
        statement=next(x for x in sql if x['operations'])
        self.assertEqual({'fees','accounts'}, {t['name'] for t in statement['tables']})
        self.assertTrue(statement['dynamic']);self.assertFalse(statement['complete'])

    def test_if_assign_without_else_does_not_certify(self):
        sql=self.statements('if ($flag) { $sql="SELECT * FROM fees"; } $db->query($sql);')
        self.assertTrue(next(x for x in sql if x['operations'])['dynamic'])

    def test_loop_append_not_complete(self):
        sql=self.statements('$sql="SELECT * FROM fees"; foreach ($x as $v) { $sql .= " JOIN accounts ON 1=1"; } $db->query($sql);')
        self.assertFalse(next(x for x in sql if x['operations'])['complete'])

    def test_unconditional_reassignment_can_restore_certainty(self):
        sql=self.statements('if ($flag) { $sql="SELECT * FROM fees"; } $sql="SELECT * FROM accounts"; $db->query($sql);')
        statement=next(x for x in sql if x['operations'])
        self.assertTrue(statement['complete']);self.assertEqual(['accounts'], [t['name'] for t in statement['tables']])

    def test_if_without_braces(self):
        sql=self.statements('$sql="SELECT * FROM fees"; if ($flag) $sql .= " JOIN accounts ON 1=1"; $db->query($sql);')
        self.assertFalse(next(x for x in sql if x['operations'])['complete'])

class NamespacesAndMethods(unittest.TestCase):
    def test_namespace_scopes(self):
        r=scan({'a.php':'namespace A; function run() {}', 'b.php':'namespace B; function run() {} run();'})
        ref=next(x for x in r['function_references']['references'] if x['name']=='run')
        self.assertEqual('b.php',ref['candidates'][0]['path'])

    def test_global_fallback(self):
        r=scan({'a.php':'function helper() {}', 'b.php':'namespace A; helper();'})
        ref=next(x for x in r['function_references']['references'] if x['name']=='helper')
        self.assertEqual('a.php',ref['candidates'][0]['path'])

    def test_function_import_alias(self):
        r=scan({'a.php':'namespace Lib; function runner() {}', 'b.php':'namespace Consumer; use function Lib\\runner as go; go();'})
        ref=next(x for x in r['function_references']['references'] if x['name']=='go')
        self.assertEqual('a.php',ref['candidates'][0]['path'])

    def test_explicit_static_method_candidate(self):
        r=scan({'a.php':'class Repo { public static function save() {} } Repo::save();'})
        refs=r['function_references']['method_references']
        ref=next(x for x in refs if x['method']=='save')
        self.assertEqual('unique_static_candidate',ref['resolution'])

    def test_instance_receiver_never_resolved_without_type(self):
        r=scan({'a.php':'class Repo { public function save() {} } $repo->save();'})
        ref=next(x for x in r['function_references']['method_references'] if x['method']=='save')
        self.assertEqual('dynamic_receiver',ref['resolution'])

class DialectTests(unittest.TestCase):
    def test_sqlserver_temp_table(self):
        r=analyze_sql('SELECT * INTO #work FROM [dbo].[accounts];',dialect='sqlserver')
        self.assertEqual(['#work','dbo.accounts'],[t['name'] for t in r['tables']])

    def test_mysql_hash_comment(self):
        r=analyze_sql('SELECT * FROM fees # comments JOIN hidden\n JOIN accounts ON 1=1',dialect='mysql')
        self.assertEqual(['fees','accounts'],[t['name'] for t in r['tables']])

    def test_pg_doublequoted_schema(self):
        r=analyze_sql('SELECT * FROM "Trading"."Open Orders"',dialect='postgresql')
        self.assertEqual(['Trading.Open Orders'],[t['name'] for t in r['tables']])

    def test_invalid_dialect_is_rejected(self):
        with self.assertRaises(ValueError):analyze_sql('SELECT 1',dialect='not_a_dialect')

    def test_cli_config_propagates(self):
        r=scan({'app.php':'$db->query("SELECT * FROM fees # hidden JOIN secret\\n JOIN accounts ON 1=1");'}, {'sql_dialect':'mysql'})
        statement=next(s for s in r['sql_analysis']['statements'] if s['operations'])
        self.assertIn('fees',[t['name'] for t in statement['tables']])

if __name__=='__main__':unittest.main()

class AdditionalSymbolAndDialectTests(unittest.TestCase):
    def test_aliased_static_method(self):
        r=scan({'a.php':'namespace Domain; class Repo { public static function save() {} }',
                'b.php':'namespace App; use Domain\\Repo as R; R::save();'})
        ref=next(x for x in r['function_references']['method_references'] if x['method']=='save')
        self.assertEqual('unique_static_candidate',ref['resolution'])
        self.assertEqual('a.php',ref['candidates'][0]['path'])

    def test_this_member_candidate(self):
        r=scan({'a.php':'class Repo { function save() {} function run() { $this->save(); } }'})
        ref=next(x for x in r['function_references']['method_references'] if x['method']=='save')
        self.assertEqual('unique_static_candidate',ref['resolution'])

    def test_pg_dollar_quoted_literal(self):
        r=analyze_sql('SELECT * FROM invoices WHERE content=$tag$ JOIN imaginary $tag$ JOIN customers ON true', dialect='postgresql')
        self.assertEqual(['invoices','customers'],[x['name'] for x in r['tables']])

    def test_sqlserver_go_batch(self):
        r=analyze_sql('SELECT * FROM invoices\nGO\nSELECT * FROM customers',dialect='sqlserver')
        self.assertEqual(['invoices','customers'],[x['name'] for x in r['tables']])
