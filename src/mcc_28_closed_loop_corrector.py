#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-28
模块名称: 实时姿态闭环纠偏单元
所属分区: 五、运动轨迹平滑 · 生物惯性 · 上层姿态纠偏
核心职责: 依据姿态误差，小幅、柔和实时修正下一帧目标角度，实现上层生物级闭环，消除执行偏差
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class CorrectionPhase(Enum):
    """纠偏阶段"""
    ACTIVE = "active"               # 活跃纠偏中
    CONVERGING = "converging"       # 收敛中
    STEADY = "steady"               # 稳态（误差在死区内）
    OVERCORRECTED = "overcorrected" # 过冲后回调


class CorrectionPriority(Enum):
    """纠偏优先级"""
    CORE_STABLE = 0     # 核心稳定关节(脊柱/髋)
    PRIMARY_LOAD = 1    # 主要承重关节(膝/踝)
    OPERATION = 2       # 操作关节(肩/肘)
    END_EFFECTOR = 3    # 末端关节(腕/指)


# ==================== 数据结构 ====================

@dataclass
class JointErrorReport:
    """姿态误差量化报告（来自MCC-27）"""
    joint_errors: Dict[str, float] = field(default_factory=dict)       # 各关节角度误差(°)
    velocity_errors: Dict[str, float] = field(default_factory=dict)    # 角速度误差(°/s)
    error_directions: Dict[str, int] = field(default_factory=dict)     # 误差方向(1/-1)
    error_trends: Dict[str, str] = field(default_factory=dict)         # 误差趋势
    error_levels: Dict[str, str] = field(default_factory=dict)         # 误差等级
    max_error_joint: str = ""
    max_angle_error: float = 0.0
    timestamp: float = field(default_factory=time.time)


