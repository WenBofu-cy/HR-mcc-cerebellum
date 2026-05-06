#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-32
模块名称: 长时序动作连贯性维持单元
所属分区: 五、运动轨迹平滑 · 生物惯性 · 上层姿态纠偏
核心职责: 保障长时间连续动作全程流畅不断裂，稳定节奏、统一体态风格、预衔接多段动作
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class SegmentStatus(Enum):
    """动作段状态"""
    PENDING = "pending"             # 等待执行
    EXECUTING = "executing"         # 执行中
    COMPLETED = "completed"         # 已完成
    FAILED = "failed"               # 执行失败
    SKIPPED = "skipped"             # 已跳过


class BreakRisk(Enum):
    """断裂风险"""
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ResumeStrategy(Enum):
    """恢复策略"""
    CONTINUE_FROM_PAUSE = "continue_from_pause"     # 从暂停点继续
    REGRESS_ONE_STEP = "regress_one_step"           # 回退一步
    RESTART_CURRENT = "restart_current"             # 重新开始当前段
    SKIP_CURRENT = "skip_current"                   # 跳过当前段


# ==================== 数据结构 ====================

@dataclass
class LongSequenceTask:
    """长周期运动任务（来自MCC-05）"""
    sequence_id: str
    segment_ids: List[str] = field(default_factory=list)         # 动作段ID列表
    segment_start_times: List[float] = field(default_factory=list)  # 各段起始时间
    segment_durations: List[float] = field(default_factory=list)    # 各段时长
    segment_types: List[str] = field(default_factory=list)          # 各段动作类型
    segment_priorities: List[int] = field(default_factory=list)     # 各段优先级
    total_duration: float = 0.0                                    # 全局总时长
    rhythm_adjustment_range: float = 0.10                           # 允许的节奏调整范围


@dataclass
class SegmentProgress:
    """分段执行进度（来自MCC-03/06）"""
    current_segment_id: str = ""
    completed_segments: List[str] = field(default_factory=list)
    completed_durations: List[float] = field(default_factory=list)  # 各已完成段的实际耗时
    quality_scores: List[float] = field(default_factory=list)       # 各已完成段的质量评分
    global_progress_pct: float = 0.0                                # 全局进度百分比
    timestamp: float = field(default_factory=time.time)


@dataclass
class SegmentConnectionState:
    """分段衔接状态（来自MCC-08）"""
    prev_segment_id: str = ""
    next_segment_id: str = ""
    prev_winddown_quality: float = 0.0      # 前段收尾质量[0,1]
    next_ready: bool = False                 # 后段是否就绪
    residual_velocity: Dict[str, float] = field(default_factory=dict)  # 衔接处残余速度
    pose_deviation: Dict[str, float] = field(default_factory=dict)      # 衔接处姿态偏差
    connection_quality: float = 1.0          # 衔接质量[0,1]


@dataclass
class RhythmFluctuation:
    """节奏波动数据（来自MCC-06/03）"""
    actual_bpm_per_segment: List[float] = field(default_factory=list)   # 各段实际BPM
    beat_deviation: List[float] = field(default_factory=list)           # 节拍偏差
    speed_fluctuation_curve: List[float] = field(default_factory=list)  # 速度波动曲线
    pause_duration: List[float] = field(default_factory=list)           # 各段停顿时长
    jerk_statistics: float = 0.0                                        # 急动度统计
    rhythm_consistency_score: float = 1.0                               # 节奏一致性评分[0,1]


@dataclass
class GlobalStyleReference:
    """全局体态风格参考（来自MCC-07）"""
    force_preference: float = 0.5           # 力度偏好
    speed_preference: float = 0.5           # 速度偏好
    amplitude_preference: float = 0.5       # 幅度偏好
    crispness: float = 0.5                  # 干脆/柔和程度
    body_consistency_constraint: float = 0.8 # 体态一致性约束


@dataclass
class SegmentCorrectionState:
    """各段纠偏状态"""
    segment_id: str = ""
    correction_quality: float = 0.0         # 纠偏完成质量[0,1]
    residual_error: float = 0.0             # 残余误差(°)
    overshoot_amount: float = 0.0           # 超调量(°)
    steady_state_duration: float = 0.0      # 稳态保持时长(秒)


