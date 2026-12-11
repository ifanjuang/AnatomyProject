import json,tempfile,unittest
from pathlib import Path
from runtime_graph import RuntimeGraph
class RuntimeGraphTests(unittest.TestCase):
    def test_append(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'g.json'; g=RuntimeGraph(p); g.add(stage='a',key='k',parents=[],status='completed'); g.add(stage='b',key='k2',parents=['k'],status='cache_hit')
            d=json.loads(p.read_text()); self.assertEqual([x['stage'] for x in d['nodes']],['a','b'])
if __name__=='__main__': unittest.main()
