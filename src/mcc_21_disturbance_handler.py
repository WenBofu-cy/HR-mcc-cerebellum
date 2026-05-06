#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-21
模块名称: 外部扰动抗干扰单元
所属分区: 四、全身重心 · 平衡 · 稳态控制集群
核心职责: 应对轻微外力触碰、环境扰动、姿态突变，快速抵消干扰、恢复稳态
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class DisturbanceType(Enum):
    LIGHT_CONTACT = "light_contact"           # 轻微接触性扰动
    MEDIUM_CONTACT = "medium_contact"         # 中等接触性扰动
    STRONG_CONTACT = "strong_contact"         # 强烈接触性扰动
    PERSISTENT_NON_CONTACT = "persistent"     # 持续性非接触扰动（大风/平台晃动）
    INSTANT_NON_CONTACT = "instant"           # 瞬时非接触扰动（地面震动/颠簸）


class ResponseStrategy(Enum):
    ANKLE_ONLY = "ankle_only"                 # 仅踝关节
    ANKLE_HIP = "ankle_hip"                   # 踝+髋联合
    FULL_BODY = "full_body"                   # 全身响应
    STEP_RECOVERY = "step_recovery"           # 主动跨步恢复
    PERSISTENT_COMPENSATION = "persistent"    # 持续补偿


class MotionMode(Enum):
    STATIC_STANDING = "static_standing"
    STATIC_SITTING = "static_sitting"
    WALKING = "walking"
    RUNNING = "running"
    OPERATING = "operating"
    SOCIAL = "social"
    EMERGENCY = "emergency"


# ==================== 数据结构 ====================

@dataclass
class DisturbanceForce:
    """外力扰动传感"""
    force_vector: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 扰动力向量(N)
    application_point: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 作用点(m)
    torque_magnitude: float = 0.0              # 力矩大小(Nm)
    direction: float = 0.0                     # 扰动方向(度)
    duration: float = 0.0                      # 持续时长(秒)
    is_contact: bool = True                    # 是否接触性扰动
    timestamp: float = field(default_factory=time.time)


@dataclass
class PoseSuddenChange:
    """姿态突变偏差"""
    change_magnitude: Dict[str, float] = field(default_factory=dict)  # 各关节变化量(度)
    change_rate: Dict[str, float] = field(default_factory=dict)       # 各关节变化速率(°/s)
    affected_joints: List[str] = field(default_factory=list)           # 受影响关节
    change_type: str = "unknown"              # 突变类型


@dataclass
class CoGDisturbance:
    """重心偏移突变"""
    post_disturbance_cog: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    offset_jump: float = 0.0                  # 偏移突增量(mm)
    offset_jump_rate: float = 0.0             # 偏移突增速率(mm/s)
    current_risk_level: str = "stable"


@dataclass
class EnvironmentalInfo:
    """环境扰动信息"""
    wind_pressure: float = 0.0                # 风压(Pa)
    ground_vibration: float = 0.0             # 地面震动(m/s²)
    platform_motion: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 平台运动
    source_estimate: str = "unknown"          # 外力来源估计
    is_persistent: bool = False               # 持续性/瞬时性


@dataclass
class SteadyStateParams:
    """稳态参数（抗扰前锁存）"""
    static_stiffness: float = 0.5
    static_damping: float = 0.3
    max_allowed_offset: float = 30.0          # 最大允许偏移(mm)
    steady_tolerance: float = 2.0


@dataclass
class AntiDisturbanceCommand:
    """快速平衡纠偏指令"""
    command_id: str
    emergency_joints: Dict[str, float] = field(default_factory=dict)   # 关节→抗扰力矩(Nm)
    response_priority: Dict[str, int] = field(default_factory=dict)    # 关节→优先级
    response_window_ms: float = 5.0           # 响应时间窗口(ms)
    anti_disturbance_direction: str = "auto"


@dataclass
class SuppressionParams:
    """扰动抑制参数"""
    increased_stiffness: float = 1.0          # 增大后的刚度系数
    increased_damping: float = 1.0            # 增大后的阻尼系数
    reduced_steady_tolerance: float = 2.0     # 降低后的稳态容差
    elevated_response_threshold: float = 1.0  # 升高后的响应阈值


