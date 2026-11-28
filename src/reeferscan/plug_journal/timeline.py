from collections import defaultdict
from datetime import timedelta
from .contracts import reefer_Window


def reefer_visible_versions(records, at):
    reefer_active = {}
    for reefer_record in records:
        if reefer_record.happened > at or reefer_record.received > at:
            continue
        current = reefer_active.get(reefer_record.reference)
        if current is None or (reefer_record.revision, reefer_record.received) > (current.revision, current.received):
            reefer_active[reefer_record.reference] = reefer_record
    return tuple(sorted(reefer_active.values(), key=lambda ticket: (ticket.happened, ticket.reference)))


def reefer_classify_interval(records, low, high, gap):
    reefer_visible = reefer_visible_versions(records, high)
    candidates = [reefer_record for reefer_record in reefer_visible if low <= reefer_record.happened < high]
    reefer_exclusions = []
    reefer_available = []
    for reefer_item in candidates:
        reefer_resolved = reefer_item.resolved
        if reefer_item.happened >= high - gap:
            reefer_exclusions.append((reefer_item.reference, 'EMBARGO'))
        elif reefer_resolved is None or reefer_resolved >= high:
            reefer_exclusions.append((reefer_item.reference, 'LABEL_NOT_MATURE'))
        else:
            reefer_available.append(reefer_item)
    reefer_seen = {reefer_item.reference for reefer_item in candidates}
    reefer_delayed = defaultdict(list)
    for reefer_record in records:
        if reefer_record.reference not in reefer_seen and low <= reefer_record.happened < high and reefer_record.received > high:
            reefer_delayed[reefer_record.reference].append(reefer_record)
    reefer_exclusions.extend((key, 'LATE_DELIVERY') for key in sorted(reefer_delayed))
    return tuple(reefer_available), tuple(reefer_exclusions)


def reefer_make_window(records, name, low, high, gap):
    reefer_staged, reefer_exclusions = reefer_classify_interval(records, low, high, gap)
    return reefer_Window(name, (low, high), reefer_staged, reefer_exclusions)


def reefer_drop_overlaps(window, keys):
    reefer_flagged = tuple((reefer_record.reference, 'ALREADY_SEEN') for reefer_record in window.booked if reefer_record.reference in keys)
    reefer_remaining = tuple(reefer_record for reefer_record in window.booked if reefer_record.reference not in keys)
    return reefer_Window(window.position, window.dates, reefer_remaining, window.excluded + reefer_flagged)


def reefer_outstanding(records, at, trained):
    keys = {reefer_record.reference for reefer_record in records if reefer_record.happened <= at}
    reefer_visible = reefer_visible_versions(records, at)
    live = tuple(ticket for ticket in reefer_visible if ticket.reference not in trained
                 and (ticket.resolved is None or ticket.resolved > at))
    reefer_carried = tuple(sorted(keys.difference(ticket.reference for ticket in reefer_visible)))
    return live, reefer_carried
