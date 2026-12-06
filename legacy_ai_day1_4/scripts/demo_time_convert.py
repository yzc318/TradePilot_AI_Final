import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend_reference.time_convert import convert_time
import json
samples=[
 {'local_datetime':'2026-11-23T00:30:00','source_timezone':'Asia/Shanghai','customer_timezone':'America/New_York'},
 {'local_datetime':'2026-11-01T01:30:00','source_timezone':'America/New_York','customer_timezone':'Asia/Tokyo','selected_utc_offset':'-04:00'},
]
for sample in samples:
 print(json.dumps(convert_time(sample),ensure_ascii=False,indent=2))
