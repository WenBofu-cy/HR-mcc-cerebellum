#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-33
模块名称: 躯体条件反射触发单元
所属分区: 六、躯体本能反射 · 应激避险 · 自我保护
核心职责: 监测突发危险刺激，无需ECC决策，瞬时触发原生本能反射，比高层认知响应快50-100倍
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class DangerLevel(Enum):
    """危险等级"""
    MILD = "mild"               # 轻微（潜在不适）
    MODERATE = "moderate"       # 中等（可能轻微损伤）
    SEVERE = "severe"           # 严重（可能明显伤害）
    FATAL = "fatal"             # 致命（可能严重伤害或系统损坏）


class ReflexType(Enum):
    """反射类型"""
    TACTILE_CONTACT = "tactile_contact"         # 触觉反射
    PROXIMITY_HAZARD = "proximity_hazard"       # 接近觉反射
    POSE_SUDDEN_CHANGE = "pose_sudden_change"   # 姿态突变反射
    CRUSH_JAM = "crush_jam"                     # 挤压卡滞反射
    INTENSE_LIGHT_SOUND = "intense_light_sound" # 强光强声反射


class ReflexActionType(Enum):
    """反射动作类型"""
    LOCAL_WITHDRAWAL = "local_withdrawal"       # 局部回缩
    DIRECTIONAL_AVOIDANCE = "directional_avoidance"  # 定向避让
    FULL_BODY_CURL = "full_body_curl"           # 全身蜷缩
    SUPPORT_EXPANSION = "support_expansion"     # 支撑面扩大
    HEAD_PROTECTION = "head_protection"         # 护头抱头
    JOINT_LOCK = "joint_lock"                   # 关节锁定
    SENSORY_PROTECTION = "sensory_protection"   # 感官保护


# 反射优先级：挤压卡滞 > 姿态突变 > 触觉 > 接近觉 > 强光强声
REFLEX_PRIORITY = {
    ReflexType.CRUSH_JAM: 0,
    ReflexType.POSE_SUDDEN_CHANGE: 1,
    ReflexType.TACTILE_CONTACT: 2,
    ReflexType.PROXIMITY_HAZARD: 3,
    ReflexType.INTENSE_LIGHT_SOUND: 4,
}


# ==================== 数据结构 ====================

@dataclass
class TactileStimulus:
    """突发触觉刺激（来自触觉传感器）"""
    contact_position: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 接触位置(m)
    contact_force: float = 0.0                  # 接触力(N)
    force_rise_rate: float = 0.0                # 力上升速率(N/s)
    contact_area_mm2: float = 100.0             # 接触面积(mm²)
    temperature: float = 25.0                   # 接触温度(°C)
    is_sharp: bool = False                      # 是否尖锐物体
    contact_duration_ms: float = 0.0            # 接触持续时长(ms)
    timestamp: float = field(default_factory=time.time)


@dataclass
class ProximityHazard:
    """近距离障碍物检测（来自接近觉/超声波/红外/视觉）"""
    obstacle_distance_m: float = 1.0            # 障碍物距离(m)
    approach_direction: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 接近方向
    approach_velocity_m_s: float = 0.0          # 接近速度(m/s)
    obstacle_type: str = "hard"                 # 硬/软/人
    predicted_trajectory: List[Tuple[float, float, float]] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


@dataclass
class PoseSuddenChange:
    """急速姿态突变（来自MCC-03汇总IMU+编码器）"""
    change_magnitude_deg: float = 0.0           # 变化幅度(°)
    change_rate_deg_s: float = 0.0              # 变化速率(°/s)
    change_direction: Tuple[float, float, float] = (0.0, 0.0, -1.0)  # 变化方向
    possible_self_collision: bool = False       # 是否可能导致自碰撞
    imbalance_risk: float = 0.0                 # 失衡风险[0,1]
    freefall_detected: bool = False             # 是否检测到自由落体
    pushed_over_detected: bool = False          # 是否被推倒
    timestamp: float = field(default_factory=time.time)


