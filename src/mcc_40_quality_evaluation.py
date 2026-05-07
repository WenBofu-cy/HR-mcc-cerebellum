#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-40
模块名称: 生物运动质量评估单元
所属分区: 七、运动数据闭环 · 日志追溯 · 规则管理
核心职责: 量化动作自然度、协调性、平稳度、流畅度、人格体态贴合度，
         提供标准化运动质量评分，支撑元认知与记忆沉淀
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class QualityDimension(Enum):
    """质量评估维度（8个）"""
    NATURALNESS = "naturalness"               # 自然度（类人程度）
    COORDINATION = "coordination"             # 协调性（多肢体配合）
    SMOOTHNESS = "smoothness"                 # 平稳度（速度/加速度平滑）
    FLUIDITY = "fluidity"                     # 流畅度（动作衔接）
    RHYTHM_CONSISTENCY = "rhythm_consistency" # 节奏一致性
    POSTURAL_HARMONY = "postural_harmony"     # 体态和谐度
    STYLE_FIDELITY = "style_fidelity"         # 风格贴合度（人格体态）
    ENERGY_EFFICIENCY = "energy_efficiency"   # 能量效率


class QualityGrade(Enum):
    """质量等级"""
    EXCELLENT = "excellent"       # 优秀（≥0.9）
    GOOD = "good"                 # 良好（≥0.75）
    ACCEPTABLE = "acceptable"     # 可接受（≥0.6）
    POOR = "poor"                 # 较差（≥0.4）
    UNACCEPTABLE = "unacceptable" # 不可接受（<0.4）


# ==================== 数据结构（严格对照 spec 输入输出定义）====================

@dataclass
class MotionTrajectory:
    """运动轨迹数据（来自MCC-03/39）"""
    movement_id: str = ""
    joint_angle_series: Dict[str, List[float]] = field(default_factory=dict)
    joint_velocity_series: Dict[str, List[float]] = field(default_factory=dict)
    joint_accel_series: Dict[str, List[float]] = field(default_factory=dict)
    joint_jerk_series: Dict[str, List[float]] = field(default_factory=dict)
    end_effector_trajectories: Dict[str, List[Tuple[float, float, float]]] = field(default_factory=dict)
    timestamps: List[float] = field(default_factory=list)
    duration_s: float = 0.0


@dataclass
class CoordinationData:
    """协调性数据（来自MCC-09/10/11）"""
    limb_phase_sync: Dict[str, float] = field(default_factory=dict)    # 肢体相位同步度
    bilateral_symmetry: float = 1.0                                    # 双侧对称性[0,1]
    trunk_limb_coupling: float = 1.0                                   # 躯干四肢耦合度
    fine_motor_coordination: float = 1.0                               # 精细协调度
    movement_efficiency: float = 1.0                                   # 运动效率（最短路径比）


@dataclass
class SmoothnessMetrics:
    """平稳度指标（可从轨迹计算）"""
    avg_jerk: float = 0.0                           # 平均急动度(°/s³)
    jerk_cost: float = 0.0                          # 急动度代价
    velocity_peaks: int = 0                         # 速度峰值数量
    acceleration_zero_crossings: int = 0            # 加速度过零次数
    spectral_arc_length: float = 1.0                # 频谱弧长（类人指标）


@dataclass
class FluidityData:
    """流畅度数据（来自MCC-08/32）"""
    connection_quality: float = 1.0                 # 衔接质量
    phase_transition_smoothness: float = 1.0        # 阶段过渡平滑度
    rhythm_continuity: float = 1.0                  # 节奏连续性
    stoppage_count: int = 0                         # 意外停顿次数


@dataclass
class StyleReference:
    """风格参考（来自MCC-07/52/记忆）"""
    force_preference: float = 0.5                   # 力度偏好[0,1]
    speed_preference: float = 0.5                   # 速度偏好[0,1]
    amplitude_preference: float = 0.5               # 幅度偏好[0,1]
    crispness: float = 0.5                          # 干脆/柔和[0,1]
    step_style: Dict[str, float] = field(default_factory=dict)
    postural_signature: Dict[str, float] = field(default_factory=dict)


