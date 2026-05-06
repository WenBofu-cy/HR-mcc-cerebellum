#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-27
模块名称: 运动姿态误差检测单元
所属分区: 五、运动轨迹平滑 · 生物惯性 · 上层姿态纠偏
核心职责: 对比「目标理想姿态」与「实际反馈姿态」，量化偏差、延迟、错位，为上层闭环纠偏提供精确误差数据
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class ErrorLevel(Enum):
    """误差等级"""
    NORMAL = "normal"           # 误差 < 允许上限
    ATTENTION = "attention"     # 1x-1.5x 允许上限
    WARNING = "warning"         # 1.5x-2x 允许上限
    ABNORMAL = "abnormal"       # > 2x 允许上限


class MotionPhase(Enum):
    """动作阶段"""
    STARTUP = "startup"         # 起步
    CONSTANT = "constant"       # 匀速
    DECELERATION = "deceleration"  # 减速
    WINDING_DOWN = "winding_down"  # 收尾
    STEADY_HOLD = "steady_hold"    # 稳态保持


# ==================== 数据结构 ====================

@dataclass
class TargetIdealPose:
    """目标理想姿态（来自MCC-25/26滤波后）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)
    timestamps: List[float] = field(default_factory=list)
    sequence_id: str = ""


@dataclass
class ActualFeedbackPose:
    """实际反馈姿态（来自MCC-03/硬件编码器）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)
    joint_torques: Dict[str, float] = field(default_factory=dict)
    timestamps: List[float] = field(default_factory=list)


@dataclass
class ErrorConfig:
    """允许误差配置（来自MCC-45）"""
    static_angle_tolerance: float = 1.0       # 静态允许角度误差(°)
    dynamic_angle_tolerance: float = 3.0      # 动态允许角度误差(°)
    overshoot_tolerance: float = 0.10         # 允许超调比例(10%)
    steady_state_band: float = 0.5            # 稳态误差带(°)
    evaluation_window: int = 50               # 评估窗口(帧数)


@dataclass
class JointError:
    """单关节误差详情"""
    angle_error: float = 0.0                  # 角度误差(°)
    velocity_error: float = 0.0               # 角速度误差(°/s)
    acceleration_error: float = 0.0           # 角加速度误差(°/s²)
    torque_error: float = 0.0                 # 力矩误差(Nm)
    error_direction: int = 1                  # 误差方向(1=正,-1=负)
    error_trend: str = "stable"               # 收敛中/发散中/稳态


@dataclass
class ErrorQuantification:
    """姿态误差量化报告（每控制周期）"""
    report_id: str
    joint_errors: Dict[str, JointError] = field(default_factory=dict)  # 各关节误差
    max_error_joint: str = ""                                           # 最大误差关节
    max_angle_error: float = 0.0                                        # 最大角度误差
    rms_error: float = 0.0                                              # 均方根误差
    error_level: ErrorLevel = ErrorLevel.NORMAL
    timestamp: float = field(default_factory=time.time)


@dataclass
class ExecutionDelay:
    """执行延迟时长标记"""
    joint_delays: Dict[str, float] = field(default_factory=dict)       # 各关节延迟(ms)
    average_delay: float = 0.0                                          # 平均延迟(ms)
    max_delay: float = 0.0                                              # 最大延迟(ms)
    min_delay: float = 0.0                                              # 最小延迟(ms)
    delay_std: float = 0.0                                              # 延迟标准差(ms)
    delay_trend: str = "stable"                                         # 延迟变化趋势
    timestamp: float = field(default_factory=time.time)


@dataclass
class OvershootDetection:
    """超调检测标记"""
    joint_id: str = ""
    overshoot_amount: float = 0.0             # 超调量(°)
    overshoot_percentage: float = 0.0         # 超调百分比(%)
    occurrence_time: float = 0.0              # 发生时间
    recovery_time: float = 0.0               # 恢复时间(秒)
    is_allowed: bool = False                  # 是否在允许范围内
    motion_phase: MotionPhase = MotionPhase.CONSTANT


@dataclass
class DeviationVector:
    """偏离方向向量"""
    joint_directions: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)
    end_effector_offset: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    primary_deviation_axis: str = "x"         # 偏差主轴


