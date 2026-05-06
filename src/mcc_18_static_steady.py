#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-18
模块名称: 静态稳态维持单元
所属分区: 四、全身重心 · 平衡 · 稳态控制集群
核心职责: 站立、静坐、待机静止状态下，持续微调节体，抵抗微小晃动、自发偏移
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class StaticStrategy(Enum):
    """静态平衡策略"""
    ANKLE = "ankle"           # 踝关节策略（偏移<20mm）
    HIP = "hip"               # 髋关节策略（偏移20-50mm）
    STEP = "step"             # 跨步策略（偏移>50mm）→ 通知MCC-19接管
    NONE = "none"             # 无需干预


class StaticMode(Enum):
    """静态模式"""
    ACTIVE = "active"         # 静态模式激活中
    INACTIVE = "inactive"     # 静态模式未激活（动态运动中）


# ==================== 数据结构 ====================

@dataclass
class CoGOffset:
    """重心偏移数据（来自MCC-17）"""
    horizontal_offset_mm: float = 0.0         # 水平偏移量(mm)
    offset_direction_deg: float = 0.0         # 偏移方向角(度)
    offset_velocity_mm_s: float = 0.0         # 偏移速率(mm/s)
    risk_level: str = "stable"                # 失衡风险等级


@dataclass
class SteadyStateBaseline:
    """基准稳态姿态（来自MCC-14）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)     # 基准关节角度
    anchor_joints: List[str] = field(default_factory=list)           # 锚定关节列表
    steady_tolerance: float = 2.0                                     # 稳态容差(度)
    recovery_priority: Dict[str, int] = field(default_factory=dict)  # 恢复优先级


@dataclass
class MicroBalanceCorrection:
    """微平衡修正量"""
    correction_id: str
    joint_corrections: Dict[str, float] = field(default_factory=dict)   # 各关节微调角度(度)
    correction_torques: Dict[str, float] = field(default_factory=dict)  # 各关节微调力矩(Nm)
    strategy: StaticStrategy = StaticStrategy.NONE
    priority: Dict[str, int] = field(default_factory=dict)              # 修正优先级


@dataclass
class StaticStabilityReport:
    """静态稳定性评估"""
    stability_score: float = 1.0                # 稳定性评分[0,1]
    primary_disturbance: str = "none"           # 主要扰源
    compensation_efficiency: float = 0.0        # 补偿效率
    estimated_recovery_time: float = 0.0        # 预计恢复时间(秒)
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC18_StaticSteady:
    """
    MCC-18 静态稳态维持单元
    
    负责:
    1. 在静态模式下激活微平衡修正
    2. 基于倒立摆模型的静态平衡策略
    3. 踝关节策略：偏移<20mm时踝力矩微调
    4. 髋关节策略：偏移20-50mm时髋角度调整
    5. 跨步策略：偏移>50mm时通知MCC-19接管
    6. PD控制：修正力矩 = Kp×偏移 + Kd×偏移速率
    7. 监测微小扰动（呼吸/心跳等）
    8. 周期性静态稳定性评估
    """
    
    # 偏移量阈值(mm)
    OFFSET_MICRO_THRESHOLD = 5.0       # 微小阈值：低于此值无需干预
    OFFSET_ANKLE_MAX = 20.0            # 踝关节策略上限
    OFFSET_HIP_MAX = 50.0              # 髋关节策略上限（超出则跨步）
    
    # PD控制默认参数
    DEFAULT_KP = 0.5                    # 比例增益
    DEFAULT_KD = 0.15                   # 微分增益
    
    # 修正速度上限(°/s)
    MAX_CORRECTION_SPEED = 2.0
    
    # 静态容差（度）
    STATIC_TOLERANCE = 2.0
    
    # 补偿过程中扰动突增阈值
    DISTURBANCE_SURGE_THRESHOLD = 3.0   # 偏移速率突增倍数
    
    def __init__(self):
        self.module_id = "MCC-18"
        
        # 当前模式
        self._mode: StaticMode = StaticMode.INACTIVE
        
        # 当前策略
        self._active_strategy: StaticStrategy = StaticStrategy.NONE
        
        # 策略权重（用于渐变切换）
        self._strategy_weights: Dict[StaticStrategy, float] = {
            StaticStrategy.ANKLE: 1.0,
            StaticStrategy.HIP: 0.0,
            StaticStrategy.STEP: 0.0,
        }
        
        # 最近稳定性评分历史
        self._stability_history: List[float] = []
        
        # PD控制参数（可被MCC-45覆盖）
        self._kp = self.DEFAULT_KP
        self._kd = self.DEFAULT_KD
        
        # 统计
        self._total_corrections = 0
        self._total_strategy_switches = 0
        self._total_disturbance_events = 0
        
        print(f"[{self.module_id}] 静态稳态维持单元初始化完成, "
              f"Kp={self._kp}, Kd={self._kd}")
    
    # ==================== 模式管理 ====================
    
    def activate(self) -> None:
        """激活静态模式"""
        if self._mode == StaticMode.INACTIVE:
            self._mode = StaticMode.ACTIVE
            self._active_strategy = StaticStrategy.NONE
            print(f"[{self.module_id}] 静态模式已激活")
    
    def deactivate(self) -> None:
        """退出静态模式"""
        self._mode = StaticMode.INACTIVE
        self._active_strategy = StaticStrategy.NONE
        print(f"[{self.module_id}] 静态模式已退出")
    
    def is_active(self) -> bool:
        """检查是否在静态模式"""
        return self._mode == StaticMode.ACTIVE
    
    # ==================== 微平衡修正主流程 ====================
    
    def maintain_stability(
        self,
        cog_offset: CoGOffset,
        current_angles: Dict[str, float],
        baseline: SteadyStateBaseline,
        ground_friction: float = 0.7,
        disturbance_detected: bool = False
    ) -> Tuple[Optional[MicroBalanceCorrection], StaticStrategy, Dict[StaticStrategy, float], StaticStabilityReport]:
        """
        在静态模式下维持稳定性
        
        处理流程:
        1. 判断偏移量是否需要干预
        2. 选择平衡策略（踝/髋/跨步）
        3. 计算PD控制修正量
        4. 生成各关节微调指令
        5. 评估静态稳定性
        
        Args:
            cog_offset: 重心偏移数据
            current_angles: 当前关节角度
            baseline: 基准稳态姿态
            ground_friction: 地面摩擦系数
            disturbance_detected: 是否检测到外部扰动
            
        Returns:
            (微平衡修正量, 当前策略, 策略权重, 稳定性评估)
        """
        if not self.is_active():
            return None, StaticStrategy.NONE, self._strategy_weights, \
                   StaticStabilityReport(stability_score=1.0)
        
        self._total_corrections += 1
        
        offset = abs(cog_offset.horizontal_offset_mm)
        offset_vel = abs(cog_offset.offset_velocity_mm_s)
        
        # 外部扰动突增
        if disturbance_detected:
            self._total_disturbance_events += 1
            print(f"[{self.module_id}] 外部扰动检测: 偏移={offset:.1f}mm, 速率={offset_vel:.1f}mm/s")
        
        # 判断策略
        strategy = self._select_strategy(offset, offset_vel)
        
        if strategy == StaticStrategy.NONE:
            # 偏移极小，无需干预
            stability_score = 1.0 - offset / self.OFFSET_MICRO_THRESHOLD * 0.1
            return None, StaticStrategy.NONE, self._strategy_weights, \
                   StaticStabilityReport(stability_score=stability_score, primary_disturbance="none")
        
        if strategy == StaticStrategy.STEP:
            # 超出静态维持能力，需要动态接管
            print(f"[{self.module_id}] 偏移{offset:.1f}mm > {self.OFFSET_HIP_MAX}mm, "
                  f"请求MCC-19动态平衡接管")
            self._total_strategy_switches += 1
            return None, StaticStrategy.STEP, self._strategy_weights, \
                   StaticStabilityReport(stability_score=0.3, primary_disturbance="large_offset")
        
        # 更新策略权重（渐变过渡）
        self._update_strategy_weights(strategy)
        
        # PD控制计算修正力矩
        correction_torques = self._compute_pd_correction(
            cog_offset, current_angles, baseline, strategy, ground_friction
        )
        
        # 计算修正角度
        joint_corrections = {}
        if strategy == StaticStrategy.ANKLE:
            joint_corrections = self._compute_ankle_correction(cog_offset, current_angles, baseline)
        elif strategy == StaticStrategy.HIP:
            joint_corrections = self._compute_hip_correction(cog_offset, current_angles, baseline)
        
        # 限制修正速度
        joint_corrections = self._clamp_correction_speed(joint_corrections, correction_torques)
        
        correction = MicroBalanceCorrection(
            correction_id=f"MBC-{uuid.uuid4().hex[:6]}",
            joint_corrections=joint_corrections,
            correction_torques=correction_torques,
            strategy=strategy,
            priority={"ankle": 0, "knee": 1, "hip": 2}
        )
        
        # 稳定性评估
        stability_score = max(0.0, 1.0 - offset / self.OFFSET_HIP_MAX)
        self._stability_history.append(stability_score)
        if len(self._stability_history) > 50:
            self._stability_history = self._stability_history[-50:]
        
        compensation_efficiency = 0.0
        if self._stability_history and len(self._stability_history) >= 2:
            # 评估最近两次的改善趋势
            compensation_efficiency = max(0.0, self._stability_history[-1] - self._stability_history[-2])
        
        report = StaticStabilityReport(
            stability_score=stability_score,
            primary_disturbance="cog_offset" if not disturbance_detected else "external",
            compensation_efficiency=compensation_efficiency,
            estimated_recovery_time=offset / max(0.1, self._kp * 10)
        )
        
        return correction, strategy, self._strategy_weights, report
    
    # ==================== 策略选择 ====================
    
    def _select_strategy(self, offset_mm: float, offset_vel_mm_s: float) -> StaticStrategy:
        """根据偏移量选择平衡策略"""
        if offset_mm < self.OFFSET_MICRO_THRESHOLD:
            return StaticStrategy.NONE
        elif offset_mm < self.OFFSET_ANKLE_MAX:
            return StaticStrategy.ANKLE
        elif offset_mm < self.OFFSET_HIP_MAX:
            return StaticStrategy.HIP
        else:
            return StaticStrategy.STEP
    
    def _update_strategy_weights(self, active_strategy: StaticStrategy) -> None:
        """渐变更新策略权重"""
        if active_strategy != self._active_strategy:
            self._total_strategy_switches += 1
            self._active_strategy = active_strategy
        
        target_weights = {s: 1.0 if s == active_strategy else 0.0 for s in StaticStrategy}
        # 平滑过渡（避免权重突变）
        for s in StaticStrategy:
            self._strategy_weights[s] += (target_weights[s] - self._strategy_weights[s]) * 0.3
    
    # ==================== PD控制计算 ====================
    
    def _compute_pd_correction(
        self, cog_offset: CoGOffset, current_angles: Dict[str, float],
        baseline: SteadyStateBaseline, strategy: StaticStrategy, friction: float
    ) -> Dict[str, float]:
        """
        PD控制计算修正力矩
        
        公式: τ_correction = Kp × e + Kd × Δe/Δt
        其中 e = 偏移量（角度误差），Δe/Δt = 偏移速率
        """
        torques = {}
        
        # 将水平偏移换算为等效角度误差
        com_height = 1.0  # 默认重心高度(m)
        angle_error_rad = math.atan(cog_offset.horizontal_offset_mm / 1000.0 / com_height)
        angle_error_deg = math.degrees(angle_error_rad)
        
        # 比例项
        kp = self._kp * friction  # 摩擦修正
        kd = self._kd * friction
        
        # 对踝关节和髋关节施加修正力矩
        if strategy == StaticStrategy.ANKLE:
            ankle_torque = kp * angle_error_deg + kd * cog_offset.offset_velocity_mm_s * 0.1
            torques["ankle"] = ankle_torque
        elif strategy == StaticStrategy.HIP:
            hip_torque = kp * angle_error_deg * 1.5 + kd * cog_offset.offset_velocity_mm_s * 0.15
            torques["hip"] = hip_torque
        
        # 钳位至合理范围
        for joint in torques:
            torques[joint] = max(-50.0, min(50.0, torques[joint]))
        
        return torques
    
    # ==================== 修正角度计算 ====================
    
    def _compute_ankle_correction(
        self, cog_offset: CoGOffset, current_angles: Dict[str, float],
        baseline: SteadyStateBaseline
    ) -> Dict[str, float]:
        """踝关节策略修正角度"""
        corrections = {}
        
        # 根据偏移方向计算踝关节微调
        dir_rad = math.radians(cog_offset.offset_direction_deg)
        pitch_correction = -math.cos(dir_rad) * cog_offset.horizontal_offset_mm * 0.02
        roll_correction = -math.sin(dir_rad) * cog_offset.horizontal_offset_mm * 0.02
        
        if "ankle_pitch" in current_angles:
            corrections["ankle_pitch"] = max(-1.5, min(1.5, pitch_correction))
        if "ankle_roll" in current_angles:
            corrections["ankle_roll"] = max(-1.0, min(1.0, roll_correction))
        
        return corrections
    
    def _compute_hip_correction(
        self, cog_offset: CoGOffset, current_angles: Dict[str, float],
        baseline: SteadyStateBaseline
    ) -> Dict[str, float]:
        """髋关节策略修正角度"""
        corrections = {}
        
        dir_rad = math.radians(cog_offset.offset_direction_deg)
        pitch_correction = -math.cos(dir_rad) * cog_offset.horizontal_offset_mm * 0.03
        roll_correction = -math.sin(dir_rad) * cog_offset.horizontal_offset_mm * 0.02
        
        if "hip_pitch" in current_angles:
            corrections["hip_pitch"] = max(-3.0, min(3.0, pitch_correction))
        
        return corrections
    
    def _clamp_correction_speed(
        self, corrections: Dict[str, float], torques: Dict[str, float]
    ) -> Dict[str, float]:
        """限制修正速度不超过MAX_CORRECTION_SPEED"""
        clamped = {}
        for joint, angle in corrections.items():
            clamped[joint] = max(-self.MAX_CORRECTION_SPEED * 0.05,
                               min(self.MAX_CORRECTION_SPEED * 0.05, angle))
        return clamped
    
    # ==================== 状态查询 ====================
    
    def get_mode(self) -> StaticMode:
        return self._mode
    
    def get_active_strategy(self) -> StaticStrategy:
        return self._active_strategy
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "mode": self._mode.value,
            "active_strategy": self._active_strategy.value,
            "total_corrections": self._total_corrections,
            "total_strategy_switches": self._total_strategy_switches,
            "total_disturbance_events": self._total_disturbance_events,
            "stability_history_size": len(self._stability_history),
            "kp": self._kp,
            "kd": self._kd,
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    import math
    
    print("=" * 60)
    print("MCC-18 静态稳态维持单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC18-01] 微小偏移无需干预（<5mm）")
    try:
        steady = MCC18_StaticSteady()
        steady.activate()
        cog = CoGOffset(horizontal_offset_mm=3.0, offset_velocity_mm_s=0.5, risk_level="stable")
        angles = {"ankle_pitch": 0.0, "hip_pitch": 0.0}
        baseline = SteadyStateBaseline(joint_angles={"ankle_pitch": 0.0, "hip_pitch": 0.0})
        
        correction, strategy, weights, report = steady.maintain_stability(cog, angles, baseline)
        assert strategy == StaticStrategy.NONE, f"微小偏移应无需干预, 实际={strategy.value}"
        assert correction is None
        assert report.stability_score > 0.9
        print(f"   偏移3mm: 策略={strategy.value}, 稳定性={report.stability_score:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC18-02] 中等偏移触发踝关节策略（<20mm）")
    try:
        steady = MCC18_StaticSteady()
        steady.activate()
        cog = CoGOffset(horizontal_offset_mm=12.0, offset_velocity_mm_s=2.0, risk_level="attention")
        angles = {"ankle_pitch": 0.0, "hip_pitch": 0.0}
        baseline = SteadyStateBaseline(joint_angles={"ankle_pitch": 0.0, "hip_pitch": 0.0})
        
        correction, strategy, weights, report = steady.maintain_stability(cog, angles, baseline)
        assert strategy == StaticStrategy.ANKLE, f"应为踝关节策略, 实际={strategy.value}"
        assert correction is not None, "应有修正量"
        assert "ankle_pitch" in correction.joint_corrections, "应包含踝关节修正"
        assert correction.strategy == StaticStrategy.ANKLE
        print(f"   偏移12mm: 策略={strategy.value}, 踝修正={correction.joint_corrections.get('ankle_pitch', 0):.2f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC18-03] 较大偏移触发髋关节策略（20-50mm）")
    try:
        steady = MCC18_StaticSteady()
        steady.activate()
        cog = CoGOffset(horizontal_offset_mm=35.0, offset_velocity_mm_s=5.0, risk_level="warning")
        angles = {"hip_pitch": 0.0}
        baseline = SteadyStateBaseline(joint_angles={"hip_pitch": 0.0})
        
        correction, strategy, weights, report = steady.maintain_stability(cog, angles, baseline)
        assert strategy == StaticStrategy.HIP, f"应为髋关节策略, 实际={strategy.value}"
        assert correction is not None
        print(f"   偏移35mm: 策略={strategy.value}, 修正={correction.joint_corrections}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC18-04] 过大偏移请求动态接管（>50mm）")
    try:
        steady = MCC18_StaticSteady()
        steady.activate()
        cog = CoGOffset(horizontal_offset_mm=60.0, offset_velocity_mm_s=15.0, risk_level="danger")
        angles = {}
        baseline = SteadyStateBaseline()
        
        correction, strategy, weights, report = steady.maintain_stability(cog, angles, baseline)
        assert strategy == StaticStrategy.STEP, f"应为跨步策略, 实际={strategy.value}"
        assert correction is None, "超限应返回None等待MCC-19接管"
        assert report.stability_score < 0.5
        print(f"   偏移60mm: 策略={strategy.value}, 稳定性={report.stability_score:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC18-05] 非静态模式不执行修正")
    try:
        steady = MCC18_StaticSteady()
        # 未激活
        cog = CoGOffset(horizontal_offset_mm=15.0)
        correction, strategy, weights, report = steady.maintain_stability(cog, {}, SteadyStateBaseline())
        assert strategy == StaticStrategy.NONE, "未激活应无策略"
        assert correction is None
        assert report.stability_score == 1.0
        print("   未激活模式下正确返回")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC18-06] 外部扰动触发扰动计数")
    try:
        steady = MCC18_StaticSteady()
        steady.activate()
        cog = CoGOffset(horizontal_offset_mm=8.0, offset_velocity_mm_s=12.0, risk_level="attention")  # 偏移速率大
        angles = {"ankle_pitch": 0.0}
        baseline = SteadyStateBaseline(joint_angles={"ankle_pitch": 0.0})
        
        correction, strategy, weights, report = steady.maintain_stability(
            cog, angles, baseline, disturbance_detected=True
        )
        assert steady._total_disturbance_events == 1, f"扰动计数应为1, 实际={steady._total_disturbance_events}"
        print(f"   扰动事件计数: {steady._total_disturbance_events}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC18-07] 策略权重渐变过渡")
    try:
        steady = MCC18_StaticSteady()
        steady.activate()
        # 先触发踝关节
        steady.maintain_stability(
            CoGOffset(horizontal_offset_mm=12.0), {"ankle_pitch": 0.0},
            SteadyStateBaseline(joint_angles={"ankle_pitch": 0.0})
        )
        assert steady._strategy_weights[StaticStrategy.ANKLE] > 0.5, "踝权重应较高"
        # 再触发髋关节
        steady.maintain_stability(
            CoGOffset(horizontal_offset_mm=35.0), {"hip_pitch": 0.0},
            SteadyStateBaseline(joint_angles={"hip_pitch": 0.0})
        )
        assert steady._strategy_weights[StaticStrategy.HIP] > steady._strategy_weights[StaticStrategy.ANKLE], \
            "髋权重应逐渐超过踝"
        print(f"   策略权重: ANKLE={steady._strategy_weights[StaticStrategy.ANKLE]:.2f}, "
              f"HIP={steady._strategy_weights[StaticStrategy.HIP]:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC18-08] 连续稳定性追踪")
    try:
        steady = MCC18_StaticSteady()
        steady.activate()
        baseline = SteadyStateBaseline(joint_angles={"ankle_pitch": 0.0})
        
        for offset in [5.0, 8.0, 6.0, 4.0, 2.0]:
            cog = CoGOffset(horizontal_offset_mm=offset, offset_velocity_mm_s=0.5)
            steady.maintain_stability(cog, {"ankle_pitch": 0.0}, baseline)
        
        assert len(steady._stability_history) == 5, f"应有5次历史记录, 实际={len(steady._stability_history)}"
        # 最后偏移2mm，稳定性应恢复
        assert steady._stability_history[-1] > 0.9, f"稳定性应恢复, 实际={steady._stability_history[-1]:.2f}"
        print(f"   稳定性历史: {[f'{s:.2f}' for s in steady._stability_history]}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")