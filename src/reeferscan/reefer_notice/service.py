from collections import defaultdict
from hashlib import sha256
from .contracts import reefer_ImportBatch, reefer_Rejection
from .parser import reefer_InvalidRow, reefer_parse_rows, reefer_parse_ticket


def reefer_reconcile_delivery(payload):
    reefer_indexed = defaultdict(list)
    reefer_quarantine = []
    reefer_delivery_count = 0
    for row, header, values in reefer_parse_rows(payload):
        reefer_delivery_count += 1
        if tuple(values) == header:
            reefer_quarantine.append(reefer_Rejection(row, '', 'REPEATED_HEADER', '交付文件分段表头'))
            continue
        reefer_candidate = values[header.index('reference')] if len(values) == len(header) else ''
        try:
            reefer_record = reefer_parse_ticket(row, header, values)
        except reefer_InvalidRow as reefer_error:
            reefer_quarantine.append(reefer_Rejection(row, reefer_candidate[:48], reefer_error.code, str(reefer_error)))
        else:
            reefer_indexed[reefer_record.identity()].append(reefer_record)
    reefer_accepted = []
    for key, reefer_versions in sorted(reefer_indexed.items()):
        reefer_branches = {reefer_item.payload() for reefer_item in reefer_versions}
        if len(reefer_branches) == 1:
            reefer_accepted.append(reefer_versions[0])
            reefer_rejected = reefer_versions[1:]
            code = 'REDELIVERY'
        else:
            reefer_rejected = reefer_versions
            code = 'REVISION_CONFLICT'
        for reefer_record in reefer_rejected:
            reefer_quarantine.append(reefer_Rejection(reefer_record.row, key[0], code, f'修订 {key[1]}'))
    reefer_result = reefer_ImportBatch(tuple(reefer_accepted), tuple(sorted(reefer_quarantine, key=lambda reefer_item: reefer_item.row)),
                         reefer_delivery_count, sha256(payload).hexdigest())
    if not reefer_result.reconciles:
        raise ValueError('导入笔数未对平')
    return reefer_result
