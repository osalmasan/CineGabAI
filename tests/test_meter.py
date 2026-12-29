from pathlib import Path
import tempfile, unittest, json, sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/cinematic-travel-director/scripts'))
from meter import checkpoint


class Meter(unittest.TestCase):
    def test_boundaries(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'thread.jsonl'
            mark = Path(d)/'marks.jsonl'
            def log(n):
                numbers = dict(input_tokens=10*n, cached_input_tokens=n, output_tokens=n*3,
                               total_tokens=13*n, reasoning_output_tokens=2*n)
                data = dict(type='event_msg',payload=dict(type='token_count',info=dict(total_token_usage=numbers)))
                with p.open('a') as file:
                    file.write(json.dumps(data)+'\n')
            p.write_text('{"type":"message","text":"secret"}\n')
            with self.assertRaises(ValueError):
                checkpoint(p,mark,'start')
            log(2)
            self.assertIsNone(checkpoint(p,mark,'start')['delta'])
            log(5)
            with p.open('a') as file:
                file.write('{"partial":')
            delta=checkpoint(p,mark,'shape')['delta']
            self.assertEqual(delta['uncached_input_tokens'],27)
            self.assertEqual(delta['total_tokens'],39)
            self.assertNotIn('secret',mark.read_text())
            p.write_text('')
            log(1)
            with self.assertRaises(ValueError):
                checkpoint(p,mark,'finish')
