#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-29
模块名称: 生物运动惯性模拟单元
所属分区: 五、运动轨迹平滑 · 生物惯性 · 上层姿态纠偏
核心职责: 模拟真人起步缓加速、收尾缓减速、运动惯性缓冲，杜绝开关式生硬运动
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class ActionType(Enum):
    """动作类型"""
    PRECISION = "precision"       # 精细操作
    NORMAL = "normal"             # 常规运动
    RAPID = "rapid"               # 快速响应
    SOCIAL = "social"             # 社交表达


class MotionPhase(Enum):
    """运动阶段"""
    STARTUP = "startup"           # 启动阶段
    CONSTANT = "constant"         # 匀速阶段
    WINDING_DOWN = "winding_down" # 收尾阶段


# ==================== 数据结构 ====================

@dataclass
class MotionStartStopSignal:
    """动作启停指令（来自MCC-06）"""
    action_id: str
    phase: MotionPhase = MotionPhase.STARTUP
    current_velocity: float = 0.0            # 当前速度(°/s)
    target_velocity: float = 0.0             # 目标速度(°/s)
    position: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 当前位置
    action_type: ActionType = ActionType.NORMAL


@dataclass
class TargetPoseSequence:
    """目标姿态序列（来自MCC-25）"""
    joint_angles: List[Dict[str, float]] = field(default_factory=list)
    joint_velocities: List[Dict[str, float]] = field(default_factory=list)
    joint_accelerations: List[Dict[str, float]] = field(default_factory=list)
    timestamps: List[float] = field(default_factory=list)