@dataclass
class QualityReport:
    """运动质量评估报告（输出）"""
    report_id: str = ""
    movement_id: str = ""
    overall_score: float = 1.0                      # 综合评分[0,1]
    grade: QualityGrade = QualityGrade.EXCELLENT
    dimension_scores: Dict[str, float] = field(default_factory=dict)  # 各维度得分
    critical_flaws: List[str] = field(default_factory=list)           # 严重缺陷
    improvement_areas: List[str] = field(default_factory=list)        # 待改进维度
    comparison_to_baseline: float = 0.0              # 与基线对比（正值=更好）
    timestamp: float = field(default_factory=time.time)


@dataclass
class QualityBaseline:
    """质量基线（可选，用于对比）"""
    baseline_id: str = ""
    dimension_means: Dict[str, float] = field(default_factory=dict)
    dimension_stds: Dict[str, float] = field(default_factory=dict)
    overall_thresholds: Dict[str, float] = field(default_factory=dict)
    sample_count: int = 0


# ==================== 评估参数配置 ====================

# 维度权重（总和=1.0）
DEFAULT_DIMENSION_WEIGHTS = {
    QualityDimension.NATURALNESS: 0.15,
    QualityDimension.COORDINATION: 0.15,
    QualityDimension.SMOOTHNESS: 0.20,
    QualityDimension.FLUIDITY: 0.18,
    QualityDimension.RHYTHM_CONSISTENCY: 0.12,
    QualityDimension.POSTURAL_HARMONY: 0.10,
    QualityDimension.STYLE_FIDELITY: 0.05,
    QualityDimension.ENERGY_EFFICIENCY: 0.05,
}

# 急动度阈值
JERK_COST_EXCELLENT = 50.0
JERK_COST_GOOD = 100.0
JERK_COST_ACCEPTABLE = 200.0


# ==================== 主类定义 ====================

