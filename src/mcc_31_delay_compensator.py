#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-31
模块名称: 运动执行延迟补偿单元
所属分区: 五、运动轨迹平滑 · 生物惯性 · 上层姿态纠偏
核心职责: 补偿硬件执行延迟、传感回传延迟，预判下一帧姿态，避免动作滞后脱节，实现前馈预测补偿
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class CompensationStrength(Enum):
    """补偿强度"""
    FULL = "full"               # 完全补偿（匀速段）
    PARTIAL = "partial"         # 部分补偿（变速段）
    WEAK = "weak"               # 弱补偿（启停阶段）
    NONE = "none"               # 无补偿（延迟数据不可用）


class MotionPhase(Enum):
    """运动阶段"""
    STARTUP = "startup"
    ACCELERATING = "accelerating"
    CONSTANT = "constant"
    DECELERATING = "decelerating"
    WINDING_DOWN = "winding_down"


# ==================== 数据结构 ====================

@dataclass
class ExecutionDelayData:
    """执行延迟时长标记（来自MCC-27）"""
    joint_delays: Dict[str, float] = field(default_factory=dict)       # 各关节延迟(ms)
    average_delay: float = 0.0                                          # 平均延迟(ms)
    max_delay: float = 0.0                                              # 最大延迟(ms)
    min_delay: float = 0.0                                              # 最小延迟(ms)
    delay_std: float = 0.0                                              # 延迟标准差(ms)
    delay_trend: str = "stable"                                         # 延迟变化趋势(increasing/decreasing/stable)
    delay_jitter_ms: float = 0.0                                        # 延迟抖动幅度(ms)
    timestamp: float = field(default_factory=time.time)


@dataclass
class ExecutionTimestamps:
    """实际执行时间戳（来自MCC-03）"""
    command_issued_time: float = 0.0        # 指令下发时间
    hardware_start_time: float = 0.0        # 硬件开始执行时间
    execution_complete_time: float = 0.0    # 执行完成时间
    sensor_feedback_time: float = 0.0       # 传感回传时间
    total_latency: float = 0.0              # 总延迟(ms)


@dataclass
class TargetPoseSequence:
    """当前目标姿态序列（未来N帧，来自MCC-25）"""
    joint_angles: List[Dict[str, float]] = field(default_factory=list)
    joint_velocities: List[Dict[str, float]] = field(default_factory=list)
    joint_accelerations: List[Dict[str, float]] = field(default_factory=list)
    timestamps: List[float] = field(default_factory=list)
    total_frames: int = 0


