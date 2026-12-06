"""Optional live model verification. Real usage may consume provider quota."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_service.service import explain
rule = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "day2_10_cases.json")
    .read_text(encoding="utf-8")
)[0]["request"]["rule_result"]
result = explain(rule)
print(json.dumps(result, ensure_ascii=False, indent=2))
if result["generator"] != "model":
    print("未完成真实模型联调：", result["fallback_code"])
