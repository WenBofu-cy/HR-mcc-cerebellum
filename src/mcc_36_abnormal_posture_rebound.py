#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-36
模块名称: 异常姿态自动回弹单元
所属分区: 六、躯体本能反射 · 应激避险 · 自我保护
核心职责: 修正非自主扭曲、意外形变、错位体态，自动回弹回归标准健康体态，
         不依赖ECC干预，但可被更高优先级反射打断
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class AbnormalPostureType(Enum):
    """异常姿态类型（5类，按spec检测顺序）"""
    JOINT_MISALIGNMENT = "joint_misalignment"         # 关节错位（偏离正常对线）
    TWIST_DEFORMITY = "twist_deformity"               # 非自主扭曲形变
    EXTERNAL_FORCE_DEFORM = "external_force_deform"   # 外力导致的形变
    SPINAL_MISALIGNMENT = "spinal_misalignment"       # 脊柱序列异常
    LIMB_SAG = "limb_sag"                             # 肢体软塌（支撑不足）


class AbnormalSeverity(Enum):
    """异常严重程度（4级）"""
    MILD = "mild"                     # 轻微偏差
    MODERATE = "moderate"             # 中度异常
    SEVERE = "severe"                 # 严重异常
    CRITICAL = "critical"             # 危险异常


class ReboundStrategy(Enum):
    """回弹策略（6种）"""
    ELASTIC_SNAP_BACK = "elastic_snap_back"           # 弹性回弹（快速恢复）
    GRADUAL_UNWIND = "gradual_unwind"                 # 渐进解旋（扭曲逐层释放）
    SEGMENT_BY_SEGMENT = "segment_by_segment"         # 逐段复位（近端→远端）
    COUNTER_ROTATION = "counter_rotation"             # 反向旋转修正
    GRAVITY_ASSISTED = "gravity_assisted"             # 重力辅助回位
    BASELINE_INTERPOLATION = "baseline_interpolation" # 基准插值回归


# ==================== 数据结构（严格对照 spec 输入输出定义）====================

@dataclass
class CurrentJointState:
    """当前关节状态（来自MCC-03直连）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_torques: Dict[str, float] = field(default_factory=dict)
    joint_temperatures: Dict[str, float] = field(default_factory=dict)
    imu_acceleration: Tuple[float, float, float] = (0.0, 0.0, -9.81)
    imu_angular_velocity: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    timestamp: float = field(default_factory=time.time)


@dataclass
class BaselinePosture:
    """基准健康体态（来自MCC-14 + MCC-54校准）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    spine_curvature: Dict[str, float] = field(default_factory=dict)
    limb_load_ratios: Dict[str, float] = field(default_factory=dict)


@dataclass
class BodyStructuralParams:
    """躯体结构参数（来自MCC-02生理边界 + MCC-54校准）"""
    joint_ranges: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    joint_coupling: Dict[str, List[str]] = field(default_factory=dict)
    segment_lengths: Dict[str, float] = field(default_factory=dict)
    joint_axes: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)


@dataclass
class AbnormalPostureReport:
    """异常姿态检测报告（输出）"""
    report_id: str = ""
    abnormal_type: AbnormalPostureType = AbnormalPostureType.JOINT_MISALIGNMENT
    severity: AbnormalSeverity = AbnormalSeverity.MILD
    affected_joints: List[str] = field(default_factory=list)
    deviation_angles: Dict[str, float] = field(default_factory=dict)
    external_force_estimate: Optional[Tuple[float, float, float]] = None
    root_cause: str = ""
    requires_immediate_action: bool = False
    timestamp: float = field(default_factory=time.time)


@dataclass
class ReboundTrajectory:
    """回弹轨迹（输出）"""
    trajectory_id: str = ""
    strategy: ReboundStrategy = ReboundStrategy.BASELINE_INTERPOLATION
    joint_waypoints: Dict[str, List[float]] = field(default_factory=dict)
    timing_sequence: List[float] = field(default_factory=list)
    velocity_profiles: Dict[str, List[float]] = field(default_factory=dict)
    total_duration_ms: float = 0.0
    is_interruptible: bool = True


@dataclass
class ReboundSafetyCheck:
    """回弹安全检查（输出）"""
    check_id: str = ""
    joint_torque_warnings: Dict[str, float] = field(default_factory=dict)
    joint_temperature_warnings: Dict[str, float] = field(default_factory=dict)
    speed_limit_violations: List[str] = field(default_factory=list)
    is_safe_to_rebound: bool = True