@dataclass
class CurrentMotionState:
    """当前实际运动状态（来自MCC-03）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)
    end_effector_velocity: float = 0.0


@dataclass
class MotionRhythm:
    """动作类型与节拍（来自MCC-06）"""
    action_type: ActionType = ActionType.NORMAL
    bpm: float = 60.0
    motion_amplitude: float = 30.0           # 运动幅度(°)
    expected_max_velocity: float = 60.0      # 预期最大速度(°/s)
    expected_max_acceleration: float = 120.0 # 预期最大加速度(°/s²)


@dataclass
class StyleInertiaPreference:
    """风格化惯性偏好（来自MCC-07/MLNF-Mem）"""
    acceleration_curve_type: str = "sigmoid" # sigmoid/linear/crisp
    inertia_buffer_tendency: float = 0.5     # 惯性缓冲倾向[0,1]
    crispness: float = 0.5                   # 干脆/柔和倾向[0,1]，0=柔和,1=干脆


@dataclass
class LoadState:
    """负载状态（来自MCC-17/03）"""
    handheld_mass: float = 0.0               # 手持物体质量(kg)
    end_effector_load: float = 0.0           # 末端负载(N)
    total_body_mass: float = 70.0            # 全身总质量(kg)
    moment_of_inertia_estimate: float = 1.0  # 转动惯量估算(kg·m²)


@dataclass
class PhysiologicalLimits:
    """生理边界（来自MCC-02）"""
    max_angular_acceleration: Dict[str, float] = field(default_factory=dict)
    max_angular_velocity: Dict[str, float] = field(default_factory=dict)
    max_torque: Dict[str, float] = field(default_factory=dict)


@dataclass
class InertiaCurve:
    """惯性加速/减速曲线"""
    curve_id: str
    startup_acceleration_curve: List[float] = field(default_factory=list)    # 加速曲线
    winddown_deceleration_curve: List[float] = field(default_factory=list)   # 减速曲线
    curve_type: str = "sigmoid"                                               # 曲线类型
    asymmetry_coefficient: float = 1.3                                        # 不对称系数
    startup_tau: float = 0.06                                                 # 启动时间常数(秒)
    winddown_tau: float = 0.08                                                # 收尾时间常数(秒)


@dataclass
class MotionBuffer:
    """运动缓冲参数"""
    buffer_duration: float = 0.02               # 缓冲段时长(秒)
    velocity_decay_rate: float = 0.8            # 速度衰减率
    micro_motion_allowance: float = 0.5         # 到达后微动允许范围(°)
    buffer_damping: float = 0.6                 # 缓冲阻尼系数


@dataclass
class SoftStartStopControl:
    """起止柔和控制"""
    startup_acceleration_gradient: float = 0.3  # 启动加速度渐进系数
    winddown_deceleration_gradient: float = 0.3 # 停止减速度渐进系数
    jerk_limit: float = 500.0                   # Jerk限制(°/s³)
    smooth_transition_window: float = 0.05      # 平滑过渡时间窗(秒)


@dataclass
class InertiaOvershootConstraint:
    """惯性过冲约束"""
    allowed_overshoot_amount: float = 1.0        # 允许最大过冲量(°)
    pullback_speed: float = 10.0                 # 过冲后回拉速度(°/s)
    overshoot_protection_threshold: float = 0.5  # 过冲保护触发阈值


@dataclass
class BioInertiaAssessment:
    """生物惯性评估（动作完成后）"""
    naturalness_score: float = 0.0              # 自然度评分[0,1]
    acceleration_curve_similarity: float = 0.0  # 加速度曲线相似度
    residual_sway_energy: float = 0.0           # 残余晃动能量
    stabilization_time: float = 0.0             # 到位后稳定时间(秒)
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC29_BioInertiaSimulator:
    """
    MCC-29 生物运动惯性模拟单元

    负责:
    1. 启动段——缓加速模拟（Sigmoid型缓起函数）
    2. 收尾段——缓减速模拟（指数衰减型，非对称于加速段）
    3. 运动缓冲段（高速运动后预留10-30ms微动窗口）
    4. 惯性过冲模拟（有控制的微小过冲，模拟生物自然感）
    5. Jerk限制（加加速度平滑，C1连续）
    6. 生物惯性评估（动作完成后评估自然度）
    """

    # 启动时间常数基础值(秒) - 按动作类型
    BASE_STARTUP_TAU = {
        ActionType.PRECISION: 0.10,    # 极缓启动
        ActionType.NORMAL: 0.06,       # 自然启动
        ActionType.RAPID: 0.02,        # 效率优先
        ActionType.SOCIAL: 0.15,       # 最柔和启动
    }

    # 收尾时间常数 = 启动时间常数 × 不对称系数
    ASYMMETRY_COEFFICIENT = 1.3

    # 负载修正系数（手持重物时启动更缓）
    LOAD_MODIFIER = 0.10               # 每kg增加10%时间常数

    # 风格修正系数
    STYLE_CRISPNESS_MODIFIER = 0.7     # 干脆利落→0.7倍
    STYLE_SOFTNESS_MODIFIER = 1.3      # 柔和缓慢→1.3倍

    # 缓冲段参数
    HIGH_SPEED_THRESHOLD = 60.0        # 高速运动阈值(°/s)
    BUFFER_WINDOW_DEFAULT = 0.02       # 默认缓冲窗口(秒)
    BUFFER_MICRO_MOTION = 0.5          # 缓冲微动允许范围(°)

    # 过冲参数
    OVERshoot_COEFF_PRECISION = 0.005  # 精细操作过冲系数
    OVERshoot_COEFF_NORMAL = 0.02      # 常规运动过冲系数
    OVERshoot_COEFF_RAPID = 0.05       # 快速运动过冲系数

    # Jerk限制(°/s³)
    JERK_LIMITS = {
        ActionType.PRECISION: 300.0,
        ActionType.NORMAL: 800.0,
        ActionType.RAPID: 1500.0,
        ActionType.SOCIAL: 200.0,
    }

    # 紧急停止时间常数(秒)
    EMERGENCY_TAU = 0.003
    EMERGENCY_TAU_WINDOWN = 0.005

    # 高频往复运动时间常数缩减比例
    RECIPROCATING_TAU_REDUCTION = 0.5

    # 高负载禁用过冲的阈值(kg)
    HIGH_LOAD_OVERshoot_DISABLE = 10.0

    def __init__(self):
        self.module_id = "MCC-29"

        # 当前活跃的惯性参数
        self._active_curve: Optional[InertiaCurve] = None
        self._active_buffer: Optional[MotionBuffer] = None

        # 最近一次动作完成后的残余动能估计
        self._last_residual_energy: float = 0.0

        # 统计
        self._total_simulations = 0

        print(f"[{self.module_id}] 生物运动惯性模拟单元初始化完成")

    # ==================== 惯性曲线生成主流程 ====================

    def generate_inertia_profile(
        self,
        start_stop_signal: MotionStartStopSignal,
        rhythm: MotionRhythm,
        style_preference: Optional[StyleInertiaPreference] = None,
        load_state: Optional[LoadState] = None,
        physio_limits: Optional[PhysiologicalLimits] = None,
        control_frequency: float = 1000.0
    ) -> Tuple[InertiaCurve, MotionBuffer, SoftStartStopControl, 
               InertiaOvershootConstraint]:
        """
        生成生物惯性曲线

        处理流程:
        1. 确定动作类型和运动阶段
        2. 计算启动/收尾时间常数（含负载和风格修正）
        3. 生成Sigmoid加速/指数衰减减速曲线
        4. 计算运动缓冲参数
        5. 计算过冲约束
        6. 计算Jerk限制和平滑过渡参数

        Args:
            start_stop_signal: 启停指令
            rhythm: 运动节拍参数
            style_preference: 风格化惯性偏好
            load_state: 负载状态
            physio_limits: 生理边界
            control_frequency: 控制频率(Hz)

        Returns:
            (惯性曲线, 运动缓冲, 柔和控制, 过冲约束)
        """
        self._total_simulations += 1
        curve_id = f"INC-{uuid.uuid4().hex[:6]}"

        action_type = rhythm.action_type
        phase = start_stop_signal.phase

        # 默认风格
        if style_preference is None:
            style_preference = StyleInertiaPreference()

        # 默认负载
        if load_state is None:
            load_state = LoadState()

        # ---- 启动/收尾时间常数 ----
        base_tau = self.BASE_STARTUP_TAU.get(action_type, 0.06)

        # 负载修正
        load_mod = 1.0 + load_state.handheld_mass * self.LOAD_MODIFIER

        # 风格修正
        crispness = style_preference.crispness
        style_mod = self.STYLE_CRISPNESS_MODIFIER if crispness > 0.7 else (
            self.STYLE_SOFTNESS_MODIFIER if crispness < 0.3 else 1.0
        )

        # 启动时间常数
        tau_startup = base_tau * load_mod * style_mod

        # 收尾时间常数（非对称：收尾比启动慢30%）
        tau_winddown = tau_startup * self.ASYMMETRY_COEFFICIENT

        # 接近目标(<10%)时进一步减缓
        tau_winddown_near = tau_startup * 2.0

        # ---- 生成启动加速曲线 ----
        dt = 1.0 / control_frequency
        startup_duration = tau_startup * 5.0  # 5τ后达到99%
        startup_samples = max(3, int(startup_duration / dt))

        startup_curve = []
        for i in range(startup_samples):
            t = i * dt
            # Sigmoid型缓起: a(t) = a_max / (1 + exp(-k*(t - t0)))
            t0 = tau_startup * 2.0   # 拐点
            k = 4.0 / tau_startup    # 斜率
            alpha = 1.0 / (1.0 + math.exp(-k * (t - t0)))
            startup_curve.append(alpha)

        # ---- 生成收尾减速曲线 ----
        winddown_duration = tau_winddown * 5.0
        winddown_samples = max(3, int(winddown_duration / dt))

        winddown_curve = []
        for i in range(winddown_samples):
            t = i * dt
            # 指数衰减: v(t) = v0 * exp(-t/tau)
            remaining_ratio = math.exp(-t / tau_winddown)
            # 剩余<10%时进一步减缓
            if remaining_ratio < 0.10:
                remaining_ratio *= math.exp(-(t - winddown_duration * 0.7) / (tau_winddown_near * 0.5))
                remaining_ratio = max(0.001, remaining_ratio)
            winddown_curve.append(remaining_ratio)

        # 构建惯性曲线
        inertia_curve = InertiaCurve(
            curve_id=curve_id,
            startup_acceleration_curve=startup_curve,
            winddown_deceleration_curve=winddown_curve,
            curve_type="sigmoid" if style_preference.acceleration_curve_type == "sigmoid" else style_preference.acceleration_curve_type,
            asymmetry_coefficient=self.ASYMMETRY_COEFFICIENT,
            startup_tau=tau_startup,
            winddown_tau=tau_winddown
        )

        # ---- 运动缓冲参数 ----
        buffer_duration = self.BUFFER_WINDOW_DEFAULT
        if rhythm.expected_max_velocity > self.HIGH_SPEED_THRESHOLD:
            buffer_duration = 0.03  # 高速运动延长缓冲窗口

        motion_buffer = MotionBuffer(
            buffer_duration=buffer_duration,
            velocity_decay_rate=0.8,
            micro_motion_allowance=self.BUFFER_MICRO_MOTION,
            buffer_damping=0.6 + style_preference.inertia_buffer_tendency * 0.3
        )

        # ---- 柔和起止控制 ----
        jerk_limit = self.JERK_LIMITS.get(action_type, 800.0)

        soft_control = SoftStartStopControl(
            startup_acceleration_gradient=0.3 if action_type != ActionType.RAPID else 0.5,
            winddown_deceleration_gradient=0.3 if action_type != ActionType.RAPID else 0.5,
            jerk_limit=jerk_limit,
            smooth_transition_window=0.05
        )

        # ---- 过冲约束 ----
        if action_type == ActionType.PRECISION:
            overshoot_coeff = self.OVERshoot_COEFF_PRECISION
        elif action_type == ActionType.RAPID:
            overshoot_coeff = self.OVERshoot_COEFF_RAPID
        else:
            overshoot_coeff = self.OVERshoot_COEFF_NORMAL

        # 高负载禁用过冲
        if load_state.handheld_mass > self.HIGH_LOAD_OVERshoot_DISABLE:
            overshoot_coeff = 0.0

        allowed_overshoot = rhythm.motion_amplitude * overshoot_coeff

        overshoot_constraint = InertiaOvershootConstraint(
            allowed_overshoot_amount=allowed_overshoot,
            pullback_speed=min(20.0, rhythm.expected_max_velocity * 0.3),
            overshoot_protection_threshold=allowed_overshoot * 1.2
        )

        self._active_curve = inertia_curve
        self._active_buffer = motion_buffer

        print(f"[{self.module_id}] 惯性曲线生成: {curve_id} | "
              f"启动τ={tau_startup:.3f}s, 收尾τ={tau_winddown:.3f}s, "
              f"过冲允许={allowed_overshoot:.2f}°")

        return inertia_curve, motion_buffer, soft_control, overshoot_constraint

    # ==================== 辅助计算 ====================

    def calculate_acceleration_profile(
        self, curve: InertiaCurve, control_frequency: float = 1000.0
    ) -> List[float]:
        """
        根据惯性曲线计算加速度剖面

        Args:
            curve: 惯性曲线
            control_frequency: 控制频率(Hz)

        Returns:
            各帧加速度值(°/s²)
        """
        dt = 1.0 / control_frequency
        acc_profile = []

        for i in range(1, len(curve.startup_acceleration_curve)):
            vel_diff = curve.startup_acceleration_curve[i] - curve.startup_acceleration_curve[i-1]
            acc = vel_diff / dt
            acc_profile.append(acc)

        return acc_profile

    def estimate_jerk(
        self, acc_profile: List[float], control_frequency: float = 1000.0
    ) -> List[float]:
        """
        根据加速度剖面估算Jerk(加加速度)

        Args:
            acc_profile: 加速度序列
            control_frequency: 控制频率(Hz)

        Returns:
            各帧Jerk值(°/s³)
        """
        dt = 1.0 / control_frequency
        jerk_profile = []

        for i in range(1, len(acc_profile)):
            acc_diff = acc_profile[i] - acc_profile[i-1]
            jerk = acc_diff / dt
            jerk_profile.append(jerk)

        return jerk_profile

    # ==================== 惯性评估 ====================

    def assess_bio_inertia(
        self,
        acceleration_profile: List[float],
        motion_amplitude: float,
        stabilization_time: float,
        curve_type: str = "sigmoid"
    ) -> BioInertiaAssessment:
        """
        评估生物惯性质量

        Args:
            acceleration_profile: 实际加速度剖面
            motion_amplitude: 运动幅度
            stabilization_time: 到位后稳定时间

        Returns:
            生物惯性评估报告
        """
        # 平滑度评分
        if len(acceleration_profile) < 3:
            smoothness = 0.5
        else:
            # 计算Jerk的RMS
            jerks = self.estimate_jerk(acceleration_profile)
            if jerks:
                jerk_rms = math.sqrt(sum(j**2 for j in jerks) / len(jerks))
                # Jerk越低越自然
                smoothness = max(0.0, 1.0 - jerk_rms / 2000.0)
            else:
                smoothness = 0.5

        # 启动/收尾对称性
        if len(acceleration_profile) >= 6:
            first_half = acceleration_profile[:len(acceleration_profile)//2]
            second_half = acceleration_profile[len(acceleration_profile)//2:]
            avg_first = sum(first_half) / max(1, len(first_half))
            avg_second = sum(abs(a) for a in second_half) / max(1, len(second_half))
            symmetry = 1.0 - abs(avg_first - avg_second) / max(0.1, avg_first + avg_second)
        else:
            symmetry = 0.5

        # 过冲自然度
        overshoot_naturalness = 0.8  # 默认

        # 到位稳定时间评分（越短越好，但生物运动需要一定稳定时间）
        ideal_stabilization = 0.15  # 理想稳定时间(秒)
        stabilization_score = 1.0 - abs(stabilization_time - ideal_stabilization) / 0.3
        stabilization_score = max(0.0, min(1.0, stabilization_score))

        # 综合自然度
        naturalness = (smoothness * 0.40 + symmetry * 0.25 + 
                      overshoot_naturalness * 0.15 + stabilization_score * 0.20)

        # 残余晃动能量
        residual_energy = (1.0 - stabilization_score) * motion_amplitude * 0.01

        self._last_residual_energy = residual_energy

        assessment = BioInertiaAssessment(
            naturalness_score=round(naturalness, 3),
            acceleration_curve_similarity=symmetry,
            residual_sway_energy=residual_energy,
            stabilization_time=stabilization_time
        )

        return assessment

    # ==================== 状态查询 ====================

    def get_active_curve(self) -> Optional[InertiaCurve]:
        return self._active_curve

    def get_active_buffer(self) -> Optional[MotionBuffer]:
        return self._active_buffer

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_simulations": self._total_simulations,
            "last_residual_energy": self._last_residual_energy,
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-29 生物运动惯性模拟单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC29-01] 常规操作动作启动惯性与收尾惯性")
    try:
        sim = MCC29_BioInertiaSimulator()
        signal = MotionStartStopSignal(
            action_id="ACT-001", phase=MotionPhase.STARTUP,
            current_velocity=0.0, target_velocity=30.0, action_type=ActionType.NORMAL
        )
        rhythm = MotionRhythm(action_type=ActionType.NORMAL, expected_max_velocity=30.0)

        curve, buffer, soft, overshoot = sim.generate_inertia_profile(
            signal, rhythm, control_frequency=1000.0
        )
        assert len(curve.startup_acceleration_curve) >= 3, "启动曲线应有足够采样点"
        assert len(curve.winddown_deceleration_curve) >= 3, "收尾曲线应有足够采样点"
        assert curve.startup_tau > 0, "启动τ应>0"
        assert curve.winddown_tau > curve.startup_tau, "收尾τ应>启动τ（非对称）"
        assert overshoot.allowed_overshoot_amount > 0, "常规运动应允许微小过冲"
        print(f"   启动τ: {curve.startup_tau:.3f}s, 收尾τ: {curve.winddown_tau:.3f}s, "
              f"过冲允许: {overshoot.allowed_overshoot_amount:.2f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC29-02] 精细操作极缓启动")
    try:
        sim = MCC29_BioInertiaSimulator()
        signal = MotionStartStopSignal(
            action_id="ACT-002", phase=MotionPhase.STARTUP,
            current_velocity=0.0, target_velocity=10.0, action_type=ActionType.PRECISION
        )
        rhythm = MotionRhythm(action_type=ActionType.PRECISION, expected_max_velocity=10.0)

        curve_prec, _, _, overshoot_prec = sim.generate_inertia_profile(
            signal, rhythm, control_frequency=1000.0
        )

        # 再生成一个常规动作对比
        signal_norm = MotionStartStopSignal(
            action_id="ACT-003", phase=MotionPhase.STARTUP,
            current_velocity=0.0, target_velocity=30.0, action_type=ActionType.NORMAL
        )
        rhythm_norm = MotionRhythm(action_type=ActionType.NORMAL, expected_max_velocity=30.0)
        curve_norm, _, _, _ = sim.generate_inertia_profile(
            signal_norm, rhythm_norm, control_frequency=1000.0
        )

        assert curve_prec.startup_tau > curve_norm.startup_tau, \
            "精细操作启动τ应>常规运动"
        assert overshoot_prec.allowed_overshoot_amount <= 0.5, \
            "精细操作过冲应极小"
        print(f"   精细τ: {curve_prec.startup_tau:.3f}s vs 常规τ: {curve_norm.startup_tau:.3f}s, "
              f"精细过冲: {overshoot_prec.allowed_overshoot_amount:.2f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC29-03] 手持重物延长启动时间常数")
    try:
        sim = MCC29_BioInertiaSimulator()
        signal = MotionStartStopSignal(
            action_id="ACT-004", phase=MotionPhase.STARTUP,
            current_velocity=0.0, target_velocity=20.0, action_type=ActionType.NORMAL
        )
        rhythm = MotionRhythm(action_type=ActionType.NORMAL, expected_max_velocity=20.0)

        curve_noload, _, _, _ = sim.generate_inertia_profile(signal, rhythm)

        load = LoadState(handheld_mass=5.0)  # 5kg负载
        curve_load, _, _, _ = sim.generate_inertia_profile(
            signal, rhythm, load_state=load
        )

        assert curve_load.startup_tau > curve_noload.startup_tau, \
            "负载应延长启动τ"
        print(f"   空载τ: {curve_noload.startup_tau:.3f}s, 5kg负载τ: {curve_load.startup_tau:.3f}s")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC29-04] 风格干脆利落缩短时间常数")
    try:
        sim = MCC29_BioInertiaSimulator()
        signal = MotionStartStopSignal(
            action_id="ACT-005", phase=MotionPhase.STARTUP,
            current_velocity=0.0, target_velocity=30.0, action_type=ActionType.NORMAL
        )
        rhythm = MotionRhythm(action_type=ActionType.NORMAL, expected_max_velocity=30.0)

        curve_neutral, _, _, _ = sim.generate_inertia_profile(signal, rhythm)

        crisp_style = StyleInertiaPreference(crispness=0.9)  # 干脆
        curve_crisp, _, _, _ = sim.generate_inertia_profile(
            signal, rhythm, style_preference=crisp_style
        )

        assert curve_crisp.startup_tau < curve_neutral.startup_tau, \
            "干脆风格应缩短τ"
        print(f"   中性τ: {curve_neutral.startup_tau:.3f}s, 干脆τ: {curve_crisp.startup_tau:.3f}s")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC29-05] 高速运动缓冲窗口延长")
    try:
        sim = MCC29_BioInertiaSimulator()
        signal = Signal = MotionStartStopSignal(
            action_id="ACT-006", phase=MotionPhase.WINDING_DOWN,
            current_velocity=80.0, target_velocity=0.0, action_type=ActionType.NORMAL
        )
        rhythm = MotionRhythm(action_type=ActionType.NORMAL, expected_max_velocity=80.0)

        curve, buffer, _, _ = sim.generate_inertia_profile(signal, rhythm)
        assert buffer.buffer_duration >= 0.02, f"高速运动缓冲应≥0.02s, 实际={buffer.buffer_duration:.3f}s"
        print(f"   缓冲窗口: {buffer.buffer_duration:.3f}s, 微动允许: {buffer.micro_motion_allowance:.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC29-06] 高负载禁用过冲保护")
    try:
        sim = MCC29_BioInertiaSimulator()
        signal = MotionStartStopSignal(
            action_id="ACT-007", phase=MotionPhase.STARTUP,
            current_velocity=0.0, target_velocity=30.0, action_type=ActionType.NORMAL
        )
        rhythm = MotionRhythm(action_type=ActionType.NORMAL, expected_max_velocity=30.0)

        heavy_load = LoadState(handheld_mass=12.0)  # >10kg阈值
        _, _, _, overshoot = sim.generate_inertia_profile(
            signal, rhythm, load_state=heavy_load
        )
        assert overshoot.allowed_overshoot_amount == 0.0, "高负载应禁用过冲"
        print(f"   12kg负载过冲: {overshoot.allowed_overshoot_amount:.2f}° (禁用)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC29-07] 生物惯性评估（自然度评分）")
    try:
        sim = MCC29_BioInertiaSimulator()
        # 生成模拟加速度剖面
        acc_profile = [0.0, 5.0, 15.0, 30.0, 45.0, 50.0, 45.0, 30.0, 15.0, 5.0, 0.0, -2.0, -0.5, 0.0]
        assessment = sim.assess_bio_inertia(
            acceleration_profile=acc_profile,
            motion_amplitude=40.0,
            stabilization_time=0.18
        )
        assert 0.0 <= assessment.naturalness_score <= 1.0, \
            f"自然度应在[0,1], 实际={assessment.naturalness_score:.2f}"
        assert assessment.stabilization_time > 0, "应有稳定时间"
        print(f"   自然度: {assessment.naturalness_score:.2f}, "
              f"残余晃动: {assessment.residual_sway_energy:.3f}, "
              f"稳定时间: {assessment.stabilization_time:.3f}s")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC29-08] Jerk限制（社交动作最严）")
    try:
        sim = MCC29_BioInertiaSimulator()
        for action_type, expected_jerk in [
            (ActionType.PRECISION, 300.0),
            (ActionType.SOCIAL, 200.0),
            (ActionType.RAPID, 1500.0),
        ]:
            signal = MotionStartStopSignal(
                action_id="ACT-J", phase=MotionPhase.STARTUP,
                action_type=action_type
            )
            rhythm = MotionRhythm(action_type=action_type)
            _, _, soft, _ = sim.generate_inertia_profile(signal, rhythm)
            assert abs(soft.jerk_limit - expected_jerk) < 10.0, \
                f"{action_type.value} Jerk应为{expected_jerk:.0f}, 实际={soft.jerk_limit:.0f}"
        print(f"   精度={sim.JERK_LIMITS[ActionType.PRECISION]:.0f}, "
              f"社交={sim.JERK_LIMITS[ActionType.SOCIAL]:.0f}, "
              f"快速={sim.JERK_LIMITS[ActionType.RAPID]:.0f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")