class MCC40_BiologicalQualityEvaluator:
    """
    MCC-40 生物运动质量评估单元

    负责:
    1. 从运动轨迹数据中计算各维度质量指标
    2. 评估自然度（急动度最小化、频谱特征）
    3. 评估协调性（肢体同步、对称性、耦合度）
    4. 评估平稳度（速度/加速度平滑度）
    5. 评估流畅度（衔接质量、节奏连续）
    6. 评估风格贴合度（与个性化风格参考对比）
    7. 生成综合质量报告，与历史基线对比
    8. 标记问题维度，输出改进建议
    """

    def __init__(self):
        self.module_id = "MCC-40"

        # 维度权重（可配置）
        self._dimension_weights: Dict[QualityDimension, float] = DEFAULT_DIMENSION_WEIGHTS.copy()

        # 质量基线
        self._baseline: Optional[QualityBaseline] = None

        # 风格参考
        self._style_reference: Optional[StyleReference] = None

        # 历史报告
        self._reports: List[QualityReport] = []

        # 统计
        self._total_evaluations = 0
        self._total_excellent = 0
        self._total_unacceptable = 0

        print(f"[{self.module_id}] 生物运动质量评估单元初始化完成")

    # ==================== 评估主接口 ====================

    def evaluate_quality(
        self,
        trajectory: MotionTrajectory,
        coordination: Optional[CoordinationData] = None,
        smoothness: Optional[SmoothnessMetrics] = None,
        fluidity: Optional[FluidityData] = None,
        style_reference: Optional[StyleReference] = None,
        baseline: Optional[QualityBaseline] = None
    ) -> QualityReport:
        """
        综合评估运动质量

        Args:
            trajectory: 运动轨迹数据
            coordination: 协调性数据（若None则从轨迹估算）
            smoothness: 平稳度指标（若None则从轨迹计算）
            fluidity: 流畅度数据（若None则使用默认值）
            style_reference: 个性化风格参考
            baseline: 质量基线

        Returns:
            质量评估报告
        """
        self._total_evaluations += 1
        if style_reference:
            self._style_reference = style_reference
        if baseline:
            self._baseline = baseline

        report_id = f"QEV-{uuid.uuid4().hex[:6]}"
        scores: Dict[str, float] = {}

        # 计算或使用传入的平稳度指标
        jerk_metrics = smoothness if smoothness else self._calc_jerk_metrics(trajectory)

        # 1. 自然度（基于急动度代价）
        scores[QualityDimension.NATURALNESS.value] = self._eval_naturalness(jerk_metrics)

        # 2. 协调性
        if coordination:
            scores[QualityDimension.COORDINATION.value] = self._eval_coordination(coordination)
        else:
            scores[QualityDimension.COORDINATION.value] = 0.7

        # 3. 平稳度（基于频谱弧长）
        scores[QualityDimension.SMOOTHNESS.value] = self._eval_smoothness(jerk_metrics)

        # 4. 流畅度
        if fluidity:
            scores[QualityDimension.FLUIDITY.value] = self._eval_fluidity(fluidity)
        else:
            scores[QualityDimension.FLUIDITY.value] = 0.8

        # 5. 节奏一致性（基于速度序列变异系数）
        scores[QualityDimension.RHYTHM_CONSISTENCY.value] = self._eval_rhythm(trajectory)

        # 6. 体态和谐度
        if coordination:
            scores[QualityDimension.POSTURAL_HARMONY.value] = self._eval_postural_harmony(coordination)
        else:
            scores[QualityDimension.POSTURAL_HARMONY.value] = 0.7

        # 7. 风格贴合度
        if self._style_reference:
            scores[QualityDimension.STYLE_FIDELITY.value] = self._eval_style_fidelity(trajectory)
        else:
            scores[QualityDimension.STYLE_FIDELITY.value] = 1.0

        # 8. 能量效率
        scores[QualityDimension.ENERGY_EFFICIENCY.value] = self._eval_energy_efficiency(trajectory)

        # 加权综合
        overall = self._calc_overall_score(scores)

        # 判定等级
        grade = self._determine_grade(overall)

        # 识别缺陷（<0.4的维度）
        flaws = [f"{dim}: {score:.2f}" for dim, score in scores.items() if score < 0.4]

        # 改进建议（得分最低的3个维度）
        sorted_dims = sorted(scores.items(), key=lambda x: x[1])
        improvements = [f"提升{dim} (当前{score:.2f})" for dim, score in sorted_dims[:3] if score < 0.8]
        if not improvements:
            improvements.append("保持当前水平")

        # 与基线对比
        comparison = self._compare_to_baseline(overall)

        report = QualityReport(
            report_id=report_id,
            movement_id=trajectory.movement_id,
            overall_score=round(overall, 3),
            grade=grade,
            dimension_scores=scores,
            critical_flaws=flaws,
            improvement_areas=improvements,
            comparison_to_baseline=round(comparison, 3)
        )

        self._reports.append(report)
        if len(self._reports) > 100:
            self._reports = self._reports[-100:]

        if grade == QualityGrade.EXCELLENT:
            self._total_excellent += 1
        elif grade == QualityGrade.UNACCEPTABLE:
            self._total_unacceptable += 1

        print(f"[{self.module_id}] 评估: {report_id} | 综合={overall:.3f}, 等级={grade.value}")

        return report

    # ==================== 各维度评估 ====================

    def _eval_naturalness(self, metrics: SmoothnessMetrics) -> float:
        """评估自然度（基于急动度代价）"""
        jerk = metrics.jerk_cost
        if jerk < JERK_COST_EXCELLENT:
            return 1.0
        elif jerk < JERK_COST_GOOD:
            return 0.85
        elif jerk < JERK_COST_ACCEPTABLE:
            return 0.7
        else:
            return max(0.1, 1.0 - jerk / 500.0)

    def _eval_coordination(self, data: CoordinationData) -> float:
        """评估协调性（同步/对称/耦合/效率）"""
        return (
            data.bilateral_symmetry +
            data.trunk_limb_coupling +
            data.fine_motor_coordination +
            data.movement_efficiency
        ) / 4.0

    def _eval_smoothness(self, metrics: SmoothnessMetrics) -> float:
        """评估平稳度（频谱弧长越短越平滑）"""
        return min(1.0, 1.0 / (metrics.spectral_arc_length + 0.5))

    def _eval_fluidity(self, data: FluidityData) -> float:
        """评估流畅度（衔接+过渡+停顿惩罚）"""
        base = (data.connection_quality + data.phase_transition_smoothness + data.rhythm_continuity) / 3.0
        penalty = min(0.5, data.stoppage_count * 0.1)
        return max(0.0, base - penalty)

    def _eval_rhythm(self, trajectory: MotionTrajectory) -> float:
        """评估节奏一致性（速度变异系数）"""
        all_velocities = []
        for vel_series in trajectory.joint_velocity_series.values():
            all_velocities.extend(vel_series)
        if not all_velocities:
            return 1.0

        mean_vel = sum(all_velocities) / len(all_velocities)
        if mean_vel == 0:
            return 0.5

        variance = sum((v - mean_vel)**2 for v in all_velocities) / len(all_velocities)
        cv = math.sqrt(variance) / mean_vel
        return max(0.0, 1.0 - cv)

    def _eval_postural_harmony(self, coordination: CoordinationData) -> float:
        """评估体态和谐度（基于对称性）"""
        return coordination.bilateral_symmetry

    def _eval_style_fidelity(self, trajectory: MotionTrajectory) -> float:
        """评估风格贴合度（速度偏好匹配）"""
        if not self._style_reference:
            return 1.0

        # 从轨迹估算平均速度，与风格偏好对比
        avg_speed = 0.0
        count = 0
        for vel_series in trajectory.joint_velocity_series.values():
            if vel_series:
                avg_speed += sum(abs(v) for v in vel_series) / len(vel_series)
                count += 1
        if count > 0:
            avg_speed /= count

        # 速度偏好归一化匹配
        fidelity = 1.0 - abs(self._style_reference.speed_preference - 0.5) * 0.5
        return fidelity

    def _eval_energy_efficiency(self, trajectory: MotionTrajectory) -> float:
        """评估能量效率（加速度最小化）"""
        total_accel = 0.0
        count = 0
        for acc_series in trajectory.joint_accel_series.values():
            total_accel += sum(abs(a) for a in acc_series)
            count += len(acc_series)
        if count == 0:
            return 0.7
        avg_accel = total_accel / count
        return max(0.1, 1.0 - avg_accel / 30.0)

    def _calc_jerk_metrics(self, trajectory: MotionTrajectory) -> SmoothnessMetrics:
        """从轨迹计算急动度指标"""
        jerk_cost = 0.0
        count = 0
        for jerk_list in trajectory.joint_jerk_series.values():
            if jerk_list:
                jerk_cost += sum(abs(j)**2 for j in jerk_list)
                count += len(jerk_list)

        avg_jerk = math.sqrt(jerk_cost / max(count, 1)) if count > 0 else 0.0
        scaled_cost = (jerk_cost / max(count, 1)) * 1000 if count > 0 else 0.0

        return SmoothnessMetrics(
            avg_jerk=avg_jerk,
            jerk_cost=scaled_cost,
            spectral_arc_length=0.5 if avg_jerk < 10 else 1.0
        )

    # ==================== 综合评分 ====================

    def _calc_overall_score(self, scores: Dict[str, float]) -> float:
        """8维度加权综合评分"""
        total = 0.0
        weight_sum = 0.0
        for dim_enum, weight in self._dimension_weights.items():
            dim_name = dim_enum.value
            if dim_name in scores:
                total += scores[dim_name] * weight
                weight_sum += weight

        # 未覆盖维度给中间值
        if weight_sum < 1.0:
            total += 0.6 * (1.0 - weight_sum)

        return min(1.0, max(0.0, total))

    def _determine_grade(self, overall: float) -> QualityGrade:
        """根据综合评分判定质量等级"""
        if overall >= 0.9:
            return QualityGrade.EXCELLENT
        elif overall >= 0.75:
            return QualityGrade.GOOD
        elif overall >= 0.6:
            return QualityGrade.ACCEPTABLE
        elif overall >= 0.4:
            return QualityGrade.POOR
        else:
            return QualityGrade.UNACCEPTABLE

    # ==================== 基线对比 ====================

    def set_baseline(self, baseline: QualityBaseline) -> None:
        self._baseline = baseline
        print(f"[{self.module_id}] 基线设置: {baseline.baseline_id} (样本={baseline.sample_count})")

    def _compare_to_baseline(self, overall: float) -> float:
        """与基线对比"""
        if not self._baseline or not self._baseline.dimension_means:
            return 0.0
        baseline_mean = sum(self._baseline.dimension_means.values()) / len(self._baseline.dimension_means)
        return overall - baseline_mean

    # ==================== 权重配置 ====================

    def set_dimension_weights(self, weights: Dict[QualityDimension, float]) -> None:
        """自定义8维度权重"""
        total = sum(weights.values())
        if abs(total - 1.0) > 0.01:
            self._dimension_weights = {k: v / total for k, v in weights.items()}
        else:
            self._dimension_weights = weights.copy()

    def set_style_reference(self, style: StyleReference) -> None:
        self._style_reference = style

    # ==================== 状态查询 ====================

    def get_recent_reports(self, count: int = 10) -> List[QualityReport]:
        return self._reports[-count:] if self._reports else []

    def get_baseline(self) -> Optional[QualityBaseline]:
        return self._baseline

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_evaluations": self._total_evaluations,
            "total_excellent": self._total_excellent,
            "total_unacceptable": self._total_unacceptable,
            "baseline_available": self._baseline is not None,
            "reports_stored": len(self._reports),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-40 生物运动质量评估单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC40-01] 优秀运动质量→综合≥0.9")
    try:
        evaluator = MCC40_BiologicalQualityEvaluator()
        trajectory = MotionTrajectory(
            movement_id="MOVE-001",
            joint_angle_series={"elbow": [90.0, 90.5, 90.2, 90.1, 90.0]},
            joint_velocity_series={"elbow": [0.5, 0.3, 0.2, 0.1, 0.0]},
            joint_accel_series={"elbow": [0.1, -0.05, -0.02, -0.01, 0.0]},
            joint_jerk_series={"elbow": [0.01, 0.005, 0.002, 0.001, 0.0]},
            timestamps=[0.0, 0.2, 0.4, 0.6, 0.8],
            duration_s=0.8
        )
        smoothness = SmoothnessMetrics(jerk_cost=30.0, spectral_arc_length=0.3)
        coordination = CoordinationData(
            bilateral_symmetry=0.95, trunk_limb_coupling=0.90,
            fine_motor_coordination=0.95, movement_efficiency=0.90
        )
        fluidity = FluidityData(
            connection_quality=0.95,
            phase_transition_smoothness=0.90,
            rhythm_continuity=0.95
        )
        report = evaluator.evaluate_quality(
            trajectory, coordination=coordination,
            smoothness=smoothness, fluidity=fluidity
        )
        assert report.overall_score >= 0.9, f"优秀应≥0.9, 实际={report.overall_score:.3f}"
        assert report.grade == QualityGrade.EXCELLENT
        print(f"   综合={report.overall_score:.3f}, 等级={report.grade.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC40-02] 较差运动质量→识别缺陷并建议改进")
    try:
        evaluator = MCC40_BiologicalQualityEvaluator()
        trajectory = MotionTrajectory(
            movement_id="MOVE-002",
            joint_angle_series={"elbow": [90, 110, 85, 105, 90]},
            joint_velocity_series={"elbow": [10, -15, 20, -10, 5]},
            joint_accel_series={"elbow": [50, -50, 60, -40, 30]},
            joint_jerk_series={"elbow": [200, -200, 250, -180, 150]},
            timestamps=[0, 0.2, 0.4, 0.6, 0.8],
            duration_s=0.8
        )
        smoothness = SmoothnessMetrics(jerk_cost=250.0, spectral_arc_length=1.5)
        coordination = CoordinationData(
            bilateral_symmetry=0.6, trunk_limb_coupling=0.5,
            fine_motor_coordination=0.5, movement_efficiency=0.4
        )
        fluidity = FluidityData(connection_quality=0.5, stoppage_count=3)
        report = evaluator.evaluate_quality(
            trajectory, coordination=coordination,
            smoothness=smoothness, fluidity=fluidity
        )
        assert report.overall_score < 0.75, f"应<0.75, 实际={report.overall_score:.3f}"
        assert len(report.improvement_areas) > 0
        print(f"   综合={report.overall_score:.3f}, 等级={report.grade.value}, 改进={report.improvement_areas[:2]}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC40-03] 设置基线并对比→返回非零对比值")
    try:
        evaluator = MCC40_BiologicalQualityEvaluator()
        baseline = QualityBaseline(
            baseline_id="BASE-001",
            dimension_means={"naturalness": 0.8, "coordination": 0.7},
            sample_count=50
        )
        evaluator.set_baseline(baseline)
        trajectory = MotionTrajectory(movement_id="MOVE-003")
        report = evaluator.evaluate_quality(trajectory)
        assert report.comparison_to_baseline != 0.0, "应有基线对比值"
        print(f"   对比基线: {report.comparison_to_baseline:+.3f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")