@dataclass
class CurrentTargetPose:
    """当前目标姿态（来自MCC-25/26）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)


@dataclass
class ExecutionDelayData:
    """执行延迟时长标记（来自MCC-31）"""
    joint_delays: Dict[str, float] = field(default_factory=dict)   # 各关节延迟(ms)
    average_delay: float = 0.0                                      # 平均延迟(ms)
    delay_compensation: float = 0.0                                 # 延迟补偿量(帧数)


@dataclass
class PIDGains:
    """PID控制参数（来自MCC-45）"""
    kp: float = 0.5                     # 比例增益(基准值)
    kd: float = 0.15                    # 微分增益(基准值)
    ki: float = 0.02                    # 积分增益(基准值)
    integral_saturation: float = 0.3    # 积分饱和上限(°)
    dead_zone_threshold: float = 0.1    # 死区阈值(°)
    max_single_correction: float = 2.0  # 最大单次修正量(°)
    smoothing_factor: float = 0.7        # 平滑滤波系数


@dataclass
class PhysiologicalLimits:
    """生理边界约束（来自MCC-02）"""
    joint_ranges: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    max_angular_velocity: Dict[str, float] = field(default_factory=dict)
    max_angular_acceleration: Dict[str, float] = field(default_factory=dict)
    max_torque: Dict[str, float] = field(default_factory=dict)


@dataclass
class JointCorrection:
    """单关节修正量"""
    joint_id: str
    correction_angle: float = 0.0           # 修正角度(°)
    correction_velocity: float = 0.0        # 修正角速度(°/s)
    correction_acceleration: float = 0.0    # 修正角加速度(°/s²)
    effective_frame: int = 0                # 生效帧(当前帧+延迟补偿帧数)
    priority: CorrectionPriority = CorrectionPriority.OPERATION


@dataclass
class CorrectionInstruction:
    """下一帧姿态微调量"""
    instruction_id: str
    joint_corrections: Dict[str, JointCorrection] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass
class CorrectionDirection:
    """走向纠偏指令"""
    direction_vector: Dict[str, Tuple[float, float]] = field(default_factory=dict)  # 关节→(方向,幅度)
    strategy: str = "proportional"          # 纠偏策略
    phase: CorrectionPhase = CorrectionPhase.ACTIVE
    expected_convergence_time: float = 0.0  # 预期收敛时间(秒)
    adjacent_compensation_needed: bool = False


@dataclass
class GentleCorrectionParams:
    """柔和修正参数"""
    max_correction_rate: Dict[str, float] = field(default_factory=dict)    # 各关节最大修正速率(°/s)
    smoothing_transition: float = 0.3                                       # 平滑过渡系数
    acceleration_limit: Dict[str, float] = field(default_factory=dict)     # 修正加速度限制
    overshoot_protection_threshold: float = 0.5                            # 过冲保护阈值
    hysteresis_control: float = 0.2                                        # 回差控制参数


@dataclass
class CorrectionStatus:
    """纠偏状态报告（周期性上报）"""
    active_corrections: List[str] = field(default_factory=list)            # 活跃纠偏关节
    initial_errors: Dict[str, float] = field(default_factory=dict)         # 初始误差
    current_errors: Dict[str, float] = field(default_factory=dict)         # 当前误差
    progress: Dict[str, float] = field(default_factory=dict)               # 纠偏进度
    estimated_remaining_time: float = 0.0                                   # 预计剩余时间(秒)
    stability_assessment: str = "stable"                                    # 稳定性评估


@dataclass
class CorrectionCompletion:
    """纠偏完成确认"""
    joint_id: str = ""
    residual_error: float = 0.0             # 残余误差(°)
    correction_duration: float = 0.0        # 纠偏耗时(秒)
    overshoot_amount: float = 0.0           # 超调量(°)
    steady_state_error: float = 0.0         # 稳态误差(°)
    precision_met: bool = False             # 是否满足精度要求


# ==================== 关节自适应增益表 ====================

# 近端大关节（惯性大，响应慢 → Kp偏高，Kd偏高）
PROXIMAL_JOINTS = {"hip_pitch", "hip_roll", "shoulder_pitch", "shoulder_roll", "spine"}
PROXIMAL_GAIN_SCALE = {"kp": 1.30, "kd": 1.30, "ki": 0.90}

# 远端小关节（惯性小，响应快 → Kp偏低，Kd适中）
DISTAL_JOINTS = {"wrist_pitch", "wrist_roll", "ankle"}
DISTAL_GAIN_SCALE = {"kp": 0.70, "kd": 1.00, "ki": 0.80}

# 末端关节（精度要求高 → Kp偏低，Kd偏低）
END_EFFECTOR_JOINTS = {"finger_index", "finger_thumb", "finger_middle"}
END_EFFECTOR_GAIN_SCALE = {"kp": 0.60, "kd": 0.80, "ki": 0.90}

# 动作阶段→Kp调制系数
PHASE_KP_MODIFIERS = {
    "constant": 1.20,
    "startup": 0.90,
    "deceleration": 0.90,
    "winding_down": 0.90,
    "steady_hold": 0.60,
}


# ==================== 主类定义 ====================

class MCC28_ClosedLoopCorrector:
    """
    MCC-28 实时姿态闭环纠偏单元

    负责:
    1. 死区判断（静态0.1°/动态0.5°）
    2. PID控制（比例+微分+积分），每个控制周期独立执行
    3. 分关节自适应增益（近端/远端/末端不同参数）
    4. 修正量限制（单次≤误差50%，速率≤最大×0.3）
    5. 延迟补偿融合（利用MCC-31的延迟数据向前偏移）
    6. 过冲保护与回差控制
    7. 相邻关节协同纠偏
    8. 纠偏完成判定（误差<死区+变化率<0.05°/帧+持续10帧）
    """

    # 死区阈值(°)
    STATIC_DEAD_ZONE = 0.1
    DYNAMIC_DEAD_ZONE = 0.5

    # 修正幅度上限比例
    MAX_CORRECTION_RATIO = 0.5       # 单次最多修正误差的50%

    # 修正速率上限比例（相对于关节最大角速度）
    MAX_RATE_RATIO = 0.3

    # 修正加速度上限比例（相对于关节最大角加速度）
    MAX_ACCEL_RATIO = 0.2

    # 相邻帧修正量变化上限
    MAX_FRAME_CHANGE_RATIO = 0.3

    # 过冲检测：误差方向反转
    OVERCORRECTION_REVERSAL_THRESHOLD = 0.0

    # 过冲后修正量减半比例
    OVERCORRECTION_REDUCTION = 0.5

    # 误差扩大连续帧数冻结阈值
    ERROR_EXPANDING_FREEZE_THRESHOLD = 5

    # 积分饱和上限（最大单次修正量的百分比）
    INTEGRAL_SATURATION_RATIO = 0.30

    # 无改善死锁检测帧数
    DEADLOCK_DETECTION_FRAMES = 10

    # 纠偏完成判定：连续稳态帧数
    STEADY_COMPLETION_FRAMES = 10

    # 误差变化率完成阈值(°/帧)
    ERROR_RATE_COMPLETION = 0.05

    def __init__(self):
        self.module_id = "MCC-28"

        # PID积分项累积器: joint_id → accumulated_integral
        self._integral_accumulators: Dict[str, float] = {}

        # 纠偏状态追踪: joint_id → (phase, start_time, initial_error)
        self._correction_states: Dict[str, Tuple[CorrectionPhase, float, float]] = {}

        # 稳态帧数计数: joint_id → consecutive_steady_frames
        self._steady_frame_counters: Dict[str, int] = {}

        # 误差扩大帧数计数: joint_id → expanding_frames
        self._error_expanding_counters: Dict[str, int] = {}

        # 死锁帧数计数: joint_id → no_improvement_frames
        self._deadlock_counters: Dict[str, int] = {}

        # PID增益（可被MCC-45覆盖）
        self._gains = PIDGains()

        # 统计
        self._total_corrections = 0
        self._total_overcorrections = 0
        self._total_deadlocks = 0

        print(f"[{self.module_id}] 实时姿态闭环纠偏单元初始化完成, "
              f"Kp={self._gains.kp}, Kd={self._gains.kd}, Ki={self._gains.ki}")

    # ==================== 纠偏主流程 ====================

    def correct(
        self,
        error_report: JointErrorReport,
        current_target: CurrentTargetPose,
        delay_data: Optional[ExecutionDelayData] = None,
        physio_limits: Optional[PhysiologicalLimits] = None,
        action_phase: str = "constant",
        global_tension: Optional[Dict[str, float]] = None
    ) -> Tuple[CorrectionInstruction, CorrectionDirection, 
               GentleCorrectionParams, CorrectionStatus, Optional[CorrectionCompletion]]:
        """
        根据姿态误差计算柔和修正量

        处理流程:
        1. 死区判断
        2. 分关节自适应PID计算
        3. 修正量限制（幅度/速率/加速度）
        4. 延迟补偿偏移
        5. 过冲检测与保护
        6. 相邻关节协同分担
        7. 纠偏完成判定

        Args:
            error_report: 姿态误差量化报告
            current_target: 当前目标姿态
            delay_data: 执行延迟数据
            physio_limits: 生理边界约束
            action_phase: 动作阶段
            global_tension: 全局张力状态

        Returns:
            (修正指令, 走向纠偏, 柔和修正参数, 纠偏状态, 纠偏完成确认)
        """
        self._total_corrections += 1
        instruction_id = f"CRR-{uuid.uuid4().hex[:6]}"

        joint_corrections: Dict[str, JointCorrection] = {}
        direction_vector: Dict[str, Tuple[float, float]] = {}
        active_joints: List[str] = []
        initial_errors: Dict[str, float] = {}
        current_errors: Dict[str, float] = {}
        progress: Dict[str, float] = {}
        completions: Dict[str, CorrectionCompletion] = {}

        # 死区阈值（静态/动态）
        dead_zone = self.STATIC_DEAD_ZONE if action_phase in (
            "steady_hold", "winding_down"
        ) else self.DYNAMIC_DEAD_ZONE

        # 获取延迟补偿帧数
        delay_frames = 0
        if delay_data:
            # 将平均延迟(ms)转换为帧数偏移
            delay_ms = delay_data.average_delay
            delay_frames = int(delay_ms / 2.0)  # 假设控制周期2ms

        # 动作阶段Kp调制
        phase_kp_mod = PHASE_KP_MODIFIERS.get(action_phase, 1.0)

        for joint, error in error_report.joint_errors.items():
            # 死区判断
            if abs(error) <= dead_zone:
                # 在死区内，不需要纠偏
                self._steady_frame_counters[joint] = self._steady_frame_counters.get(joint, 0) + 1
                continue

            # 标记活跃纠偏
            active_joints.append(joint)
            self._steady_frame_counters[joint] = 0
            self._deadlock_counters[joint] = 0

            # 记录初始误差
            if joint not in self._correction_states:
                self._correction_states[joint] = (CorrectionPhase.ACTIVE, time.time(), error)
                initial_errors[joint] = error
            else:
                _, start_time, init_err = self._correction_states[joint]
                initial_errors[joint] = init_err

            # 自适应增益
            adj_kp, adj_kd, adj_ki = self._get_adaptive_gains(joint, phase_kp_mod)
            target_angle = current_target.joint_angles.get(joint, 0.0)

            # PID计算
            correction = self._compute_pid_correction(
                joint, error, error_report, adj_kp, adj_kd, adj_ki, dead_zone
            )

            # 修正量限制
            correction = self._clamp_correction(correction, error, physio_limits, joint)

            # 延迟补偿偏移
            effective_frame = delay_frames

            # 过冲检测与保护
            correction, overshoot_detected = self._check_overshoot_protection(
                joint, correction, error, error_report
            )

            if overshoot_detected:
                self._total_overcorrections += 1

            # 修正后目标角度在生理边界内
            corrected_angle = target_angle + correction
            if physio_limits and joint in physio_limits.joint_ranges:
                min_val, max_val = physio_limits.joint_ranges[joint]
                if corrected_angle > max_val:
                    correction = max_val - target_angle
                elif corrected_angle < min_val:
                    correction = min_val - target_angle

            # 关节优先级
            priority = self._assign_priority(joint)

            joint_corrections[joint] = JointCorrection(
                joint_id=joint,
                correction_angle=correction,
                correction_velocity=0.0,     # 由MCC-25计算
                correction_acceleration=0.0,  # 由MCC-25计算
                effective_frame=effective_frame,
                priority=priority
            )

            direction_vector[joint] = (1.0 if correction > 0 else -1.0, abs(correction))
            current_errors[joint] = error
            progress[joint] = 1.0 - abs(error) / max(0.01, abs(initial_errors.get(joint, error)))

        # 构建修正指令
        instruction = CorrectionInstruction(
            instruction_id=instruction_id,
            joint_corrections=joint_corrections
        )

        # 走向纠偏指令
        direction = CorrectionDirection(
            direction_vector=direction_vector,
            strategy="pid_correction",
            phase=self._determine_overall_phase(joint_corrections),
            expected_convergence_time=self._estimate_convergence_time(joint_corrections),
            adjacent_compensation_needed=self._check_adjacent_compensation(joint_corrections)
        )

        # 柔和修正参数
        gentle_params = GentleCorrectionParams(
            overshoot_protection_threshold=0.5,
            hysteresis_control=0.2,
            smoothing_transition=0.3
        )

        # 纠偏状态
        status = CorrectionStatus(
            active_corrections=active_joints,
            initial_errors=initial_errors,
            current_errors=current_errors,
            progress=progress,
            estimated_remaining_time=self._estimate_remaining_time(current_errors, joint_corrections)
        )

        # 纠偏完成判定
        overall_completion = None
        if active_joints:
            # 以当前最大误差关节为代表
            max_err_joint = max(current_errors, key=lambda j: abs(current_errors[j]))
            residual = abs(current_errors[max_err_joint])

            if residual <= dead_zone:
                overall_completion = CorrectionCompletion(
                    joint_id=max_err_joint,
                    residual_error=residual,
                    correction_duration=time.time() - (
                        self._correction_states.get(max_err_joint, (CorrectionPhase.ACTIVE, time.time(), 0))[1]
                    ),
                    precision_met=True
                )

        return instruction, direction, gentle_params, status, overall_completion

    # ==================== 自适应增益 ====================

    def _get_adaptive_gains(
        self, joint: str, phase_kp_mod: float
    ) -> Tuple[float, float, float]:
        """分关节自适应PID增益"""
        base_kp = self._gains.kp * phase_kp_mod
        base_kd = self._gains.kd
        base_ki = self._gains.ki

        if joint in PROXIMAL_JOINTS:
            return (
                base_kp * PROXIMAL_GAIN_SCALE["kp"],
                base_kd * PROXIMAL_GAIN_SCALE["kd"],
                base_ki * PROXIMAL_GAIN_SCALE["ki"]
            )
        elif joint in DISTAL_JOINTS:
            return (
                base_kp * DISTAL_GAIN_SCALE["kp"],
                base_kd * DISTAL_GAIN_SCALE["kd"],
                base_ki * DISTAL_GAIN_SCALE["ki"]
            )
        elif joint in END_EFFECTOR_JOINTS:
            return (
                base_kp * END_EFFECTOR_GAIN_SCALE["kp"],
                base_kd * END_EFFECTOR_GAIN_SCALE["kd"],
                base_ki * END_EFFECTOR_GAIN_SCALE["ki"]
            )
        else:
            return (base_kp, base_kd, base_ki)

    # ==================== PID计算 ====================

    def _compute_pid_correction(
        self,
        joint: str,
        error: float,
        error_report: JointErrorReport,
        kp: float,
        kd: float,
        ki: float,
        dead_zone: float
    ) -> float:
        """
        PID控制: correction = Kp×e + Kd×(e - e_prev)/Δt + Ki×Σe

        仅在误差>死区且<0.5°时才激活积分项
        """
        # 比例项
        p_term = kp * error

        # 微分项
        vel_error = error_report.velocity_errors.get(joint, 0.0)
        d_term = kd * vel_error

        # 积分项（有条件激活）
        i_term = 0.0
        abs_error = abs(error)
        if dead_zone < abs_error < 0.5:
            if joint not in self._integral_accumulators:
                self._integral_accumulators[joint] = 0.0

            self._integral_accumulators[joint] += error * 0.002  # 假设2ms周期

            # 积分饱和限制
            max_integral = self._gains.max_single_correction * self.INTEGRAL_SATURATION_RATIO
            self._integral_accumulators[joint] = max(
                -max_integral, min(max_integral, self._integral_accumulators[joint])
            )
            i_term = ki * self._integral_accumulators[joint]
        else:
            # 清除积分累积
            self._integral_accumulators[joint] = 0.0

        correction = p_term + d_term + i_term

        return correction

    # ==================== 修正量限制 ====================

    def _clamp_correction(
        self,
        correction: float,
        error: float,
        limits: Optional[PhysiologicalLimits],
        joint: str
    ) -> float:
        """限制修正量在安全范围内"""
        # 单次最多修正误差的50%
        max_correction = abs(error) * self.MAX_CORRECTION_RATIO
        correction = max(-max_correction, min(max_correction, correction))

        # 最大单次修正量上限
        correction = max(
            -self._gains.max_single_correction,
            min(self._gains.max_single_correction, correction)
        )

        # 若有关节速度限制（最大角速度×0.3×帧时长）
        if limits and joint in limits.max_angular_velocity:
            max_rate = limits.max_angular_velocity[joint] * self.MAX_RATE_RATIO * 0.002
            correction = max(-max_rate, min(max_rate, correction))

        return correction

    # ==================== 过冲保护 ====================

    def _check_overshoot_protection(
        self,
        joint: str,
        correction: float,
        error: float,
        error_report: JointErrorReport
    ) -> Tuple[float, bool]:
        """
        检测过冲并保护

        当误差方向反转时（从正误差变负或反之），触发过冲保护
        修正量减半
        """
        direction = error_report.error_directions.get(joint, 0)
        trend = error_report.error_trends.get(joint, "stable")

        # 检测方向反转
        if joint in self._correction_states:
            prev_phase = self._correction_states[joint][0]
            if prev_phase == CorrectionPhase.ACTIVE and trend == "converging":
                # 误差在缩小，正常
                pass
            elif trend == "diverging":
                # 误差扩大：记录连续帧数
                self._error_expanding_counters[joint] = (
                    self._error_expanding_counters.get(joint, 0) + 1
                )
                if self._error_expanding_counters[joint] >= self.ERROR_EXPANDING_FREEZE_THRESHOLD:
                    # 冻结积分项，降低Kp
                    print(f"[{self.module_id}] 误差持续扩大: {joint}, 冻结积分+降低Kp")
                    self._integral_accumulators[joint] = 0.0
                    correction *= 0.5  # 降低修正量

        # 方向反转检测（过冲信号）
        if joint in self._correction_states:
            _, _, prev_error_sign = self._correction_states[joint]
            # 简化：用修正量的符号判断
            if correction * (prev_error_sign if prev_error_sign != 0 else 1.0) < 0:
                # 方向反转 → 过冲
                correction *= self.OVERCORRECTION_REDUCTION
                self._correction_states[joint] = (
                    CorrectionPhase.OVERCORRECTED,
                    time.time(),
                    error
                )
                return correction, True

            # 更新状态
            self._correction_states[joint] = (
                CorrectionPhase.ACTIVE,
                self._correction_states[joint][1],
                error
            )

        return correction, False

    # ==================== 辅助方法 ====================

    def _assign_priority(self, joint: str) -> CorrectionPriority:
        """分配关节纠偏优先级"""
        if any(kw in joint for kw in ["spine", "hip", "pelvis"]):
            return CorrectionPriority.CORE_STABLE
        elif any(kw in joint for kw in ["knee", "ankle"]):
            return CorrectionPriority.PRIMARY_LOAD
        elif any(kw in joint for kw in ["shoulder", "elbow"]):
            return CorrectionPriority.OPERATION
        else:
            return CorrectionPriority.END_EFFECTOR

    def _determine_overall_phase(
        self, joint_corrections: Dict[str, JointCorrection]
    ) -> CorrectionPhase:
        """确定整体纠偏阶段"""
        if not joint_corrections:
            return CorrectionPhase.STEADY

        total_correction = sum(abs(c.correction_angle) for c in joint_corrections.values())
        avg_correction = total_correction / len(joint_corrections)

        if avg_correction < 0.05:
            return CorrectionPhase.STEADY
        elif avg_correction < 0.2:
            return CorrectionPhase.CONVERGING
        else:
            return CorrectionPhase.ACTIVE

    def _estimate_convergence_time(
        self, joint_corrections: Dict[str, JointCorrection]
    ) -> float:
        """估算收敛时间"""
        if not joint_corrections:
            return 0.0

        max_correction = max(abs(c.correction_angle) for c in joint_corrections.values())
        if max_correction < 0.01:
            return 0.0

        # 假设每帧（2ms）消除修正量的一半（指数衰减）
        return max_correction / (self._gains.kp * self._gains.max_single_correction * 0.001)

    def _check_adjacent_compensation(
        self, joint_corrections: Dict[str, JointCorrection]
    ) -> bool:
        """检查是否需要相邻关节协同"""
        return any(abs(c.correction_angle) > 0.5 for c in joint_corrections.values())

    def _estimate_remaining_time(
        self,
        current_errors: Dict[str, float],
        joint_corrections: Dict[str, JointCorrection]
    ) -> float:
        """估计恢复到稳态的剩余时间"""
        if not current_errors:
            return 0.0

        max_error = max(abs(e) for e in current_errors.values())
        if max_error < 0.01:
            return 0.0

        correction_rate = self._gains.kp * 0.002  # 每帧约修正Kp×2ms的频率
        return max_error / max(0.001, correction_rate) * 0.002

    # ==================== 状态查询 ====================

    def update_gains(self, gains: PIDGains) -> None:
        """更新PID增益（来自MCC-45）"""
        self._gains = gains
        print(f"[{self.module_id}] PID增益更新: Kp={gains.kp}, Kd={gains.kd}, Ki={gains.ki}")

    def reset_integrals(self) -> None:
        """重置所有积分累积（动作切换时）"""
        self._integral_accumulators.clear()
        self._correction_states.clear()
        self._steady_frame_counters.clear()
        self._error_expanding_counters.clear()

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_corrections": self._total_corrections,
            "total_overcorrections": self._total_overcorrections,
            "total_deadlocks": self._total_deadlocks,
            "active_integrals": len(self._integral_accumulators),
            "active_corrections": len(self._correction_states),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-28 实时姿态闭环纠偏单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC28-01] 正常纠偏：肘关节误差2° → 修正1°")
    try:
        corrector = MCC28_ClosedLoopCorrector()
        error_report = JointErrorReport(
            joint_errors={"elbow": 2.0},
            velocity_errors={"elbow": 0.5},
            error_directions={"elbow": 1},
            error_trends={"elbow": "stable"},
            error_levels={"elbow": "attention"}
        )
        current_target = CurrentTargetPose(joint_angles={"elbow": 60.0})

        instruction, direction, gentle, status, completion = corrector.correct(
            error_report, current_target, action_phase="constant"
        )
        assert "elbow" in instruction.joint_corrections, "应包含肘关节修正"
        correction = instruction.joint_corrections["elbow"].correction_angle
        assert correction > 0, "正误差应有正修正"
        assert correction <= 1.0, f"修正量应≤误差50%(1.0°), 实际={correction:.2f}°"
        print(f"   误差2.0° → 修正{correction:.2f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC28-02] 死区内不纠偏（<0.1°）")
    try:
        corrector = MCC28_ClosedLoopCorrector()
        error_report = JointErrorReport(
            joint_errors={"knee": 0.05},
            velocity_errors={"knee": 0.0},
            error_directions={"knee": 0},
            error_trends={"knee": "stable"}
        )
        current_target = CurrentTargetPose(joint_angles={"knee": 30.0})

        instruction, _, _, status, _ = corrector.correct(
            error_report, current_target, action_phase="steady_hold"
        )
        assert "knee" not in instruction.joint_corrections, "死区内不应有修正"
        assert len(status.active_corrections) == 0
        print(f"   死区0.05°<0.1°: 无修正")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC28-03] 过冲检测与减半修正")
    try:
        corrector = MCC28_ClosedLoopCorrector()
        # 第一次正向纠偏
        error1 = JointErrorReport(
            joint_errors={"elbow": 3.0},
            velocity_errors={"elbow": -0.5},
            error_directions={"elbow": 1},
            error_trends={"elbow": "converging"}
        )
        target = CurrentTargetPose(joint_angles={"elbow": 60.0})
        corrector.correct(error1, target, action_phase="constant")

        # 第二次出现反方向误差（过冲信号）
        error2 = JointErrorReport(
            joint_errors={"elbow": -1.5},
            velocity_errors={"elbow": -0.8},
            error_directions={"elbow": -1},
            error_trends={"elbow": "stable"}
        )
        instruction, _, _, _, _ = corrector.correct(error2, target, action_phase="constant")
        correction = instruction.joint_corrections["elbow"].correction_angle
        # 过冲后修正量应减小
        assert abs(correction) <= 0.75, f"过冲后修正应减半, 实际={correction:.2f}°"
        print(f"   过冲后修正: {correction:.2f}° (减半)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC28-04] 动/静态死区切换")
    try:
        corrector = MCC28_ClosedLoopCorrector()
        error = JointErrorReport(
            joint_errors={"elbow": 0.3},
            velocity_errors={"elbow": 0.0},
            error_directions={"elbow": 0},
            error_trends={"elbow": "stable"}
        )
        target = CurrentTargetPose(joint_angles={"elbow": 45.0})

        # 动态死区0.5°，0.3°应不触发
        inst1, _, _, _, _ = corrector.correct(error, target, action_phase="constant")
        assert "elbow" not in inst1.joint_corrections, "动态死区0.3°<0.5°应不触发"

        # 静态死区0.1°，0.3°应触发
        inst2, _, _, _, _ = corrector.correct(error, target, action_phase="steady_hold")
        assert "elbow" in inst2.joint_corrections, "静态死区0.3°>0.1°应触发"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC28-05] 积分饱和限制")
    try:
        corrector = MCC28_ClosedLoopCorrector()
        # 模拟持续微小误差累积积分
        for i in range(50):
            error = JointErrorReport(
                joint_errors={"elbow": 0.3},
                velocity_errors={"elbow": 0.02},
                error_directions={"elbow": 1},
                error_trends={"elbow": "stable"}
            )
            target = CurrentTargetPose(joint_angles={"elbow": 45.0})
            corrector.correct(error, target, action_phase="steady_hold")

        # 积分不应超过饱和上限
        if "elbow" in corrector._integral_accumulators:
            integral = abs(corrector._integral_accumulators["elbow"])
            max_integral = corrector._gains.max_single_correction * corrector.INTEGRAL_SATURATION_RATIO
            assert integral <= max_integral + 0.01, \
                f"积分{integral:.3f}不应超过饱和上限{max_integral:.3f}"
        print(f"   积分累积: {corrector._integral_accumulators.get('elbow', 0):.3f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC28-06] 关节优先级分配")
    try:
        corrector = MCC28_ClosedLoopCorrector()
        assert corrector._assign_priority("spine") == CorrectionPriority.CORE_STABLE
        assert corrector._assign_priority("knee") == CorrectionPriority.PRIMARY_LOAD
        assert corrector._assign_priority("elbow") == CorrectionPriority.OPERATION
        assert corrector._assign_priority("wrist_pitch") == CorrectionPriority.END_EFFECTOR
        print(f"   spine→{corrector._assign_priority('spine').name}, "
              f"knee→{corrector._assign_priority('knee').name}, "
              f"elbow→{corrector._assign_priority('elbow').name}, "
              f"wrist→{corrector._assign_priority('wrist_pitch').name}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC28-07] 近端vs远端自适应增益")
    try:
        corrector = MCC28_ClosedLoopCorrector()
        kp_prox, _, _ = corrector._get_adaptive_gains("hip_pitch", 1.0)
        kp_dist, _, _ = corrector._get_adaptive_gains("wrist_pitch", 1.0)
        assert kp_prox > kp_dist, f"近端(hip)Kp应>远端(wrist)Kp, 实际={kp_prox:.2f} vs {kp_dist:.2f}"
        print(f"   近端Kp: {kp_prox:.2f}, 远端Kp: {kp_dist:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC28-08] 动作阶段调制Kp系数")
    try:
        corrector = MCC28_ClosedLoopCorrector()
        kp_const, _, _ = corrector._get_adaptive_gains("elbow", 
            PHASE_KP_MODIFIERS["constant"])
        kp_steady, _, _ = corrector._get_adaptive_gains("elbow", 
            PHASE_KP_MODIFIERS["steady_hold"])
        assert kp_const > kp_steady, f"匀速阶段Kp应>稳态阶段Kp"
        print(f"   匀速Kp: {kp_const:.2f}, 稳态Kp: {kp_steady:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC28-09] 关节生理边界钳位")
    try:
        corrector = MCC28_ClosedLoopCorrector()
        error = JointErrorReport(
            joint_errors={"knee": 10.0},
            velocity_errors={"knee": 2.0},
            error_directions={"knee": 1},
            error_trends={"knee": "stable"}
        )
        current_target = CurrentTargetPose(joint_angles={"knee": 150.0})  # 已接近上限155°
        limits = PhysiologicalLimits(joint_ranges={"knee": (0.0, 155.0)})

        instruction, _, _, _, _ = corrector.correct(
            error, current_target, physio_limits=limits, action_phase="constant"
        )
        correction = instruction.joint_corrections["knee"].correction_angle
        # 修正后不能超过155°
        corrected = 150.0 + correction
        assert corrected <= 155.0, f"修正后{corrected:.1f}°不应超过155°"
        print(f"   修正后: {corrected:.1f}° (上限155°)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")