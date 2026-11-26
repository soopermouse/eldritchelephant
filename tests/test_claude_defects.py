import tempfile
import unittest
from pathlib import Path
from mapper.core import Scanner

class ClaudeDefectRegressions(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name)
    def tearDown(self): self.temp.cleanup()
    def put(self,name,body):
        p=self.root/name; p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body)
    def scan(self,config=None): return Scanner(self.root,config=config).scan()
    def labels(self,r,kind): return {n['label'] for n in r['graph']['nodes'] if n['kind']==kind}
    def findings(self,r): return [f['code'] for f in r['graph']['findings']]
    def has_include(self,r,a,b):
        nodes={n['id']:n['label'] for n in r['graph']['nodes']}
        return any(e['relationship']=='includes_file' and nodes[e['source']]==a and nodes[e['target']]==b for e in r['graph']['edges'])
    def test_multihop_database_and_legacy_apis(self):
        self.put('page.php', '<?php $this->db->query("SELECT * FROM accounts"); $stmt->execute("SELECT * FROM clients"); mssql_query("SELECT * FROM fees"); sybase_query("SELECT * FROM t1"); odbc_exec($conn,"SELECT * FROM t2"); oci_parse($conn,"SELECT * FROM t3");')
        r=self.scan()
        self.assertTrue({'accounts','clients','fees','t1','t2','t3'} <= set(r['summary']['tables']))
    def test_configured_wrapper_procedure(self):
        self.put('page.php','<?php getFromBankingRT("VirPermRemove", $id); $this->getFromBankingRT("sp_VirPermGetListKC", 1);')
        r=self.scan({'database_functions':['getFromBankingRT'],'stored_procedure_prefixes':['VirPerm','sp_']})
        self.assertIn('VirPermRemove',self.labels(r,'stored_procedure'))
        self.assertIn('sp_VirPermGetListKC',self.labels(r,'stored_procedure'))
    def test_variable_sql(self):
        self.put('page.php','<?php $sql = "SELECT * FROM accounts"; $db->query($sql);')
        self.assertIn('accounts',self.scan()['summary']['tables'])
    def test_concat_and_interpolation_partial(self):
        self.put('page.php','<?php $db->query("SELECT * FROM orders WHERE id=" . $id); $db->query("SELECT * FROM {$table} JOIN clients");')
        r=self.scan();self.assertTrue({'orders','clients'}<=set(r['summary']['tables']))
        self.assertNotIn('__DYNAMIC__',r['summary']['tables'])
        self.assertIn('DYNAMIC_SQL',self.findings(r))
    def test_include_path_and_document_root(self):
        self.put('public/index.php','<?php include "lib/common.inc";')
        self.put('lib/common.inc','<?php include "lib/db.inc"; include $_SERVER["DOCUMENT_ROOT"] . "/lib/db.inc";')
        self.put('lib/db.inc','<?php ')
        r=self.scan({'include_paths':['.'],'document_root':'.'})
        self.assertTrue(self.has_include(r,'lib/common.inc','lib/db.inc'))
        self.assertTrue(self.has_include(r,'public/index.php','lib/common.inc'))
    def test_text_false_include_and_mixed_php_entry(self):
        self.put('old.php','<html>hello</html><?php echo "Please include your name"; ?>')
        r=self.scan()
        self.assertNotIn('DYNAMIC_INCLUDE',self.findings(r))
        self.assertIn('HTTP candidate: old.php',self.labels(r,'entrypoint'))

if __name__=='__main__':unittest.main()
