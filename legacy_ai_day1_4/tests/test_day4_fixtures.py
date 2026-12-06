"""Snapshot fixtures and generated safe template expectations remain deterministic."""
import unittest, json
from pathlib import Path
from ai_service.machine_bridge import generate_from_snapshot
ROOT=Path(__file__).resolve().parents[1]
class TestDay4ExpectedFallback(unittest.TestCase):
    def test_each_fixture_has_matching_expected_template(self):
        rows=json.loads((ROOT/'fixtures/day4_12_machine_results.json').read_text(encoding='utf-8'))
        expected=json.loads((ROOT/'fixtures/day4_expected_fallback.json').read_text(encoding='utf-8'))
        self.assertEqual([x['id'] for x in rows],[x['id'] for x in expected])
        for row,ex in zip(rows,expected):
            raw=row['machine_json']
            output=generate_from_snapshot(raw['check_id'],lambda _:raw,model_callable=lambda _: 'bad json')
            for key in ('status','data_quality','reason_codes','missing_data','explanation',
                        'recommendation','generation_source','fallback_code'):
                with self.subTest(id=row['id'],key=key):self.assertEqual(output[key],ex[key])