@dataclass
class ActualPoseData:
    """当前实际姿态数据（来自MCC-03）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)
    joint_torques: Dict[str, float] = field(default_factory=dict)
    timestamps: List[float] = field(default_factory=list)


@dataclass
class MotionRate:
    """运动变化速率（来自MCC-25/27）"""
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)
    end_effector_velocity: float = 0.0
    motion_direction: float = 0.0


@dataclass
class CompensatorConfig:
    """延迟补偿配置（来自MCC-45）"""
    max_compensation_frames: int = 10
    prediction_algorithm: str = "linear_extrapolation"
    adaptive_window_size: int = 5
    compensation_smoothing: float = 0.3
    delay_surge_threshold: float = 3.0       # 延迟突变判定(Z-score)


@dataclass
class LeadCompensation:
    """超前姿态补偿量（发往MCC-25）"""
    compensation_id: str
    lead_joint_angles: Dict[str, float] = field(default_factory=dict)
    lead_joint_velocities: Dict[str, float] = field(default_factory=dict)
    lead_joint_accelerations: Dict[str, float] = field(default_factory=dict)
    lead_frames: int = 0                      # 超前帧数
    confidence: float = 1.0                   # 补偿置信度[0,1]
    strength: CompensationStrength = CompensationStrength.FULL


@dataclass
class PredictiveCorrection:
    """预判修正指令（发往MCC-28）"""
    compensated_target: Dict[str, float] = field(default_factory=dict)
    prediction_offset_ms: float = 0.0         # 预判时间偏移(ms)
    downgrade_to_no_prediction: bool = False   # 是否降级为无预测模式


@dataclass
class TimingSyncParams:
    """时序同步参数"""
    command_advance_ms: float = 0.0           # 指令下发提前量(ms)
    sensor_offset_ms: float = 0.0             # 传感采集偏移量(ms)
    global_phase_adjustment: float = 0.0      # 全局同步相位调整(ms)
    sync_tolerance: float = 1.0               # 同步容差(ms)


@dataclass
class DelayPerformanceReport:
    """延迟性能报告"""
    total_latency: float = 0.0                # 当前总延迟(ms)
    command_latency_pct: float = 0.0          # 指令下发占比(%)
    execution_latency_pct: float = 0.0        # 执行响应占比(%)
    sensor_latency_pct: float = 0.0           # 传感回传占比(%)
    delay_trend: str = "stable"
    peak_latency: float = 0.0                 # 峰值延迟(ms)
    quality_impact: str = "minimal"           # 对运动质量的影响评估
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC31_DelayCompensator:
    """
    MCC-31 运动执行延迟补偿单元

    负责:
    1. 延迟分解（指令/执行/传感三环节）
    2. 超前预测补偿（Smith预估器原理）
    3. 自适应补偿强度（匀速全补偿/变速部分补偿/启停弱补偿）
    4. 延迟突变渐进适应
    5. 预判修正指令生成
    6. 时序同步参数调整
    7. 延迟性能评估
    """

    # 补偿强度系数（按运动阶段）
    PHASE_STRENGTH = {
        MotionPhase.CONSTANT: 1.0,          # 匀速段：完全补偿
        MotionPhase.ACCELERATING: 0.7,      # 变速段：70%补偿
        MotionPhase.DECELERATING: 0.7,
        MotionPhase.STARTUP: 0.3,           # 启停段：30%补偿
        MotionPhase.WINDING_DOWN: 0.3,
    }

    # 延迟不稳定降级阈值
    JITTER_DOWNGRADE_THRESHOLD = 5.0        # 抖动>5ms降级
    JITTER_CRITICAL_THRESHOLD = 5.0         # 连续10帧抖动>5ms→无预测模式
    JITTER_CRITICAL_FRAMES = 10

    # 严重延迟阈值
    SEVERE_DELAY_THRESHOLD = 20.0           # ms

    # 延迟数据不可用降级补偿强度
    UNAVAILABLE_DATA_STRENGTH = 0.5

    # 渐进适应速率（每帧过渡比例）
    GRADUAL_ADAPT_RATE = 0.25

    def __init__(self):
        self.module_id = "MCC-31"

        # 上一周期延迟值（用于渐进过渡）
        self._last_compensation_frames: float = 0.0

        # 延迟抖动历史追踪
        self._jitter_history: List[float] = []
        self._consecutive_high_jitter: int = 0

        # 延迟数据可用标记
        self._delay_data_available: bool = True

        # 当前活跃的补偿参数
        self._active_compensation_frames: int = 0
        self._active_strength: CompensationStrength = CompensationStrength.FULL

        # 统计
        self._total_compensations = 0
        self._total_downgrades = 0

        print(f"[{self.module_id}] 运动执行延迟补偿单元初始化完成")

    # ==================== 延迟补偿主流程 ====================

    def compensate(
        self,
        delay_data: Optional[ExecutionDelayData],
        timestamps: Optional[ExecutionTimestamps],
        target_sequence: TargetPoseSequence,
        actual_pose: ActualPoseData,
        motion_rate: MotionRate,
        motion_phase: MotionPhase = MotionPhase.CONSTANT,
        control_period_ms: float = 2.0,
        config: Optional[CompensatorConfig] = None
    ) -> Tuple[LeadCompensation, PredictiveCorrection, 
               TimingSyncParams, DelayPerformanceReport]:
        """
        计算超前姿态补偿

        处理流程:
        1. 确定当前总延迟
        2. 计算补偿帧数
        3. 根据运动阶段确定补偿强度
        4. 在目标序列中提取超前目标
        5. 基于运动速率进行前向预测修正
        6. 延迟不稳定时降级处理

        Args:
            delay_data: 延迟时长数据
            timestamps: 执行时间戳
            target_sequence: 目标姿态序列
            actual_pose: 实际姿态
            motion_rate: 运动速率
            motion_phase: 运动阶段
            control_period_ms: 控制周期(ms)
            config: 补偿配置

        Returns:
            (超前补偿量, 预判修正指令, 时序同步参数, 延迟性能报告)
        """
        self._total_compensations += 1
        compensation_id = f"LDC-{uuid.uuid4().hex[:6]}"

        if config is None:
            config = CompensatorConfig()

        # ---- 1. 确定总延迟 ----
        total_delay_ms = self._determine_total_delay(delay_data, timestamps)
        self._delay_data_available = delay_data is not None

        # ---- 2. 计算补偿帧数 ----
        raw_compensation_frames = total_delay_ms / control_period_ms

        # 渐进过渡
        comp_frames = self._gradual_adapt(raw_compensation_frames)

        # 钳位至最大帧数
        comp_frames = min(comp_frames, config.max_compensation_frames)
        comp_frames = max(0, comp_frames)

        # 检查目标序列长度
        available_frames = target_sequence.total_frames
        if comp_frames >= available_frames:
            comp_frames = max(0, available_frames - 1)
            # 不足部分用匀速外推

        # ---- 3. 确定补偿强度 ----
        strength = self._determine_strength(motion_phase, delay_data)
        self._active_strength = strength

        # 延迟数据不可用降级
        if not self._delay_data_available:
            strength = CompensationStrength.WEAK
            comp_frames *= self.UNAVAILABLE_DATA_STRENGTH

        # ---- 4. 提取超前目标 ----
        lead_frame_idx = int(comp_frames)

        lead_angles = {}
        lead_vels = {}
        lead_accs = {}

        if lead_frame_idx < available_frames and target_sequence.joint_angles:
            # 从目标序列提取超前帧
            base_angles = target_sequence.joint_angles[lead_frame_idx]
            base_vels = target_sequence.joint_velocities[lead_frame_idx] if lead_frame_idx < len(target_sequence.joint_velocities) else {}
            base_accs = target_sequence.joint_accelerations[lead_frame_idx] if lead_frame_idx < len(target_sequence.joint_accelerations) else {}

            # 基于运动速率进行前向预测修正
            frac_part = comp_frames - lead_frame_idx
            if frac_part > 0.01 and motion_rate.joint_velocities:
                for joint, vel in motion_rate.joint_velocities.items():
                    base_val = base_angles.get(joint, actual_pose.joint_angles.get(joint, 0.0))
                    predicted_val = base_val + vel * (frac_part * control_period_ms / 1000.0)
                    lead_angles[joint] = predicted_val
            else:
                lead_angles = dict(base_angles)

            lead_vels = dict(base_vels) if base_vels else {}
            lead_accs = dict(base_accs) if base_accs else {}
        else:
            # 无可用超前帧，使用当前实际姿态+运动速率外推
            for joint, angle in actual_pose.joint_angles.items():
                vel = motion_rate.joint_velocities.get(joint, 0.0)
                lead_angles[joint] = angle + vel * (comp_frames * control_period_ms / 1000.0)

        # ---- 5. 计算置信度 ----
        confidence = self._calculate_confidence(delay_data)

        # ---- 6. 延迟不稳定降级 ----
        downgrade = self._check_downgrade(delay_data)
        if downgrade:
            self._total_downgrades += 1
            strength = CompensationStrength.NONE

        # ---- 构建输出 ----
        compensation = LeadCompensation(
            compensation_id=compensation_id,
            lead_joint_angles=lead_angles,
            lead_joint_velocities=lead_vels,
            lead_joint_accelerations=lead_accs,
            lead_frames=int(comp_frames),
            confidence=confidence,
            strength=strength
        )

        # 预判修正指令
        correction = PredictiveCorrection(
            compensated_target=lead_angles,
            prediction_offset_ms=comp_frames * control_period_ms,
            downgrade_to_no_prediction=downgrade
        )

        # 时序同步参数
        sync_params = TimingSyncParams(
            command_advance_ms=total_delay_ms,
            sensor_offset_ms=0.0,
            global_phase_adjustment=0.0,
            sync_tolerance=1.0
        )

        # 延迟性能报告
        performance = self._generate_performance_report(
            total_delay_ms, delay_data, timestamps
        )

        # 保存状态
        self._last_compensation_frames = comp_frames
        self._active_compensation_frames = int(comp_frames)

        print(f"[{self.module_id}] 延迟补偿: {compensation_id} | "
              f"超前={comp_frames:.1f}帧, 强度={strength.value}, 置信度={confidence:.2f}")

        return compensation, correction, sync_params, performance

    # ==================== 总延迟确定 ====================

    def _determine_total_delay(
        self,
        delay_data: Optional[ExecutionDelayData],
        timestamps: Optional[ExecutionTimestamps]
    ) -> float:
        """
        确定当前总延迟

        Args:
            delay_data: 延迟时长数据
            timestamps: 执行时间戳

        Returns:
            总延迟(ms)
        """
        if delay_data and delay_data.average_delay > 0:
            return delay_data.average_delay

        if timestamps and timestamps.total_latency > 0:
            return timestamps.total_latency

        # 默认值
        return 5.0

    # ==================== 渐进过渡 ====================

    def _gradual_adapt(self, target_frames: float) -> float:
        """
        渐进过渡补偿帧数（避免突变）

        Args:
            target_frames: 目标补偿帧数

        Returns:
            渐进过渡后的帧数
        """
        if self._last_compensation_frames == 0.0:
            return target_frames

        diff = target_frames - self._last_compensation_frames
        adapted = self._last_compensation_frames + diff * self.GRADUAL_ADAPT_RATE

        return adapted

    # ==================== 补偿强度确定 ====================

    def _determine_strength(
        self,
        motion_phase: MotionPhase,
        delay_data: Optional[ExecutionDelayData]
    ) -> CompensationStrength:
        """
        根据运动阶段和延迟稳定性确定补偿强度

        Args:
            motion_phase: 运动阶段
            delay_data: 延迟数据

        Returns:
            补偿强度
        """
        base_strength = self.PHASE_STRENGTH.get(motion_phase, 0.5)

        # 延迟不稳定降低强度
        if delay_data and delay_data.delay_jitter_ms > self.JITTER_DOWNGRADE_THRESHOLD:
            jitter_factor = max(0.3, 1.0 - delay_data.delay_jitter_ms / 10.0)
            base_strength *= jitter_factor

        if base_strength >= 0.95:
            return CompensationStrength.FULL
        elif base_strength >= 0.6:
            return CompensationStrength.PARTIAL
        elif base_strength >= 0.2:
            return CompensationStrength.WEAK
        else:
            return CompensationStrength.NONE

    # ==================== 置信度计算 ====================

    def _calculate_confidence(
        self, delay_data: Optional[ExecutionDelayData]
    ) -> float:
        """
        计算补偿置信度

        置信度 = 1.0 - 延迟标准差/平均延迟

        Args:
            delay_data: 延迟数据

        Returns:
            置信度[0,1]
        """
        if delay_data is None:
            return 0.3

        if delay_data.average_delay < 0.01:
            return 1.0

        confidence = 1.0 - delay_data.delay_std / max(0.01, delay_data.average_delay)
        return max(0.1, min(1.0, confidence))

    # ==================== 降级检查 ====================

    def _check_downgrade(
        self, delay_data: Optional[ExecutionDelayData]
    ) -> bool:
        """
        检查是否需要降级为无预测模式

        Args:
            delay_data: 延迟数据

        Returns:
            是否降级
        """
        if delay_data is None:
            return True

        # 检查延迟抖动
        jitter = delay_data.delay_jitter_ms

        self._jitter_history.append(jitter)
        if len(self._jitter_history) > self.JITTER_CRITICAL_FRAMES:
            self._jitter_history = self._jitter_history[-self.JITTER_CRITICAL_FRAMES:]

        # 连续高抖动判定
        if jitter > self.JITTER_CRITICAL_THRESHOLD:
            self._consecutive_high_jitter += 1
        else:
            self._consecutive_high_jitter = 0

        if self._consecutive_high_jitter >= self.JITTER_CRITICAL_FRAMES:
            print(f"[{self.module_id}] 延迟极度不稳定: 连续{self._consecutive_high_jitter}帧抖动>{self.JITTER_CRITICAL_THRESHOLD}ms, 降级")
            return True

        # 严重延迟
        if delay_data.average_delay > self.SEVERE_DELAY_THRESHOLD:
            print(f"[{self.module_id}] 严重延迟: {delay_data.average_delay:.0f}ms > {self.SEVERE_DELAY_THRESHOLD}ms")
            return True

        return False

    # ==================== 延迟性能报告 ====================

    def _generate_performance_report(
        self,
        total_delay: float,
        delay_data: Optional[ExecutionDelayData],
        timestamps: Optional[ExecutionTimestamps]
    ) -> DelayPerformanceReport:
        """
        生成延迟性能报告

        Args:
            total_delay: 总延迟(ms)
            delay_data: 延迟数据
            timestamps: 时间戳

        Returns:
            性能报告
        """
        report = DelayPerformanceReport(
            total_latency=total_delay,
            delay_trend="stable"
        )

        if timestamps:
            # 各环节占比
            cmd_lat = timestamps.hardware_start_time - timestamps.command_issued_time
            exec_lat = timestamps.execution_complete_time - timestamps.hardware_start_time
            sensor_lat = timestamps.sensor_feedback_time - timestamps.execution_complete_time
            total = cmd_lat + exec_lat + sensor_lat

            if total > 0:
                report.command_latency_pct = cmd_lat / total * 100.0
                report.execution_latency_pct = exec_lat / total * 100.0
                report.sensor_latency_pct = sensor_lat / total * 100.0

            report.total_latency = total * 1000.0  # 转ms

        if delay_data:
            report.delay_trend = delay_data.delay_trend
            report.peak_latency = max(report.peak_latency, delay_data.max_delay)

        # 质量影响评估
        if total_delay < 5.0:
            report.quality_impact = "minimal"
        elif total_delay < 15.0:
            report.quality_impact = "acceptable"
        else:
            report.quality_impact = "significant"

        return report

    # ==================== 状态查询 ====================

    def get_active_compensation_frames(self) -> int:
        return self._active_compensation_frames

    def get_active_strength(self) -> CompensationStrength:
        return self._active_strength

    def is_delay_data_available(self) -> bool:
        return self._delay_data_available

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_compensations": self._total_compensations,
            "total_downgrades": self._total_downgrades,
            "active_compensation_frames": self._active_compensation_frames,
            "active_strength": self._active_strength.value,
            "delay_data_available": self._delay_data_available,
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-31 运动执行延迟补偿单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC31-01] 正常延迟补偿：8ms延迟+匀速运动→超前4帧")
    try:
        comp = MCC31_DelayCompensator()
        delay_data = ExecutionDelayData(average_delay=8.0, delay_std=1.0, delay_jitter_ms=1.0,
                                       delay_trend="stable", max_delay=10.0, min_delay=6.0)
        target_seq = TargetPoseSequence(
            joint_angles=[{"elbow": 30.0 + i*2.0} for i in range(20)],
            total_frames=20
        )
        actual = ActualPoseData(joint_angles={"elbow": 30.0})
        motion_rate = MotionRate(joint_velocities={"elbow": 5.0})

        lead, correction, sync, report = comp.compensate(
            delay_data, None, target_seq, actual, motion_rate,
            motion_phase=MotionPhase.CONSTANT, control_period_ms=2.0
        )
        assert lead.lead_frames == 4, f"8ms/2ms=4帧, 实际={lead.lead_frames}帧"
        assert lead.strength in (CompensationStrength.FULL, CompensationStrength.PARTIAL)
        assert lead.confidence >= 0.8, f"低抖动应有高置信度, 实际={lead.confidence:.2f}"
        print(f"   超前: {lead.lead_frames}帧, 强度={lead.strength.value}, 置信度={lead.confidence:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC31-02] 变速阶段弱补偿")
    try:
        comp = MCC31_DelayCompensator()
        delay_data = ExecutionDelayData(average_delay=8.0, delay_std=1.0, delay_jitter_ms=1.0)
        target_seq = TargetPoseSequence(joint_angles=[{"elbow": 30.0}], total_frames=10)
        actual = ActualPoseData(joint_angles={"elbow": 30.0})
        motion_rate = MotionRate(joint_velocities={"elbow": 10.0})

        lead, _, _, _ = comp.compensate(
            delay_data, None, target_seq, actual, motion_rate,
            motion_phase=MotionPhase.ACCELERATING, control_period_ms=2.0
        )
        assert lead.strength in (CompensationStrength.PARTIAL, CompensationStrength.WEAK), \
            f"变速应弱补偿, 实际={lead.strength.value}"
        print(f"   加速阶段强度: {lead.strength.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC31-03] 延迟突变渐进适应")
    try:
        comp = MCC31_DelayCompensator()
        delay_data = ExecutionDelayData(average_delay=4.0, delay_std=1.0, delay_jitter_ms=1.0)
        target_seq = TargetPoseSequence(joint_angles=[{"elbow": 30.0}], total_frames=10)
        actual = ActualPoseData(joint_angles={"elbow": 30.0})
        motion_rate = MotionRate()

        # 第一次补偿4ms→2帧
        comp.compensate(delay_data, None, target_seq, actual, motion_rate,
                       motion_phase=MotionPhase.CONSTANT, control_period_ms=2.0)

        # 第二次延迟突增至15ms→7.5帧
        delay_data2 = ExecutionDelayData(average_delay=15.0, delay_std=2.0, delay_jitter_ms=3.0)
        lead2, _, _, _ = comp.compensate(
            delay_data2, None, target_seq, actual, motion_rate,
            motion_phase=MotionPhase.CONSTANT, control_period_ms=2.0
        )
        # 渐进过渡后帧数应在2和7.5之间
        assert 2.0 < lead2.lead_frames < 7, \
            f"渐进过渡应逐步靠近目标, 实际={lead2.lead_frames:.1f}帧"
        print(f"   渐进过渡: 2.0帧→{lead2.lead_frames:.1f}帧 (目标7.5帧)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC31-04] 急停放弃超前补偿")
    try:
        comp = MCC31_DelayCompensator()
        delay_data = ExecutionDelayData(average_delay=8.0, delay_std=1.0, delay_jitter_ms=1.0)
        target_seq = TargetPoseSequence(joint_angles=[{"elbow": 30.0}], total_frames=10)
        actual = ActualPoseData(joint_angles={"elbow": 30.0})
        motion_rate = MotionRate()

        lead, _, _, _ = comp.compensate(
            delay_data, None, target_seq, actual, motion_rate,
            motion_phase=MotionPhase.WINDING_DOWN, control_period_ms=2.0
        )
        assert lead.strength == CompensationStrength.WEAK, \
            f"收尾应弱补偿, 实际={lead.strength.value}"
        print(f"   收尾阶段: {lead.strength.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC31-05] 控制频率变更自适应")
    try:
        comp = MCC31_DelayCompensator()
        delay_data = ExecutionDelayData(average_delay=8.0, delay_std=1.0, delay_jitter_ms=1.0)
        target_seq = TargetPoseSequence(joint_angles=[{"elbow": 30.0}], total_frames=20)
        actual = ActualPoseData(joint_angles={"elbow": 30.0})
        motion_rate = MotionRate()

        # 1000Hz→周期2ms: 8ms/2ms=4帧
        lead_2ms, _, _, _ = comp.compensate(
            delay_data, None, target_seq, actual, motion_rate,
            motion_phase=MotionPhase.CONSTANT, control_period_ms=2.0
        )
        assert lead_2ms.lead_frames == 4, f"2ms周期应为4帧, 实际={lead_2ms.lead_frames}"

        # 500Hz→周期4ms: 8ms/4ms=2帧
        lead_4ms, _, _, _ = comp.compensate(
            delay_data, None, target_seq, actual, motion_rate,
            motion_phase=MotionPhase.CONSTANT, control_period_ms=4.0
        )
        assert lead_4ms.lead_frames == 2, f"4ms周期应为2帧, 实际={lead_4ms.lead_frames}"
        print(f"   2ms周期={lead_2ms.lead_frames}帧, 4ms周期={lead_4ms.lead_frames}帧")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC31-06] 延迟性能报告")
    try:
        comp = MCC31_DelayCompensator()
        delay_data = ExecutionDelayData(
            average_delay=6.0, delay_std=2.0, delay_jitter_ms=1.5,
            max_delay=12.0, min_delay=4.0, delay_trend="stable"
        )
        target_seq = TargetPoseSequence(joint_angles=[{"elbow": 30.0}], total_frames=10)
        actual = ActualPoseData(joint_angles={"elbow": 30.0})
        motion_rate = MotionRate()

        _, _, _, report = comp.compensate(
            delay_data, None, target_seq, actual, motion_rate,
            motion_phase=MotionPhase.CONSTANT
        )
        assert report.total_latency > 0, "应有延迟统计"
        assert report.quality_impact in ("minimal", "acceptable"), \
            f"6ms延迟影响应可接受, 实际={report.quality_impact}"
        print(f"   总延迟: {report.total_latency:.1f}ms, 影响评估: {report.quality_impact}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")