"""按失温概率区间做最坏情况稳健排班的精确求解器。

入选资格（不占容量的人工复核单、分区暂停单由 service 层先行剔除）：
* 点概率达线 ``prediction >= cutoff``——点概率预计的失温箱；
* 区间跨线 ``band[0] < cutoff <= band[1]``——点概率虽未达线，但区间上沿
  跨过处置线，最坏情况下同样会失温，因此也有资格入选巡线。

目标按字典序优化：
1. 入选箱数最多（容量受限下，尽量少漏掉最坏情况下会失温的箱）；
2. 其中点概率达线箱在不少于原方案基线的前提下尽量多；
3. 再比较入选箱的区间上沿总和（同箱数时把更危险的箱先排进去）；
4. 再比容量利用率，最后用名单的规范序列化兜底，
   保证结果与输入顺序无关、可回放。
"""


def reefer_band_eligibility(candidate):
    """返回候选在区间口径下的入选资格与分类。"""
    low, high = candidate.band
    point_action = candidate.prediction >= candidate.cutoff
    band_cross = (not point_action) and low < candidate.cutoff <= high
    return {
        'eligible': point_action or band_cross,
        'point_action': point_action,
        'band_cross': band_cross,
        'worst_case': high >= candidate.cutoff,
    }


def reefer_robust_selection(items, budget, baseline):
    """带点概率达线数量约束的 0/1 背包，返回入选单号集合与守卫指标。

    items 只含具备入选资格、且所在分区可用、无人工复核理由的候选。
    baseline 是同容量下原方案实际排入的点概率达线箱数，新方案不得低于它。
    """
    if baseline < 0:
        raise ValueError('点概率基线不能为负')

    def score(used, point_count, upper_sum, chosen):
        # 字典序目标：箱数 → 达线箱数 → 区间上沿和 → 容量利用 → 单号规范序。
        return (len(chosen), point_count, upper_sum, used, '|'.join(sorted(chosen)))

    # 状态键为 (已用容量, 达线箱数)，值保留该键下字典序最优的
    # (区间上沿总和, 入选单号集合)。
    states = {(0, 0): (0.0, frozenset())}
    for candidate in items:
        facts = reefer_band_eligibility(candidate)
        point_gain = 1 if facts['point_action'] else 0
        for (used, point_count), (upper_sum, chosen) in tuple(states.items()):
            next_used = used + candidate.request
            if next_used > budget:
                continue
            next_key = (next_used, point_count + point_gain)
            candidate_state = (upper_sum + candidate.band[1], chosen | {candidate.reference})
            current = states.get(next_key)
            if current is None or score(next_used, next_key[1], *candidate_state) > \
                    score(next_used, next_key[1], *current):
                states[next_key] = candidate_state
    feasible = {key: state for key, state in states.items() if key[1] >= baseline}
    if not feasible:
        raise ValueError('区间稳健排班无法守住点概率基线，请放宽容量或停用分区')

    (best_used, best_points), (best_upper, best_set) = max(
        feasible.items(),
        key=lambda entry: score(entry[0][0], entry[0][1], entry[1][0], entry[1][1]))
    return set(best_set), {
        'budget': budget,
        'baseline_point_action': baseline,
        'scheduled_total': len(best_set),
        'scheduled_point_action': best_points,
        'scheduled_band_cross': len(best_set) - best_points,
        'used': best_used,
        'remaining': budget - best_used,
        'upper_sum': round(best_upper, 12),
        'guardrail_held': best_points >= baseline,
    }
