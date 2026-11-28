import csv
import io
import json
from hashlib import sha256
from .contracts import reefer_Export


def reefer_canonical_json(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',',':'), allow_nan=False)


def reefer_fingerprint(payload):
    return sha256(reefer_canonical_json(payload).encode()).hexdigest()


def reefer_cell(value):
    if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'"+value
    return value


def reefer_export_plan(plan, reference):
    reefer_buffer = io.StringIO(newline='')
    reefer_writer = csv.writer(reefer_buffer,lineterminator='\r\n')
    reefer_writer.writerow(['reference','area','prediction','lower','upper','revision','state','units','resolution'])
    for reefer_entry in plan.queue:
        reefer_item = reefer_entry.candidate
        reefer_writer.writerow([reefer_cell(reefer_item.reference),reefer_cell(reefer_item.area),reefer_item.prediction,*reefer_item.band,reefer_item.source_revision,
                         reefer_entry.state,reefer_entry.units,'|'.join(reefer_entry.resolution)])
    reefer_contents = reefer_buffer.getvalue().encode('utf-8-sig')
    return reefer_Export(reefer_contents,'reeferscan-'+reference[:12]+'.csv',sha256(reefer_contents).hexdigest(),len(plan.queue))
