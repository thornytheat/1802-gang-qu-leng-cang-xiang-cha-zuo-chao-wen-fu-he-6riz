from datetime import timedelta
from .contracts import reefer_Replay
from .timeline import reefer_make_window, reefer_drop_overlaps, reefer_outstanding, reefer_visible_versions


def reefer_for_decision(records, clock):
    records = tuple(records)
    gap = timedelta(hours=clock.embargo_hours)
    reefer_fit = reefer_make_window(records, '训练', clock.opened, clock.fit_end, gap)
    if reefer_fit.count() < 12:
        raise ValueError('已成熟的训练单据少于 12 条')
    reefer_cal = reefer_make_window(records, '校准', clock.fit_end, clock.calibration_end, gap)
    reefer_cal = reefer_drop_overlaps(reefer_cal, reefer_fit.row_keys())
    reefer_audit = reefer_make_window(records, '留出', clock.calibration_end, clock.scored, gap)
    reefer_observed = reefer_fit.row_keys() | reefer_cal.row_keys()
    reefer_audit = reefer_drop_overlaps(reefer_audit, reefer_observed)
    live, reefer_carried = reefer_outstanding(records, clock.scored, reefer_observed | reefer_audit.row_keys())
    return reefer_Replay(reefer_fit, reefer_cal, reefer_audit, live, reefer_carried)


def reefer_revision_chain(records, reference, at):
    reefer_relevant = tuple(sorted((row for row in records if row.reference == reference), key=lambda row: row.revision))
    reefer_visible = reefer_visible_versions(reefer_relevant, at)
    reefer_winner = reefer_visible[0].revision if reefer_visible else None
    return tuple({**row.public(), 'state': '未到达' if row.received > at else
                  '使用中' if row.revision == reefer_winner else '已替代'}
                 for row in reefer_relevant)


def reefer_embargo_audit(replay):
    reefer_groups = [replay.fit, replay.calibration, replay.audit]
    return {'windows': replay.sections(), 'eligible': sum(reefer_group.count() for reefer_group in reefer_groups),
            'pending_delivery': list(replay.carried),
            'label_not_mature': sum(reefer_reason == 'LABEL_NOT_MATURE' for reefer_group in reefer_groups for _, reefer_reason in reefer_group.excluded)}


def reefer_clock_diagnostics(records, replay, clock):
    from collections import Counter
    from .timeline import reefer_visible_versions
    reefer_active = reefer_visible_versions(records, clock.scored)
    reefer_by_key = {ticket.reference: ticket for ticket in reefer_active}
    reefer_transitions = Counter()
    reefer_changes = []
    for reefer_record in sorted(records, key=lambda reefer_item:(reefer_item.reference,reefer_item.revision)):
        if reefer_record.received > clock.scored or reefer_record.happened > clock.scored:
            reefer_transitions['FUTURE'] += 1
            reefer_visible = reefer_by_key.get(reefer_record.reference)
            if reefer_visible:
                reefer_changes.append({'reference':reefer_visible.reference,'active_version':reefer_visible.revision,
                                'excluded_revision':reefer_record.revision,'received':reefer_record.received.isoformat()})
        elif reefer_by_key[reefer_record.reference].revision != reefer_record.revision:
            reefer_transitions['SUPERSEDED'] += 1
        elif reefer_record.resolved and reefer_record.resolved <= clock.scored:
            reefer_transitions['CLOSED'] += 1
        else:
            reefer_transitions['OPEN'] += 1
    return {'by_status':dict(reefer_transitions),'changes':reefer_changes,'total':sum(reefer_transitions.values()),
            'queued':len(replay.live),'oldest_live':min((r.happened.isoformat() for r in replay.live),default=None)}
def reefer_cutoff_comparison(records,reference,at,other):
    reefer_earlier = reefer_revision_chain(records,reference,min(at,other))
    reefer_later = reefer_revision_chain(records,reference,max(at,other))
    reefer_selected = lambda values: next((row for row in values if row['state']=='使用中'),None)
    return {'before':reefer_selected(reefer_earlier),'after':reefer_selected(reefer_later),'changed':reefer_selected(reefer_earlier)!=reefer_selected(reefer_later)}
