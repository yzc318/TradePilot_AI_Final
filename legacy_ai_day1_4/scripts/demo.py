"""Demo without an API key: template explanations for 10 mock rule outcomes."""
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_service.service import explain

def main():
    # Demo mode avoids external billing and uses deterministic text.
    os.environ["AI_ENABLED"] = "false"
    path = Path(__file__).resolve().parents[1] / "fixtures" / "day2_10_cases.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    outputs = []
    for case in records:
        response = explain(case["request"]["rule_result"])
        outputs.append({"id": case["id"], "scenario": case["scenario"], "result": response})
        print(f'{case["id"]} | {response["status"]:7} | {response["data_quality"]:8} | '
              f'{response["summary"]} {response["recommendation"]}')
    out = Path(__file__).resolve().parents[1] / "fixtures" / "day2_expected_outputs.json"
    out.write_text(json.dumps(outputs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved: {out}")
if __name__ == "__main__":
    main()