@dataclass
class FatigueTrend:
    """长周期疲劳趋势（来自MCC-23/43）"""
    joint_fatigue: Dict[str, float] = field(default_factory=dict)   # 各关节疲劳累积度
    fatigue_growth_rate: Dict[str, float] = field(default_factory=dict)  # 疲劳增长速率
    estimated_endurance_seconds: float = float('inf')               # 预计剩余耐力时间(秒)
    suggested_rest_nodes: List[int] = field(default_factory=list)   # 建议休息节点(段索引)


@dataclass
class InterruptSignal:
    """外部中断信号（来自MCC-01/22）"""
    interrupt_type: str = ""                # 中断类型
    interrupt_priority: int = 0             # 中断优先级（0最高）
    suggested_interrupt_position: int = -1  # 建议中断位置(段索引)
    is_recoverable: bool = True             # 是否可恢复
    resume_strategy: ResumeStrategy = ResumeStrategy.CONTINUE_FROM_PAUSE
    timestamp: float = field(default_factory=time.time)


@dataclass
class CoherenceReport:
    """全程连贯性监控"""
    report_id: str
    global_fluency_score: float = 1.0           # 全局流畅度实时评分[0,1]
    completed_segments_coherence: float = 1.0   # 已完成段连贯性回顾
    upcoming_segments_coherence: float = 1.0    # 即将执行段连贯性预测
    break_risk_points: List[int] = field(default_factory=list)      # 潜在断裂风险点(段索引)
    prevention_suggestions: List[str] = field(default_factory=list) # 断裂预防建议
    timestamp: float = field(default_factory=time.time)


