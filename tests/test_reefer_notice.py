from io import StringIO
import csv
import pytest
from reeferscan.workflow import reefer_DEFAULT_INPUT
from reeferscan.reefer_notice.service import reefer_reconcile_delivery
from reeferscan.reefer_notice.parser import number,reefer_timestamp,reefer_InvalidRow


def test_delivery_conservation():
    reefer_result = reefer_reconcile_delivery(reefer_DEFAULT_INPUT.read_bytes())
    assert reefer_result.reconciles
    assert reefer_result.delivery_count > 220
    assert len(reefer_result.digest) == 64
    assert len({reefer_entry.identity() for reefer_entry in reefer_result.rows}) == len(reefer_result.rows)


def test_revision_collision_quarantines_both():
    # TRAP-14
    reefer_batch = reefer_reconcile_delivery(reefer_DEFAULT_INPUT.read_bytes())
    reefer_conflicts = [row for row in reefer_batch.rejected if row.reason=='REVISION_CONFLICT']
    assert len(reefer_conflicts)==2
    assert reefer_conflicts[0].reference==reefer_conflicts[1].reference
    assert all(reefer_entry.reference!=reefer_conflicts[0].reference for reefer_entry in reefer_batch.rows)


def test_duplicate_is_not_a_conflict():
    reefer_batch = reefer_reconcile_delivery(reefer_DEFAULT_INPUT.read_bytes())
    reefer_duplicate = next(row for row in reefer_batch.rejected if row.reason=='REDELIVERY')
    reefer_winning = [row for row in reefer_batch.rows if row.reference==reefer_duplicate.reference]
    assert len(reefer_winning)==1 and reefer_winning[0].row<reefer_duplicate.row


def test_flexible_number_with_strict_groups():
    assert number('１,２３０.５','reading')==1230.5
    with pytest.raises(reefer_InvalidRow,match='reading'):
        number('1,2','reading')
    with pytest.raises(reefer_InvalidRow) as reefer_error:
        number('NaN','outcome')
    assert reefer_error.value.code=='NONFINITE_READING'


def test_explicit_offset_and_clock_order():
    assert reefer_timestamp('2025-04-08T08:00+08:00','received')==reefer_timestamp('2025-04-08T00:00Z','received')
    with pytest.raises(reefer_InvalidRow) as reefer_error:
        reefer_timestamp('2025-04-08T08:00','received')
    assert reefer_error.value.code=='BAD_TIMESTAMP'


def test_empty_schema_is_a_delivery_error():
    with pytest.raises(ValueError,match='列缺失'):
        reefer_reconcile_delivery(b'unknown\n')


def test_reordered_header_preserves_payloads():
    source=list(csv.reader(StringIO(reefer_DEFAULT_INPUT.read_text(encoding='utf-8-sig'))))[:9]
    reefer_stream=StringIO(newline='')
    csv.writer(reefer_stream).writerows([reefer_entry[::-1] for reefer_entry in source])
    reefer_reversed_batch=reefer_reconcile_delivery(reefer_stream.getvalue().encode())
    reefer_compare=StringIO(newline='')
    csv.writer(reefer_compare).writerows(source)
    reefer_original=reefer_reconcile_delivery(reefer_compare.getvalue().encode())
    assert [reefer_entry.payload() for reefer_entry in reefer_reversed_batch.rows]==[reefer_entry.payload() for reefer_entry in reefer_original.rows]


def test_utf8_bom_repeated_header_has_own_reason():
    reefer_delivery = reefer_reconcile_delivery(reefer_DEFAULT_INPUT.read_bytes())
    reefer_repeated = [reefer_entry for reefer_entry in reefer_delivery.rejected if reefer_entry.reason=='REPEATED_HEADER']
    assert len(reefer_repeated)==1
    assert reefer_repeated[0].row==reefer_delivery.delivery_count+1
    assert reefer_repeated[0].reference==''


def test_legacy_export_is_readable():
    reefer_original = reefer_DEFAULT_INPUT.read_text(encoding='utf-8-sig')
    expected = reefer_reconcile_delivery(reefer_original.encode('utf-8'))
    reefer_legacy = reefer_reconcile_delivery(reefer_original.encode('gb18030'))
    assert reefer_legacy.rows==expected.rows
    assert reefer_legacy.rejected==expected.rejected
    assert reefer_legacy.digest!=expected.digest


def test_event_receipt_protection():
    with reefer_DEFAULT_INPUT.open(encoding='utf-8-sig',newline='') as source:
        reefer_cols,reefer_entry = [next(reefer_feed) for reefer_feed in [csv.reader(source),csv.reader(source)]]
    reefer_entry[3]='2020-04-08T00:00Z'
    reefer_output=StringIO(newline='')
    csv.writer(reefer_output).writerows([reefer_cols,reefer_entry])
    reefer_result=reefer_reconcile_delivery(reefer_output.getvalue().encode())
    assert reefer_result.rejected[0].reason=='RECEIVED_BEFORE_EVENT'
    assert reefer_result.reconciles and not reefer_result.rows
