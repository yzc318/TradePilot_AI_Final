"""Offline mock demonstration; all rule statuses are synthetic backend fixtures."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pathlib import Path
import json
from ai_service.machine_bridge import generate_from_snapshot

src=Path(__file__).resolve().parents[1]/'fixtures/day4_12_machine_results.json'
rows=json.loads(src.read_text(encoding='utf-8'))
for row in rows:
 rule=row['machine_json']
 out=generate_from_snapshot(rule['check_id'],lambda _:rule,
                  model_callable=lambda _: 'INVALID JSON',zhihu_query=None)
 print(f"{row['id']} {row['scene']} | {out['status']} / {out['data_quality']} | {out['generation_source']}")
 print(' ',out['explanation'],'|',out['recommendation'])