@dataclass
class CrushJamSignal:
    """挤压卡滞信号（来自关节力矩+电机电流）"""
    joint_name: str = ""                        # 被卡关节
    resistance_increase_ratio: float = 1.0      # 阻力增大比例（当前/预期）
    resistance_duration_ms: float = 0.0         # 阻力持续时长(ms)
    torque_abnormal: bool = False               # 力矩异常
    temperature_rising: bool = False            # 温度快速上升
    abnormal_sound_detected: bool = False       # 伴随异响
    timestamp: float = field(default_factory=time.time)


@dataclass
class IntenseStimulus:
    """突发强光/强声刺激（来自环境传感器）"""
    stimulus_type: str = "light"                # light/sound
    intensity: float = 0.0                      # 强度(lux或dB)
    direction: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 方向
    startle_response: bool = False              # 是否伴随惊吓
    duration_ms: float = 0.0                    # 持续时长(ms)
    timestamp: float = field(default_factory=time.time)


@dataclass
class CurrentBodyPose:
    """当前躯体姿态（来自MCC-03，直连读取）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    cog_position: Tuple[float, float, float] = (0.0, 0.0, 1.0)
    support_state: str = "double_feet"          # 支撑状态
    head_orientation: Tuple[float, float, float] = (0.0, 0.0, 1.0)


@dataclass
class ReflexTriggerSignal:
    """反射触发信号"""
    reflex_id: str
    reflex_type: ReflexType
    danger_level: DangerLevel
    trigger_reason: str = ""
    reflex_action_type: ReflexActionType = ReflexActionType.LOCAL_WITHDRAWAL
    response_priority: int = 99                 # 0最高
    max_response_delay_ms: float = 5.0          # 最大响应延迟(ms)
    timestamp: float = field(default_factory=time.time)


@dataclass
class EmergencyProtectionRequest:
    """应急保护动作请求"""
    request_id: str
    target_pose: Dict[str, float] = field(default_factory=dict)      # 反射目标姿态
    contraction_directions: Dict[str, str] = field(default_factory=dict)  # 各关节收缩方向
    contraction_amplitude: Dict[str, float] = field(default_factory=dict)  # 收缩幅度
    contraction_speed_scale: float = 1.5                               # 收缩速度倍率
    priority_override: bool = True                                      # 是否允许覆盖高层指令


@dataclass
class InstantJointLock:
    """瞬时姿态锁定指令"""
    locked_joints: List[str] = field(default_factory=list)             # 需锁定的关节
    lock_positions: Dict[str, float] = field(default_factory=dict)     # 锁定位置(°)
    lock_stiffness: Dict[str, float] = field(default_factory=dict)     # 锁定刚度(Nm/rad)
    release_condition: str = "manual_inspection"                        # 释放条件
    max_lock_duration_ms: float = 5000.0                                # 最大锁定时长(ms)


@dataclass
class ReflexEventRecord:
    """反射事件记录"""
    reflex_id: str
    trigger_time: float = 0.0
    reflex_type: ReflexType = ReflexType.TACTILE_CONTACT
    trigger_cause: str = ""
    danger_level: DangerLevel = DangerLevel.MILD
    reflex_result: str = "success"
    injury_assessment: str = "none"
    recovery_duration_ms: float = 0.0
    timestamp: float = field(default_factory=time.time)


# ==================== 反射检测阈值配置 ====================

# 触觉反射阈值
TACTILE_FORCE_THRESHOLD = 15.0          # N
TACTILE_TEMP_HIGH = 45.0                # °C
TACTILE_RISE_RATE_THRESHOLD = 50.0      # N/s
TACTILE_SHARP_AREA_MAX = 10.0           # mm²（小面积=尖锐）

# 接近觉反射阈值
PROXIMITY_DISTANCE_THRESHOLD = 0.3      # m
PROXIMITY_VELOCITY_THRESHOLD = 1.0      # m/s
PROXIMITY_HUMAN_VELOCITY = 0.5          # m/s（人体接近阈值更低）

# 姿态突变反射阈值
FREEFALL_ACCELERATION = 9.0             # m/s²
FREEFALL_SUPPORT_LOSS = True
PUSHED_OVER_ACCELERATION = 3.0          # m/s²

# 挤压卡滞反射阈值
CRUSH_RESISTANCE_RATIO = 2.0            # 阻力/预期
CRUSH_DURATION_MIN_MS = 10.0            # 持续>10ms判定
CRUSH_TEMP_RISE_THRESHOLD = 5.0         # °C/s

# 强光强声反射阈值
INTENSE_LIGHT_LUX = 10000.0             # lux
INTENSE_SOUND_DB = 100.0                # dB

# 信号去抖时长（持续>3ms才判定真实触发）
SIGNAL_DEBOUNCE_MS = 3.0

# 传感器假反射高频阈值
FALSE_REFLEX_THRESHOLD = 5              # 5秒内次数
FALSE_REFLEX_WINDOW = 5.0               # 秒


# ==================== 主类定义 ====================

class MCC33_ReflexTrigger:
    """
    MCC-33 躯体条件反射触发单元

    负责:
    1. 直接连接硬件传感器，不经ECC认知层
    2. 检测各类危险刺激并分类危险等级
    3. 生成反射触发信号（<5ms响应）
    4. 反射优先级仲裁（挤压卡滞>姿态突变>触觉>接近觉>强光强声）
    5. 信号去抖（持续>3ms才判定真实触发）
    6. 传感器误触发检测与隔离
    7. 反射事件记录
    """

    def __init__(self):
        self.module_id = "MCC-33"

        # 传感器状态追踪
        self._sensor_health: Dict[str, bool] = {}          # sensor_id → is_healthy
        self._sensor_false_triggers: Dict[str, List[float]] = {}  # sensor_id → [触发时间]

        # 当前活跃的反射
        self._active_reflexes: Dict[str, ReflexTriggerSignal] = {}

        # 训练模式标记（模拟器/仿真时不执行真实反射）
        self._training_mode: bool = False

        # 统计
        self._total_reflexes_triggered = 0
        self._total_false_positive_filtered = 0

        print(f"[{self.module_id}] 躯体条件反射触发单元初始化完成")

    # ==================== 刺激检测主接口 ====================

    def detect_and_trigger(
        self,
        tactile: Optional[TactileStimulus] = None,
        proximity: Optional[ProximityHazard] = None,
        pose_change: Optional[PoseSuddenChange] = None,
        crush_jam: Optional[CrushJamSignal] = None,
        intense_stimulus: Optional[IntenseStimulus] = None,
        current_pose: Optional[CurrentBodyPose] = None,
        is_training: bool = False
    ) -> Tuple[Optional[ReflexTriggerSignal], Optional[EmergencyProtectionRequest], 
               Optional[InstantJointLock]]:
        """
        检测各类危险刺激并触发反射

        处理流程:
        1. 并行检测五类危险刺激
        2. 每类刺激持续>3ms（去抖）才判定
        3. 按优先级仲裁多反射
        4. 生成反射触发信号和紧急保护动作请求
        5. 挤压卡滞生成瞬时锁定指令

        Args:
            tactile: 触觉刺激
            proximity: 接近觉危险
            pose_change: 姿态突变
            crush_jam: 挤压卡滞
            intense_stimulus: 强光强声
            current_pose: 当前姿态
            is_training: 是否训练模式

        Returns:
            (反射触发信号, 应急保护动作请求, 瞬时姿态锁定指令)
        """
        self._training_mode = is_training

        # 候选反射列表
        candidate_reflexes: List[Tuple[ReflexTriggerSignal, int]] = []

        # ---- 1. 挤压卡滞检测（最高优先级） ----
        if crush_jam and crush_jam.resistance_duration_ms > SIGNAL_DEBOUNCE_MS:
            if self._detect_crush_jam(crush_jam):
                signal = ReflexTriggerSignal(
                    reflex_id=f"RFX-{uuid.uuid4().hex[:6]}",
                    reflex_type=ReflexType.CRUSH_JAM,
                    danger_level=DangerLevel.SEVERE,
                    trigger_reason=f"{crush_jam.joint_name}挤压卡滞",
                    reflex_action_type=ReflexActionType.JOINT_LOCK,
                    response_priority=REFLEX_PRIORITY[ReflexType.CRUSH_JAM],
                    max_response_delay_ms=3.0
                )
                candidate_reflexes.append((signal, REFLEX_PRIORITY[ReflexType.CRUSH_JAM]))

        # ---- 2. 姿态突变检测 ----
        if pose_change and self._detect_pose_sudden_change(pose_change):
            danger = DangerLevel.SEVERE if (pose_change.freefall_detected or 
                    pose_change.pushed_over_detected) else DangerLevel.MODERATE
            action = ReflexActionType.FULL_BODY_CURL if pose_change.freefall_detected else \
                     ReflexActionType.SUPPORT_EXPANSION

            signal = ReflexTriggerSignal(
                reflex_id=f"RFX-{uuid.uuid4().hex[:6]}",
                reflex_type=ReflexType.POSE_SUDDEN_CHANGE,
                danger_level=danger,
                trigger_reason="自由落体" if pose_change.freefall_detected else "姿态突变",
                reflex_action_type=action,
                response_priority=REFLEX_PRIORITY[ReflexType.POSE_SUDDEN_CHANGE],
                max_response_delay_ms=3.0
            )
            candidate_reflexes.append((signal, REFLEX_PRIORITY[ReflexType.POSE_SUDDEN_CHANGE]))

        # ---- 3. 触觉反射检测 ----
        if tactile and tactile.contact_duration_ms > SIGNAL_DEBOUNCE_MS:
            if self._detect_tactile_reflex(tactile):
                danger = DangerLevel.MODERATE if tactile.temperature > TACTILE_TEMP_HIGH or \
                         tactile.is_sharp else DangerLevel.MILD
                signal = ReflexTriggerSignal(
                    reflex_id=f"RFX-{uuid.uuid4().hex[:6]}",
                    reflex_type=ReflexType.TACTILE_CONTACT,
                    danger_level=danger,
                    trigger_reason=f"触觉刺激(力={tactile.contact_force:.0f}N)",
                    reflex_action_type=ReflexActionType.LOCAL_WITHDRAWAL,
                    response_priority=REFLEX_PRIORITY[ReflexType.TACTILE_CONTACT],
                    max_response_delay_ms=5.0
                )
                candidate_reflexes.append((signal, REFLEX_PRIORITY[ReflexType.TACTILE_CONTACT]))

        # ---- 4. 接近觉反射检测 ----
        if proximity and self._detect_proximity_hazard(proximity):
            danger = DangerLevel.MODERATE if proximity.obstacle_type == "human" else DangerLevel.MILD
            signal = ReflexTriggerSignal(
                reflex_id=f"RFX-{uuid.uuid4().hex[:6]}",
                reflex_type=ReflexType.PROXIMITY_HAZARD,
                danger_level=danger,
                trigger_reason=f"物体接近({proximity.approach_velocity_m_s:.1f}m/s)",
                reflex_action_type=ReflexActionType.DIRECTIONAL_AVOIDANCE,
                response_priority=REFLEX_PRIORITY[ReflexType.PROXIMITY_HAZARD],
                max_response_delay_ms=5.0
            )
            candidate_reflexes.append((signal, REFLEX_PRIORITY[ReflexType.PROXIMITY_HAZARD]))

        # ---- 5. 强光强声反射检测 ----
        if intense_stimulus and self._detect_intense_stimulus(intense_stimulus):
            signal = ReflexTriggerSignal(
                reflex_id=f"RFX-{uuid.uuid4().hex[:6]}",
                reflex_type=ReflexType.INTENSE_LIGHT_SOUND,
                danger_level=DangerLevel.MILD,
                trigger_reason=f"强{intense_stimulus.stimulus_type}({intense_stimulus.intensity:.0f})",
                reflex_action_type=ReflexActionType.SENSORY_PROTECTION,
                response_priority=REFLEX_PRIORITY[ReflexType.INTENSE_LIGHT_SOUND],
                max_response_delay_ms=10.0
            )
            candidate_reflexes.append((signal, REFLEX_PRIORITY[ReflexType.INTENSE_LIGHT_SOUND]))

        # ---- 优先级仲裁 ----
        if not candidate_reflexes:
            return None, None, None

        # 按priority升序（0最高）排列，选择最高优先级
        candidate_reflexes.sort(key=lambda x: x[1])
        selected_signal = candidate_reflexes[0][0]

        # 检查传感器误触发
        if self._is_false_positive(selected_signal):
            self._total_false_positive_filtered += 1
            return None, None, None

        # 训练模式不执行
        if self._training_mode:
            print(f"[{self.module_id}] 训练模式: 反射{selected_signal.reflex_type.value}仅记录不执行")
            return selected_signal, None, None

        # 生成应急保护动作请求
        protection_request = self._generate_protection_request(
            selected_signal, current_pose
        )

        # 挤压卡滞：额外生成瞬时锁定指令
        joint_lock = None
        if selected_signal.reflex_type == ReflexType.CRUSH_JAM and crush_jam:
            joint_lock = InstantJointLock(
                locked_joints=[crush_jam.joint_name],
                lock_positions={crush_jam.joint_name: 0.0},
                lock_stiffness={crush_jam.joint_name: 100.0},
                release_condition="manual_inspection_after_30s",
                max_lock_duration_ms=30000.0
            )

        # 记录反射
        self._active_reflexes[selected_signal.reflex_id] = selected_signal
        self._total_reflexes_triggered += 1

        print(f"[{self.module_id}] 反射触发: {selected_signal.reflex_type.value} | "
              f"危险={selected_signal.danger_level.value}, 优先级={selected_signal.response_priority}")

        return selected_signal, protection_request, joint_lock

    # ==================== 各类刺激检测 ====================

    def _detect_tactile_reflex(self, stimulus: TactileStimulus) -> bool:
        """检测触觉反射触发条件"""
        # 力度超阈值
        if stimulus.contact_force > TACTILE_FORCE_THRESHOLD:
            return True
        # 高温
        if stimulus.temperature > TACTILE_TEMP_HIGH:
            return True
        # 尖锐物体
        if stimulus.is_sharp and stimulus.contact_area_mm2 < TACTILE_SHARP_AREA_MAX:
            return True
        # 力上升速率快
        if stimulus.force_rise_rate > TACTILE_RISE_RATE_THRESHOLD:
            return True
        return False

    def _detect_proximity_hazard(self, hazard: ProximityHazard) -> bool:
        """检测接近觉危险"""
        if hazard.obstacle_distance_m < PROXIMITY_DISTANCE_THRESHOLD:
            if hazard.approach_velocity_m_s > PROXIMITY_VELOCITY_THRESHOLD:
                return True
            if hazard.obstacle_type == "human" and hazard.approach_velocity_m_s > PROXIMITY_HUMAN_VELOCITY:
                return True
        return False

    def _detect_pose_sudden_change(self, change: PoseSuddenChange) -> bool:
        """检测姿态突变"""
        if change.freefall_detected:
            return True
        if change.pushed_over_detected:
            return True
        if change.imbalance_risk > 0.8:
            return True
        return False

    def _detect_crush_jam(self, signal: CrushJamSignal) -> bool:
        """检测挤压卡滞"""
        if signal.resistance_increase_ratio > CRUSH_RESISTANCE_RATIO:
            return True
        if signal.torque_abnormal and signal.resistance_duration_ms > CRUSH_DURATION_MIN_MS:
            return True
        if signal.abnormal_sound_detected:
            return True
        return False

    def _detect_intense_stimulus(self, stimulus: IntenseStimulus) -> bool:
        """检测强光强声"""
        if stimulus.stimulus_type == "light" and stimulus.intensity > INTENSE_LIGHT_LUX:
            return True
        if stimulus.stimulus_type == "sound" and stimulus.intensity > INTENSE_SOUND_DB:
            return True
        return False

    # ==================== 误触发检测 ====================

    def _is_false_positive(self, signal: ReflexTriggerSignal) -> bool:
        """检查是否为传感器误触发"""
        sensor_id = f"{signal.reflex_type.value}_sensor"

        if sensor_id not in self._sensor_false_triggers:
            self._sensor_false_triggers[sensor_id] = []

        now = time.time()
        self._sensor_false_triggers[sensor_id].append(now)

        # 清理5秒前的记录
        self._sensor_false_triggers[sensor_id] = [
            t for t in self._sensor_false_triggers[sensor_id]
            if now - t < FALSE_REFLEX_WINDOW
        ]

        recent_count = len(self._sensor_false_triggers[sensor_id])

        if recent_count >= FALSE_REFLEX_THRESHOLD:
            print(f"[{self.module_id}] 传感器{sensor_id}持续误触发({recent_count}次/{FALSE_REFLEX_WINDOW}s)，隔离")
            self._sensor_health[sensor_id] = False
            return True

        return False

    # ==================== 保护动作生成 ====================

    def _generate_protection_request(
        self,
        signal: ReflexTriggerSignal,
        pose: Optional[CurrentBodyPose]
    ) -> EmergencyProtectionRequest:
        """生成应急保护动作请求"""
        request = EmergencyProtectionRequest(
            request_id=f"EPR-{uuid.uuid4().hex[:6]}",
            priority_override=True
        )

        if signal.reflex_action_type == ReflexActionType.LOCAL_WITHDRAWAL:
            request.target_pose = {"affected_limb": "retract_to_body"}
            request.contraction_speed_scale = 1.5

        elif signal.reflex_action_type == ReflexActionType.FULL_BODY_CURL:
            request.target_pose = {
                "spine": "flexion_max", "hip": "flexion_max",
                "knee": "flexion_max", "elbow": "flexion_max",
                "head": "tuck_to_chest"
            }
            request.contraction_speed_scale = 2.0

        elif signal.reflex_action_type == ReflexActionType.HEAD_PROTECTION:
            request.target_pose = {
                "shoulder": "elevation_max", "elbow": "flexion_max",
                "wrist": "neutral_guard"
            }
            request.contraction_speed_scale = 2.0

        elif signal.reflex_action_type == ReflexActionType.SUPPORT_EXPANSION:
            request.target_pose = {
                "hip": "abduction_slight", "knee": "slight_flexion",
                "ankle": "dorsiflexion_slight"
            }
            request.contraction_speed_scale = 1.0

        elif signal.reflex_action_type == ReflexActionType.JOINT_LOCK:
            request.target_pose = {"affected_joint": "lock_current_position"}
            request.contraction_speed_scale = 2.0

        return request

    # ==================== 传感器健康管理 ====================

    def report_sensor_health(self, sensor_id: str, is_healthy: bool) -> None:
        """更新传感器健康状态"""
        self._sensor_health[sensor_id] = is_healthy
        if not is_healthy:
            print(f"[{self.module_id}] 传感器{sensor_id}标记为不健康")

    def reset_sensor_isolation(self, sensor_id: str) -> None:
        """重置传感器隔离状态"""
        if sensor_id in self._sensor_false_triggers:
            self._sensor_false_triggers[sensor_id].clear()
        self._sensor_health[sensor_id] = True

    # ==================== 状态查询 ====================

    def set_training_mode(self, enabled: bool) -> None:
        self._training_mode = enabled

    def is_training_mode(self) -> bool:
        return self._training_mode

    def get_active_reflex_count(self) -> int:
        return len(self._active_reflexes)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_reflexes_triggered": self._total_reflexes_triggered,
            "total_false_positive_filtered": self._total_false_positive_filtered,
            "active_reflex_count": len(self._active_reflexes),
            "training_mode": self._training_mode,
            "unhealthy_sensors": sum(1 for h in self._sensor_health.values() if not h),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-33 躯体条件反射触发单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC33-01] 高温触觉反射")
    try:
        trigger = MCC33_ReflexTrigger()
        tactile = TactileStimulus(
            contact_force=5.0, temperature=80.0,  # >45°
            contact_duration_ms=5.0, force_rise_rate=10.0
        )
        signal, protection, lock = trigger.detect_and_trigger(tactile=tactile)
        assert signal is not None, "应触发反射"
        assert signal.reflex_type == ReflexType.TACTILE_CONTACT
        assert signal.danger_level == DangerLevel.MODERATE
        print(f"   反射: {signal.reflex_type.value}, 危险={signal.danger_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC33-02] 高速物体接近头部")
    try:
        trigger = MCC33_ReflexTrigger()
        proximity = ProximityHazard(
            obstacle_distance_m=0.2,            # <0.3m
            approach_velocity_m_s=2.0,          # >1.0m/s
            obstacle_type="hard"
        )
        signal, protection, lock = trigger.detect_and_trigger(proximity=proximity)
        assert signal is not None, "应触发反射"
        assert signal.reflex_type == ReflexType.PROXIMITY_HAZARD
        print(f"   反射: {signal.reflex_type.value}, 动作={signal.reflex_action_type.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC33-03] 自由落体检测")
    try:
        trigger = MCC33_ReflexTrigger()
        pose_change = PoseSuddenChange(freefall_detected=True, imbalance_risk=1.0)
        signal, protection, lock = trigger.detect_and_trigger(pose_change=pose_change)
        assert signal is not None, "应触发反射"
        assert signal.reflex_type == ReflexType.POSE_SUDDEN_CHANGE
        assert signal.danger_level == DangerLevel.SEVERE
        assert signal.reflex_action_type == ReflexActionType.FULL_BODY_CURL
        print(f"   反射: 全身蜷缩, 危险={signal.danger_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC33-04] 挤压卡滞关节锁定")
    try:
        trigger = MCC33_ReflexTrigger()
        crush = CrushJamSignal(
            joint_name="elbow",
            resistance_increase_ratio=2.5,      # >2.0
            resistance_duration_ms=15.0,        # >10ms
            torque_abnormal=True,
            abnormal_sound_detected=True
        )
        signal, protection, lock = trigger.detect_and_trigger(crush_jam=crush)
        assert signal is not None, "应触发反射"
        assert signal.reflex_type == ReflexType.CRUSH_JAM
        assert lock is not None, "应有关节锁定指令"
        assert "elbow" in lock.locked_joints
        print(f"   反射: 关节锁定, 关节={lock.locked_joints}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC33-05] 强光反射")
    try:
        trigger = MCC33_ReflexTrigger()
        intense = IntenseStimulus(stimulus_type="light", intensity=15000.0)  # >10000lux
        signal, protection, lock = trigger.detect_and_trigger(intense_stimulus=intense)
        assert signal is not None, "应触发反射"
        assert signal.reflex_type == ReflexType.INTENSE_LIGHT_SOUND
        print(f"   反射: {signal.reflex_type.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC33-06] 优先级仲裁：自由落体(高) vs 触觉(中)")
    try:
        trigger = MCC33_ReflexTrigger()
        tactile = TactileStimulus(contact_force=20.0, contact_duration_ms=5.0)
        pose_change = PoseSuddenChange(freefall_detected=True, imbalance_risk=1.0)
        signal, _, _ = trigger.detect_and_trigger(tactile=tactile, pose_change=pose_change)
        assert signal is not None, "应触发反射"
        # 自由落体（姿态突变）优先级高于触觉
        assert signal.reflex_type == ReflexType.POSE_SUDDEN_CHANGE, \
            f"自由落体应优先触发, 实际={signal.reflex_type.value}"
        print(f"   优先反射: {signal.reflex_type.value} (姿态突变>触觉)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC33-07] 传感器误触发过滤")
    try:
        trigger = MCC33_ReflexTrigger()
        # 连续5次触发同一传感器
        for _ in range(trigger.FALSE_REFLEX_THRESHOLD):
            tactile = TactileStimulus(contact_force=80.0, contact_duration_ms=5.0)
            trigger.detect_and_trigger(tactile=tactile)
        # 第6次应被过滤
        tactile = TactileStimulus(contact_force=80.0, contact_duration_ms=5.0)
        signal, _, _ = trigger.detect_and_trigger(tactile=tactile)
        assert signal is None, "隔离后应无触发"
        print(f"   隔离后无触发: 正确")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC33-08] 训练模式不执行反射")
    try:
        trigger = MCC33_ReflexTrigger()
        tactile = TactileStimulus(contact_force=20.0, contact_duration_ms=5.0)
        signal, protection, _ = trigger.detect_and_trigger(tactile=tactile, is_training=True)
        assert signal is not None, "训练模式仍应识别反射"
        assert protection is None, "训练模式不应生成保护动作"
        print(f"   训练模式: 识别反射但不执行")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")