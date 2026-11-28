import csv
import io
import math
import unicodedata
from datetime import datetime, timezone
from .contracts import reefer_Record
from ..profile import reefer_FIELDS, reefer_AREA_NAMES, reefer_CLASSIFICATION

reefer_BASE_COLUMNS = ('reference', 'area', 'happened', 'received', 'revision', 'resolved', 'outcome', 'censored')
reefer_SCHEMA = reefer_BASE_COLUMNS + tuple(field[0] for field in reefer_FIELDS)

class reefer_InvalidRow(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def reefer_timestamp(value, field):
    try:
        reefer_result = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        if reefer_result.utcoffset() is None:
            raise ValueError('offset missing')
    except ValueError as reefer_error:
        raise reefer_InvalidRow('BAD_TIMESTAMP', field) from reefer_error
    return reefer_result.astimezone(timezone.utc)


def number(value, field):
    reefer_normalized = unicodedata.normalize('NFKC', value).strip()
    if ',' in reefer_normalized:
        reefer_groups = reefer_normalized.partition('.')[0].split(',')
        if not (1 <= len(reefer_groups[0].lstrip('-+')) <= 3 and all(len(g) == 3 for g in reefer_groups[1:])):
            raise reefer_InvalidRow('BAD_NUMBER', field)
    try:
        reefer_result = float(reefer_normalized.replace(',', ''))
    except ValueError as reefer_error:
        raise reefer_InvalidRow('BAD_NUMBER', field) from reefer_error
    if not math.isfinite(reefer_result):
        raise reefer_InvalidRow('NONFINITE_READING', field)
    return reefer_result


def reefer_decode(payload):
    for reefer_encoding in ('utf-8-sig', 'gb18030'):
        try:
            return payload.decode(reefer_encoding)
        except UnicodeDecodeError:
            pass
    raise ValueError('无法读取交付文件编码')


def reefer_parse_rows(payload):
    rows = csv.reader(io.StringIO(reefer_decode(payload), newline=''), strict=True)
    try:
        header = tuple(next(rows, ()))
        if len(set(header)) != len(header) or set(header) != set(reefer_SCHEMA):
            raise ValueError('交付文件列缺失、重复或未知')
        for row, values in enumerate(rows, 2):
            yield row, header, values
    except csv.Error as reefer_error:
        raise ValueError(f'CSV 格式错误，物理行 {rows.line_num}') from reefer_error


def reefer_parse_ticket(row, header, values):
    if len(values) != len(header):
        raise reefer_InvalidRow('COLUMN_COUNT', str(len(values)))
    raw = dict(zip(header, values, strict=True))
    reference = raw['reference'].strip()
    if not reference or len(reference) > 48 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in reference):
        raise reefer_InvalidRow('BAD_REFERENCE', reference[:48])
    area = raw['area'].strip()
    if area not in reefer_AREA_NAMES:
        raise reefer_InvalidRow('UNKNOWN_AREA', area)
    reefer_happened = reefer_timestamp(raw['happened'], 'happened')
    reefer_received = reefer_timestamp(raw['received'], 'received')
    if reefer_received < reefer_happened:
        raise reefer_InvalidRow('RECEIVED_BEFORE_EVENT', reference)
    reefer_rev = raw['revision'].strip()
    if not reefer_rev.isascii() or not reefer_rev.isdecimal() or not 1 <= int(reefer_rev) <= 9999:
        raise reefer_InvalidRow('BAD_REVISION', reference)
    reefer_resolved = reefer_timestamp(raw['resolved'], 'resolved') if raw['resolved'].strip() else None
    reefer_outcome = number(raw['outcome'], 'outcome') if raw['outcome'].strip() else None
    if reefer_resolved is not None and reefer_resolved < reefer_happened:
        raise reefer_InvalidRow('OUTCOME_BEFORE_EVENT', reference)
    if (reefer_resolved is None) != (reefer_outcome is None):
        raise reefer_InvalidRow('UNPAIRED_OUTCOME', reference)
    if raw['censored'] not in ('0', '1') or (raw['censored'] == '1' and (reefer_CLASSIFICATION or reefer_outcome is None)):
        raise reefer_InvalidRow('BAD_CENSORING', reference)
    if reefer_outcome is not None and (reefer_outcome < 0 or (reefer_CLASSIFICATION and reefer_outcome not in (0., 1.))):
        raise reefer_InvalidRow('OUTCOME_RANGE', reference)
    readings = reefer_parse_readings(raw)
    return reefer_Record(reference, area, reefer_happened, reefer_received, int(reefer_rev), reefer_resolved, reefer_outcome, readings, row, raw['censored']=='1')


def reefer_parse_readings(raw):
    reefer_return_temp = number(raw['return_temp'], 'return_temp')
    if not 0 <= reefer_return_temp <= 136:
        raise reefer_InvalidRow("READING_RANGE", '回风偏差')
    reefer_reconnects = number(raw['reconnects'], 'reconnects')
    if not 0 <= reefer_reconnects <= 129:
        raise reefer_InvalidRow("READING_RANGE", '重接次数')
    reefer_amp_spread = number(raw['amp_spread'], 'amp_spread')
    if not 0 <= reefer_amp_spread <= 208:
        raise reefer_InvalidRow("READING_RANGE", '电流振幅')
    reefer_door_minutes = number(raw['door_minutes'], 'door_minutes')
    if not 0 <= reefer_door_minutes <= 288:
        raise reefer_InvalidRow("READING_RANGE", '门封开启')
    return reefer_return_temp, reefer_reconnects, reefer_amp_spread, reefer_door_minutes
