"""Day3: show 12 authoritative mock time outcomes and AI-safe explanations.

No API key, networking, real rule evaluation or AI time calculations required.
"""
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_service.service import explain

ROOT = Path(__file__).resolve().parents[1]
IN_PATH = ROOT / "fixtures" / "day3_12_time_scenarios.json"
OUT_PATH = ROOT / "fixtures" / "day3_expected_outputs.json"

def main():
    os.environ["AI_ENABLED"]="false"
    examples=json.loads(IN_PATH.read_text(encoding="utf-8"))
    output=[]
    for case in examples:
        result=explain(case["request"]["rule_result"])
        assert result["time_facts"] == case["expected_time_facts"], case["id"]
        output.append({"id":case["id"],"scenario":case["scenario"],
                      "synthetic_only":True,"result":result})
        facts=result["time_facts"]
        print(f'{case["id"]:5} | {result["status"]:7} | '
              f'{(facts["time_resolution"] or "unset"):11} | '
              f'{facts["timezone"] or "UNSET":18} | '
              f'{facts["local_datetime"] or "UNRESOLVED":25} | '
              f'{facts["utc_offset"] or "--":6} | '
              f'{result["generator"]}')
    OUT_PATH.write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"\n12 个模拟时间场景全部已完成基础解释；输出：{OUT_PATH}")
if __name__=="__main__":
    main()