@dataclass
class ReboundHistoryEntry:
    """回弹历史记录（输出，用于趋势分析）"""
    entry_id: str = ""
    abnormal_type: AbnormalPostureType = AbnormalPostureType.JOINT_MISALIGNMENT
    severity: AbnormalSeverity = AbnormalSeverity.MILD
    strategy_used: ReboundStrategy = ReboundStrategy.BASELINE_INTERPOLATION
    duration_ms: float = 0.0
    success: bool = True
    residual_deviation_deg: float = 0.0
    timestamp: float = field(default_factory=time.time)


# ==================== 检测阈值 ====================

JOINT_MISALIGNMENT_MILD_DEG = 5.0
JOINT_MISALIGNMENT_MODERATE_DEG = 12.0
JOINT_MISALIGNMENT_SEVERE_DEG = 25.0
JOINT_MISALIGNMENT_CRITICAL_DEG = 40.0

TWIST_SEQUENCE_THRESHOLD = 3
TWIST_TOTAL_ANGLE_THRESHOLD = 30.0

EXTERNAL_FORCE_ACCEL_THRESHOLD = 2.0          # m/s²
EXTERNAL_FORCE_TORQUE_THRESHOLD = 5.0         # Nm

SPINE_DEVIATION_DEG = 8.0

LIMB_SAG_ANGULAR_VELOCITY = 15.0              # °/s
LIMB_SAG_DEVIATION_THRESHOLD = 10.0           # °

MAX_REBOUND_VELOCITY_DEG_S = 60.0
SAFE_REBOUND_VELOCITY_DEG_S = 30.0

REBOUND_COMPLETE_DEVIATION_DEG = 1.5
MAX_REBOUND_RETRIES = 3

TEMPERATURE_BLOCK_THRESHOLD_C = 65.0
TORQUE_BLOCK_THRESHOLD_NM = 30.0


# ==================== 主类定义 ====================