@dataclass
class InstantPostureReinforcement:
    """瞬时体态加固"""
    core_tightness: float = 0.5               # 核心收紧度[0,1]
    knee_lock_coefficient: float = 0.0        # 膝锁定系数
    ankle_lock_coefficient: float = 0.0       # 踝锁定系数
    support_base_expansion: float = 0.0       # 支撑基底扩大(m)
    arm_balance_torque: float = 0.0           # 手臂平衡辅助力矩(Nm)


@dataclass
class DisturbanceRecoveryState:
    """扰动恢复状态"""
    disturbance_id: str
    recovery_progress: float = 0.0            # 恢复进度[0,1]
    residual_offset: float = 0.0              # 残余偏移量(mm)
    residual_vibration: float = 0.0           # 残余振动量
    estimated_remaining_time: float = 0.0     # 预计恢复剩余时间(秒)
    fully_recovered: bool = False


@dataclass
class DisturbanceEventRecord:
    """扰动事件记录"""
    event_id: str
    disturbance_type: DisturbanceType
    magnitude: float = 0.0                    # 扰动幅度
    affected_joints: List[str] = field(default_factory=list)
    strategy_used: str = ""
    recovery_time: float = 0.0                # 恢复时间(秒)
    successfully_resisted: bool = True
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC21_DisturbanceHandler:
    """
    MCC-21 外部扰动抗干扰单元
    
    负责:
    1. 实时监测力/触觉和姿态变化率，判定扰动事件
    2. 扰动分类（轻微/中等/强烈接触性、持续性/瞬时非接触）
    3. 抗扰力矩计算（阻抗控制模型）
    4. 瞬时体态加固（核心收紧+关节锁定+手臂平衡辅助）
    5. 扰动后渐进恢复（刚度和阻尼回落）
    6. 区分自主运动与外部扰动（基于运动预期）
    """
    
    # 扰动检测阈值
    FORCE_DETECTION_THRESHOLD = 5.0           # N
    POSE_CHANGE_RATE_THRESHOLD = 50.0         # °/s
    COG_JUMP_THRESHOLD = 10.0                 # mm
    
    # 扰动分类阈值
    LIGHT_FORCE_MAX = 20.0                    # N
    MEDIUM_FORCE_MAX = 60.0                   # N
    
    # 抗扰响应时间(ms)
    ANKLE_RESPONSE_TIME = 5.0
    ANKLE_HIP_RESPONSE_TIME = 8.0
    FULL_BODY_RESPONSE_TIME = 10.0
    
    # Kp/Kd 调整系数
    STIFFNESS_MULTIPLIER_LIGHT = 1.5
    STIFFNESS_MULTIPLIER_MEDIUM = 2.0
    STIFFNESS_MULTIPLIER_STRONG = 3.0
    DAMPING_MULTIPLIER_LIGHT = 2.0
    DAMPING_MULTIPLIER_MEDIUM = 3.0
    DAMPING_MULTIPLIER_STRONG = 4.0
    
    # 持续性扰动判定阈值(秒)
    PERSISTENT_DURATION_THRESHOLD = 5.0
    
    # 连续扰动高频阈值
    HIGH_FREQUENCY_THRESHOLD = 3             # 次
    HIGH_FREQUENCY_WINDOW = 10.0              # 秒
    
    # 力传感器降级时IMU+编码器间接检测额外延迟(ms)
    INDIRECT_DETECTION_DELAY_MS = 7.0
    
    def __init__(self):
        self.module_id = "MCC-21"
        
        # 力传感器状态
        self._force_sensors_active = True
        
        # 当前是否处于抗扰状态
        self._is_resisting = False
        self._active_disturbance_id: Optional[str] = None
        self._disturbance_start_time: float = 0.0
        
        # 最近扰动事件时间戳（用于高频检测）
        self._recent_disturbance_times: List[float] = []
        
        # 统计
        self._total_disturbances = 0
        self._total_resisted = 0
        self._total_failed = 0
        
        print(f"[{self.module_id}] 外部扰动抗干扰单元初始化完成")
    
    # ==================== 扰动检测与分类 ====================
    
    def detect_and_classify(
        self,
        force: Optional[DisturbanceForce],
        pose_change: Optional[PoseSuddenChange],
        cog_disturbance: Optional[CoGDisturbance],
        motion_mode: MotionMode,
        environmental: Optional[EnvironmentalInfo] = None,
        expected_motion: Optional[Dict[str, Any]] = None
    ) -> Tuple[Optional[DisturbanceType], Optional[float]]:
        """
        检测并分类扰动事件
        
        Args:
            force: 外力扰动数据
            pose_change: 姿态突变数据
            cog_disturbance: 重心突变数据
            motion_mode: 当前运动模式
            environmental: 环境扰动信息
            expected_motion: 预期运动信号（用于排除自主运动）
            
        Returns:
            (扰动类型, 扰动幅度)，无扰动时返回(None, None)
        """
        disturbance_type = None
        magnitude = 0.0
        
        # 接触性扰动检测
        if force and force.is_contact and self._force_sensors_active:
            force_mag = math.sqrt(force.force_vector[0]**2 + 
                                 force.force_vector[1]**2 + 
                                 force.force_vector[2]**2)
            
            if force_mag > self.FORCE_DETECTION_THRESHOLD:
                # 区分是否自主运动
                if self._is_self_motion(force, expected_motion):
                    return None, None
                
                if force_mag < self.LIGHT_FORCE_MAX:
                    disturbance_type = DisturbanceType.LIGHT_CONTACT
                elif force_mag < self.MEDIUM_FORCE_MAX:
                    disturbance_type = DisturbanceType.MEDIUM_CONTACT
                else:
                    disturbance_type = DisturbanceType.STRONG_CONTACT
                magnitude = force_mag
        
        # 非接触性扰动（环境）
        if environmental and not disturbance_type:
            if environmental.is_persistent and environmental.wind_pressure > 1.0:
                disturbance_type = DisturbanceType.PERSISTENT_NON_CONTACT
                magnitude = environmental.wind_pressure
            elif environmental.ground_vibration > 0.5:
                disturbance_type = DisturbanceType.INSTANT_NON_CONTACT
                magnitude = environmental.ground_vibration
        
        # 重心或姿态突变（力传感器故障时降级检测）
        if not disturbance_type and (pose_change or cog_disturbance):
            if cog_disturbance and cog_disturbance.offset_jump > self.COG_JUMP_THRESHOLD:
                if cog_disturbance.offset_jump < 20.0:
                    disturbance_type = DisturbanceType.LIGHT_CONTACT
                elif cog_disturbance.offset_jump < 50.0:
                    disturbance_type = DisturbanceType.MEDIUM_CONTACT
                else:
                    disturbance_type = DisturbanceType.STRONG_CONTACT
                magnitude = cog_disturbance.offset_jump
        
        if disturbance_type:
            self._total_disturbances += 1
            self._recent_disturbance_times.append(time.time())
            # 清理旧记录
            self._recent_disturbance_times = [
                t for t in self._recent_disturbance_times
                if time.time() - t < self.HIGH_FREQUENCY_WINDOW
            ]
        
        return disturbance_type, magnitude
    
    def _is_self_motion(
        self, force: DisturbanceForce, expected_motion: Optional[Dict[str, Any]]
    ) -> bool:
        """判断是否为自主运动而非外部扰动"""
        if expected_motion is None:
            return False
        
        expected_force_dir = expected_motion.get("expected_force_direction", 0.0)
        actual_dir = math.degrees(math.atan2(force.force_vector[1], force.force_vector[0]))
        
        dir_diff = abs(actual_dir - expected_force_dir)
        if dir_diff < 30.0 and force.duration < 0.1:
            return True  # 方向和时间符合预期，判定为自主运动
        
        return False
    
    # ==================== 抗扰主流程 ====================
    
    def resist(
        self,
        disturbance_type: DisturbanceType,
        magnitude: float,
        force: Optional[DisturbanceForce],
        pose_change: Optional[PoseSuddenChange],
        cog_disturbance: Optional[CoGDisturbance],
        motion_mode: MotionMode,
        steady_params: SteadyStateParams
    ) -> Tuple[AntiDisturbanceCommand, SuppressionParams, InstantPostureReinforcement]:
        """
        执行抗扰响应
        
        处理流程:
        1. 根据扰动类型和运动模式选择策略
        2. 计算抗扰力矩（阻抗控制）
        3. 生成瞬时体态加固指令
        4. 设置扰动抑制参数
        
        Args:
            disturbance_type: 扰动类型
            magnitude: 扰动幅度
            force: 外力数据
            pose_change: 姿态变化
            cog_disturbance: 重心突变
            motion_mode: 运动模式
            steady_params: 稳态参数
            
        Returns:
            (抗扰指令, 抑制参数, 瞬时体态加固)
        """
        self._is_resisting = True
        self._active_disturbance_id = f"DIST-{uuid.uuid4().hex[:6]}"
        self._disturbance_start_time = time.time()
        self._total_resisted += 1
        
        # 选择策略
        strategy = self._select_strategy(disturbance_type, motion_mode, magnitude)
        
        # 计算响应时间
        if strategy == ResponseStrategy.ANKLE_ONLY:
            response_ms = self.ANKLE_RESPONSE_TIME
        elif strategy == ResponseStrategy.ANKLE_HIP:
            response_ms = self.ANKLE_HIP_RESPONSE_TIME
        else:
            response_ms = self.FULL_BODY_RESPONSE_TIME
        
        # 计算抗扰力矩
        emergency_joints = self._compute_impedance_torques(
            disturbance_type, magnitude, force, cog_disturbance, steady_params
        )
        
        command = AntiDisturbanceCommand(
            command_id=f"ADC-{uuid.uuid4().hex[:6]}",
            emergency_joints=emergency_joints,
            response_priority={"ankle": 0, "knee": 1, "hip": 2, "core": 3},
            response_window_ms=response_ms,
            anti_disturbance_direction="opposite" if force else "auto"
        )
        
        # 抑制参数
        if disturbance_type == DisturbanceType.LIGHT_CONTACT:
            stiff_mult = self.STIFFNESS_MULTIPLIER_LIGHT
            damp_mult = self.DAMPING_MULTIPLIER_LIGHT
        elif disturbance_type == DisturbanceType.MEDIUM_CONTACT:
            stiff_mult = self.STIFFNESS_MULTIPLIER_MEDIUM
            damp_mult = self.DAMPING_MULTIPLIER_MEDIUM
        else:
            stiff_mult = self.STIFFNESS_MULTIPLIER_STRONG
            damp_mult = self.DAMPING_MULTIPLIER_STRONG
        
        suppression = SuppressionParams(
            increased_stiffness=steady_params.static_stiffness * stiff_mult,
            increased_damping=steady_params.static_damping * damp_mult,
            reduced_steady_tolerance=steady_params.steady_tolerance * 0.5,
            elevated_response_threshold=steady_params.max_allowed_offset * 0.7
        )
        
        # 瞬时体态加固
        reinforcement = self._compute_reinforcement(disturbance_type, magnitude, motion_mode)
        
        print(f"[{self.module_id}] 抗扰响应: 类型={disturbance_type.value}, "
              f"幅度={magnitude:.1f}, 策略={strategy.value}, 响应={response_ms:.0f}ms")
        
        return command, suppression, reinforcement
    
    # ==================== 策略选择 ====================
    
    def _select_strategy(
        self, disturbance_type: DisturbanceType, motion_mode: MotionMode, magnitude: float
    ) -> ResponseStrategy:
        """根据扰动类型和运动模式选择抗扰策略"""
        
        if disturbance_type == DisturbanceType.LIGHT_CONTACT:
            if motion_mode in (MotionMode.STATIC_STANDING, MotionMode.STATIC_SITTING):
                return ResponseStrategy.ANKLE_ONLY
            else:
                return ResponseStrategy.ANKLE_HIP
        
        elif disturbance_type == DisturbanceType.MEDIUM_CONTACT:
            if motion_mode == MotionMode.WALKING:
                return ResponseStrategy.ANKLE_HIP
            else:
                return ResponseStrategy.FULL_BODY
        
        elif disturbance_type == DisturbanceType.STRONG_CONTACT:
            if magnitude > 100.0:
                return ResponseStrategy.STEP_RECOVERY
            return ResponseStrategy.FULL_BODY
        
        elif disturbance_type == DisturbanceType.PERSISTENT_NON_CONTACT:
            return ResponseStrategy.PERSISTENT_COMPENSATION
        
        else:
            return ResponseStrategy.ANKLE_HIP
    
    # ==================== 阻抗控制抗扰力矩计算 ====================
    
    def _compute_impedance_torques(
        self,
        disturbance_type: DisturbanceType,
        magnitude: float,
        force: Optional[DisturbanceForce],
        cog: Optional[CoGDisturbance],
        steady: SteadyStateParams
    ) -> Dict[str, float]:
        """
        阻抗控制模型计算抗扰力矩
        
        τ = Kp × Δθ + Kd × Δθ_dot + τ_feedforward
        """
        torques = {}
        
        # 根据扰动类型确定增益倍数
        if disturbance_type == DisturbanceType.LIGHT_CONTACT:
            kp_mult, kd_mult = 1.5, 2.0
        elif disturbance_type == DisturbanceType.MEDIUM_CONTACT:
            kp_mult, kd_mult = 2.0, 3.0
        else:
            kp_mult, kd_mult = 3.0, 4.0
        
        Kp = steady.static_stiffness * kp_mult
        Kd = steady.static_damping * kd_mult
        
        # 等效角度误差
        if cog:
            angle_error = cog.offset_jump * 0.02  # mm转等效角度
            angle_velocity = cog.offset_jump_rate * 0.02
        else:
            angle_error = magnitude * 0.01
            angle_velocity = 0.0
        
        # 主要关节抗扰力矩
        ankle_torque = Kp * angle_error + Kd * angle_velocity
        ankle_torque = max(-80.0, min(80.0, ankle_torque))
        torques["ankle"] = ankle_torque
        
        if disturbance_type in (DisturbanceType.MEDIUM_CONTACT, DisturbanceType.STRONG_CONTACT):
            hip_torque = Kp * angle_error * 1.2 + Kd * angle_velocity
            hip_torque = max(-120.0, min(120.0, hip_torque))
            torques["hip"] = hip_torque
        
        # 前馈力矩（抵抗已知扰动方向）
        if force:
            feedforward = magnitude * 0.3
            torques["feedforward"] = min(50.0, feedforward)
        
        return torques
    
    # ==================== 瞬时体态加固 ====================
    
    def _compute_reinforcement(
        self, disturbance_type: DisturbanceType, magnitude: float, motion_mode: MotionMode
    ) -> InstantPostureReinforcement:
        """生成瞬时体态加固指令"""
        reinforcement = InstantPostureReinforcement()
        
        if disturbance_type == DisturbanceType.STRONG_CONTACT:
            reinforcement.core_tightness = 0.9
            reinforcement.knee_lock_coefficient = 0.8
            reinforcement.ankle_lock_coefficient = 0.7
            reinforcement.support_base_expansion = 0.1  # 扩大支撑面10cm
            reinforcement.arm_balance_torque = magnitude * 0.2
        elif disturbance_type == DisturbanceType.MEDIUM_CONTACT:
            reinforcement.core_tightness = 0.7
            reinforcement.knee_lock_coefficient = 0.4
        else:
            reinforcement.core_tightness = 0.5
        
        return reinforcement
    
    # ==================== 扰动恢复 ====================
    
    def check_recovery(self) -> DisturbanceRecoveryState:
        """
        检查扰动恢复状态
        
        Returns:
            恢复状态
        """
        if not self._is_resisting:
            return DisturbanceRecoveryState(
                disturbance_id="none", recovery_progress=1.0, fully_recovered=True
            )
        
        elapsed = time.time() - self._disturbance_start_time
        recovery_time = 1.0  # 默认1秒恢复
        
        progress = min(1.0, elapsed / recovery_time)
        fully_recovered = progress >= 1.0
        
        if fully_recovered:
            self._is_resisting = False
        
        return DisturbanceRecoveryState(
            disturbance_id=self._active_disturbance_id or "unknown",
            recovery_progress=progress,
            residual_offset=(1.0 - progress) * 10.0,
            residual_vibration=(1.0 - progress) * 0.5,
            estimated_remaining_time=recovery_time - elapsed if not fully_recovered else 0.0,
            fully_recovered=fully_recovered
        )
    
    def apply_recovery_damping(self, current_damping: float) -> float:
        """扰动结束后额外阻尼吸收残余振动（+20%，持续1-2秒）"""
        if self._is_resisting:
            elapsed = time.time() - self._disturbance_start_time
            if elapsed < 1.5:
                return current_damping * 1.2
        return current_damping
    
    # ==================== 高频扰动检测 ====================
    
    def is_high_frequency_disturbance(self) -> bool:
        """检查是否为高频扰动（>3次/10秒）"""
        recent = [t for t in self._recent_disturbance_times 
                 if time.time() - t < self.HIGH_FREQUENCY_WINDOW]
        return len(recent) >= self.HIGH_FREQUENCY_THRESHOLD
    
    # ==================== 力传感器状态 ====================
    
    def set_force_sensors_active(self, active: bool) -> None:
        self._force_sensors_active = active
        if not active:
            print(f"[{self.module_id}] 力传感器标记为不可用，降级为间接检测(+{self.INDIRECT_DETECTION_DELAY_MS:.0f}ms)")
    
    # ==================== 状态查询 ====================
    
    def is_resisting(self) -> bool:
        return self._is_resisting
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_disturbances": self._total_disturbances,
            "total_resisted": self._total_resisted,
            "total_failed": self._total_failed,
            "is_resisting": self._is_resisting,
            "force_sensors_active": self._force_sensors_active,
            "recent_disturbance_count": len(self._recent_disturbance_times),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-21 外部扰动抗干扰单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC21-01] 静态站立轻微接触扰动 → 踝关节策略")
    try:
        handler = MCC21_DisturbanceHandler()
        force = DisturbanceForce(force_vector=(10.0, 0.0, 0.0), application_point=(0.0, 1.0, 0.0),
                                torque_magnitude=10.0, is_contact=True, duration=0.1)
        steady = SteadyStateParams(static_stiffness=0.5, static_damping=0.3, max_allowed_offset=30.0)
        
        dist_type, mag = handler.detect_and_classify(force, None, None, MotionMode.STATIC_STANDING)
        assert dist_type == DisturbanceType.LIGHT_CONTACT, f"应为轻微扰动, 实际={dist_type}"
        
        cmd, supp, reinf = handler.resist(dist_type, mag, force, None, None, MotionMode.STATIC_STANDING, steady)
        assert cmd.response_window_ms <= 5.0, "轻微扰动踝策略响应应≤5ms"
        assert "ankle" in cmd.emergency_joints
        print(f"   响应: {cmd.response_window_ms:.0f}ms, 踝力矩: {cmd.emergency_joints.get('ankle', 0):.1f}Nm")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC21-02] 静态站立强烈扰动 → 全身响应+体态加固")
    try:
        handler = MCC21_DisturbanceHandler()
        force = DisturbanceForce(force_vector=(80.0, 0.0, 0.0), is_contact=True, duration=0.3)
        steady = SteadyStateParams(static_stiffness=0.5, static_damping=0.3)
        
        dist_type, mag = handler.detect_and_classify(force, None, None, MotionMode.STATIC_STANDING)
        assert dist_type == DisturbanceType.STRONG_CONTACT, f"应为强烈扰动, 实际={dist_type}"
        
        cmd, supp, reinf = handler.resist(dist_type, mag, force, None, None, MotionMode.STATIC_STANDING, steady)
        assert "hip" in cmd.emergency_joints or "ankle" in cmd.emergency_joints
        assert reinf.core_tightness > 0.7, "强烈扰动应加固核心"
        print(f"   核心收紧: {reinf.core_tightness:.0%}, 膝锁定: {reinf.knee_lock_coefficient:.0%}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC21-03] 行走中侧向扰动 → 踝+髋联合")
    try:
        handler = MCC21_DisturbanceHandler()
        force = DisturbanceForce(force_vector=(40.0, 0.0, 0.0), is_contact=True, duration=0.2)
        steady = SteadyStateParams(static_stiffness=0.5, static_damping=0.3)
        
        dist_type, mag = handler.detect_and_classify(force, None, None, MotionMode.WALKING)
        assert dist_type == DisturbanceType.MEDIUM_CONTACT, f"应为中等扰动, 实际={dist_type}"
        
        cmd, supp, reinf = handler.resist(dist_type, mag, force, None, None, MotionMode.WALKING, steady)
        assert cmd.response_window_ms >= 8.0, "行走中中等扰动应踝+髋联合"
        print(f"   响应: {cmd.response_window_ms:.0f}ms")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC21-04] 持续性大风 → 持续补偿策略")
    try:
        handler = MCC21_DisturbanceHandler()
        env = EnvironmentalInfo(is_persistent=True, wind_pressure=5.0)
        steady = SteadyStateParams(static_stiffness=0.5, static_damping=0.3)
        
        dist_type, mag = handler.detect_and_classify(None, None, None, MotionMode.STATIC_STANDING, environmental=env)
        assert dist_type == DisturbanceType.PERSISTENT_NON_CONTACT, f"应为持续性扰动, 实际={dist_type}"
        
        cmd, supp, reinf = handler.resist(dist_type, mag, None, None, None, MotionMode.STATIC_STANDING, steady)
        assert supp.increased_stiffness > 1.0, "持续扰动应增大刚度"
        print(f"   刚度倍数: {supp.increased_stiffness / steady.static_stiffness:.1f}x")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC21-05] 高频扰动判定危险")
    try:
        handler = MCC21_DisturbanceHandler()
        for _ in range(handler.HIGH_FREQUENCY_THRESHOLD):
            force = DisturbanceForce(force_vector=(15.0, 0.0, 0.0), is_contact=True)
            handler.detect_and_classify(force, None, None, MotionMode.STATIC_STANDING)
        
        assert handler.is_high_frequency_disturbance(), f"应判定为高频扰动"
        print(f"   高频扰动: {handler.is_high_frequency_disturbance()}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC21-06] 自主快速转身不触发抗扰")
    try:
        handler = MCC21_DisturbanceHandler()
        force = DisturbanceForce(force_vector=(10.0, 15.0, 0.0), is_contact=True, duration=0.05)
        expected = {"expected_force_direction": 56.0}  # 方向接近15N→(10,15)的方向
        
        dist_type, mag = handler.detect_and_classify(
            force, None, None, MotionMode.STATIC_STANDING, expected_motion=expected
        )
        assert dist_type is None, "自主运动不应触发抗扰"
        print(f"   自主运动正确跳过")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC21-07] 扰动后残余振动吸收（额外阻尼+20%）")
    try:
        handler = MCC21_DisturbanceHandler()
        force = DisturbanceForce(force_vector=(15.0, 0.0, 0.0), is_contact=True)
        steady = SteadyStateParams(static_damping=0.3)
        
        dist_type, mag = handler.detect_and_classify(force, None, None, MotionMode.STATIC_STANDING)
        handler.resist(dist_type, mag, force, None, None, MotionMode.STATIC_STANDING, steady)
        
        damped = handler.apply_recovery_damping(0.3)
        assert damped > 0.3, f"应增加额外阻尼, 实际={damped:.2f}"
        print(f"   阻尼: 0.3 → {damped:.2f} (+20%)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC21-08] 扰动超出补偿能力触发临界保护")
    try:
        handler = MCC21_DisturbanceHandler()
        force = DisturbanceForce(force_vector=(120.0, 0.0, 0.0), is_contact=True)  # >100N
        steady = SteadyStateParams()
        
        dist_type, mag = handler.detect_and_classify(force, None, None, MotionMode.STATIC_STANDING)
        cmd, supp, reinf = handler.resist(dist_type, mag, force, None, None, MotionMode.STATIC_STANDING, steady)
        # 强烈扰动+大力度=步态恢复策略
        assert reinf.core_tightness > 0.8, "超大扰动应最大加固"
        print(f"   超大扰动加固: 核心={reinf.core_tightness:.0%}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC21-09] 力传感器故障降级检测")
    try:
        handler = MCC21_DisturbanceHandler()
        handler.set_force_sensors_active(False)
        
        # 使用重心突变间接检测
        cog = CoGDisturbance(offset_jump=15.0, offset_jump_rate=30.0)
        
        dist_type, mag = handler.detect_and_classify(None, None, cog, MotionMode.STATIC_STANDING)
        assert dist_type is not None, "力传感器故障时仍应通过IMU/编码器间接检测"
        print(f"   降级检测: {dist_type.value if dist_type else 'none'}, 幅度={mag:.1f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC21-10] 扰动恢复追踪")
    try:
        handler = MCC21_DisturbanceHandler()
        force = DisturbanceForce(force_vector=(10.0, 0.0, 0.0), is_contact=True)
        steady = SteadyStateParams()
        
        dist_type, mag = handler.detect_and_classify(force, None, None, MotionMode.STATIC_STANDING)
        handler.resist(dist_type, mag, force, None, None, MotionMode.STATIC_STANDING, steady)
        
        recovery = handler.check_recovery()
        assert not recovery.fully_recovered, "刚触发不应立即恢复"
        assert 0.0 <= recovery.recovery_progress <= 1.0
        
        time.sleep(1.2)  # 等待恢复
        recovery2 = handler.check_recovery()
        assert recovery2.fully_recovered, "1.2秒后应恢复完成"
        print(f"   恢复进度: {recovery2.recovery_progress:.0%}, 完成: {recovery2.fully_recovered}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")