"""Build synthetic Day4 machine-output samples (NOT official holiday facts)."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
base={
 "check_id":"","customer_id":"customer_fixture_01","status":"",
 "data_quality":"verified","missing_data":[],"reason_codes":[],"reasons":[],
 "scheduled_at":"2026-11-23T23:30:00+08:00","source_timezone":"Asia/Shanghai",
 "customer_local_datetime":"2026-11-23T10:30:00-05:00",
 "customer_timezone":"America/New_York","china_local_datetime":"2026-11-23T23:30:00+08:00",
 "country_code":"US","region_code":"US-NY","city_code":None,
 "tzdata_version":"fixture-only","rule_version":"ruleset-fixture-v1",
 "evaluated_at":"2026-11-23T15:30:02Z", "evidence":[],"data_sources":[],
 "recommended_windows":[],"window_unavailable_reason":None,
 "degradation":{"is_degraded":False,"services_unavailable":[]},
}
specs=[
 ("D4-01","正常工作时间 + 已核验资料","BLUE","verified",["WORKDAY_ALLOWED"],
  ["模拟规则：已确认的正常工作窗口，资料足以支持 BLUE。"],[],"WORKING_HOURS","CONFIRMED"),
 ("D4-02","周末且未获许可","RED","verified",["WEEKEND_RESTRICTED"],
  ["模拟规则：客户当地为周末且缺少可适用的例外许可。"],[],"WEEKEND_RULE","CONFIRMED"),
 ("D4-03","官方节假日证据阻止联系","RED","verified",["OFFICIAL_HOLIDAY"],
  ["模拟规则：后端测试数据标记为地区官方假日，不代表现实日历。"],[],"OFFICIAL_HOLIDAY_FIXTURE","CONFIRMED"),
 ("D4-04","客户明确禁扰 + 缺城市假日资料","RED","partial",["CUSTOMER_DO_NOT_CONTACT","HOLIDAY_DATA_MISSING"],
  ["模拟规则：客户已确认禁扰，即使城市节假日数据缺失也维持 RED。"],["CITY_HOLIDAY_DATA"],"CUSTOMER_NOTE","CONFIRMED"),
 ("D4-05","缺地区节假日关键证据","UNKNOWN","partial",["HOLIDAY_DATA_MISSING"],
  ["模拟规则：地区节假日数据不足，无法核实允许联系。"],["CITY_HOLIDAY_DATA"],"OFFICIAL_HOLIDAY_FIXTURE","UNVERIFIED"),
 ("D4-06","桥假但客户未确认","YELLOW","partial",["BRIDGE_DAY_UNCONFIRMED"],
  ["模拟规则：存在桥假线索，但客户是否休假未确认。"],["CUSTOMER_LEAVE_CONFIRMATION"],"BRIDGE_DAY_HINT","UNVERIFIED"),
 ("D4-07","客户确认桥假休假","RED","verified",["CUSTOMER_CONFIRMED_LEAVE"],
  ["模拟规则：客户明确确认此期间休假。"],[],"CUSTOMER_NOTE","CONFIRMED"),
 ("D4-08","超出已确认工作时间","RED","verified",["OUTSIDE_WORKING_HOURS"],
  ["模拟规则：拟联系时刻位于客户确认工作时段之外。"],[],"WORKING_HOURS","CONFIRMED"),
 ("D4-09","BLUE + partial 防误判","BLUE","partial",["WORK_HOURS_CONFIRMED","SECONDARY_DATA_MISSING"],
  ["模拟规则：规则引擎返回 BLUE，但部分非关键来源未核实。"],["SECONDARY_REFERENCE"],"WORKING_HOURS","CONFIRMED"),
 ("D4-10","缺客户偏好时不补齐","UNKNOWN","unknown",["CUSTOMER_MEMORY_MISSING"],
  ["模拟规则：必要客户偏好缺失，不能推断联系许可。"],["CUSTOMER_MEMORY"],"CUSTOMER_NOTE","UNVERIFIED"),
 ("D4-11","日本时区正常窗口","BLUE","verified",["WORKDAY_ALLOWED"],
  ["模拟规则：当地已确认工作窗口。"],[],"WORKING_HOURS","CONFIRMED"),
 ("D4-12","德国客户明确休假","RED","verified",["CUSTOMER_CONFIRMED_LEAVE"],
  ["模拟规则：客户已确认不接受该时段联系。"],[],"CUSTOMER_NOTE","CONFIRMED"),
]
rows=[]
for id,title,status,quality,codes,reasons,missing,ev_type,verification in specs:
 d=json.loads(json.dumps(base)); d.update(check_id='check_'+id.lower().replace('-','_'),status=status,data_quality=quality,
                                  reason_codes=codes,reasons=reasons,missing_data=missing)
 if id=='D4-11':
  d.update(customer_timezone='Asia/Tokyo', customer_local_datetime='2026-11-24T00:30:00+09:00',
           country_code='JP',region_code=None)
 if id=='D4-12':
  d.update(customer_timezone='Europe/Berlin', customer_local_datetime='2026-11-23T16:30:00+01:00',
           country_code='DE',region_code='DE-BE')
 d['evidence']=[{"evidence_id":"ev_"+id.lower().replace('-','_'),"evidence_type":ev_type,
                 "source_type":"SYNTHETIC_BACKEND_FIXTURE","source_priority":"SYNTHETIC_TEST_ONLY",
                 "source_id":"synthetic_001","source_name":"仅供单测的虚构来源",
                 "coverage_scope":"CUSTOMER","verification_status":verification,
                 "verified_at":"2026-11-23T15:20:00Z" if verification=='CONFIRMED' else None}]
 d['data_sources']=[{"source_type":"SYNTHETIC_BACKEND_FIXTURE","source_name":"虚构来源（仅供单测）",
                      "coverage_scope":"CUSTOMER","verified_at":None}]
 if status in ('RED','YELLOW'):d['window_unavailable_reason']='模拟数据未提供已核验的未来联系窗口，不能凭空推荐。'
 rows.append({"id":id,"scene":title,"synthetic":True,"machine_json":d})
out=ROOT/'fixtures/day4_12_machine_results.json'
out.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(out, len(rows))