class MCC36_AbnormalPostureRebound:
    """
    MCC-36 异常姿态自动回弹单元

    负责:
    1. 按顺序检测5类异常：关节错位→扭曲形变→外力形变→脊柱序列→肢体软塌
    2. 区分自主运动（不干预）与非自主形变（需修正）
    3. 评估严重程度，规划6种回弹策略之一
    4. 执行回弹前做安全检查（温度/力矩/速度）
    5. 回弹完成后验证是否回归基准
    6. 异常事件记录与趋势分析
    """

    def __init__(self):
        self.module_id = "MCC-36"

        self._baseline: Optional[BaselinePosture] = None
        self._structural_params: Optional[BodyStructuralParams] = None

        self._active_rebound: Optional[ReboundTrajectory] = None
        self._rebound_history: List[ReboundHistoryEntry] = []
        self._retry_counts: Dict[str, int] = {}

        self._total_abnormal_detected = 0
        self._total_rebounds_executed = 0
        self._total_rebounds_failed = 0

        print(f"[{self.module_id}] 异常姿态自动回弹单元初始化完成")

    # ==================== 检测主接口（严格按 spec 9步处理流程）====================

    def detect_and_rebound(
        self,
        current_state: CurrentJointState,
        baseline: Optional[BaselinePosture] = None,
        structural_params: Optional[BodyStructuralParams] = None,
        is_voluntary_movement: bool = False,
        active_reflex_priority: int = 99,
        gravity_vector: Tuple[float, float, float] = (0.0, 0.0, -9.81)
    ) -> Tuple[Optional[AbnormalPostureReport], Optional[ReboundTrajectory], ReboundSafetyCheck]:
        """
        检测异常姿态并规划回弹

        处理流程（按spec顺序）:
        1. 更新基准体态和结构参数
        2. 自主运动检查 → 是则跳过
        3. 高优先级反射检查（0-1）→ 是则跳过
        4. 关节错位检测
        5. 扭曲形变检测
        6. 外力形变检测
        7. 脊柱序列异常检测
        8. 肢体软塌检测
        9. 选最严重异常→评估严重度→选回弹策略→安全检查

        Args:
            current_state: 当前关节状态
            baseline: 基准健康体态
            structural_params: 躯体结构参数
            is_voluntary_movement: 是否自主运动
            active_reflex_priority: 当前活跃反射优先级（0最高）
            gravity_vector: 重力向量

        Returns:
            (异常检测报告, 回弹轨迹, 安全检查)
        """
        # 1. 更新基准
        if baseline:
            self._baseline = baseline
        if structural_params:
            self._structural_params = structural_params

        # 2. 自主运动不干预
        if is_voluntary_movement:
            return None, None, ReboundSafetyCheck(check_id="SKIP-VOLUNTARY", is_safe_to_rebound=False)

        # 3. 高优先级反射不打断（0或1）
        if active_reflex_priority <= 1:
            return None, None, ReboundSafetyCheck(check_id="SKIP-REFLEX", is_safe_to_rebound=False)

        # 4-8. 按顺序检测5类异常
        abnormalities: List[AbnormalPostureReport] = []

        misalignment = self._detect_joint_misalignment(current_state)
        if misalignment:
            abnormalities.append(misalignment)

        twist = self._detect_twist_deformity(current_state)
        if twist:
            abnormalities.append(twist)

        force_deform = self._detect_external_force_deform(current_state, gravity_vector)
        if force_deform:
            abnormalities.append(force_deform)

        spine = self._detect_spinal_misalignment(current_state)
        if spine:
            abnormalities.append(spine)

        sag = self._detect_limb_sag(current_state)
        if sag:
            abnormalities.append(sag)

        # 无异常
        if not abnormalities:
            return None, None, ReboundSafetyCheck(check_id="ALL-CLEAR", is_safe_to_rebound=False)

        self._total_abnormal_detected += 1

        # 9. 取最严重异常
        report = self._select_worst(abnormalities)

        # 评估严重度
        report.severity = self._assess_severity(report)

        # 安全检查
        safety = self._check_rebound_safety(current_state, report)
        if not safety.is_safe_to_rebound:
            return report, None, safety

        # 选回弹策略
        strategy = self._select_strategy(report.abnormal_type, report.severity)

        # 规划回弹轨迹
        trajectory = self._plan_trajectory(report, current_state, strategy)
        self._active_rebound = trajectory
        self._total_rebounds_executed += 1

        print(f"[{self.module_id}] 异常检测: {report.abnormal_type.value} | "
              f"严重度={report.severity.value}, 策略={strategy.value}")

        return report, trajectory, safety

    # ==================== 五类异常检测 ====================

    def _detect_joint_misalignment(self, state: CurrentJointState) -> Optional[AbnormalPostureReport]:
        """4. 检测关节错位（偏离基准角度）"""
        if not self._baseline:
            return None

        deviations = {}
        affected = []
        max_dev = 0.0

        for joint, current in state.joint_angles.items():
            if joint in self._baseline.joint_angles:
                baseline_angle = self._baseline.joint_angles[joint]
                dev = abs(current - baseline_angle)
                if dev > JOINT_MISALIGNMENT_MILD_DEG:
                    deviations[joint] = dev
                    affected.append(joint)
                    max_dev = max(max_dev, dev)

        if not affected:
            return None

        return AbnormalPostureReport(
            report_id=f"ABN-{uuid.uuid4().hex[:6]}",
            abnormal_type=AbnormalPostureType.JOINT_MISALIGNMENT,
            severity=AbnormalSeverity.MILD,
            affected_joints=affected,
            deviation_angles=deviations,
            root_cause="unknown_force_or_control_error"
        )

    def _detect_twist_deformity(self, state: CurrentJointState) -> Optional[AbnormalPostureReport]:
        """5. 检测非自主扭曲形变"""
        rotation_joints = [
            j for j in state.joint_angles
            if "rotation" in j.lower() or "twist" in j.lower() or "pronation" in j.lower()
        ]

        if len(rotation_joints) < TWIST_SEQUENCE_THRESHOLD:
            return None

        positive = sum(1 for j in rotation_joints if state.joint_angles.get(j, 0) > 0)
        negative = len(rotation_joints) - positive

        if positive >= TWIST_SEQUENCE_THRESHOLD or negative >= TWIST_SEQUENCE_THRESHOLD:
            total_twist = sum(abs(state.joint_angles.get(j, 0)) for j in rotation_joints)
            if total_twist > TWIST_TOTAL_ANGLE_THRESHOLD:
                return AbnormalPostureReport(
                    report_id=f"ABN-{uuid.uuid4().hex[:6]}",
                    abnormal_type=AbnormalPostureType.TWIST_DEFORMITY,
                    severity=AbnormalSeverity.MODERATE,
                    affected_joints=rotation_joints,
                    deviation_angles={j: state.joint_angles[j] for j in rotation_joints},
                    root_cause="non_voluntary_torsion"
                )

        return None

    def _detect_external_force_deform(
        self, state: CurrentJointState, gravity: Tuple[float, float, float]
    ) -> Optional[AbnormalPostureReport]:
        """6. 检测外力导致的形变"""
        ax, ay, az = state.imu_acceleration
        gx, gy, gz = gravity
        non_g = math.sqrt((ax - gx)**2 + (ay - gy)**2 + (az - gz)**2)

        if non_g < EXTERNAL_FORCE_ACCEL_THRESHOLD:
            return None

        affected = [j for j, t in state.joint_torques.items() if abs(t) > EXTERNAL_FORCE_TORQUE_THRESHOLD]
        if not affected:
            return None

        return AbnormalPostureReport(
            report_id=f"ABN-{uuid.uuid4().hex[:6]}",
            abnormal_type=AbnormalPostureType.EXTERNAL_FORCE_DEFORM,
            severity=AbnormalSeverity.SEVERE,
            affected_joints=affected,
            external_force_estimate=(ax - gx, ay - gy, az - gz),
            root_cause="unexpected_external_force",
            requires_immediate_action=True
        )

    def _detect_spinal_misalignment(self, state: CurrentJointState) -> Optional[AbnormalPostureReport]:
        """7. 检测脊柱序列异常"""
        spine_joints = [
            j for j in state.joint_angles
            if "spine" in j.lower() or "lumbar" in j.lower()
            or "thoracic" in j.lower() or "cervical" in j.lower()
        ]

        if not spine_joints or not self._baseline:
            return None

        deviations = {}
        for joint in spine_joints:
            if joint in self._baseline.joint_angles:
                dev = abs(state.joint_angles[joint] - self._baseline.joint_angles[joint])
                if dev > SPINE_DEVIATION_DEG:
                    deviations[joint] = dev

        if not deviations:
            return None

        return AbnormalPostureReport(
            report_id=f"ABN-{uuid.uuid4().hex[:6]}",
            abnormal_type=AbnormalPostureType.SPINAL_MISALIGNMENT,
            severity=AbnormalSeverity.MODERATE,
            affected_joints=list(deviations.keys()),
            deviation_angles=deviations,
            root_cause="postural_collapse_or_external_force"
        )

    def _detect_limb_sag(self, state: CurrentJointState) -> Optional[AbnormalPostureReport]:
        """8. 检测肢体软塌"""
        if not self._baseline:
            return None

        limb_endpoints = ["wrist", "elbow", "ankle", "knee"]
        sag_joints = []
        deviations = {}

        for joint in state.joint_angles:
            if any(ep in joint.lower() for ep in limb_endpoints):
                velocity = abs(state.joint_velocities.get(joint, 0))
                if velocity > LIMB_SAG_ANGULAR_VELOCITY:
                    if joint in self._baseline.joint_angles:
                        dev = abs(state.joint_angles[joint] - self._baseline.joint_angles[joint])
                        if dev > LIMB_SAG_DEVIATION_THRESHOLD:
                            sag_joints.append(joint)
                            deviations[joint] = dev

        if not sag_joints:
            return None

        return AbnormalPostureReport(
            report_id=f"ABN-{uuid.uuid4().hex[:6]}",
            abnormal_type=AbnormalPostureType.LIMB_SAG,
            severity=AbnormalSeverity.SEVERE,
            affected_joints=sag_joints,
            deviation_angles=deviations,
            root_cause="loss_of_muscle_tone_or_power_loss",
            requires_immediate_action=True
        )

    # ==================== 严重度评估 ====================

    def _select_worst(self, abnormalities: List[AbnormalPostureReport]) -> AbnormalPostureReport:
        """选出最严重的异常"""
        severity_order = {
            AbnormalSeverity.MILD: 0,
            AbnormalSeverity.MODERATE: 1,
            AbnormalSeverity.SEVERE: 2,
            AbnormalSeverity.CRITICAL: 3,
        }
        worst = abnormalities[0]
        for a in abnormalities[1:]:
            if severity_order[a.severity] > severity_order[worst.severity]:
                worst = a
            elif severity_order[a.severity] == severity_order[worst.severity]:
                if len(a.affected_joints) > len(worst.affected_joints):
                    worst = a
        return worst

    def _assess_severity(self, report: AbnormalPostureReport) -> AbnormalSeverity:
        """根据偏差幅度评估严重度"""
        if not report.deviation_angles:
            return AbnormalSeverity.MILD

        max_dev = max(report.deviation_angles.values())

        if max_dev > JOINT_MISALIGNMENT_CRITICAL_DEG:
            return AbnormalSeverity.CRITICAL
        elif max_dev > JOINT_MISALIGNMENT_SEVERE_DEG:
            return AbnormalSeverity.SEVERE
        elif max_dev > JOINT_MISALIGNMENT_MODERATE_DEG:
            return AbnormalSeverity.MODERATE
        else:
            return AbnormalSeverity.MILD

    # ==================== 回弹策略选择 ====================

    def _select_strategy(
        self, abnormal_type: AbnormalPostureType, severity: AbnormalSeverity
    ) -> ReboundStrategy:
        """根据异常类型和严重度选择回弹策略"""
        if abnormal_type == AbnormalPostureType.TWIST_DEFORMITY:
            return ReboundStrategy.COUNTER_ROTATION
        elif abnormal_type == AbnormalPostureType.LIMB_SAG:
            return ReboundStrategy.GRAVITY_ASSISTED
        elif abnormal_type == AbnormalPostureType.EXTERNAL_FORCE_DEFORM:
            return ReboundStrategy.ELASTIC_SNAP_BACK
        elif severity in (AbnormalSeverity.CRITICAL, AbnormalSeverity.SEVERE):
            return ReboundStrategy.SEGMENT_BY_SEGMENT
        else:
            return ReboundStrategy.BASELINE_INTERPOLATION

    # ==================== 回弹轨迹规划 ====================

    def _plan_trajectory(
        self,
        report: AbnormalPostureReport,
        state: CurrentJointState,
        strategy: ReboundStrategy
    ) -> ReboundTrajectory:
        """规划回弹轨迹"""
        trajectory_id = f"RBD-{uuid.uuid4().hex[:6]}"
        joint_waypoints = {}
        velocity_profiles = {}
        timing = []
        total_duration = 0.0

        for joint in report.affected_joints:
            if joint not in state.joint_angles:
                continue

            current = state.joint_angles[joint]
            target = self._baseline.joint_angles.get(joint, current) if self._baseline else current

            if abs(current - target) < REBOUND_COMPLETE_DEVIATION_DEG:
                continue

            if strategy == ReboundStrategy.ELASTIC_SNAP_BACK:
                mid = current + (target - current) * 0.7
                joint_waypoints[joint] = [current, mid, target]
                velocity_profiles[joint] = [SAFE_REBOUND_VELOCITY_DEG_S, MAX_REBOUND_VELOCITY_DEG_S]
                dur = abs(target - current) / SAFE_REBOUND_VELOCITY_DEG_S * 1000
            elif strategy == ReboundStrategy.SEGMENT_BY_SEGMENT:
                p1 = current + (target - current) * 0.33
                p2 = current + (target - current) * 0.66
                joint_waypoints[joint] = [current, p1, p2, target]
                velocity_profiles[joint] = [SAFE_REBOUND_VELOCITY_DEG_S * 0.5] * 3
                dur = abs(target - current) / (SAFE_REBOUND_VELOCITY_DEG_S * 0.5) * 1000
            elif strategy == ReboundStrategy.GRAVITY_ASSISTED:
                joint_waypoints[joint] = [current, target]
                velocity_profiles[joint] = [SAFE_REBOUND_VELOCITY_DEG_S * 0.3]
                dur = abs(target - current) / (SAFE_REBOUND_VELOCITY_DEG_S * 0.3) * 1000
            else:
                joint_waypoints[joint] = [current, target]
                velocity_profiles[joint] = [SAFE_REBOUND_VELOCITY_DEG_S]
                dur = abs(target - current) / SAFE_REBOUND_VELOCITY_DEG_S * 1000

            timing.append(dur)
            total_duration = max(total_duration, dur)

        return ReboundTrajectory(
            trajectory_id=trajectory_id,
            strategy=strategy,
            joint_waypoints=joint_waypoints,
            timing_sequence=timing,
            velocity_profiles=velocity_profiles,
            total_duration_ms=total_duration,
            is_interruptible=(report.severity != AbnormalSeverity.CRITICAL)
        )

    # ==================== 安全检查 ====================

    def _check_rebound_safety(
        self, state: CurrentJointState, report: AbnormalPostureReport
    ) -> ReboundSafetyCheck:
        """回弹前安全检查"""
        check_id = f"SAF-{uuid.uuid4().hex[:6]}"
        torque_warnings = {}
        temp_warnings = {}
        speed_violations = []
        is_safe = True

        for joint in report.affected_joints:
            if joint in state.joint_torques and abs(state.joint_torques[joint]) > TORQUE_BLOCK_THRESHOLD_NM:
                torque_warnings[joint] = abs(state.joint_torques[joint])
                is_safe = False

            if joint in state.joint_temperatures and state.joint_temperatures[joint] > TEMPERATURE_BLOCK_THRESHOLD_C:
                temp_warnings[joint] = state.joint_temperatures[joint]
                is_safe = False

            if joint in state.joint_velocities and abs(state.joint_velocities[joint]) > MAX_REBOUND_VELOCITY_DEG_S:
                speed_violations.append(joint)
                is_safe = False

        return ReboundSafetyCheck(
            check_id=check_id,
            joint_torque_warnings=torque_warnings,
            joint_temperature_warnings=temp_warnings,
            speed_limit_violations=speed_violations,
            is_safe_to_rebound=is_safe
        )

    # ==================== 回弹验证 ====================

    def verify_rebound(
        self, current_state: CurrentJointState, trajectory: ReboundTrajectory
    ) -> Tuple[bool, float, List[str]]:
        """验证回弹是否完成"""
        incomplete = []
        total_dev = 0.0
        count = 0

        for joint, waypoints in trajectory.joint_waypoints.items():
            if not waypoints:
                continue
            target = waypoints[-1]
            current = current_state.joint_angles.get(joint, target)
            dev = abs(current - target)
            total_dev += dev
            count += 1
            if dev > REBOUND_COMPLETE_DEVIATION_DEG:
                incomplete.append(joint)

        avg_dev = total_dev / max(count, 1)

        if not incomplete:
            return True, avg_dev, []

        # 重试逻辑
        tid = trajectory.trajectory_id
        self._retry_counts[tid] = self._retry_counts.get(tid, 0) + 1
        if self._retry_counts[tid] > MAX_REBOUND_RETRIES:
            self._total_rebounds_failed += 1
            return True, avg_dev, incomplete

        return False, avg_dev, incomplete

    # ==================== 历史记录 ====================

    def record_history(
        self,
        report: AbnormalPostureReport,
        trajectory: ReboundTrajectory,
        duration_ms: float,
        success: bool,
        residual: float
    ) -> None:
        """记录回弹历史"""
        entry = ReboundHistoryEntry(
            entry_id=f"HST-{uuid.uuid4().hex[:6]}",
            abnormal_type=report.abnormal_type,
            severity=report.severity,
            strategy_used=trajectory.strategy,
            duration_ms=duration_ms,
            success=success,
            residual_deviation_deg=residual
        )
        self._rebound_history.append(entry)
        if len(self._rebound_history) > 50:
            self._rebound_history = self._rebound_history[-50:]

    # ==================== 状态查询 ====================

    def set_baseline(self, baseline: BaselinePosture) -> None:
        self._baseline = baseline

    def get_active_rebound(self) -> Optional[ReboundTrajectory]:
        return self._active_rebound

    def get_history(self) -> List[ReboundHistoryEntry]:
        return self._rebound_history[-20:] if self._rebound_history else []

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_abnormal_detected": self._total_abnormal_detected,
            "total_rebounds_executed": self._total_rebounds_executed,
            "total_rebounds_failed": self._total_rebounds_failed,
            "active_rebound": self._active_rebound.trajectory_id if self._active_rebound else None,
            "history_size": len(self._rebound_history),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-36 异常姿态自动回弹单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    baseline = BaselinePosture(
        joint_angles={
            "shoulder_flexion": 30.0, "elbow_flexion": 90.0,
            "spine_flexion": 0.0, "knee_flexion": 5.0,
            "hip_flexion": 0.0, "neck_rotation": 0.0
        },
        spine_curvature={"spine_flexion": 0.0}
    )

    print("\n[TC36-01] 正常姿态→无异常")
    try:
        rebounder = MCC36_AbnormalPostureRebound()
        rebounder.set_baseline(baseline)
        state = CurrentJointState(
            joint_angles={"shoulder_flexion": 30.0, "elbow_flexion": 90.0}
        )
        report, trajectory, safety = rebounder.detect_and_rebound(state)
        assert report is None, f"正常姿态不应触发, 实际={report}"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC36-02] 关节错位→检测到异常并规划回弹")
    try:
        rebounder = MCC36_AbnormalPostureRebound()
        rebounder.set_baseline(baseline)
        state = CurrentJointState(
            joint_angles={"shoulder_flexion": -10.0, "elbow_flexion": 170.0},
            joint_velocities={"shoulder_flexion": 0.0, "elbow_flexion": 0.0},
            joint_torques={"shoulder_flexion": 2.0, "elbow_flexion": 2.0},
            joint_temperatures={"shoulder_flexion": 35.0, "elbow_flexion": 35.0}
        )
        report, trajectory, safety = rebounder.detect_and_rebound(state)
        assert report is not None, "应检测到异常"
        assert report.abnormal_type == AbnormalPostureType.JOINT_MISALIGNMENT
        assert trajectory is not None, "应规划回弹轨迹"
        assert trajectory.strategy is not None
        print(f"   异常: {report.abnormal_type.value}, 严重度={report.severity.value}, "
              f"策略={trajectory.strategy.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC36-03] 外力形变→检测到外力导致的异常")
    try:
        rebounder = MCC36_AbnormalPostureRebound()
        rebounder.set_baseline(baseline)
        state = CurrentJointState(
            joint_angles={"shoulder_flexion": 45.0},
            joint_velocities={"shoulder_flexion": 20.0},
            joint_torques={"shoulder_flexion": 12.0},
            imu_acceleration=(0.0, 3.0, -9.81)
        )
        report, trajectory, safety = rebounder.detect_and_rebound(state)
        assert report is not None, "应检测到异常"
        print(f"   异常: {report.abnormal_type.value}, 外力估计={report.external_force_estimate}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC36-04] 自主运动→不干预")
    try:
        rebounder = MCC36_AbnormalPostureRebound()
        rebounder.set_baseline(baseline)
        state = CurrentJointState(joint_angles={"shoulder_flexion": -10.0})
        report, trajectory, safety = rebounder.detect_and_rebound(state, is_voluntary_movement=True)
        assert report is None, "自主运动不应干预"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC36-05] 关节温度过高→安全检查不通过")
    try:
        rebounder = MCC36_AbnormalPostureRebound()
        rebounder.set_baseline(baseline)
        state = CurrentJointState(
            joint_angles={"shoulder_flexion": -10.0},
            joint_velocities={"shoulder_flexion": 0.0},
            joint_torques={"shoulder_flexion": 2.0},
            joint_temperatures={"shoulder_flexion": 70.0}
        )
        report, trajectory, safety = rebounder.detect_and_rebound(state)
        assert report is not None, "应检测到异常"
        assert not safety.is_safe_to_rebound, "高温应阻止回弹"
        assert len(safety.joint_temperature_warnings) > 0
        print(f"   安全拦截: 关节温度={safety.joint_temperature_warnings}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC36-06] 回弹完成验证→偏差小于阈值判定完成")
    try:
        rebounder = MCC36_AbnormalPostureRebound()
        rebounder.set_baseline(baseline)
        trajectory = ReboundTrajectory(
            trajectory_id="TEST-RBD",
            strategy=ReboundStrategy.BASELINE_INTERPOLATION,
            joint_waypoints={"elbow_flexion": [170.0, 90.0]}
        )
        state = CurrentJointState(joint_angles={"elbow_flexion": 90.8})  # 偏差0.8°<1.5°
        complete, avg_dev, incomplete = rebounder.verify_rebound(state, trajectory)
        assert complete, f"偏差0.8°应判定完成, 实际={complete}"
        print(f"   完成: {complete}, 残余偏差: {avg_dev:.2f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")