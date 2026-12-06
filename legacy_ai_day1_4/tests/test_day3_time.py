"""Day3 AI constraints: mock backend time facts; no AI-side timezone conversion."""
import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import unittest

from ai_service.contracts import ContractError, validate_rule_result
from ai_service.prompt import SYSTEM_PROMPT_V2, messages_for
from ai_service.service import explain
from ai_service.time_guard import IMMUTABLE_TIME_FIELDS

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures/day3_12_time_scenarios.json")
    .read_text(encoding="utf-8")
)
GENERIC_AI_TEXT = "本次安排应遵循后端规则结论，并按已明确的约束处理。"

def harmless_model(rule):
    return json.dumps({"status":rule.status, "data_quality":rule.data_quality,
                       "intro":GENERIC_AI_TEXT}, ensure_ascii=False)

def model_claiming_time(rule):
    return json.dumps({"status":rule.status, "data_quality":rule.data_quality,
                       "intro":"请于明天上午九点直接联系。"}, ensure_ascii=False)

class TestDay3ImmutableTime(unittest.TestCase):
    def test_all_12_cases_echo_every_time_fact_without_modification(self):
        self.assertEqual(len(CASES), 12)
        self.assertEqual(len({row["id"] for row in CASES}), 12)
        for case in CASES:
            with self.subTest(case=case["id"]):
                src=case["request"]["rule_result"]
                result=explain(src, model_callable=harmless_model)
                self.assertEqual(result["status"], src["status"])
                self.assertEqual(result["data_quality"], src["data_quality"])
                self.assertEqual(result["generator"], "model")
                self.assertEqual(result["time_facts"], case["expected_time_facts"])
                self.assertEqual(set(result["time_facts"]), set(IMMUTABLE_TIME_FIELDS))
                self.assertEqual(result["reason_texts"], src["reasons"])
                self.assertEqual(result["reason_codes"], src["reason_codes"])
                self.assertEqual(result["evidence"], src["evidence"])
                self.assertEqual(result["local_datetime"], src["local_datetime"])
                self.assertEqual(result["timezone"], src["timezone"])

    def test_all_cases_fallback_preserves_time_without_model(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                src=case["request"]["rule_result"]
                out=explain(src, model_callable=lambda _: "not json")
                self.assertEqual(out["generator"],"template")
                self.assertEqual(out["fallback_code"],"AI_BAD_OUTPUT")
                self.assertEqual(out["time_facts"],case["expected_time_facts"])

    def test_ai_cannot_add_an_unverified_time_into_intro(self):
        for case in CASES:
            with self.subTest(case=case["id"]):
                out=explain(case["request"]["rule_result"], model_callable=model_claiming_time)
                self.assertIsNone(out["ai_narrative"])
                self.assertEqual(out["generator"],"template")
                self.assertEqual(out["fallback_code"],"AI_BAD_OUTPUT")
                self.assertEqual(out["time_facts"],case["expected_time_facts"])

    def test_ai_cannot_override_time_facts_with_extra_json_field(self):
        rule=CASES[0]["request"]["rule_result"]
        def injected(r):
            return json.dumps({"status":r.status,"data_quality":r.data_quality,
                              "intro":GENERIC_AI_TEXT,
                              "utc_offset":"+08:00"},ensure_ascii=False)
        out=explain(rule, model_callable=injected)
        self.assertEqual(out["generator"],"template")
        self.assertEqual(out["time_facts"]["utc_offset"],"-05:00")

    def test_prompt_mentions_all_immutable_fields_and_no_recalculation(self):
        for field in IMMUTABLE_TIME_FIELDS:
            self.assertIn(field, SYSTEM_PROMPT_V2)
        self.assertIn("不得重新换算", SYSTEM_PROMPT_V2)
        msg=messages_for(validate_rule_result(CASES[0]["request"]["rule_result"]))
        serialized=json.loads(msg[1]["content"].split("\n",1)[1])
        self.assertEqual(serialized["time_facts"], CASES[0]["expected_time_facts"])

    def test_missing_input_is_not_inferred(self):
        case=CASES[-1]["request"]["rule_result"]
        out=explain(case, model_callable=harmless_model)
        self.assertIsNone(out["time_facts"]["local_datetime"])
        self.assertIsNone(out["time_facts"]["utc_offset"])
        self.assertIsNone(out["time_facts"]["timezone"])
        self.assertEqual(out["status"],"UNKNOWN")

    def test_us_2026_spring_forward_input_invalid_at_0230(self):
        # This is ONLY fixture-oracle verification; the explanation module NEVER calculates DST.
        local=datetime.fromisoformat("2026-03-08T02:30:00")
        z=ZoneInfo("America/New_York")
        for fold in (0,1):
            d=local.replace(tzinfo=z,fold=fold)
            recovered=d.astimezone(timezone.utc).astimezone(z).replace(tzinfo=None)
            self.assertNotEqual(recovered, local)
        case=CASES[4]["request"]["rule_result"]
        self.assertEqual(case["time_resolution"],"nonexistent")
        self.assertIsNone(case["local_datetime"])
        self.assertEqual(case["status"],"UNKNOWN")

    def test_us_2026_fall_fold_two_distinct_utc_instants(self):
        a=CASES[5]["request"]["rule_result"]
        b=CASES[6]["request"]["rule_result"]
        self.assertEqual(a["requested_local_datetime"],None)
        self.assertEqual(a["local_datetime"][:19],b["local_datetime"][:19])
        self.assertNotEqual(a["utc_offset"],b["utc_offset"])
        self.assertNotEqual(a["utc_datetime"],b["utc_datetime"])
        self.assertEqual(a["dst_fold"],0)
        self.assertEqual(b["dst_fold"],1)
        for c in (a,b):
            utc=datetime.fromisoformat(c["utc_datetime"].replace("Z","+00:00"))
            local=utc.astimezone(ZoneInfo(c["timezone"]))
            self.assertEqual(local.isoformat(timespec="seconds"),c["local_datetime"])
            self.assertEqual(local.fold,c["dst_fold"])

    def test_cross_day_flag_oracle_is_correct(self):
        for case in CASES:
            src=case["request"]["rule_result"]
            if src["source_datetime"] and src["local_datetime"]:
                start=datetime.fromisoformat(src["source_datetime"])
                end=datetime.fromisoformat(src["local_datetime"])
                self.assertEqual(src["crosses_date"],start.date()!=end.date())

    def test_consistent_all_resolved_fixture_conversions_oracle(self):
        for case in CASES:
            src=case["request"]["rule_result"]
            if not (src["local_datetime"] and src["utc_datetime"]):
                continue
            with self.subTest(id=case["id"]):
                local = datetime.fromisoformat(src["utc_datetime"].replace("Z","+00:00")).astimezone(
                    ZoneInfo(src["timezone"]))
                self.assertEqual(local.isoformat(timespec="seconds"),src["local_datetime"])
                self.assertEqual(local.strftime("%z")[:3]+":"+local.strftime("%z")[3:],
                                 src["utc_offset"])

class TestTemporalContractRejectsBadInput(unittest.TestCase):
    def setUp(self):
        self.good=CASES[0]["request"]["rule_result"]

    def _raises(self, **changes):
        with self.assertRaises(ContractError):
            validate_rule_result({**self.good,**changes})

    def test_offset_local_mismatch(self):
        self._raises(utc_offset="+08:00")
    def test_offset_out_of_range(self):
        self._raises(utc_offset="+15:00")
    def test_bad_utc_datetime(self):
        self._raises(utc_datetime="2026-11-22T11:30:00-05:00")
    def test_invalid_source_timezone(self):
        self._raises(source_timezone="Earth/DoesNotExist")
    def test_invalid_nonexistent_resolution(self):
        self._raises(time_resolution="nonexistent")
    def test_invalid_fold_with_valid_resolution(self):
        self._raises(dst_fold=1,time_resolution="valid")
    def test_missing_fold_with_ambiguous_resolution(self):
        self._raises(dst_fold=None,time_resolution="ambiguous")
    def test_wrong_crosses_date_type(self):
        self._raises(crosses_date="true")
    def test_invalid_rule_time_state(self):
        self._raises(rule_time_state="activeish")
    def test_expired_without_expiry_date(self):
        self._raises(rule_time_state="expired",rule_expires_at=None)
    def test_nonaive_requested_local_datetime(self):
        self._raises(requested_local_datetime="2026-11-22T01:30:00-05:00")
    def test_bad_date_values(self):
        self._raises(requested_local_datetime="2026-02-30T01:30:00")

if __name__=="__main__":
    unittest.main()
