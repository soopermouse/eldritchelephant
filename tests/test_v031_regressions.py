import tempfile
import time
import unittest
from pathlib import Path
from mapper.core import Scanner

class ClaudeSecondRoundTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name)
    def tearDown(self): self.temp.cleanup()
    def put(self,rel,text):
        f=self.root/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(text,encoding='utf-8')
    def result(self,conf=None):return Scanner(self.root,config=conf).scan()
    @staticmethod
    def labels(res,kind):return {n['label'] for n in res['graph']['nodes'] if n['kind']==kind}
    @staticmethod
    def linked(res,src,dst):
        nodes={n['id']:n['label'] for n in res['graph']['nodes']}
        return any(e['relationship']=='includes_file' and nodes[e['source']]==src and nodes[e['target']]==dst for e in res['graph']['edges'])

    def test_parenthesized_include_paths_and_doc_root(self):
        self.put('pages/sub/page.php','<?php include("lib/common.inc"); include($_SERVER["DOCUMENT_ROOT"] . "/lib/db.inc");')
        self.put('lib/common.inc','<?php function someUtil() {}')
        self.put('lib/db.inc','<?php $db=1;')
        r=self.result({'include_paths':['.'],'document_root':'.'})
        self.assertTrue(self.linked(r,'pages/sub/page.php','lib/common.inc'))
        self.assertTrue(self.linked(r,'pages/sub/page.php','lib/db.inc'))
        self.assertNotIn('DYNAMIC_INCLUDE',[f['code'] for f in r['graph']['findings']])

    def test_unicode_tokenization_without_fallback(self):
        self.put('pages/one.php','<html>Créer un compte</html><?php // Opération\necho "Éléphant"; $db->query("SELECT * FROM clients"); ?>')
        r=self.result()
        self.assertEqual(1,r['parser']['counts'].get('php_native_tokenized'))
        self.assertEqual(0,r['parser']['counts'].get('lexical_fallback',0))
        self.assertIn('clients',r['summary']['tables'])

    def test_worker_reused(self):
        for i in range(30):self.put(f'pages/{i}.php','<?php $db->query("SELECT * FROM customers");')
        r=self.result()
        self.assertEqual(30,r['parser']['counts']['php_native_tokenized'])

    def test_generic_wrapper_not_keytrade_specific(self):
        self.put('page.php','<?php getFromBankingRT("VirPermRemove");')
        r=self.result()
        self.assertNotIn('getFromBankingRT',self.labels(r,'database_wrapper'))
        r=self.result({'database_functions':['getFromBankingRT']})
        self.assertIn('getFromBankingRT',self.labels(r,'database_wrapper'))

    def test_sp_variable_not_procedure(self):
        self.put('page.php','<?php $sp_count=7; echo $sp_count;')
        r=self.result({'stored_procedure_prefixes':['sp_']})
        self.assertNotIn('sp_count',self.labels(r,'stored_procedure'))

    def test_single_wrapper_node(self):
        self.put('page.php','<?php getFromBankingRT("VirPermRemove"); $this->getFromBankingRT("Another");')
        r=self.result({'database_functions':['getFromBankingRT']})
        self.assertEqual({'getFromBankingRT'},self.labels(r,'database_wrapper'))
        self.assertIn('Another',self.labels(r,'stored_procedure'))

    def test_sql_vars_do_not_cross_function_boundaries(self):
        self.put('page.php','<?php function first() { $sql="SELECT * FROM private_table"; } function second() { $db->query($sql); }')
        r=self.result()
        self.assertNotIn('private_table',r['summary']['tables'])
        self.assertIn('DYNAMIC_SQL',[f['code'] for f in r['graph']['findings']])
        self.put('page.php','<?php function first() { $sql="SELECT * FROM actual_table"; $db->query($sql); }')
        self.assertIn('actual_table',self.result()['summary']['tables'])

    def test_common_builtins_not_function_nodes(self):
        self.put('page.php','<?php strlen("a"); count($x); customTask();')
        names=self.labels(self.result(),'function_reference')
        self.assertNotIn('strlen',names)
        self.assertNotIn('count',names)
        self.assertIn('customTask',names)

    def test_inc_html_not_entrypoint(self):
        self.put('lib/fragment.inc','<div><table><?php echo "x"; ?></table></div>')
        self.put('pages/index.php','<?php include("../lib/fragment.inc");')
        r=self.result()
        self.assertNotIn('HTTP candidate: lib/fragment.inc',self.labels(r,'entrypoint'))

if __name__=='__main__':unittest.main()
