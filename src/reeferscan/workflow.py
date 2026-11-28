from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json
from .profile import reefer_CLASSIFICATION, reefer_BASE_CAPACITY
from .reefer_notice.service import reefer_reconcile_delivery
from .plug_journal.contracts import reefer_Clock
from .plug_journal.service import reefer_for_decision, reefer_revision_chain, reefer_embargo_audit, reefer_clock_diagnostics, reefer_cutoff_comparison
from .cabinet_features.service import reefer_learn_geometry, reefer_signal_row, reefer_support_check, reefer_perturbation_paths, reefer_feature_quality, reefer_summarize_feature_flags
from .thaw_logit.service import reefer_fit, reefer_paired, reefer_local_sensitivity, reefer_measurement_uncertainty, reefer_grouped_fit_effects, reefer_attribution_breakdown, reefer_scored_revisions, reefer_low_high_accounts
from .inspection_quality.service import reefer_calibrate, reefer_evaluate, reefer_benchmark, reefer_audit_residuals, reefer_reliability_points, reefer_choose_operating_threshold
from .union_shift.service import reefer_watch, reefer_conditional_population, reefer_isolate_mix, reefer_paired_historical_reasons, reefer_observable_shift_alerts
from .socket_round.service import reefer_build_plan, reefer_judge, reefer_affected, reefer_reserve_sensitivity, reefer_availability_impact, reefer_build_robust_plan, reefer_point_action_baseline
from .reefer_ledger.service import reefer_fingerprint

reefer_DATA = Path(__file__).resolve().parents[2]/'sample_data'
reefer_DEFAULT_INPUT = reefer_DATA/'reeferscan-business-export.csv'
reefer_DEFAULT_CLOCK = reefer_DATA/'decision-window.json'


