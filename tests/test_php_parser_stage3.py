import tempfile
import unittest
from pathlib import Path
from mapper.core import Scanner

class PhpParserStageThreeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def scan(self, source):
        (self.root/'entry.php').write_text(source,encoding='utf8')
        return Scanner(self.root).scan()
    def test_definitions_and_calls(self):
        r=self.scan('<?php function calculate($x) { return $x; } calculate(2); echo "phantom()"; // ghost()')
        self.assertIn('entry.php::calculate',{n['label'] for n in r['graph']['nodes'] if n['kind']=='function'})
        names={n['label'] for n in r['graph']['nodes'] if n['kind']=='function_reference'}
        self.assertIn('calculate',names)
        self.assertNotIn('phantom',names)
        self.assertNotIn('ghost',names)
    def test_parser_disclosure(self):
        r=self.scan('<?php echo "foo";')
        self.assertFalse(r['parser']['ast_complete'])
        self.assertEqual(r['parser']['counts']['php_native_tokenized'],1)
    def test_stored_procedure_config(self):
        (self.root/'entry.php').write_text('<?php getFromBankingRT("VirPermRemove", 4);')
        r=Scanner(self.root,config={'database_functions':['getFromBankingRT'],'stored_procedure_prefixes':['VirPerm']}).scan()
        names={n['label'] for n in r['graph']['nodes'] if n['kind']=='stored_procedure'}
        self.assertIn('VirPermRemove',names)

if __name__=='__main__':unittest.main()
