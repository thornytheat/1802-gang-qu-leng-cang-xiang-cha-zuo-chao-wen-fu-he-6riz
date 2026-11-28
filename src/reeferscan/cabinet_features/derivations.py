from .contracts import reefer_Signals

reefer_FEATURE_NAMES = ('return_temp', 'reconnects', 'amp_spread', 'door_minutes', 'thermal_gap', 'repeat_disconnect', 'load_imbalance', 'unsealed_load')


def reefer_derive(values):
    reefer_return_temp, reefer_reconnects, reefer_amp_spread, reefer_door_minutes = reefer_scaled_inputs(values)
    reefer_thermal_gap = reefer_return_temp*reefer_reconnects
    reefer_repeat_disconnect = reefer_reconnects*reefer_reconnects
    reefer_load_imbalance = reefer_amp_spread*(1-reefer_return_temp)
    reefer_unsealed_load = reefer_return_temp*reefer_door_minutes
    return (reefer_return_temp, reefer_reconnects, reefer_amp_spread, reefer_door_minutes,
            reefer_thermal_gap, reefer_repeat_disconnect, reefer_load_imbalance, reefer_unsealed_load)


def reefer_signal_row(ticket):
    reefer_derived = reefer_derive(ticket.readings)
    return reefer_Signals(ticket.reference, ticket.area, reefer_derived, ticket.readings, ticket.outcome, ticket.censored)


def reefer_scaled_inputs(values):
    reefer_return_temp, reefer_reconnects, reefer_amp_spread, reefer_door_minutes = values
    reefer_return_temp_fraction = (reefer_return_temp - 1.) / (16. - 1.)
    reefer_reconnects_fraction = (reefer_reconnects - 0.) / (9. - 0.)
    reefer_amp_spread_fraction = (reefer_amp_spread - 1.) / (26. - 1.)
    reefer_door_minutes_fraction = (reefer_door_minutes - 0.) / (36. - 0.)
    return reefer_return_temp_fraction, reefer_reconnects_fraction, reefer_amp_spread_fraction, reefer_door_minutes_fraction


def reefer_feature_facts(values):
    reefer_normalized = reefer_scaled_inputs(values)
    reefer_calculated = reefer_derive(values)
    return [{'field': name, 'raw': raw, 'position': round(reefer_pos, 4), 'derived': round(reefer_mix, 5)}
            for name, raw, reefer_pos, reefer_mix in zip(reefer_FEATURE_NAMES[:4], values, reefer_normalized, reefer_calculated[4:], strict=True)]
