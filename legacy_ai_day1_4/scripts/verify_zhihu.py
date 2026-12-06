"""Credentialed live verification. Default is quota-only (no content search charge)."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_service.zhihu import check_quota, search_experience

parser = argparse.ArgumentParser()
parser.add_argument("--search", type=str, default=None,
                    help="明确传入搜索词才执行正式内容搜索（可能产生费用）")
args = parser.parse_args()
print("Official quota result:")
print(json.dumps(check_quota(), ensure_ascii=False, indent=2))
if args.search:
    print("Official search result:")
    print(json.dumps(search_experience(args.search), ensure_ascii=False, indent=2))