class Session:
    def __init__(self, source=reefer_DEFAULT_INPUT, specification=reefer_DEFAULT_CLOCK):
        payload = Path(source).read_bytes()
        raw_clock = json.loads(Path(specification).read_text(encoding='utf-8'))
        self.clock = reefer_Clock(*(datetime.fromisoformat(raw_clock[key]) for key in
                             ('opened','fit_end','calibration_end','scored')), raw_clock['embargo_hours'])
        self.source = reefer_reconcile_delivery(payload)
        self.replay = reefer_for_decision(self.source.rows,self.clock)
        reefer_training = tuple(reefer_signal_row(row) for row in self.replay.fit.booked)
        cal_rows = tuple(reefer_signal_row(row) for row in self.replay.calibration.booked)
        audit_rows = tuple(reefer_signal_row(row) for row in self.replay.audit.booked)
        self.training = reefer_training
        self.audit = audit_rows
        self.calibration_rows = cal_rows
        self.by_reference = {row.reference:row for row in self.replay.live}
        self.live_signals = {row.reference:reefer_signal_row(row) for row in self.replay.live}
        self.geometry = reefer_learn_geometry(reefer_training)
        self.model = reefer_fit(reefer_training)
        self.calibration = reefer_calibrate(reefer_paired(self.model,cal_rows),reefer_CLASSIFICATION)
        baseline = reefer_benchmark([row.target for row in reefer_training if not row.censored],reefer_CLASSIFICATION)
        self.validation = reefer_evaluate(reefer_paired(self.model,audit_rows),self.calibration,baseline,reefer_CLASSIFICATION)
        self.shift = reefer_watch(reefer_training,tuple(self.live_signals.values()),self.geometry)
        self.candidates = tuple(reefer_judge(ticket,self.live_signals[ticket.reference],self.calibration,
                                      reefer_support_check(self.live_signals[ticket.reference],self.geometry,
                                                    {row.area for row in reefer_training}),self.model)
                                for ticket in self.replay.live)
        self.data_key = reefer_fingerprint({'payload':self.source.digest,'window':raw_clock,
                                     'estimator':self.model.describe(),'policy':'reeferscan-1'})

    def evidence(self):
        return {'source': {'delivered':self.source.delivery_count,'accepted':len(self.source.rows),
                            'rejected':len(self.source.rejected),'digest':self.source.digest},
                'replay':reefer_embargo_audit(self.replay),'validation':self.validation.public(),
                'model':self.model.describe(),'calibration':self.calibration.public(),
                'geometry':self.geometry.inspect(),'shift':self.shift.public(),'as_of':self.clock.scored.isoformat()}

    def diagnostics(self):
        incoming = tuple(self.live_signals.values())
        evaluation = reefer_paired(self.model,self.audit)
        return {'timeline':reefer_clock_diagnostics(self.source.rows,self.replay,self.clock),
                'training_support':reefer_feature_quality(self.training,self.geometry),
                'training_residuals':reefer_grouped_fit_effects(self.model,self.training),
                'projection_boundaries':reefer_low_high_accounts(self.model,incoming),
                'shift_alerts':reefer_observable_shift_alerts(incoming,self.training,self.geometry),
                'flagged_signals':reefer_summarize_feature_flags(incoming,self.geometry,{row.area for row in self.training}),
                'residuals':reefer_audit_residuals(evaluation,self.calibration),
                'reliability':reefer_reliability_points(evaluation,self.calibration),
                'operating_threshold':reefer_choose_operating_threshold(reefer_paired(self.model,self.calibration_rows),self.calibration),
                'outlier_reasons':reefer_paired_historical_reasons(incoming,self.geometry,self.training),
                'audited_records':reefer_scored_revisions(self.model,self.audit),
                'conditional_drift':reefer_conditional_population(self.shift,self.training,incoming),
                'composition':reefer_isolate_mix(self.training,incoming),
                'capacity_sensitivity':reefer_reserve_sensitivity(self.candidates,reefer_BASE_CAPACITY,()),
                'area_impact':reefer_availability_impact(self.candidates,reefer_BASE_CAPACITY)}

    def preview(self, capacity=reefer_BASE_CAPACITY, unavailable=()):
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable))}
        plan = reefer_build_plan(self.candidates,capacity,scenario['unavailable'])
        key = reefer_fingerprint({'source':self.data_key,'scenario':scenario})
        return key, plan, scenario

    def robust_preview(self, capacity=reefer_BASE_CAPACITY, unavailable=()):
        """区间稳健试算：指纹同时绑定概率区间、排班策略与容量参数。"""
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable)),'strategy':'band-robust'}
        plan, guard = reefer_build_robust_plan(self.candidates,capacity,scenario['unavailable'])
        bands = {candidate.reference: candidate.band for candidate in self.candidates}
        key = reefer_fingerprint({'source':self.data_key,'scenario':scenario,
                                  'bands':bands,'cutoffs':{candidate.reference: candidate.cutoff
                                                           for candidate in self.candidates}})
        return key, plan, scenario, guard

    def robust_document(self, capacity=reefer_BASE_CAPACITY, unavailable=()):
        key,plan,scenario,guard = self.robust_preview(capacity,unavailable)
        legacy_baseline = reefer_point_action_baseline(self.candidates,capacity,scenario['unavailable'])
        return {'scenario':scenario,'fingerprint':key,'summary':plan.summary(),
                'queue':[reefer_item.public() for reefer_item in plan.queue],
                'guardrail':{**guard,'legacy_point_action':legacy_baseline},'evidence':self.evidence()}

    def document(self, capacity=reefer_BASE_CAPACITY, unavailable=()):
        key,plan,scenario = self.preview(capacity,unavailable)
        return {'scenario':scenario,'fingerprint':key,'summary':plan.summary(),
                'queue':[reefer_item.public() for reefer_item in plan.queue], 'evidence':self.evidence()}

    def explain(self, reference):
        source = self.by_reference[reference]
        ticket = next(reefer_item for reefer_item in self.candidates if reefer_item.reference==reference)
        return {**ticket.public(),'record':source.public(),
                'revisions':reefer_revision_chain(self.source.rows,reference,self.clock.scored),
                'sensitivity':reefer_local_sensitivity(self.model,self.live_signals[reference]),
                'measurement_bounds':reefer_measurement_uncertainty(self.model,reefer_perturbation_paths(source,self.geometry)),
                'importance':reefer_attribution_breakdown(self.model,self.live_signals[reference]),
                'cutoff_transition':reefer_cutoff_comparison(self.source.rows,reference,self.clock.calibration_end,self.clock.scored)}

    def rejection_manifest(self):
        return [asdict(reefer_item) for reefer_item in self.source.rejected]

    def difference(self, capacity, unavailable):
        before = self.preview()[1]
        after = self.preview(capacity,unavailable)[1]
        return {'before':before.summary(),'after':after.summary(),'changed':reefer_affected(before,after)}

    def robust_affected(self, capacity, unavailable):
        """同一班容量下，区间稳健方案相对原点概率方案的逐单变化。"""
        legacy = self.preview(capacity,unavailable)[1]
        robust = self.robust_preview(capacity,unavailable)[1]
        return reefer_affected(legacy,robust)
