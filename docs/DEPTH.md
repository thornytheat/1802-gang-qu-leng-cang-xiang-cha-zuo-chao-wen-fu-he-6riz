# 深度登记 · AI/ML

## 功能模块

| 模块 ID | 职责 | 算法与约束 | 核心实现 | 独立测试 |
| --- | --- | --- | --- | --- |
| M1 | reefer_notice · 单据规范校验、同版冲突隔离和来源对账 | 插座复核单 | `src/reeferscan/reefer_notice/service.py` | `tests/test_reefer_notice.py` |
| M2 | plug_journal · 按收件与标签成熟时点分别回放三套时间窗 | 插座复核单 | `src/reeferscan/plug_journal/service.py` | `tests/test_plug_journal.py` |
| M3 | cabinet_features · 按工艺派生指标、锁定训练窗口尺度和异常边界 | 插座复核单 | `src/reeferscan/cabinet_features/service.py` | `tests/test_cabinet_features.py` |
| M4 | thaw_logit · 训练主模型、逐单推断并留存可追溯参数 | 插座复核单 | `src/reeferscan/thaw_logit/service.py` | `tests/test_thaw_logit.py` |
| M5 | inspection_quality · 使用独立校准与留出窗，报告区间覆盖和历史基线 | 插座复核单 | `src/reeferscan/inspection_quality/service.py` | `tests/test_inspection_quality.py` |
| M6 | union_shift · 按历史分桶和工位构成报告分布变化 | 插座复核单 | `src/reeferscan/union_shift/service.py` | `tests/test_union_shift.py` |
| M7 | socket_round · 按多条状态约束和可用容量形成处置单 | 插座复核单 | `src/reeferscan/socket_round/service.py` | `tests/test_socket_round.py` |
| M7b | socket_round.band_solver · 概率区间跨线资格与带点概率基线的 0/1 背包稳健排班 | 插座复核单 | `src/reeferscan/socket_round/band_solver.py` | `tests/test_band_round.py` |
| M8 | reefer_ledger · 原子签发、并发拦截和 CSV 守恒导出 | 插座复核单 | `src/reeferscan/reefer_ledger/service.py` | `tests/test_reefer_ledger.py` |

## 陷阱登记

| TRAP | 输入情况 | 设计 | 实现 | 测试锚点 |
| --- | --- | --- | --- | --- |
| TRAP-14 | 同修订版本冲突 | 显式边界验证与可定位回执 | `src/reeferscan/reefer_notice/service.py` | `tests/test_reefer_notice.py::test_revision_collision_quarantines_both` |
| TRAP-19 | 异常证据优先于容量条件 | 显式边界验证与可定位回执 | `src/reeferscan/socket_round/service.py` | `tests/test_socket_round.py::test_rule_order_is_explicit_when_failures_overlap` |
| TRAP-23 | 迟到记录只有收件后才可见 | 显式边界验证与可定位回执 | `src/reeferscan/plug_journal/service.py` | `tests/test_plug_journal.py::test_event_and_receipt_must_both_be_visible` |
| TRAP-24 | 分配总量与剩余容量守恒 | 显式边界验证与可定位回执 | `src/reeferscan/socket_round/service.py` | `tests/test_socket_round.py::test_default_reservation_reconciles` |
| TRAP-32 | 恒定观测列稳健缩放 | 显式边界验证与可定位回执 | `src/reeferscan/cabinet_features/service.py` | `tests/test_cabinet_features.py::test_zero_spread_is_well_defined` |
| TRAP-42 | 未来修订隔离 | 显式边界验证与可定位回执 | `src/reeferscan/plug_journal/service.py` | `tests/test_plug_journal.py::test_future_correction_cannot_reach_training` |
| TRAP-43 | 空正例平均精确率 | 显式边界验证与可定位回执 | `src/reeferscan/inspection_quality/service.py` | `tests/test_inspection_quality.py::test_class_prior_never_explodes` |
| TRAP-44 | 分布外警戒转人工 | 显式边界验证与可定位回执 | `src/reeferscan/cabinet_features/service.py` | `tests/test_cabinet_features.py::test_ood_can_veto_a_high_point_forecast` |
| TRAP-53 | 逐笔与批量推断一致 | 显式边界验证与可定位回执 | `src/reeferscan/thaw_logit/service.py` | `tests/test_thaw_logit.py::test_batch_and_singleton_agree` |
| TRAP-54 | 上游变化更新预览指纹 | 显式边界验证与可定位回执 | `src/reeferscan/reefer_ledger/service.py` | `tests/test_reefer_ledger.py::test_changed_input_rejects_old_preview` |
| TRAP-61 | 低点概率箱在区间上沿更危险 | 区间跨线即取得巡线入选资格，背包按上沿排序 | `src/reeferscan/socket_round/band_solver.py` | `tests/test_band_round.py::test_straddler_with_low_point_but_high_upper_gets_selected` |
| TRAP-62 | 新方案不得少交点概率预计失温箱 | 点概率达线箱数守卫基线，不可行时显式报错 | `src/reeferscan/socket_round/service.py` | `tests/test_band_round.py::test_guardrail_never_drops_below_legacy_point_count` |
| TRAP-63 | 概率区间更新后旧试算失效 | 稳健试算指纹绑定逐单 band/cutoff，区间变化即 409 | `src/reeferscan/workflow.py` | `tests/test_workflow.py::test_band_update_invalidates_stale_robust_trial` |

## 对账与不变量规则

- 巡检分钟 = 已预留量 + 剩余量。
- 预览绑定输入数据、建模结果和容量参数。签发凭当前版本比较并返回可回放快照。
- 区间稳健试算额外绑定逐单概率区间与处置线；回执 `queue` 留存当时的 `band`、`cutoff`、状态与预留量，`guardrail` 留存点概率基线和最坏情况漏箱。
- 稳健方案排入的点概率达线箱数 ≥ 同容量原方案排入数；人工复核单与停用分区单不占巡线容量。
- 原始交付数量等于接收笔数和隔离笔数之和。
