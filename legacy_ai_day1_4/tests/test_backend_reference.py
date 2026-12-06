import unittest
from backend_reference.time_convert import convert_time,TimeConvertError

class TestDay3TimeConvert(unittest.TestCase):
 def test_cross_day_china_to_new_york(self):
  got=convert_time({'local_datetime':'2026-11-23T00:30:00','source_timezone':'Asia/Shanghai',
                    'customer_timezone':'America/New_York'})
  self.assertEqual(got['customer_local_datetime'],'2026-11-22T11:30:00-05:00')
  self.assertEqual(got['utc_datetime'],'2026-11-22T16:30:00Z')
  self.assertEqual(got['utc_offset'],'-05:00')
  self.assertTrue(got['crosses_date'])

 def test_spring_nonexistent_must_422_not_unknown(self):
  with self.assertRaises(TimeConvertError) as err:
   convert_time({'local_datetime':'2026-03-08T02:30:00','source_timezone':'America/New_York',
                 'customer_timezone':'Asia/Shanghai'})
  self.assertEqual(err.exception.status_code,422)
  self.assertEqual(err.exception.code,'DST_NONEXISTENT_TIME')

 def test_fall_ambiguous_without_offset_must_422(self):
  with self.assertRaises(TimeConvertError) as err:
   convert_time({'local_datetime':'2026-11-01T01:30:00','source_timezone':'America/New_York',
                 'customer_timezone':'Asia/Tokyo'})
  self.assertEqual(err.exception.code,'DST_AMBIGUOUS_TIME')

 def test_fall_ambiguous_with_offset_picks_distinct_utc(self):
  def one(off):
   return convert_time({'local_datetime':'2026-11-01T01:30:00','source_timezone':'America/New_York',
                  'customer_timezone':'Asia/Tokyo','selected_utc_offset':off})
  first=one('-04:00');second=one('-05:00')
  self.assertEqual(first['utc_datetime'],'2026-11-01T05:30:00Z')
  self.assertEqual(second['utc_datetime'],'2026-11-01T06:30:00Z')
  self.assertEqual((first['dst_fold'],second['dst_fold']),(0,1))

 def test_berlin_and_japan(self):
  b=convert_time({'local_datetime':'2026-03-29T03:30:00','source_timezone':'Europe/Berlin',
                  'customer_timezone':'Asia/Tokyo'})
  self.assertEqual(b['source_utc_offset'],'+02:00')
  j=convert_time({'local_datetime':'2026-11-23T14:00:00','source_timezone':'Asia/Tokyo',
                  'customer_timezone':'Asia/Shanghai'})
  self.assertEqual(j['customer_local_datetime'],'2026-11-23T13:00:00+08:00')

 def test_malformed_timezone_and_date(self):
  bad={'local_datetime':'2026-11-23T12:00:00','source_timezone':'Invalid/Zone','customer_timezone':'Asia/Shanghai'}
  with self.assertRaises(TimeConvertError) as e: convert_time(bad)
  self.assertEqual(e.exception.code,'INVALID_TIMEZONE')
  with self.assertRaises(TimeConvertError) as e:
   convert_time({**bad,'source_timezone':'Asia/Shanghai','local_datetime':'2026-02-30T12:00:00'})
  self.assertEqual(e.exception.code,'INVALID_DATETIME')

 def test_bad_offset_rejected(self):
  with self.assertRaises(TimeConvertError) as e:
   convert_time({'local_datetime':'2026-11-01T01:30:00','source_timezone':'America/New_York',
                  'customer_timezone':'Asia/Tokyo','selected_utc_offset':'+08:00'})
  self.assertEqual(e.exception.code,'INVALID_OFFSET')

if __name__=='__main__':unittest.main()
