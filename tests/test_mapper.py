import json
import tempfile
import unittest
from pathlib import Path
from mapper.core import Scanner
from mapper.export import write_outputs

EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'legacy_app'

class ScannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.result = Scanner(EXAMPLE).scan()

    def test_readonly(self):
        before = {str(p): p.read_bytes() for p in EXAMPLE.rglob('*') if p.is_file()}
        Scanner(EXAMPLE).scan()
        after = {str(p): p.read_bytes() for p in EXAMPLE.rglob('*') if p.is_file()}
        self.assertEqual(before, after)

    def test_partial_framework_components(self):
        nodes = self.result['graph']['nodes']
        self.assertTrue(any(n['kind']=='component' and n['label']=='Symfony Console' for n in nodes))
        self.assertTrue(any(n['kind']=='component' and n['label']=='Zend DB' for n in nodes))
        self.assertFalse(any(n['kind']=='framework' and n['label']=='Symfony' for n in nodes))

    def test_table_inventory(self):
        self.assertIn('orders', self.result['summary']['tables'])
        self.assertIn('customers', self.result['summary']['tables'])

    def test_legacy_api_warning(self):
        self.assertIn('REMOVED_MYSQL_API', [x['code'] for x in self.result['graph']['findings']])

    def test_cli_discovery(self):
        self.assertTrue(any(n['kind']=='entrypoint' and n['label']=='CLI: bin/report.php' for n in self.result['graph']['nodes']))

    def test_options_not_claimed_implemented(self):
        self.assertEqual(len(self.result['migration_options']), 6)
        self.assertTrue(all(x['status']=='NOT_EVALUATED' for x in self.result['migration_options']))
        self.assertFalse(any('7.4' in x['target'] for x in self.result['migration_options']))

    def test_exports(self):
        with tempfile.TemporaryDirectory() as t:
            write_outputs(self.result, Path(t))
            self.assertEqual(len(json.loads((Path(t)/'architecture.json').read_text())['graph']['nodes']), len(self.result['graph']['nodes']))
            self.assertIn('digraph architecture', (Path(t)/'architecture.dot').read_text())
            self.assertIn('Application Architecture Map', (Path(t)/'architecture.html').read_text())

    def test_edges_are_evidence_backed(self):
        graph = self.result['graph']
        self.assertTrue(any(e['relationship']=='references_table' and e['evidence'] for e in graph['edges']))

if __name__ == '__main__': unittest.main()