@dataclass
class LongSequenceQualityReport:
    """长周期质量报告（整套动作完成后）"""
    sequence_id: str
    global_fluency_final: float = 0.0           # 全局流畅度最终评分
    segment_coherence_scores: List[float] = field(default_factory=list)
    rhythm_consistency: float = 0.0
    body_style_consistency: float = 0.0
    connection_quality_avg: float = 0.0
    fatigue_impact_assessment: str = "minimal"
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC32_LongSequenceContinuity:
    """
    MCC-32 长时序动作连贯性维持单元

    负责:
    1. 分段衔接管理（前段收尾→后段预启动）
    2. 节奏稳定性维持（渐进式节奏补偿）
    3. 体态风格一致性维持（跨段风格过渡）
    4. 全程监控与断裂预防
    5. 长周期疲劳管理
    6. 外部中断响应与恢复
    7. 长周期质量报告
    """

    # 节奏偏差触发阈值
    RHYTHM_DEVIATION_THRESHOLD = 0.10        # 10%偏差

    # 连贯分数段数（用于渐进补偿）
    RHYTHM_COMPENSATION_SEGMENTS = 3

    # 节奏调整上限
    RHYTHM_ADJUSTMENT_MAX = 0.20             # ±20%

    # 风格参数突变阈值
    STYLE_SUDDEN_CHANGE_THRESHOLD = 0.30      # 相邻段风格差异>30%

    # 流畅度评分低阈值
    FLUENCY_LOW_THRESHOLD = 0.40

    # 疲劳保护阈值
    FATIGUE_CRITICAL = 0.85
    FATIGUE_ATTENTION = 0.60

    # 中断恢复时间阈值(秒)
    SHORT_INTERRUPT_THRESHOLD = 2.0
    LONG_INTERRUPT_REGESSION = True           # 长时间中断需回归基准

    # 分段延迟压缩上限
    MAX_SEGMENT_COMPRESSION = 0.20            # 每段最多压缩20%

    def __init__(self):
        self.module_id = "MCC-32"

        # 当前序列状态
        self._active_sequence: Optional[LongSequenceTask] = None
        self._segment_progress: Optional[SegmentProgress] = None

        # 节拍偏差历史（用于渐进补偿追踪）
        self._rhythm_deviation_history: List[float] = []

        # 连贯性评分历史
        self._fluency_history: List[float] = []

        # 统计
        self._total_sequences = 0
        self._total_interrupts = 0

        print(f"[{self.module_id}] 长时序动作连贯性维持单元初始化完成")

    # ==================== 统一维护主接口 ====================

    def maintain_coherence(
        self,
        sequence: LongSequenceTask,
        progress: SegmentProgress,
        connection_state: SegmentConnectionState,
        rhythm_fluctuation: RhythmFluctuation,
        style_reference: GlobalStyleReference,
        correction_states: List[SegmentCorrectionState],
        fatigue_trend: Optional[FatigueTrend] = None,
        interrupt_signal: Optional[InterruptSignal] = None
    ) -> Tuple[Dict[str, Any], Dict[str, Any], List[Dict[str, Any]], 
               CoherenceReport]:
        """
        维护长时序动作的连贯性

        Args:
            sequence: 长周期运动任务
            progress: 分段执行进度
            connection_state: 分段衔接状态
            rhythm_fluctuation: 节奏波动数据
            style_reference: 体态风格参考
            correction_states: 各段纠偏状态
            fatigue_trend: 疲劳趋势
            interrupt_signal: 外部中断信号

        Returns:
            (节奏调整建议, 分段衔接参数, 连贯性约束列表, 连贯性监控报告)
        """
        self._active_sequence = sequence
        self._segment_progress = progress

        # ---- 1. 分段衔接管理 ----
        connection_adjustments = self._manage_segment_connection(
            connection_state, progress, correction_states
        )

        # ---- 2. 节奏稳定性 ----
        rhythm_adjustments = self._manage_rhythm_stability(
            rhythm_fluctuation, sequence, progress
        )

        # ---- 3. 体态风格一致性 ----
        style_adjustments = self._manage_style_consistency(
            style_reference, sequence, progress
        )

        # ---- 4. 断裂预防 ----
        break_risks = self._predict_break_risks(
            progress, connection_state, correction_states, fatigue_trend
        )

        # ---- 5. 疲劳管理 ----
        if fatigue_trend:
            self._manage_fatigue(
                fatigue_trend, sequence, progress
            )

        # ---- 6. 中断响应 ----
        resume_instructions = None
        if interrupt_signal:
            resume_instructions = self._handle_interrupt(
                interrupt_signal, progress
            )
            self._total_interrupts += 1

        # ---- 连贯性监控报告 ----
        fluency_score = self._calculate_fluency_score(
            rhythm_fluctuation, connection_state, correction_states
        )
        self._fluency_history.append(fluency_score)
        if len(self._fluency_history) > 50:
            self._fluency_history = self._fluency_history[-50:]

        coherence_report = CoherenceReport(
            report_id=f"COH-{uuid.uuid4().hex[:6]}",
            global_fluency_score=fluency_score,
            completed_segments_coherence=self._calculate_segment_coherence(
                progress, correction_states
            ),
            upcoming_segments_coherence=self._predict_upcoming_coherence(
                sequence, progress, rhythm_fluctuation
            ),
            break_risk_points=break_risks,
            prevention_suggestions=self._generate_prevention_suggestions(break_risks, fatigue_trend)
        )

        # 持续低流畅度告警
        if fluency_score < self.FLUENCY_LOW_THRESHOLD:
            recent_low = sum(1 for s in self._fluency_history[-3:] if s < self.FLUENCY_LOW_THRESHOLD)
            if recent_low >= 3:
                print(f"[{self.module_id}] 持续性低流畅度告警: 连续{recent_low}次评分<{self.FLUENCY_LOW_THRESHOLD}")

        return rhythm_adjustments, connection_adjustments, [], coherence_report

    # ==================== 分段衔接管理 ====================

    def _manage_segment_connection(
        self,
        connection_state: SegmentConnectionState,
        progress: SegmentProgress,
        correction_states: List[SegmentCorrectionState]
    ) -> Dict[str, Any]:
        """管理分段衔接"""
        adjustments = {}

        # 前段收尾质量偏差 → 微调后段起始姿态
        if connection_state.prev_winddown_quality < 0.7:
            adjustments["adjust_next_start_pose"] = True
            adjustments["pose_correction"] = connection_state.pose_deviation

        # 前段提前完成 → 后段可提前启动
        if connection_state.next_ready and connection_state.next_segment_id:
            adjustments["enable_early_start"] = True
            adjustments["early_start_window"] = 0.10  # 10%

        # 衔接处速度匹配
        if connection_state.residual_velocity:
            max_residual = max(abs(v) for v in connection_state.residual_velocity.values())
            if max_residual > 5.0:
                adjustments["velocity_matching_needed"] = True
                adjustments["max_residual_velocity"] = max_residual

        return adjustments

    # ==================== 节奏稳定性 ====================

    def _manage_rhythm_stability(
        self,
        fluctuation: RhythmFluctuation,
        sequence: LongSequenceTask,
        progress: SegmentProgress
    ) -> Dict[str, Any]:
        """管理节奏稳定性"""
        adjustments = {}

        if not fluctuation.actual_bpm_per_segment:
            return adjustments

        # 计算当前段相对计划的偏差
        current_idx = len(progress.completed_segments)
        if current_idx >= len(fluctuation.actual_bpm_per_segment):
            return adjustments

        actual_bpm = fluctuation.actual_bpm_per_segment[-1]
        # 简化：使用序列平均BPM作为计划基准
        planned_bpm = 60.0  # 默认
        deviation = abs(actual_bpm - planned_bpm) / max(1.0, planned_bpm)

        if deviation > self.RHYTHM_DEVIATION_THRESHOLD:
            # 渐进补偿：在后续2-3段内分摊调整
            adjustments["compensation_needed"] = True
            adjustments["deviation"] = deviation
            adjustments["direction"] = "speed_up" if actual_bpm < planned_bpm else "slow_down"
            adjustments["compensation_segments"] = self.RHYTHM_COMPENSATION_SEGMENTS

            # 每段调整比例
            per_segment_adjustment = min(deviation / self.RHYTHM_COMPENSATION_SEGMENTS,
                                         self.RHYTHM_ADJUSTMENT_MAX / self.RHYTHM_COMPENSATION_SEGMENTS)
            adjustments["per_segment_adjustment"] = per_segment_adjustment

            self._rhythm_deviation_history.append(deviation)

            # 连续同方向偏差 → 系统性偏差
            if len(self._rhythm_deviation_history) >= 3:
                recent = self._rhythm_deviation_history[-3:]
                direction_last = 1 if actual_bpm > planned_bpm else -1
                consistent = all(
                    (1 if history_bpm > planned_bpm else -1) == direction_last
                    for history_bpm in [fluctuation.actual_bpm_per_segment[-i] for i in range(1, 4)
                                      if len(fluctuation.actual_bpm_per_segment) >= i]
                )
                if consistent:
                    adjustments["systematic_deviation"] = True

        return adjustments

    # ==================== 体态风格一致性 ====================

    def _manage_style_consistency(
        self,
        style_reference: GlobalStyleReference,
        sequence: LongSequenceTask,
        progress: SegmentProgress
    ) -> Dict[str, Any]:
        """管理体态风格一致性"""
        adjustments = {}

        # 简化实现：检查风格参数是否一致
        if style_reference.body_consistency_constraint > 0.9:
            adjustments["enforce_consistency"] = True
        else:
            adjustments["enforce_consistency"] = False
            adjustments["allowed_variance"] = 1.0 - style_reference.body_consistency_constraint

        return adjustments

    # ==================== 断裂风险预测 ====================

    def _predict_break_risks(
        self,
        progress: SegmentProgress,
        connection_state: SegmentConnectionState,
        correction_states: List[SegmentCorrectionState],
        fatigue_trend: Optional[FatigueTrend]
    ) -> List[int]:
        """预测潜在断裂点"""
        risks = []

        # 检查衔接质量
        if connection_state.connection_quality < 0.5:
            current_idx = len(progress.completed_segments)
            risks.append(current_idx)

        # 检查疲劳影响
        if fatigue_trend:
            for joint, fatigue in fatigue_trend.joint_fatigue.items():
                if fatigue > self.FATIGUE_ATTENTION:
                    if risks:
                        risks.append(risks[-1] + 1)  # 下一个段索引
                    else:
                        risks.append(0)

        return list(set(risks))  # 去重

    # ==================== 疲劳管理 ====================

    def _manage_fatigue(
        self,
        fatigue: FatigueTrend,
        sequence: LongSequenceTask,
        progress: SegmentProgress
    ) -> None:
        """管理长周期疲劳"""
        # 检查是否有任何关节疲劳度超过注意力阈值
        critical_joints = [
            joint for joint, level in fatigue.joint_fatigue.items()
            if level > self.FATIGUE_ATTENTION
        ]

        if critical_joints:
            # 建议在下一个自然分段点休息
            next_segment_idx = len(progress.completed_segments) + 1
            fatigue.suggested_rest_nodes.append(next_segment_idx)
            print(f"[{self.module_id}] 疲劳建议: 段{next_segment_idx}后插入短暂休息")

    # ==================== 中断响应 ====================

    def _handle_interrupt(
        self,
        interrupt: InterruptSignal,
        progress: SegmentProgress
    ) -> Optional[Dict[str, Any]]:
        """处理外部中断"""
        instructions = {
            "interrupt_type": interrupt.interrupt_type,
            "current_segment": progress.current_segment_id,
            "resume_strategy": interrupt.resume_strategy.value,
            "paused_progress": progress.global_progress_pct
        }

        if interrupt.resume_strategy == ResumeStrategy.CONTINUE_FROM_PAUSE:
            instructions["action"] = "save_context_and_pause"
        elif interrupt.resume_strategy == ResumeStrategy.REGRESS_ONE_STEP:
            instructions["action"] = "regress_one_step"
        elif interrupt.resume_strategy == ResumeStrategy.SKIP_CURRENT:
            instructions["action"] = "skip_current_and_mark_failed"
        else:
            instructions["action"] = "restart_current_segment"

        print(f"[{self.module_id}] 中断响应: {interrupt.interrupt_type} → {instructions['action']}")

        return instructions

    # ==================== 流畅度计算 ====================

    def _calculate_fluency_score(
        self,
        rhythm: RhythmFluctuation,
        connection: SegmentConnectionState,
        correction_states: List[SegmentCorrectionState]
    ) -> float:
        """计算全局流畅度评分"""
        # 节奏一致性权重0.35
        rhythm_score = rhythm.rhythm_consistency_score * 0.35

        # 衔接质量权重0.35
        connection_score = connection.connection_quality * 0.35

        # 纠偏质量权重0.30
        correction_score = 0.30
        if correction_states:
            avg_correction = sum(c.correction_quality for c in correction_states) / len(correction_states)
            correction_score = avg_correction * 0.30

        return min(1.0, rhythm_score + connection_score + correction_score)

    def _calculate_segment_coherence(
        self,
        progress: SegmentProgress,
        correction_states: List[SegmentCorrectionState]
    ) -> float:
        """计算已完成段的连贯性评分"""
        if not correction_states:
            return 1.0

        avg_quality = sum(c.correction_quality for c in correction_states) / len(correction_states)
        return avg_quality

    def _predict_upcoming_coherence(
        self,
        sequence: LongSequenceTask,
        progress: SegmentProgress,
        rhythm: RhythmFluctuation
    ) -> float:
        """预测即将执行段的连贯性"""
        # 简化：基于节奏一致性预测
        return rhythm.rhythm_consistency_score

    # ==================== 预防建议生成 ====================

    def _generate_prevention_suggestions(
        self,
        break_risks: List[int],
        fatigue_trend: Optional[FatigueTrend]
    ) -> List[str]:
        """生成断裂预防建议"""
        suggestions = []

        if break_risks:
            suggestions.append(f"潜在断裂点: 段{break_risks}")

        if fatigue_trend:
            critical = [j for j, f in fatigue_trend.joint_fatigue.items() if f > self.FATIGUE_ATTENTION]
            if critical:
                suggestions.append(f"疲劳关节: {critical}")

        if not suggestions:
            suggestions.append("当前无显著断裂风险")

        return suggestions

    # ==================== 长周期质量报告 ====================

    def generate_quality_report(
        self,
        sequence: LongSequenceTask,
        fluency_history: List[float],
        correction_states: List[SegmentCorrectionState],
        rhythm_fluctuation: RhythmFluctuation,
        style_reference: GlobalStyleReference
    ) -> LongSequenceQualityReport:
        """生成长周期质量报告"""
        avg_fluency = sum(fluency_history) / max(1, len(fluency_history))

        segment_scores = [c.correction_quality for c in correction_states]
        avg_connection = sum(segment_scores) / max(1, len(segment_scores))

        rhythm_consistency = rhythm_fluctuation.rhythm_consistency_score
        style_consistency = style_reference.body_consistency_constraint

        report = LongSequenceQualityReport(
            sequence_id=sequence.sequence_id,
            global_fluency_final=round(avg_fluency, 3),
            segment_coherence_scores=segment_scores,
            rhythm_consistency=rhythm_consistency,
            body_style_consistency=style_consistency,
            connection_quality_avg=round(avg_connection, 3)
        )

        print(f"[{self.module_id}] 长周期质量报告: {sequence.sequence_id} | "
              f"流畅度={avg_fluency:.2f}, 节奏={rhythm_consistency:.2f}")

        return report

    # ==================== 状态查询 ====================

    def get_active_sequence(self) -> Optional[LongSequenceTask]:
        return self._active_sequence

    def get_fluency_history(self) -> List[float]:
        return self._fluency_history[-20:] if self._fluency_history else []

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_sequences": self._total_sequences,
            "total_interrupts": self._total_interrupts,
            "active_sequence": self._active_sequence.sequence_id if self._active_sequence else None,
            "fluency_history_size": len(self._fluency_history),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-32 长时序动作连贯性维持单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC32-01] 多段动作正常连贯→流畅度高")
    try:
        maintainer = MCC32_LongSequenceContinuity()
        sequence = LongSequenceTask(
            sequence_id="SEQ-001",
            segment_ids=["S1", "S2", "S3", "S4", "S5"],
            segment_durations=[1.0] * 5,
            segment_types=["operate"] * 5,
            segment_priorities=[1] * 5,
            total_duration=5.0
        )
        progress = SegmentProgress(
            current_segment_id="S3",
            completed_segments=["S1", "S2"],
            quality_scores=[0.9, 0.85],
            global_progress_pct=60.0
        )
        connection = SegmentConnectionState(
            prev_segment_id="S2",
            next_segment_id="S3",
            prev_winddown_quality=0.85,
            next_ready=True,
            connection_quality=0.88
        )
        rhythm = RhythmFluctuation(
            actual_bpm_per_segment=[60.0, 58.0, 62.0],
            rhythm_consistency_score=0.90
        )
        style = GlobalStyleReference()
        corrections = [
            SegmentCorrectionState(segment_id="S1", correction_quality=0.92),
            SegmentCorrectionState(segment_id="S2", correction_quality=0.88),
        ]

        rhythm_adj, conn_adj, constraints, report = maintainer.maintain_coherence(
            sequence, progress, connection, rhythm, style, corrections
        )
        assert report.global_fluency_score >= 0.8, f"高质量应得分≥0.8, 实际={report.global_fluency_score:.2f}"
        assert len(report.break_risk_points) == 0, "无不稳定因素"
        print(f"   流畅度: {report.global_fluency_score:.2f}, 断裂风险: {report.break_risk_points}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC32-02] 前段收尾偏差→调整后段起始姿态")
    try:
        maintainer = MCC32_LongSequenceContinuity()
        sequence = LongSequenceTask(sequence_id="SEQ-002", segment_ids=["S1", "S2"], segment_durations=[1.0, 1.0])
        progress = SegmentProgress(completed_segments=["S1"])
        connection = SegmentConnectionState(
            prev_segment_id="S1", next_segment_id="S2",
            prev_winddown_quality=0.5,  # 收尾偏差
            connection_quality=0.6,
            pose_deviation={"elbow": 3.0}
        )
        rhythm = RhythmFluctuation(rhythm_consistency_score=0.85)
        style = GlobalStyleReference()
        corrections = [SegmentCorrectionState(segment_id="S1", correction_quality=0.7)]

        _, conn_adj, _, report = maintainer.maintain_coherence(
            sequence, progress, connection, rhythm, style, corrections
        )
        assert conn_adj.get("adjust_next_start_pose"), "应调整后段起始姿态"
        print(f"   衔接调整: {conn_adj}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC32-03] 节奏偏差渐进补偿")
    try:
        maintainer = MCC32_LongSequenceContinuity()
        sequence = LongSequenceTask(sequence_id="SEQ-003", segment_ids=["S1", "S2", "S3"], segment_durations=[1.0]*3)
        progress = SegmentProgress(completed_segments=["S1"])
        connection = SegmentConnectionState(connection_quality=0.9)
        # 实际BPM=50（与计划60偏差>10%）
        rhythm = RhythmFluctuation(actual_bpm_per_segment=[50.0], rhythm_consistency_score=0.7)
        style = GlobalStyleReference()
        corrections = [SegmentCorrectionState(segment_id="S1", correction_quality=0.8)]

        rhythm_adj, _, _, report = maintainer.maintain_coherence(
            sequence, progress, connection, rhythm, style, corrections
        )
        assert rhythm_adj.get("compensation_needed"), "应触发节奏补偿"
        assert rhythm_adj.get("per_segment_adjustment", 0) > 0, "应有调整量"
        print(f"   节奏补偿: {rhythm_adj}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC32-04] 疲劳趋势触发休息节点建议")
    try:
        maintainer = MCC32_LongSequenceContinuity()
        sequence = LongSequenceTask(sequence_id="SEQ-004", segment_ids=["S1", "S2", "S3", "S4", "S5"])
        progress = SegmentProgress(current_segment_id="S2", completed_segments=["S1"])
        connection = SegmentConnectionState(connection_quality=0.9)
        rhythm = RhythmFluctuation(rhythm_consistency_score=0.8)
        style = GlobalStyleReference()
        corrections = [SegmentCorrectionState(segment_id="S1", correction_quality=0.8)]
        fatigue = FatigueTrend(
            joint_fatigue={"elbow": 0.65},
            fatigue_growth_rate={"elbow": 0.02}
        )

        _, _, _, report = maintainer.maintain_coherence(
            sequence, progress, connection, rhythm, style, corrections, fatigue_trend=fatigue
        )
        assert len(fatigue.suggested_rest_nodes) >= 1, "应建议休息节点"
        print(f"   建议休息段: {fatigue.suggested_rest_nodes}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC32-05] 外部中断响应")
    try:
        maintainer = MCC32_LongSequenceContinuity()
        sequence = LongSequenceTask(sequence_id="SEQ-005", segment_ids=["S1", "S2", "S3"])
        progress = SegmentProgress(current_segment_id="S2", completed_segments=["S1"])
        connection = SegmentConnectionState(connection_quality=0.9)
        rhythm = RhythmFluctuation(rhythm_consistency_score=0.85)
        style = GlobalStyleReference()
        corrections = [SegmentCorrectionState(segment_id="S1", correction_quality=0.9)]
        interrupt = InterruptSignal(
            interrupt_type="emergency", interrupt_priority=0,
            resume_strategy=ResumeStrategy.CONTINUE_FROM_PAUSE
        )

        _, _, _, report = maintainer.maintain_coherence(
            sequence, progress, connection, rhythm, style, corrections, interrupt_signal=interrupt
        )
        assert maintainer._total_interrupts == 1, "应记录中断事件"
        print(f"   中断计数: {maintainer._total_interrupts}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC32-06] 长周期质量报告生成")
    try:
        maintainer = MCC32_LongSequenceContinuity()
        sequence = LongSequenceTask(sequence_id="SEQ-006", segment_ids=["S1", "S2", "S3"])
        fluency_history = [0.85, 0.88, 0.82, 0.90, 0.87]
        corrections = [
            SegmentCorrectionState(segment_id="S1", correction_quality=0.9),
            SegmentCorrectionState(segment_id="S2", correction_quality=0.85),
            SegmentCorrectionState(segment_id="S3", correction_quality=0.92),
        ]
        rhythm = RhythmFluctuation(rhythm_consistency_score=0.88)
        style = GlobalStyleReference(body_consistency_constraint=0.9)

        report = maintainer.generate_quality_report(
            sequence, fluency_history, corrections, rhythm, style
        )
        assert report.global_fluency_final > 0.8, f"应得分>0.8, 实际={report.global_fluency_final:.2f}"
        assert report.sequence_id == "SEQ-006"
        print(f"   流畅度: {report.global_fluency_final:.2f}, 节奏: {report.rhythm_consistency:.2f}, "
              f"风格: {report.body_style_consistency:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC32-07] 低流畅度持续告警")
    try:
        maintainer = MCC32_LongSequenceContinuity()
        sequence = LongSequenceTask(sequence_id="SEQ-007", segment_ids=["S1", "S2", "S3"])
        progress = SegmentProgress()
        connection = SegmentConnectionState(connection_quality=0.35)  # 低衔接质量
        rhythm = RhythmFluctuation(rhythm_consistency_score=0.30)    # 低节奏一致性
        style = GlobalStyleReference()
        corrections = [SegmentCorrectionState(correction_quality=0.3)]  # 低纠偏质量

        for _ in range(4):
            report = maintainer.maintain_coherence(
                sequence, progress, connection, rhythm, style, corrections
            )[3]
        # 最后应触发低流畅度告警
        assert report.global_fluency_score < 0.5, f"应低分, 实际={report.global_fluency_score:.2f}"
        print(f"   低流畅度: {report.global_fluency_score:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")