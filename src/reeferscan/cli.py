import argparse
import json
from pathlib import Path
from .workflow import Session,reefer_DEFAULT_INPUT,reefer_DEFAULT_CLOCK
from .profile import reefer_BASE_CAPACITY
from .reefer_ledger.service import reefer_export_plan


def reefer_main(arguments=None):
    reefer_command = argparse.ArgumentParser(description='业务单据复演')
    reefer_command.add_argument('--source',type=Path,default=reefer_DEFAULT_INPUT)
    reefer_command.add_argument('--clock',type=Path,default=reefer_DEFAULT_CLOCK)
    reefer_actions = reefer_command.add_subparsers(dest='command',required=True)
    for name in ('evidence','rejections'):
        reefer_actions.add_parser(name)
    for name in ('plan','compare','export'):
        reefer_task = reefer_actions.add_parser(name)
        reefer_task.add_argument('--capacity',type=int,default=reefer_BASE_CAPACITY)
        reefer_task.add_argument('--unavailable',action='append',default=[])
        reefer_task.add_argument('--strategy',choices=('point','band-robust'),default='point')
        if name=='export':
            reefer_task.add_argument('destination',type=Path)
    reefer_detail = reefer_actions.add_parser('record')
    reefer_detail.add_argument('reference')
    reefer_config = reefer_command.parse_args(arguments)
    try:
        session = Session(reefer_config.source,reefer_config.clock)
        if reefer_config.command=='evidence':
            report=session.evidence()
        elif reefer_config.command=='rejections':
            report=session.rejection_manifest()
        elif reefer_config.command=='record':
            report=session.explain(reefer_config.reference)
        elif reefer_config.command=='plan':
            if reefer_config.strategy=='band-robust':
                report=session.robust_document(reefer_config.capacity,reefer_config.unavailable)
            else:
                report=session.document(reefer_config.capacity,reefer_config.unavailable)
        elif reefer_config.command=='compare':
            if reefer_config.strategy=='band-robust':
                legacy=session.document(reefer_config.capacity,reefer_config.unavailable)
                robust=session.robust_document(reefer_config.capacity,reefer_config.unavailable)
                report={'before':legacy['summary'],'after':robust['summary'],
                        'changed':session.robust_affected(reefer_config.capacity,reefer_config.unavailable),
                        'guardrail':robust['guardrail']}
            else:
                report=session.difference(reefer_config.capacity,reefer_config.unavailable)
        else:
            if reefer_config.strategy=='band-robust':
                key,plan,_,_=session.robust_preview(reefer_config.capacity,reefer_config.unavailable)
            else:
                key,plan,_=session.preview(reefer_config.capacity,reefer_config.unavailable)
            reefer_export=reefer_export_plan(plan,key)
            reefer_config.destination.write_bytes(reefer_export.contents)
            report={'sha256':reefer_export.sha256,'rows':reefer_export.row_count,'file':str(reefer_config.destination)}
    except (ValueError,KeyError,OSError) as reefer_error:
        reefer_command.exit(2,f'{reefer_error}\n')
    print(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2))

if __name__=='__main__':
    reefer_main()
