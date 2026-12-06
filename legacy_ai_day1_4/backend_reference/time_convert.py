"""Day3 backend time-conversion reference: zoneinfo and strict DST handling.

This module computes only time conversion. It does NOT evaluate business hours,
official holidays, customer notes, contact statuses or 14-day alternatives.
Invalid nonexistent or unresolved ambiguous SOURCE-local times should become 422
at a proper authenticated API boundary, never a generic UNKNOWN rule result.
"""
from __future__ import annotations
import re
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

NAIVE_ISO = re.compile(r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(?:\.\d{1,6})?)?$')
OFFSET = re.compile(r'^[+-](?:0\d|1[0-3]):[0-5]\d$|^[+]14:00$')

class TimeConvertError(ValueError):
    status_code = 422
    def __init__(self, code:str, field:str, message:str):
        self.code=code;self.field=field;self.message=message
        super().__init__(f'{code}: {message}')
    def as_error(self)->dict:
        return {'code':self.code,'field':self.field,'message':self.message}


def _zone(name, field):
    if not isinstance(name,str) or not name.strip():
        raise TimeConvertError('INVALID_TIMEZONE',field,'须使用明确的 IANA 时区')
    try:return ZoneInfo(name)
    except (ValueError,ZoneInfoNotFoundError):
        raise TimeConvertError('INVALID_TIMEZONE',field,'无效 IANA 时区')


def _format_offset(offset: timedelta)->str:
    minutes=int(offset.total_seconds()//60)
    sign='+' if minutes>=0 else '-'
    minutes=abs(minutes)
    return f'{sign}{minutes//60:02d}:{minutes%60:02d}'


def _decode_source(local_str,source_zone,selected_offset):
    if not isinstance(local_str,str) or not NAIVE_ISO.fullmatch(local_str):
        raise TimeConvertError('INVALID_DATETIME','local_datetime','须传无偏移量的 ISO 本地时间')
    try:
        plain=datetime.fromisoformat(local_str)
        if plain.tzinfo is not None:raise ValueError()
    except ValueError:
        raise TimeConvertError('INVALID_DATETIME','local_datetime','日期或时间不合法')
    candidates=[]
    for fold in (0,1):
        local=plain.replace(tzinfo=source_zone,fold=fold)
        utc=local.astimezone(timezone.utc)
        roundtrip=utc.astimezone(source_zone)
        if roundtrip.replace(tzinfo=None)!=plain:continue
        if not any(prev[0]==utc for prev in candidates): candidates.append((utc,local,fold))
    if not candidates:
        raise TimeConvertError('DST_NONEXISTENT_TIME','local_datetime','该本地时间在夏令时跳时中不存在')
    if selected_offset is not None:
        if not isinstance(selected_offset,str) or not OFFSET.fullmatch(selected_offset):
            raise TimeConvertError('INVALID_OFFSET','selected_utc_offset','须是 ±HH:MM')
        matches=[v for v in candidates if _format_offset(v[1].utcoffset())==selected_offset]
        if not matches:
            raise TimeConvertError('INVALID_OFFSET','selected_utc_offset','偏移量与该本地时间不匹配')
        chosen=matches[0]
    elif len(candidates)>1:
        raise TimeConvertError('DST_AMBIGUOUS_TIME','local_datetime','本地时刻重复，请指定 selected_utc_offset')
    else:
        chosen=candidates[0]
    return chosen, len(candidates)>1


def convert_time(request:dict)->dict:
    if not isinstance(request,dict):
        raise TimeConvertError('INVALID_BODY','body','请求必须是 JSON 对象')
    source_zone=_zone(request.get('source_timezone'),'source_timezone')
    customer_name=request.get('customer_timezone')
    customer_zone=_zone(customer_name,'customer_timezone')
    selected=request.get('selected_utc_offset')
    (utc,source_local,fold),ambiguous=_decode_source(request.get('local_datetime'),source_zone,selected)
    customer_local=utc.astimezone(customer_zone)
    china_local=utc.astimezone(_zone('Asia/Shanghai','china_timezone'))
    src_offset=source_local.utcoffset()
    dst=customer_local.dst()
    try:
        from importlib.metadata import version,PackageNotFoundError
        try:tzver=version('tzdata')
        except PackageNotFoundError:tzver='system-unreported'
    except ImportError:tzver='system-unreported'
    return {
        'source_datetime':source_local.isoformat(timespec='seconds'),
        'source_timezone':request['source_timezone'],
        'customer_local_datetime':customer_local.isoformat(timespec='seconds'),
        'customer_timezone':customer_name,
        'china_local_datetime':china_local.isoformat(timespec='seconds'),
        'utc_datetime':utc.isoformat(timespec='seconds').replace('+00:00','Z'),
        'utc_offset':_format_offset(customer_local.utcoffset()),
        'source_utc_offset':_format_offset(src_offset),
        'dst_state':'dst' if dst and dst != timedelta(0) else 'standard',
        'time_resolution':'ambiguous' if ambiguous else 'valid',
        'dst_fold':fold if ambiguous else None,
        'crosses_date':source_local.date()!=customer_local.date(),
        'tzdata_version':tzver,
    }