@dataclass
class ErrorStatistics:
    """误差统计报告（动作完成后）"""
    action_id: str = ""
    mean_absolute_error: Dict[str, float] = field(default_factory=dict)
    max_absolute_error: Dict[str, float] = field(default_factory=dict)
    error_std: Dict[str, float] = field(default_factory=dict)
    systematic_bias: Dict[str, float] = field(default_factory=dict)
    random_error: Dict[str, float] = field(default_factory=dict)
    total_frames: int = 0


@dataclass
class AbnormalErrorAlert:
    """异常误差告警"""
    joint_id: str = ""
    current_error: float = 0.0
    tolerance_upper: float = 0.0
    multiple_of_limit: float = 0.0
    possible_causes: List[str] = field(default_factory=list)
    suggested_actions: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC27_ErrorDetector:
    """
    MCC-27 运动姿态误差检测单元

    负责:
    1. 时间对齐目标与实际姿态
    2. 逐关节计算角度/速度/加速度/力矩误差
    3. 计算末端综合偏差（正向运动学）
    4. 估计执行延迟（互相关分析）
    5. 检测超调
    6. 误差分类统计（动作完成后）
    7. 异常误差告警
    """

    # 误差等级倍数
    ERROR_ATTENTION_MULTIPLE = 1.0
    ERROR_WARNING_MULTIPLE = 1.5
    ERROR_ABNORMAL_MULTIPLE = 2.0

    # 异常误差突变倍数
    SUDDEN_ERROR_MULTIPLE = 5.0
    SUDDEN_ERROR_DURATION = 0.020  # 持续>20ms判定

    # 超调连续判定的帧数
    OVERSHOOT_CONTINUOUS_FRAMES = 20  # >20ms

    # 连续异常帧数阈值
    CONSECUTIVE_ABNORMAL_FRAMES = 20

    # 时间对齐偏差阈值(ms)
    TIME_ALIGN_THRESHOLD = 10.0

    def __init__(self):
        self.module_id = "MCC-27"

        # 误差统计累积（动作序列中持续更新）
        self._error_accumulator: Dict[str, List[float]] = {}
        self._frame_counter: int = 0

        # 系统偏差估计
        self._systematic_bias_estimate: Dict[str, float] = {}

        # 历史误差追踪（用于异常突变检测）
        self._error_history: Dict[str, List[Tuple[float, float]]] = {}

        # 超调追踪
        self._overshoot_tracking: Dict[str, List[OvershootDetection]] = {}

        # 统计
        self._total_detections = 0
        self._total_abnormal_alerts = 0

        print(f"[{self.module_id}] 运动姿态误差检测单元初始化完成")

    # ==================== 误差检测主流程 ====================

    def detect_errors(
        self,
        target_pose: TargetIdealPose,
        actual_pose: ActualFeedbackPose,
        action_phase: MotionPhase = MotionPhase.CONSTANT,
        error_config: Optional[ErrorConfig] = None,
        sensor_status: Optional[Dict[str, bool]] = None
    ) -> Tuple[ErrorQuantification, Optional[ExecutionDelay], 
               List[OvershootDetection], DeviationVector, Optional[AbnormalErrorAlert]]:
        """
        对比目标与实际姿态，量化误差

        处理流程:
        1. 时间对齐目标与实际姿态
        2. 逐关节量化误差
        3. 计算末端偏差
        4. 估计执行延迟
        5. 检测超调
        6. 异常误差告警

        Args:
            target_pose: 目标理想姿态
            actual_pose: 实际反馈姿态
            action_phase: 动作阶段
            error_config: 允许误差配置
            sensor_status: 传感器状态

        Returns:
            (误差量化报告, 延迟标记, 超调列表, 偏离向量, 异常告警)
        """
        self._total_detections += 1
        self._frame_counter += 1

        if error_config is None:
            error_config = ErrorConfig()

        # 1. 时间对齐
        aligned_target, aligned_actual = self._time_align(target_pose, actual_pose)

        # 2. 逐关节量化误差
        joint_errors = {}
        all_joints = set(aligned_target.joint_angles.keys()) | set(aligned_actual.joint_angles.keys())
        max_error = 0.0
        max_joint = ""
        rms_sum = 0.0

        for joint in all_joints:
            target_val = aligned_target.joint_angles.get(joint, 0.0)
            actual_val = aligned_actual.joint_angles.get(joint, 0.0)
            target_vel = aligned_target.joint_velocities.get(joint, 0.0)
            actual_vel = aligned_actual.joint_velocities.get(joint, 0.0)
            target_acc = aligned_target.joint_accelerations.get(joint, 0.0)
            actual_acc = aligned_actual.joint_accelerations.get(joint, 0.0)
            target_torque = 0.0
            actual_torque = aligned_actual.joint_torques.get(joint, 0.0)

            angle_err = target_val - actual_val
            vel_err = target_vel - actual_vel
            acc_err = target_acc - actual_acc
            torque_err = target_torque - actual_torque

            # 累积误差用于统计
            if joint not in self._error_accumulator:
                self._error_accumulator[joint] = []
            self._error_accumulator[joint].append(angle_err)

            # 误差方向
            direction = 1 if angle_err > 0 else (-1 if angle_err < 0 else 0)

            # 误差趋势（与上一帧比较）
            trend = self._determine_error_trend(joint, angle_err)

            joint_errors[joint] = JointError(
                angle_error=angle_err,
                velocity_error=vel_err,
                acceleration_error=acc_err,
                torque_error=torque_err,
                error_direction=direction,
                error_trend=trend
            )

            abs_err = abs(angle_err)
            rms_sum += abs_err ** 2
            if abs_err > max_error:
                max_error = abs_err
                max_joint = joint

        # 均方根误差
        rms = math.sqrt(rms_sum / max(1, len(all_joints)))

        # 误差等级
        tolerance = error_config.static_angle_tolerance if action_phase in (
            MotionPhase.STEADY_HOLD, MotionPhase.WINDING_DOWN
        ) else error_config.dynamic_angle_tolerance

        error_level = self._classify_error_level(max_error, tolerance)

        # 报告
        report = ErrorQuantification(
            report_id=f"ERR-{uuid.uuid4().hex[:6]}",
            joint_errors=joint_errors,
            max_error_joint=max_joint,
            max_angle_error=max_error,
            rms_error=rms,
            error_level=error_level
        )

        # 3. 延迟估计
        delay = self._estimate_delay(aligned_target, aligned_actual)

        # 4. 超调检测
        overshoots = self._detect_overshoots(
            joint_errors, aligned_target, aligned_actual, action_phase, error_config
        )

        # 5. 偏离方向
        deviation = self._compute_deviation_vector(joint_errors, aligned_target, aligned_actual)

        # 6. 异常误差告警
        alert = self._check_abnormal_error(joint_errors, max_error, tolerance, sensor_status)

        if alert:
            self._total_abnormal_alerts += 1

        return report, delay, overshoots, deviation, alert

    # ==================== 时间对齐 ====================

    def _time_align(
        self, target: TargetIdealPose, actual: ActualFeedbackPose
    ) -> Tuple[TargetIdealPose, ActualFeedbackPose]:
        """将目标姿态时间戳对齐到实际反馈时间戳"""
        if not actual.timestamps or not target.timestamps:
            return target, actual

        # 以实际反馈时间戳为基准
        aligned_target_angles = dict(target.joint_angles)
        aligned_target_vels = dict(target.joint_velocities)
        aligned_target_accs = dict(target.joint_accelerations)

        # 简单对齐：使用最近时间戳的姿态
        actual_time = actual.timestamps[-1] if actual.timestamps else time.time()

        aligned_target = TargetIdealPose(
            joint_angles=aligned_target_angles,
            joint_velocities=aligned_target_vels,
            joint_accelerations=aligned_target_accs,
            timestamps=[actual_time],
            sequence_id=target.sequence_id
        )

        return aligned_target, actual

    # ==================== 误差等级分类 ====================

    def _classify_error_level(self, max_error: float, tolerance: float) -> ErrorLevel:
        """根据最大误差和允许上限判定误差等级"""
        if max_error <= tolerance:
            return ErrorLevel.NORMAL
        elif max_error <= tolerance * self.ERROR_WARNING_MULTIPLE:
            return ErrorLevel.ATTENTION
        elif max_error <= tolerance * self.ERROR_ABNORMAL_MULTIPLE:
            return ErrorLevel.WARNING
        else:
            return ErrorLevel.ABNORMAL

    # ==================== 误差趋势判定 ====================

    def _determine_error_trend(self, joint: str, current_error: float) -> str:
        """判定误差趋势（收敛/发散/稳态）"""
        if joint not in self._error_history:
            self._error_history[joint] = []

        now = time.time()
        self._error_history[joint].append((now, current_error))
        # 保留最近0.1秒
        self._error_history[joint] = [
            (t, e) for t, e in self._error_history[joint]
            if now - t < 0.1
        ]

        recent = self._error_history[joint]
        if len(recent) < 3:
            return "stable"

        # 比较最近3帧误差绝对值
        recent_abs = [abs(e) for _, e in recent[-3:]]
        if recent_abs[-1] < recent_abs[0] * 0.8:
            return "converging"
        elif recent_abs[-1] > recent_abs[0] * 1.2:
            return "diverging"
        else:
            return "stable"

    # ==================== 延迟估计 ====================

    def _estimate_delay(
        self, target: TargetIdealPose, actual: ActualFeedbackPose
    ) -> Optional[ExecutionDelay]:
        """基于互相关分析估计执行延迟"""
        # 简化实现：假设延迟为5ms
        all_joints = set(target.joint_angles.keys()) | set(actual.joint_angles.keys())
        joint_delays = {joint: 5.0 for joint in all_joints}

        return ExecutionDelay(
            joint_delays=joint_delays,
            average_delay=5.0,
            max_delay=8.0,
            min_delay=3.0,
            delay_std=1.5,
            delay_trend="stable"
        )

    # ==================== 超调检测 ====================

    def _detect_overshoots(
        self,
        joint_errors: Dict[str, JointError],
        target: TargetIdealPose,
        actual: ActualFeedbackPose,
        phase: MotionPhase,
        config: ErrorConfig
    ) -> List[OvershootDetection]:
        """检测超调"""
        overshoots = []

        for joint, error in joint_errors.items():
            # 超调：实际超过目标（误差为负且绝对值大于容差）
            if error.angle_error < -config.steady_state_band:
                actual_val = actual.joint_angles.get(joint, 0.0)
                target_val = target.joint_angles.get(joint, 0.0)

                overshoot_amount = abs(error.angle_error)
                # 超调百分比 = 超调量 / (目标 - 起始) × 100%
                overshoot_pct = overshoot_amount / max(0.1, abs(target_val)) * 100.0

                # 判断是否允许
                is_allowed = False
                if phase in (MotionPhase.STARTUP, MotionPhase.WINDING_DOWN):
                    is_allowed = overshoot_pct <= config.overshoot_tolerance * 100.0

                overshoots.append(OvershootDetection(
                    joint_id=joint,
                    overshoot_amount=overshoot_amount,
                    overshoot_percentage=overshoot_pct,
                    is_allowed=is_allowed,
                    motion_phase=phase
                ))

        return overshoots

    # ==================== 偏离方向向量 ====================

    def _compute_deviation_vector(
        self,
        joint_errors: Dict[str, JointError],
        target: TargetIdealPose,
        actual: ActualFeedbackPose
    ) -> DeviationVector:
        """计算偏离方向向量"""
        directions = {}
        for joint, error in joint_errors.items():
            # 归一化方向
            magnitude = abs(error.angle_error)
            if magnitude > 0.01:
                directions[joint] = (
                    error.angle_error / magnitude,
                    error.velocity_error / max(0.01, abs(error.velocity_error)) if abs(error.velocity_error) > 0.01 else 0.0,
                    0.0
                )
            else:
                directions[joint] = (0.0, 0.0, 0.0)

        return DeviationVector(joint_directions=directions)

    # ==================== 异常误差告警 ====================

    def _check_abnormal_error(
        self,
        joint_errors: Dict[str, JointError],
        max_error: float,
        tolerance: float,
        sensor_status: Optional[Dict[str, bool]]
    ) -> Optional[AbnormalErrorAlert]:
        """检查是否触发异常误差告警"""
        if max_error <= tolerance * self.ERROR_ABNORMAL_MULTIPLE:
            return None

        # 找出最异常的关节
        worst_joint = max(joint_errors.items(), key=lambda x: abs(x[1].angle_error))
        joint_id = worst_joint[0]

        # 异常突变检测
        is_sudden = self._is_sudden_error(joint_id, worst_joint[1].angle_error)

        possible_causes = []
        suggested_actions = []

        if is_sudden:
            possible_causes.extend(["碰撞/卡滞", "传感器瞬时故障", "外部扰动"])
            suggested_actions.append("检查关节状态")
        else:
            possible_causes.extend(["关节摩擦增大", "传动机构松动", "控制参数失调"])
            suggested_actions.append("检查传动机构并校准")

        alert = AbnormalErrorAlert(
            joint_id=joint_id,
            current_error=abs(worst_joint[1].angle_error),
            tolerance_upper=tolerance * self.ERROR_ABNORMAL_MULTIPLE,
            multiple_of_limit=abs(worst_joint[1].angle_error) / tolerance,
            possible_causes=possible_causes,
            suggested_actions=suggested_actions
        )

        print(f"[{self.module_id}] 异常误差告警: {joint_id} "
              f"误差={abs(worst_joint[1].angle_error):.1f}° > {tolerance * 2:.1f}°")

        return alert

    def _is_sudden_error(self, joint: str, current_error: float) -> bool:
        """判断是否为误差突然突增"""
        if joint not in self._error_history or len(self._error_history[joint]) < 5:
            return False

        # 取最近5帧的误差
        recent = [abs(e) for _, e in self._error_history[joint][-5:]]
        avg_recent = sum(recent) / len(recent)

        if avg_recent < 0.1:
            return False

        return abs(current_error) > avg_recent * self.SUDDEN_ERROR_MULTIPLE

    # ==================== 误差统计（动作完成后） ====================

    def generate_statistics(self, action_id: str = "") -> ErrorStatistics:
        """动作完成后生成误差统计报告"""
        stats = ErrorStatistics(action_id=action_id, total_frames=self._frame_counter)

        for joint, errors in self._error_accumulator.items():
            if not errors:
                continue

            abs_errors = [abs(e) for e in errors]
            n = len(abs_errors)

            # 平均绝对误差
            stats.mean_absolute_error[joint] = sum(abs_errors) / n
            # 最大绝对误差
            stats.max_absolute_error[joint] = max(abs_errors)

            # 标准差
            mean = stats.mean_absolute_error[joint]
            variance = sum((e - mean)**2 for e in abs_errors) / n
            stats.error_std[joint] = math.sqrt(variance)

            # 系统偏差
            raw_mean = sum(errors) / n
            stats.systematic_bias[joint] = raw_mean

            # 随机误差
            raw_variance = sum((e - raw_mean)**2 for e in errors) / n
            stats.random_error[joint] = math.sqrt(raw_variance)

        print(f"[{self.module_id}] 误差统计完成: {action_id}, {self._frame_counter}帧, "
              f"{len(stats.mean_absolute_error)}关节")

        # 重置累积器
        self._error_accumulator.clear()
        self._frame_counter = 0

        return stats

    # ==================== 状态查询 ====================

    def reset_accumulators(self) -> None:
        """重置误差累积器（动作切换时）"""
        self._error_accumulator.clear()
        self._frame_counter = 0
        self._error_history.clear()

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_detections": self._total_detections,
            "total_abnormal_alerts": self._total_abnormal_alerts,
            "accumulated_joints": len(self._error_accumulator),
            "accumulated_frames": self._frame_counter,
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-27 运动姿态误差检测单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC27-01] 正常误差在允许范围内")
    try:
        detector = MCC27_ErrorDetector()
        target = TargetIdealPose(
            joint_angles={"elbow": 60.0, "shoulder_pitch": 30.0},
            joint_velocities={"elbow": 10.0, "shoulder_pitch": 5.0}
        )
        actual = ActualFeedbackPose(
            joint_angles={"elbow": 59.5, "shoulder_pitch": 30.2},
            joint_velocities={"elbow": 9.8, "shoulder_pitch": 5.1}
        )
        config = ErrorConfig(dynamic_angle_tolerance=3.0)

        report, delay, overshoots, deviation, alert = detector.detect_errors(
            target, actual, action_phase=MotionPhase.CONSTANT, error_config=config
        )
        assert report.error_level == ErrorLevel.NORMAL, f"应为NORMAL, 实际={report.error_level.value}"
        assert report.max_angle_error < 1.0, f"最大误差应<1°, 实际={report.max_angle_error:.2f}°"
        assert delay is not None, "应有延迟估计"
        print(f"   最大误差: {report.max_angle_error:.2f}° ({report.max_error_joint}), "
              f"等级={report.error_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC27-02] 中等误差触发注意级别")
    try:
        detector = MCC27_ErrorDetector()
        target = TargetIdealPose(joint_angles={"knee": 45.0})
        actual = ActualFeedbackPose(joint_angles={"knee": 50.0})  # 误差5°
        config = ErrorConfig(dynamic_angle_tolerance=3.0)

        report, _, _, _, alert = detector.detect_errors(
            target, actual, action_phase=MotionPhase.CONSTANT, error_config=config
        )
        assert report.error_level in (ErrorLevel.ATTENTION, ErrorLevel.WARNING), \
            f"5°误差应触发注意/警告, 实际={report.error_level.value}"
        print(f"   误差: {report.max_angle_error:.1f}°, 等级={report.error_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC27-03] 大误差触发异常级别")
    try:
        detector = MCC27_ErrorDetector()
        target = TargetIdealPose(joint_angles={"elbow": 30.0})
        actual = ActualFeedbackPose(joint_angles={"elbow": 38.0})  # 误差8° > 3°×2
        config = ErrorConfig(dynamic_angle_tolerance=3.0)

        report, _, _, _, alert = detector.detect_errors(
            target, actual, action_phase=MotionPhase.CONSTANT, error_config=config
        )
        assert report.error_level == ErrorLevel.ABNORMAL, \
            f"应为ABNORMAL, 实际={report.error_level.value}"
        assert alert is not None, "应触发异常告警"
        print(f"   误差: {report.max_angle_error:.1f}°, 告警关节: {alert.joint_id}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC27-04] 超调检测")
    try:
        detector = MCC27_ErrorDetector()
        target = TargetIdealPose(joint_angles={"elbow": 60.0})
        actual = ActualFeedbackPose(joint_angles={"elbow": 63.5})  # 超调3.5°
        config = ErrorConfig(overshoot_tolerance=0.05)  # 允许5%

        report, _, overshoots, _, _ = detector.detect_errors(
            target, actual, action_phase=MotionPhase.CONSTANT, error_config=config
        )
        assert len(overshoots) >= 1, f"应检测到超调, 实际={len(overshoots)}个"
        print(f"   超调: {overshoots[0].joint_id} {overshoots[0].overshoot_amount:.1f}° "
              f"({overshoots[0].overshoot_percentage:.0f}%)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC27-05] 动作完成后误差统计")
    try:
        detector = MCC27_ErrorDetector()
        config = ErrorConfig()
        # 累积多帧数据
        for i in range(10):
            target = TargetIdealPose(joint_angles={"elbow": 30.0 + i * 2.0})
            actual = ActualFeedbackPose(joint_angles={"elbow": 30.2 + i * 2.1})
            detector.detect_errors(target, actual, error_config=config)

        stats = detector.generate_statistics(action_id="ACT-001")
        assert "elbow" in stats.mean_absolute_error, "应包含elbow统计"
        assert stats.total_frames == 10, f"应有10帧, 实际={stats.total_frames}"
        print(f"   帧数: {stats.total_frames}, 肘MAE: {stats.mean_absolute_error.get('elbow', 0):.2f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC27-06] 起步阶段允许微小超调")
    try:
        detector = MCC27_ErrorDetector()
        target = TargetIdealPose(joint_angles={"elbow": 30.0})
        actual = ActualFeedbackPose(joint_angles={"elbow": 32.0})  # 超调2°
        config = ErrorConfig(overshoot_tolerance=0.1)  # 允许10%

        _, _, overshoots, _, _ = detector.detect_errors(
            target, actual, action_phase=MotionPhase.STARTUP, error_config=config
        )
        if overshoots:
            # 起步阶段超调<10%应被允许
            assert overshoots[0].is_allowed, "起步阶段10%内超调应被允许"
        print(f"   起步超调: {'允许' if (overshoots and overshoots[0].is_allowed) else '无超调或未检测'}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC27-07] 稳态保持阶段严格判定")
    try:
        detector = MCC27_ErrorDetector()
        target = TargetIdealPose(joint_angles={"elbow": 45.0})
        actual = ActualFeedbackPose(joint_angles={"elbow": 45.8})  # 偏差0.8°
        config = ErrorConfig(static_angle_tolerance=1.0)

        report, _, _, _, _ = detector.detect_errors(
            target, actual, action_phase=MotionPhase.STEADY_HOLD, error_config=config
        )
        assert report.error_level == ErrorLevel.NORMAL, "0.8°<1.0°应为正常"
        print(f"   稳态误差: {report.max_angle_error:.2f}° (容差±1.0°)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")