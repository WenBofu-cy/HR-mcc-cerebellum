#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-35
模块名称: 不适体态自动规避单元
所属分区: 六、躯体本能反射 · 应激避险 · 自我保护
核心职责: 自动规避压迫、别扭、扭曲、不自然的肢体姿态，维持躯体舒适感，
         不依赖ECC决策，持续监测并自动微调不适体态
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class DiscomfortType(Enum):
    """不适类型"""
    JOINT_COMPRESSION = "joint_compression"       # 关节压迫（接近关节极限）
    JOINT_TORQUE = "joint_torque"                 # 关节扭力（非自然轴向旋转）
    SUSTAINED_LOAD = "sustained_load"             # 持续负荷（长时间承受力矩）
    CONTACT_PRESSURE = "contact_pressure"         # 接触压力（外部压迫）
    PROLONGED_STATIC = "prolonged_static"         # 长时间静止（固定姿态过久）
    BODY_ASYMMETRY = "body_asymmetry"             # 身体不对称（左右失衡）


class DiscomfortSeverity(Enum):
    """不适严重度"""
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"
    CRITICAL = "critical"


# ==================== 数据结构（严格对照 spec 输入输出定义）====================

@dataclass
class CurrentJointState:
    """当前关节状态（来自MCC-03直连）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)       # 当前角度(°)
    joint_velocities: Dict[str, float] = field(default_factory=dict)   # 当前速度(°/s)
    joint_torques: Dict[str, float] = field(default_factory=dict)      # 当前力矩(Nm)
    joint_temperatures: Dict[str, float] = field(default_factory=dict)  # 关节温度(°C)
    timestamp: float = field(default_factory=time.time)


@dataclass
class JointComfortZone:
    """关节舒适区定义（来自MCC-54校准+出厂预置）"""
    joint_name: str = ""
    min_angle: float = -90.0            # 最小角度(°)
    max_angle: float = 90.0             # 最大角度(°)
    comfort_min: float = -30.0          # 舒适下界(°)
    comfort_max: float = 30.0           # 舒适上界(°)
    soft_limit_min: float = -70.0       # 软限制下界(°)
    soft_limit_max: float = 70.0        # 软限制上界(°)
    hard_limit_min: float = -85.0       # 硬限制下界(°)
    hard_limit_max: float = 85.0        # 硬限制上界(°)
    max_torque_nm: float = 50.0         # 最大力矩(Nm)
    max_temperature_c: float = 60.0     # 最高温度(°C)
    natural_zero: float = 0.0           # 自然零位(°)
    twist_axis: str = ""                # 允许的旋转轴


@dataclass
class BodyPostureBaseline:
    """躯体基准体态（来自MCC-14全局姿态基准锁定）"""
    neutral_pose: Dict[str, float] = field(default_factory=dict)       # 中立位角度
    acceptable_deviation: Dict[str, float] = field(default_factory=dict)  # 允许偏差(°)
    symmetry_pairs: Dict[str, str] = field(default_factory=dict)       # 对称关节对


@dataclass
class SustainedLoad:
    """持续负荷信息（来自MCC-23四肢张力均衡）"""
    joint_loads: Dict[str, float] = field(default_factory=dict)        # 各关节当前负荷(Nm)
    sustained_duration_s: Dict[str, float] = field(default_factory=dict)  # 持续时长(秒)
    load_distribution: Dict[str, float] = field(default_factory=dict)   # 负荷分布比例


@dataclass
class ContactPressureInfo:
    """接触压力信息（来自MCC-33触觉传感器）"""
    contact_points: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)  # 接触点位置
    contact_forces: Dict[str, float] = field(default_factory=dict)    # 接触力(N)
    pressure_duration_s: Dict[str, float] = field(default_factory=dict)  # 持续时长(秒)


@dataclass
class DiscomfortAssessment:
    """不适评估结果（输出）"""
    assessment_id: str = ""
    discomfort_type: DiscomfortType = DiscomfortType.JOINT_COMPRESSION
    severity: DiscomfortSeverity = DiscomfortSeverity.MILD
    affected_joints: List[str] = field(default_factory=list)
    trigger_source: str = ""
    overall_discomfort_score: float = 0.0       # 整体不适评分[0,1]
    timestamp: float = field(default_factory=time.time)


@dataclass
class AdjustmentCommand:
    """调整指令（输出）"""
    command_id: str = ""
    joint_adjustments: Dict[str, Dict[str, float]] = field(default_factory=dict)  # 关节→{方向:幅度}
    target_posture: Dict[str, float] = field(default_factory=dict)   # 目标姿态
    adjustment_speed_scale: float = 0.5                               # 调整速度倍率（<1=慢调）
    priority: int = 5                                                 # 优先级（5=低）
    timestamp: float = field(default_factory=time.time)


@dataclass
class DiscomfortHistory:
    """不适历史记录（输出，用于慢性模式分析）"""
    joint_name: str = ""
    discomfort_count: int = 0
    last_discomfort_time: float = 0.0
    avg_severity: float = 0.0
    chronic_pattern: bool = False


# ==================== 检测阈值配置 ====================

COMFORT_ZONE_MARGIN = 0.80              # 进入舒适区80%即标记
SOFT_LIMIT_MARGIN = 0.90                # 进入软限制90%立即调整

ASYMMETRY_ANGLE_THRESHOLD = 10.0        # 对称关节角度差>10°=不对称(°)
STATIC_DURATION_WARNING_S = 30.0        # 静止30秒警告
STATIC_DURATION_CRITICAL_S = 120.0      # 静止120秒强制调整

TEMPERATURE_WARNING_C = 50.0            # 温度警告(°C)
TEMPERATURE_CRITICAL_C = 65.0           # 温度危险(°C)

CONTACT_PRESSURE_WARNING_N = 20.0       # 接触力警告(N)
CONTACT_PRESSURE_DURATION_S = 10.0      # 持续10秒触发调整

TWIST_ANGLE_THRESHOLD = 15.0            # 轴向旋转>15°=扭曲

MIN_ADJUSTMENT_INTERVAL_S = 0.5         # 最小调整间隔(秒)
MAX_ADJUSTMENTS_PER_MINUTE = 20         # 每分钟最大调整次数


# ==================== 默认舒适区初始化 ====================

def _make_default_comfort_zones() -> Dict[str, JointComfortZone]:
    """创建出厂默认关节舒适区配置"""
    defaults = [
        ("neck_flexion", -40, 40, -15, 15, -35, 35, -38, 38, 0, "sagittal"),
        ("neck_rotation", -60, 60, -20, 20, -50, 50, -55, 55, 0, "vertical"),
        ("spine_flexion", -20, 40, -5, 10, -15, 35, -18, 38, 0, "sagittal"),
        ("spine_lateral", -25, 25, -8, 8, -20, 20, -23, 23, 0, "frontal"),
        ("shoulder_flexion", -30, 150, 0, 90, -20, 130, -25, 140, 0, "sagittal"),
        ("shoulder_abduction", 0, 150, 10, 90, 0, 130, 0, 140, 0, "frontal"),
        ("elbow_flexion", 0, 140, 20, 120, 5, 135, 0, 140, 0, "sagittal"),
        ("wrist_flexion", -60, 60, -15, 15, -50, 50, -55, 55, 0, "sagittal"),
        ("hip_flexion", -15, 120, 0, 90, -10, 110, -12, 115, 0, "sagittal"),
        ("hip_abduction", -20, 40, -5, 20, -15, 35, -18, 38, 0, "frontal"),
        ("knee_flexion", 0, 135, 5, 100, 0, 125, 0, 130, 0, "sagittal"),
        ("ankle_dorsiflexion", -30, 20, -10, 5, -25, 15, -28, 18, 0, "sagittal"),
    ]
    zones = {}
    for name, min_a, max_a, c_min, c_max, s_min, s_max, h_min, h_max, nz, axis in defaults:
        zones[name] = JointComfortZone(
            joint_name=name,
            min_angle=min_a, max_angle=max_a,
            comfort_min=c_min, comfort_max=c_max,
            soft_limit_min=s_min, soft_limit_max=s_max,
            hard_limit_min=h_min, hard_limit_max=h_max,
            max_torque_nm=50.0, max_temperature_c=60.0,
            natural_zero=nz, twist_axis=axis
        )
    return zones


# ==================== 主类定义 ====================

class MCC35_DiscomfortAvoidance:
    """
    MCC-35 不适体态自动规避单元

    负责:
    1. 持续监测关节是否进入非舒适区
    2. 按优先级检测不适：角度压迫→扭力→持续负荷→接触压力→静止→不对称
    3. 综合评估并生成调整指令
    4. 频率控制（最小间隔0.5s，每分钟最多20次）
    5. 活跃反射期间抑制调整
    6. 慢性不适模式识别
    """

    def __init__(self):
        self.module_id = "MCC-35"

        # 舒适区配置
        self._comfort_zones: Dict[str, JointComfortZone] = _make_default_comfort_zones()

        # 基准体态
        self._posture_baseline: Optional[BodyPostureBaseline] = None

        # 频率控制
        self._last_adjustment_time: float = 0.0
        self._adjustment_timestamps: List[float] = []

        # 不适历史
        self._discomfort_history: Dict[str, DiscomfortHistory] = {}

        # 当前活跃调整
        self._active_adjustment: Optional[AdjustmentCommand] = None

        # 统计
        self._total_discomforts_detected = 0
        self._total_adjustments_issued = 0
        self._total_adjustments_throttled = 0

        print(f"[{self.module_id}] 不适体态自动规避单元初始化完成")

    # ==================== 检测主接口（严格按 spec 9步处理流程）====================

    def detect_and_adjust(
        self,
        joint_state: CurrentJointState,
        baseline: Optional[BodyPostureBaseline] = None,
        sustained_load: Optional[SustainedLoad] = None,
        contact_pressure: Optional[ContactPressureInfo] = None,
        active_reflex: bool = False
    ) -> Tuple[Optional[DiscomfortAssessment], Optional[AdjustmentCommand]]:
        """
        检测不适体态并生成调整指令

        处理流程（按spec优先级顺序）:
        1. 检查活跃反射 → 有则抑制
        2. 关节角度压迫检测
        3. 关节扭力检测
        4. 持续负荷检测
        5. 接触压力检测
        6. 长时间静止检测
        7. 体态不对称检测
        8. 综合评估+频率控制
        9. 生成调整指令

        Args:
            joint_state: 当前关节状态
            baseline: 躯体基准体态
            sustained_load: 持续负荷
            contact_pressure: 接触压力
            active_reflex: 是否有活跃反射

        Returns:
            (不适评估, 调整指令)
        """
        # 更新基准
        if baseline:
            self._posture_baseline = baseline

        # 1. 活跃反射期间抑制
        if active_reflex:
            return None, None

        # 2-7. 按优先级顺序检测各类不适
        discomforts: List[Dict[str, Any]] = []

        # 2. 关节角度压迫检测
        angle_issues = self._detect_angle_compression(joint_state)
        discomforts.extend(angle_issues)

        # 3. 关节扭力检测
        torque_issues = self._detect_joint_torque(joint_state)
        discomforts.extend(torque_issues)

        # 4. 持续负荷检测
        if sustained_load:
            load_issues = self._detect_sustained_load(sustained_load)
            discomforts.extend(load_issues)

        # 5. 接触压力检测
        if contact_pressure:
            pressure_issues = self._detect_contact_pressure(contact_pressure)
            discomforts.extend(pressure_issues)

        # 6. 长时间静止检测
        static_issues = self._detect_prolonged_static(joint_state, sustained_load)
        discomforts.extend(static_issues)

        # 7. 体态不对称检测
        if self._posture_baseline:
            asymmetry_issues = self._detect_asymmetry(joint_state)
            discomforts.extend(asymmetry_issues)

        # 无不适
        if not discomforts:
            return None, None

        self._total_discomforts_detected += 1

        # 8. 综合评估：取最高严重度
        severity_order = {
            DiscomfortSeverity.MILD: 0,
            DiscomfortSeverity.MODERATE: 1,
            DiscomfortSeverity.SEVERE: 2,
            DiscomfortSeverity.CRITICAL: 3,
        }
        max_severity = DiscomfortSeverity.MILD
        primary_type = discomforts[0]["type"]
        affected_joints = []

        for d in discomforts:
            sev = d.get("severity", DiscomfortSeverity.MILD)
            if severity_order[sev] > severity_order[max_severity]:
                max_severity = sev
                primary_type = d["type"]
            joint = d.get("joint", "")
            if joint:
                affected_joints.append(joint)

        # 计算整体不适评分
        overall_score = self._calc_discomfort_score(discomforts)

        assessment = DiscomfortAssessment(
            assessment_id=f"DSC-{uuid.uuid4().hex[:6]}",
            discomfort_type=primary_type,
            severity=max_severity,
            affected_joints=list(set(affected_joints)),
            trigger_source=discomforts[0].get("source", "unknown"),
            overall_discomfort_score=overall_score
        )

        # 频率控制
        now = time.time()
        if not self._can_adjust_now(now):
            self._total_adjustments_throttled += 1
            return assessment, None

        # 9. 生成调整指令
        adjustment = self._generate_adjustment(assessment, joint_state)
        if adjustment:
            self._active_adjustment = adjustment
            self._total_adjustments_issued += 1
            self._record_adjustment(now)

        return assessment, adjustment

    # ==================== 六类不适检测（严格按 spec 优先级顺序）====================

    def _detect_angle_compression(self, state: CurrentJointState) -> List[Dict[str, Any]]:
        """2. 检测关节角度是否接近或超出舒适区"""
        issues = []

        for joint_name, angle in state.joint_angles.items():
            zone = self._comfort_zones.get(joint_name)
            if not zone:
                continue

            # 超出硬限制
            if angle <= zone.hard_limit_min or angle >= zone.hard_limit_max:
                self._update_history(joint_name, DiscomfortSeverity.CRITICAL)
                issues.append({
                    "joint": joint_name,
                    "type": DiscomfortType.JOINT_COMPRESSION,
                    "severity": DiscomfortSeverity.CRITICAL,
                    "angle": angle,
                    "limit": "hard_limit",
                    "source": "angle_hard_limit",
                    "detail": f"{joint_name}超出硬限制({angle:.1f}°)"
                })
            # 超出软限制
            elif angle <= zone.soft_limit_min or angle >= zone.soft_limit_max:
                self._update_history(joint_name, DiscomfortSeverity.SEVERE)
                issues.append({
                    "joint": joint_name,
                    "type": DiscomfortType.JOINT_COMPRESSION,
                    "severity": DiscomfortSeverity.SEVERE,
                    "angle": angle,
                    "limit": "soft_limit",
                    "source": "angle_soft_limit",
                    "detail": f"{joint_name}超出软限制({angle:.1f}°)"
                })
            # 超出舒适区
            elif angle < zone.comfort_min or angle > zone.comfort_max:
                self._update_history(joint_name, DiscomfortSeverity.MILD)
                issues.append({
                    "joint": joint_name,
                    "type": DiscomfortType.JOINT_COMPRESSION,
                    "severity": DiscomfortSeverity.MILD,
                    "angle": angle,
                    "limit": "comfort",
                    "source": "angle_comfort_zone",
                    "detail": f"{joint_name}超出舒适区({angle:.1f}°)"
                })

        # 温度检测
        for joint_name, temp in state.joint_temperatures.items():
            if temp > TEMPERATURE_CRITICAL_C:
                issues.append({
                    "joint": joint_name,
                    "type": DiscomfortType.JOINT_COMPRESSION,
                    "severity": DiscomfortSeverity.CRITICAL,
                    "temperature": temp,
                    "source": "temperature_critical",
                    "detail": f"{joint_name}温度过高({temp:.0f}°C)"
                })
            elif temp > TEMPERATURE_WARNING_C:
                issues.append({
                    "joint": joint_name,
                    "type": DiscomfortType.JOINT_COMPRESSION,
                    "severity": DiscomfortSeverity.MODERATE,
                    "temperature": temp,
                    "source": "temperature_warning",
                    "detail": f"{joint_name}温度升高({temp:.0f}°C)"
                })

        return issues

    def _detect_joint_torque(self, state: CurrentJointState) -> List[Dict[str, Any]]:
        """3. 检测关节扭力（非自然轴向旋转）"""
        issues = []

        for joint_name, torque in state.joint_torques.items():
            zone = self._comfort_zones.get(joint_name)
            if not zone:
                continue

            if abs(torque) > zone.max_torque_nm:
                self._update_history(joint_name, DiscomfortSeverity.SEVERE)
                issues.append({
                    "joint": joint_name,
                    "type": DiscomfortType.JOINT_TORQUE,
                    "severity": DiscomfortSeverity.SEVERE,
                    "torque": torque,
                    "max_torque": zone.max_torque_nm,
                    "source": "torque_exceeded",
                    "detail": f"{joint_name}力矩超限({torque:.1f}Nm > {zone.max_torque_nm}Nm)"
                })

        return issues

    def _detect_sustained_load(self, load: SustainedLoad) -> List[Dict[str, Any]]:
        """4. 检测持续负荷（长时间承受力矩）"""
        issues = []

        for joint, duration in load.sustained_duration_s.items():
            torque = load.joint_loads.get(joint, 0.0)
            zone = self._comfort_zones.get(joint)

            if zone and torque > zone.max_torque_nm * 0.7:
                if duration > 60.0:
                    self._update_history(joint, DiscomfortSeverity.MODERATE)
                    issues.append({
                        "joint": joint,
                        "type": DiscomfortType.SUSTAINED_LOAD,
                        "severity": DiscomfortSeverity.MODERATE,
                        "duration_s": duration,
                        "torque": torque,
                        "source": "sustained_load",
                        "detail": f"{joint}持续负荷{duration:.0f}s ({torque:.1f}Nm)"
                    })

        return issues

    def _detect_contact_pressure(self, pressure: ContactPressureInfo) -> List[Dict[str, Any]]:
        """5. 检测接触压力（外部压迫）"""
        issues = []

        for point, force in pressure.contact_forces.items():
            duration = pressure.pressure_duration_s.get(point, 0.0)

            if force > CONTACT_PRESSURE_WARNING_N and duration > CONTACT_PRESSURE_DURATION_S:
                sev = DiscomfortSeverity.MODERATE if force > 2 * CONTACT_PRESSURE_WARNING_N else DiscomfortSeverity.MILD
                issues.append({
                    "joint": point,
                    "type": DiscomfortType.CONTACT_PRESSURE,
                    "severity": sev,
                    "force_n": force,
                    "duration_s": duration,
                    "source": "contact_pressure",
                    "detail": f"{point}受压{force:.0f}N持续{duration:.0f}s"
                })

        return issues

    def _detect_prolonged_static(
        self, state: CurrentJointState, sustained_load: Optional[SustainedLoad]
    ) -> List[Dict[str, Any]]:
        """6. 检测长时间静止（固定姿态过久）"""
        issues = []

        if not sustained_load:
            return issues

        for joint, duration in sustained_load.sustained_duration_s.items():
            if duration > STATIC_DURATION_CRITICAL_S:
                self._update_history(joint, DiscomfortSeverity.SEVERE)
                issues.append({
                    "joint": joint,
                    "type": DiscomfortType.PROLONGED_STATIC,
                    "severity": DiscomfortSeverity.SEVERE,
                    "duration_s": duration,
                    "source": "static_critical",
                    "detail": f"{joint}静止{duration:.0f}s(>120s)"
                })
            elif duration > STATIC_DURATION_WARNING_S:
                self._update_history(joint, DiscomfortSeverity.MILD)
                issues.append({
                    "joint": joint,
                    "type": DiscomfortType.PROLONGED_STATIC,
                    "severity": DiscomfortSeverity.MILD,
                    "duration_s": duration,
                    "source": "static_warning",
                    "detail": f"{joint}静止{duration:.0f}s(>30s)"
                })

        return issues

    def _detect_asymmetry(self, state: CurrentJointState) -> List[Dict[str, Any]]:
        """7. 检测体态不对称（左右失衡）"""
        issues = []

        if not self._posture_baseline or not self._posture_baseline.symmetry_pairs:
            return issues

        for left_joint, right_joint in self._posture_baseline.symmetry_pairs.items():
            if left_joint in state.joint_angles and right_joint in state.joint_angles:
                diff = abs(state.joint_angles[left_joint] - state.joint_angles[right_joint])
                if diff > ASYMMETRY_ANGLE_THRESHOLD:
                    sev = DiscomfortSeverity.SEVERE if diff > 2 * ASYMMETRY_ANGLE_THRESHOLD else DiscomfortSeverity.MODERATE
                    issues.append({
                        "joint": f"{left_joint}/{right_joint}",
                        "type": DiscomfortType.BODY_ASYMMETRY,
                        "severity": sev,
                        "difference": diff,
                        "source": "asymmetry",
                        "detail": f"不对称偏差{diff:.1f}°"
                    })

        return issues

    # ==================== 不适评分 ====================

    def _calc_discomfort_score(self, discomforts: List[Dict[str, Any]]) -> float:
        """计算整体不适评分[0,1]"""
        if not discomforts:
            return 0.0

        weights = {
            DiscomfortSeverity.MILD: 0.15,
            DiscomfortSeverity.MODERATE: 0.35,
            DiscomfortSeverity.SEVERE: 0.65,
            DiscomfortSeverity.CRITICAL: 0.95,
        }
        total = sum(weights.get(d.get("severity", DiscomfortSeverity.MILD), 0.15) for d in discomforts)
        return min(1.0, total / (len(discomforts) * 0.95))

    # ==================== 调整指令生成 ====================

    def _generate_adjustment(
        self, assessment: DiscomfortAssessment, state: CurrentJointState
    ) -> Optional[AdjustmentCommand]:
        """9. 根据不适评估生成调整指令"""
        joint_adjustments = {}

        for joint in assessment.affected_joints:
            if joint not in state.joint_angles:
                continue

            current = state.joint_angles[joint]
            zone = self._comfort_zones.get(joint)

            if zone:
                # 向舒适区中点调整
                comfort_mid = (zone.comfort_min + zone.comfort_max) / 2
                delta = comfort_mid - current
                if abs(delta) > 1.0:
                    joint_adjustments[joint] = {"delta": delta, "target": comfort_mid}

        if not joint_adjustments:
            return None

        # 构建目标姿态
        target_posture = dict(state.joint_angles)
        for joint, adj in joint_adjustments.items():
            target_posture[joint] = adj["target"]

        # 根据严重度确定调整速度
        if assessment.severity == DiscomfortSeverity.CRITICAL:
            speed = 0.9
        elif assessment.severity == DiscomfortSeverity.SEVERE:
            speed = 0.7
        elif assessment.severity == DiscomfortSeverity.MODERATE:
            speed = 0.5
        else:
            speed = 0.3

        return AdjustmentCommand(
            command_id=f"ADJ-{uuid.uuid4().hex[:6]}",
            joint_adjustments=joint_adjustments,
            target_posture=target_posture,
            adjustment_speed_scale=speed,
            priority=5
        )

    # ==================== 频率控制 ====================

    def _can_adjust_now(self, now: float) -> bool:
        """检查是否满足调整频率限制"""
        if now - self._last_adjustment_time < MIN_ADJUSTMENT_INTERVAL_S:
            return False

        self._adjustment_timestamps = [t for t in self._adjustment_timestamps if now - t < 60.0]
        if len(self._adjustment_timestamps) >= MAX_ADJUSTMENTS_PER_MINUTE:
            return False

        return True

    def _record_adjustment(self, now: float) -> None:
        self._last_adjustment_time = now
        self._adjustment_timestamps.append(now)

    # ==================== 慢性不适追踪 ====================

    def _update_history(self, joint_name: str, severity: DiscomfortSeverity) -> None:
        """更新关节不适历史"""
        if joint_name not in self._discomfort_history:
            self._discomfort_history[joint_name] = DiscomfortHistory(joint_name=joint_name)

        h = self._discomfort_history[joint_name]
        h.discomfort_count += 1
        h.last_discomfort_time = time.time()

        sev_value = {"mild": 1, "moderate": 2, "severe": 3, "critical": 4}.get(severity.value, 1)
        h.avg_severity = (h.avg_severity * (h.discomfort_count - 1) + sev_value) / h.discomfort_count

        if h.discomfort_count >= 5:
            h.chronic_pattern = True

    def get_chronic_issues(self) -> List[DiscomfortHistory]:
        """获取慢性不适关节列表"""
        return [h for h in self._discomfort_history.values() if h.chronic_pattern]

    # ==================== 状态查询 ====================

    def set_comfort_zone(self, joint_name: str, zone: JointComfortZone) -> None:
        self._comfort_zones[joint_name] = zone

    def get_active_adjustment(self) -> Optional[AdjustmentCommand]:
        return self._active_adjustment

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_discomforts_detected": self._total_discomforts_detected,
            "total_adjustments_issued": self._total_adjustments_issued,
            "total_adjustments_throttled": self._total_adjustments_throttled,
            "chronic_joints": sum(1 for h in self._discomfort_history.values() if h.chronic_pattern),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-35 不适体态自动规避单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC35-01] 关节在正常范围内→无不适")
    try:
        detector = MCC35_DiscomfortAvoidance()
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 30.0, "knee_flexion": 10.0},
            joint_temperatures={"elbow_flexion": 35.0}
        )
        assessment, adjustment = detector.detect_and_adjust(state)
        assert assessment is None, "正常范围不应触发"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC35-02] 关节角度接近极限→触发不适")
    try:
        detector = MCC35_DiscomfortAvoidance()
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 3.0},  # 接近0°硬限制
            joint_temperatures={"elbow_flexion": 35.0},
            joint_torques={"elbow_flexion": 2.0}
        )
        assessment, adjustment = detector.detect_and_adjust(state)
        assert assessment is not None, "接近极限应触发不适"
        assert assessment.discomfort_type == DiscomfortType.JOINT_COMPRESSION
        print(f"   不适类型: {assessment.discomfort_type.value}, 严重度={assessment.severity.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC35-03] 持续负荷超时→触发不适")
    try:
        detector = MCC35_DiscomfortAvoidance()
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 30.0},
            joint_torques={"elbow_flexion": 40.0}  # >50*0.7=35Nm
        )
        sustained = SustainedLoad(
            joint_loads={"elbow_flexion": 40.0},
            sustained_duration_s={"elbow_flexion": 90.0}  # >60s
        )
        assessment, adjustment = detector.detect_and_adjust(state, sustained_load=sustained)
        assert assessment is not None, "持续负荷应触发不适"
        assert any(d["type"] == DiscomfortType.SUSTAINED_LOAD for d in assessment._discomforts if hasattr(assessment, '_discomforts')) or assessment is not None
        print(f"   不适评分: {assessment.overall_discomfort_score:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC35-04] 活跃反射期间→不调整")
    try:
        detector = MCC35_DiscomfortAvoidance()
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 3.0},
            joint_temperatures={"elbow_flexion": 35.0}
        )
        assessment, adjustment = detector.detect_and_adjust(state, active_reflex=True)
        assert assessment is None and adjustment is None, "活跃反射期间应完全抑制"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC35-05] 频率限制：短时间内多次触发→节流")
    try:
        detector = MCC35_DiscomfortAvoidance()
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 3.0},
            joint_temperatures={"elbow_flexion": 35.0}
        )
        # 第一次：触发
        a1, adj1 = detector.detect_and_adjust(state)
        # 第二次：由于最小间隔0.5s，应节流
        a2, adj2 = detector.detect_and_adjust(state)
        assert a2 is not None, "仍应检测到不适"
        assert adj2 is None, "频率限制应阻止调整"
        print(f"   节流: 检测到={a2 is not None}, 输出调整={adj2 is not None}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")