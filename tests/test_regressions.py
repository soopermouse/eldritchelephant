import tempfile
import unittest
from pathlib import Path
from mapper.core import Scanner
from mapper.export import write_outputs

class LegacyIntranetRegressions(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def add(self,path,text):
        p=self.root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
    def result(self):return Scanner(self.root).scan()
    def edges(self,r,relation):return [(next(n['label'] for n in r['graph']['nodes'] if n['id']==e['source']),next(n['label'] for n in r['graph']['nodes'] if n['id']==e['target'])) for e in r['graph']['edges'] if e['relationship']==relation]
    def test_objects_and_dynamic_sql(self):
        self.add('page.php', '''<?php $db->query("SELECT * FROM orders"); $db->prepare('INSERT INTO clients VALUES (1)'); $db->exec($generated); ?>''')
        r=self.result();self.assertEqual(set(r['summary']['tables']),{'orders','clients'});self.assertIn('DYNAMIC_SQL',[f['code'] for f in r['graph']['findings']])
    def test_include_once_and_relative_inc(self):
        self.add('public/page.php','''<?php require_once('../app/orders.php'); include_once('../lib/common.inc'); ?>''')
        self.add('app/orders.php','<?php ');self.add('lib/common.inc','<?php ')
        r=self.result();self.assertIn(('public/page.php','app/orders.php'),self.edges(r,'includes_file'));self.assertIn(('public/page.php','lib/common.inc'),self.edges(r,'includes_file'))
        self.assertNotIn('DYNAMIC_INCLUDE',[f['code'] for f in r['graph']['findings']])
    def test_dir_include(self):
        self.add('pages/list.php',"<?php require __DIR__ . '/../lib/db.php';")
        self.add('lib/db.php','<?php ')
        self.assertIn(('pages/list.php','lib/db.php'),self.edges(self.result(),'includes_file'))
    def test_embedded_php_html_and_http(self):
        self.add('admin/order.html','<html>new account</html><?php include_once "../lib/common.inc"; $db->query("SELECT * FROM orders"); ?>')
        self.add('lib/common.inc','<?php ')
        r=self.result();self.assertIn('orders',r['summary']['tables']);self.assertIn(('admin/order.html','lib/common.inc'),self.edges(r,'includes_file'))
        self.assertTrue(any(n['label']=='HTTP candidate: admin/order.html' for n in r['graph']['nodes']))
        self.assertFalse(any(n['label']=='account' and n['kind']=='symbol' for n in r['graph']['nodes']))
    def test_comment_not_symbol(self):
        self.add('app.php',"<?php // create a new instance\n/* new Phantom */\n echo 'Create new account';")
        r=self.result();self.assertFalse(any(n['kind']=='symbol' and n['label'] in ('instance','Phantom','account') for n in r['graph']['nodes']))
    def test_grouped_imports_and_class_dependencies(self):
        self.add('types.php','''<?php namespace Foo; class Bar {} interface Baz {} class ParentThing {} class Child extends ParentThing implements Baz {}''')
        self.add('app.php','''<?php use Foo\\{Bar as X, Baz}; $a = new X();''')
        r=self.result();self.assertIn(('app.php','Foo\\Bar'),self.edges(r,'depends_on_class'))
        self.assertIn(('Foo\\Child','Foo\\Baz'),self.edges(r,'implements'))
        self.assertIn(('Foo\\Child','Foo\\ParentThing'),self.edges(r,'extends'))
    def test_sql_no_false_table(self):
        self.add('schema.sql','''INSERT INTO orders (id) VALUES (1) ON DUPLICATE KEY UPDATE counter=counter+1; SELECT col INTO @var FROM accounts;''')
        r=self.result();self.assertEqual(set(r['summary']['tables']),{'orders','accounts'})
    def test_scans_ambiguous_folders(self):
        self.add('var/legacy/page.php','<?php $db->query("SELECT * FROM invoices");')
        r=self.result();self.assertIn('invoices',r['summary']['tables']);self.assertIn('AMBIGUOUS_SOURCE_FOLDER',[f['code'] for f in r['graph']['findings']])
    def test_unranked_options_and_dot(self):
        self.add('index.php','<?php echo 1;')
        r=self.result();self.assertEqual(len(r['migration_options']),6);self.assertTrue(all(x['fit_signal'] is None for x in r['migration_options']))
        with tempfile.TemporaryDirectory() as d:
            write_outputs(r,Path(d));dot=(Path(d)/'architecture.dot').read_text();self.assertIn(r'\n',dot);self.assertNotIn(r'\\n',dot)
    def test_no_source_retention(self):
        self.add('index.php','<?php echo 1;')
        scanner=Scanner(self.root);scanner.scan();self.assertNotIn('index.php',scanner.files)

if __name__=='__main__':unittest.main()
