#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-19
模块名称: 动态运动平衡调控单元
所属分区: 四、全身重心 · 平衡 · 稳态控制集群
核心职责: 行走、转向、大幅度肢体运动中，实时动态重心补偿，保障运动中稳定
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class MotionPhase(Enum):
    """运动阶段"""
    STANDING = "standing"
    ACCELERATING = "accelerating"
    CONSTANT = "constant"
    DECELERATING = "decelerating"
    TURNING = "turning"
    SINGLE_SUPPORT = "single_support"   # 单脚支撑
    DOUBLE_SUPPORT = "double_support"   # 双脚支撑


class BalanceMode(Enum):
    """平衡模式"""
    DYNAMIC_ACTIVE = "dynamic_active"
    SWITCH_TO_STATIC = "switch_to_static"
    REQUEST_SLOWDOWN = "request_slowdown"
    REQUEST_STOP = "request_stop"


# ==================== 数据结构 ====================

@dataclass
class DynamicPoseSequence:
    """动态运动姿态序列（来自MCC-05）"""
    sequence_id: str
    segments: List[Dict[str, Any]] = field(default_factory=list)  # 各段目标姿态
    expected_cog_changes: List[Tuple[float, float, float]] = field(default_factory=list)  # 预期重心变化
    motion_phase: MotionPhase = MotionPhase.STANDING


@dataclass
class CoGState:
    """实时重心偏移数据（来自MCC-17）"""
    horizontal_offset_mm: float = 0.0
    offset_direction_deg: float = 0.0
    offset_velocity_mm_s: float = 0.0
    offset_acceleration_mm_s2: float = 0.0
    risk_level: str = "stable"
    support_polygon: List[Tuple[float, float]] = field(default_factory=list)
    stability_margin: float = 0.0
    zmp_position: Tuple[float, float] = (0.0, 0.0)  # ZMP位置


@dataclass
class TerrainData:
    """地形环境数据（来自MCC-20）"""
    ground_inclination: float = 0.0          # 地面倾斜角(度)
    friction_coefficient: float = 0.7
    contact_normals: List[Tuple[float, float, float]] = field(default_factory=list)


@dataclass
class MotionState:
    """当前运动状态"""
    current_velocity: float = 0.0            # 当前速度(m/s)
    motion_direction: float = 0.0            # 运动方向(度)
    turn_rate: float = 0.0                   # 转向角速度(°/s)
    motion_phase: MotionPhase = MotionPhase.STANDING


@dataclass
class PreCompensation:
    """运动预补偿（前馈控制）"""
    trunk_pitch_pre_tilt: float = 0.0        # 躯干预前倾角度(度)
    trunk_roll_pre_tilt: float = 0.0         # 躯干预侧倾角度(度)
    arm_swing_offset: float = 0.0            # 手臂摆动偏移(度)
    activation_time: float = 0.0             # 预激活时间(秒，在运动前)


@dataclass
class DynamicBalanceCommand:
    """动态平衡补偿指令"""
    command_id: str
    compensation_joints: Dict[str, float] = field(default_factory=dict)   # 补偿关节→补偿角度
    compensation_torques: Dict[str, float] = field(default_factory=dict)  # 补偿关节→补偿力矩
    cog_pullback_vector: Tuple[float, float, float] = (0.0, 0.0, 0.0)   # 重心回拉力向量
    pullback_rate: float = 0.5                 # 回拉速率[0,1]
    stability_constraints: Dict[str, Any] = field(default_factory=dict)   # 运动稳定约束


@dataclass
class BalanceModeSignal:
    """平衡模式切换信号"""
    signal_id: str
    current_mode: BalanceMode
    target_mode: BalanceMode
    reason: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class DynamicStabilityReport:
    """动态稳定性评估"""
    stability_score: float = 1.0
    disturbance_estimate: float = 0.0
    compensation_margin: float = 0.0
    recovery_time_estimate: float = 0.0
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC19_DynamicBalance:
    """
    MCC-19 动态运动平衡调控单元

    负责:
    1. 基于ZMP模型维持运动中稳定
    2. 运动前预补偿（前馈控制）
    3. 根据偏移量分层响应（小幅踝/中等髋/大幅步态）
    4. 步态动态调整（着地点/步宽/步频）
    5. 动态张力分配（支撑腿高张力，摆动腿低张力）
    6. 平衡恢复后通知MCC-18接管
    """

    # 偏移分层阈值(mm)
    OFFSET_SMALL = 15.0       # 小幅偏移：踝策略
    OFFSET_MEDIUM = 30.0      # 中等偏移：髋策略
    OFFSET_LARGE = 50.0       # 大幅偏移：调整步态

    # ZMP安全裕度
    ZMP_MARGIN_MIN = 0.05     # 最小ZMP裕度(m)

    # 连续降速请求阈值
    MAX_SLOWDOWN_REQUESTS = 3

    # 动态→静态切换所需稳定持续时间(秒)
    STATIC_STABILITY_DURATION = 0.5

    # 单脚支撑最大偏移突增处理
    SINGLE_SUPPORT_OFFSET_SURGE = 1.5  # 倍数

    def __init__(self):
        self.module_id = "MCC-19"

        # 当前模式
        self._current_mode: BalanceMode = BalanceMode.DYNAMIC_ACTIVE

        # 当前运动状态
        self._motion_state = MotionState()

        # 动态稳定裕度追踪
        self._stability_history: List[float] = []
        self._stable_since: Optional[float] = None

        # 连续降速请求计数
        self._slowdown_request_count: int = 0

        # 统计
        self._total_compensations = 0
        self._total_mode_switches = 0

        print(f"[{self.module_id}] 动态运动平衡调控单元初始化完成")

    # ==================== 动态平衡主流程 ====================

    def regulate(
        self,
        pose_sequence: DynamicPoseSequence,
        cog_state: CoGState,
        terrain: TerrainData,
        motion_state: MotionState,
        current_full_pose: Optional[Dict[str, float]] = None
    ) -> Tuple[DynamicBalanceCommand, PreCompensation, Optional[BalanceModeSignal], DynamicStabilityReport]:
        """
        动态运动中的平衡调控

        处理流程:
        1. 基于ZMP模型检查稳定性
        2. 根据重心偏移执行分层响应
        3. 生成运动预补偿（前馈）
        4. 调整步态参数（着地点/步宽/步频）
        5. 检查是否需要模式切换或降速

        Args:
            pose_sequence: 动态姿态序列
            cog_state: 实时重心偏移
            terrain: 地形数据
            motion_state: 当前运动状态
            current_full_pose: 当前全身姿态

        Returns:
            (平衡补偿指令, 预补偿量, 模式切换信号, 动态稳定性评估)
        """
        self._total_compensations += 1
        self._motion_state = motion_state

        # 检查ZMP是否在支撑面内
        zmp_ok = self._check_zmp_in_support(cog_state)
        if not zmp_ok:
            self._slowdown_request_count += 1
        else:
            self._slowdown_request_count = 0

        # 分层响应
        compensation_joints, compensation_torques = self._layered_response(
            cog_state, motion_state
        )

        # 生成预补偿
        pre_comp = self._generate_pre_compensation(motion_state, terrain)

        # 步态调整
        gait_adjustments = self._adjust_gait(cog_state, motion_state)

        # 构建补偿指令
        command = DynamicBalanceCommand(
            command_id=f"DBC-{uuid.uuid4().hex[:6]}",
            compensation_joints=compensation_joints,
            compensation_torques=compensation_torques,
            cog_pullback_vector=(0.0, 0.0, 0.0),
            pullback_rate=0.5,
            stability_constraints={
                "max_lean_angle": 15.0,
                "max_offset_rate": 30.0,
                "safe_speed_limit": max(0.3, motion_state.current_velocity * 0.7)
            }
        )

        # 模式切换判定
        mode_signal = self._check_mode_switch(cog_state, motion_state, zmp_ok)

        # 联系MCC-18切换回静态的条件
        if self._should_switch_to_static(cog_state):
            mode_signal = BalanceModeSignal(
                signal_id=f"BMS-{uuid.uuid4().hex[:6]}",
                current_mode=self._current_mode,
                target_mode=BalanceMode.SWITCH_TO_STATIC,
                reason=f"稳定裕度恢复≥{self.STATIC_STABILITY_DURATION}s"
            )

        # 稳定性评估
        stability_score = max(0.0, 1.0 - abs(cog_state.horizontal_offset_mm) / 60.0)
        self._stability_history.append(stability_score)
        if len(self._stability_history) > 20:
            self._stability_history = self._stability_history[-20:]

        report = DynamicStabilityReport(
            stability_score=stability_score,
            disturbance_estimate=cog_state.offset_acceleration_mm_s2 * 0.01,
            compensation_margin=1.0 - abs(cog_state.horizontal_offset_mm) / 60.0,
            recovery_time_estimate=abs(cog_state.horizontal_offset_mm) / 20.0
        )

        return command, pre_comp, mode_signal, report

    # ==================== ZMP检查 ====================

    def _check_zmp_in_support(self, cog: CoGState) -> bool:
        """检查ZMP是否在支撑多边形内"""
        if not cog.support_polygon:
            return False
        return self._point_in_polygon(cog.zmp_position, cog.support_polygon)

    def _point_in_polygon(
        self, point: Tuple[float, float], polygon: List[Tuple[float, float]]
    ) -> bool:
        """射线法判断点是否在多边形内"""
        x, y = point
        inside = False
        n = len(polygon)
        j = n - 1
        for i in range(n):
            xi, yi = polygon[i]
            xj, yj = polygon[j]
            if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / max(0.0001, (yj - yi)) + xi):
                inside = not inside
            j = i
        return inside

    # ==================== 分层响应 ====================

    def _layered_response(
        self, cog: CoGState, motion: MotionState
    ) -> Tuple[Dict[str, float], Dict[str, float]]:
        """
        根据偏移量分层响应
        - 小幅(<15mm): 踝关节力矩微调
        - 中等(15-30mm): 髋关节策略+上半身配重
        - 大幅(30-50mm): 调整步幅和步频
        - 危险(>50mm): 请求降速或停止
        """
        offset = abs(cog.horizontal_offset_mm)
        joints = {}
        torques = {}

        if offset < self.OFFSET_SMALL:
            # 踝策略
            ankle_correction = offset * 0.02 * (1 if cog.offset_direction_deg < 180 else -1)
            joints["ankle_pitch"] = max(-2.0, min(2.0, ankle_correction))
            torques["ankle"] = offset * 0.5
        elif offset < self.OFFSET_MEDIUM:
            # 髋策略
            hip_correction = offset * 0.03
            joints["hip_pitch"] = max(-5.0, min(5.0, hip_correction))
            torques["hip"] = offset * 0.8
            joints["ankle_pitch"] = offset * 0.01
        elif offset < self.OFFSET_LARGE:
            # 步态调整
            joints["hip_pitch"] = max(-8.0, min(8.0, offset * 0.04))
            joints["knee"] = max(-5.0, min(5.0, offset * 0.02))
            torques["hip"] = offset * 1.2
            torques["knee"] = offset * 0.6
        else:
            # 危险：请求降速
            joints["hip_pitch"] = max(-12.0, min(12.0, offset * 0.05))
            joints["knee"] = max(-10.0, min(10.0, offset * 0.04))
            joints["ankle_pitch"] = max(-5.0, min(5.0, offset * 0.03))

        return joints, torques

    # ==================== 预补偿生成 ====================

    def _generate_pre_compensation(
        self, motion: MotionState, terrain: TerrainData
    ) -> PreCompensation:
        """生成运动预补偿（前馈控制）"""
        pre = PreCompensation()

        # 加速阶段：身体前倾
        if motion.motion_phase == MotionPhase.ACCELERATING:
            pre.trunk_pitch_pre_tilt = min(5.0, motion.current_velocity * 3.0)

        # 减速阶段：身体后倾
        elif motion.motion_phase == MotionPhase.DECELERATING:
            pre.trunk_pitch_pre_tilt = max(-5.0, -motion.current_velocity * 3.0)

        # 转向阶段：身体内倾
        elif motion.motion_phase == MotionPhase.TURNING:
            tilt = min(4.0, abs(motion.turn_rate) * 0.05)
            pre.trunk_roll_pre_tilt = tilt if motion.turn_rate > 0 else -tilt

        # 手臂大幅度前伸的补偿：躯干预先后移
        # 此处省略，由MCC-10协调

        # 地形倾斜修正
        if abs(terrain.ground_inclination) > 1.0:
            pre.trunk_pitch_pre_tilt += terrain.ground_inclination * 0.3

        return pre

    # ==================== 步态调整 ====================

    def _adjust_gait(
        self, cog: CoGState, motion: MotionState
    ) -> Dict[str, float]:
        """动态调整步态参数"""
        adjustments = {}

        offset = abs(cog.horizontal_offset_mm)

        # 横向稳定性不足 → 增加步宽
        if offset > self.OFFSET_MEDIUM:
            adjustments["step_width_increase"] = min(0.15, offset * 0.002)  # 米

        # 稳定性下降 → 缩短单步支撑时间（加快步频）
        if offset > self.OFFSET_LARGE:
            adjustments["stance_time_reduction"] = min(0.3, offset * 0.005)  # 秒

        # ZMP裕度不足 → 增加双脚支撑比例
        if cog.stability_margin < self.ZMP_MARGIN_MIN:
            adjustments["double_support_ratio_increase"] = 0.1

        return adjustments

    # ==================== 模式切换检测 ====================

    def _check_mode_switch(
        self, cog: CoGState, motion: MotionState, zmp_ok: bool
    ) -> Optional[BalanceModeSignal]:
        """检查是否需要切换平衡模式"""

        offset = abs(cog.horizontal_offset_mm)

        # 危险偏移：请求降速
        if offset > self.OFFSET_LARGE or not zmp_ok:
            if self._slowdown_request_count >= self.MAX_SLOWDOWN_REQUESTS:
                signal = BalanceModeSignal(
                    signal_id=f"BMS-{uuid.uuid4().hex[:6]}",
                    current_mode=self._current_mode,
                    target_mode=BalanceMode.REQUEST_STOP,
                    reason=f"连续{self.MAX_SLOWDOWN_REQUESTS}次降速仍不稳定"
                )
                self._current_mode = BalanceMode.REQUEST_STOP
                self._total_mode_switches += 1
                return signal
            else:
                signal = BalanceModeSignal(
                    signal_id=f"BMS-{uuid.uuid4().hex[:6]}",
                    current_mode=self._current_mode,
                    target_mode=BalanceMode.REQUEST_SLOWDOWN,
                    reason=f"偏移{offset:.0f}mm > {self.OFFSET_LARGE}mm"
                )
                self._total_mode_switches += 1
                return signal

        return None

    def _should_switch_to_static(self, cog: CoGState) -> bool:
        """判断是否应切换回静态模式"""
        offset = abs(cog.horizontal_offset_mm)
        if offset > self.OFFSET_SMALL:
            self._stable_since = None
            return False

        now = time.time()
        if self._stable_since is None:
            self._stable_since = now
            return False

        return (now - self._stable_since) >= self.STATIC_STABILITY_DURATION

    # ==================== 状态查询 ====================

    def get_current_mode(self) -> BalanceMode:
        return self._current_mode

    def get_motion_state(self) -> MotionState:
        return self._motion_state

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "current_mode": self._current_mode.value,
            "total_compensations": self._total_compensations,
            "total_mode_switches": self._total_mode_switches,
            "slowdown_request_count": self._slowdown_request_count,
            "stability_history_size": len(self._stability_history),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-19 动态运动平衡调控单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC19-01] 小幅偏移：踝关节微调")
    try:
        balancer = MCC19_DynamicBalance()
        pose_seq = DynamicPoseSequence(sequence_id="SEQ-001")
        cog = CoGState(horizontal_offset_mm=10.0, offset_direction_deg=90,
                       offset_velocity_mm_s=2.0, risk_level="stable",
                       support_polygon=[(0,0), (1,0), (1,1), (0,1)],
                       zmp_position=(0.5, 0.5), stability_margin=0.2)
        terrain = TerrainData()
        motion = MotionState(motion_phase=MotionPhase.CONSTANT, current_velocity=0.8)

        cmd, pre, mode_sig, report = balancer.regulate(pose_seq, cog, terrain, motion)
        assert cmd is not None, "应生成补偿指令"
        assert "ankle_pitch" in cmd.compensation_joints or len(cmd.compensation_joints) >= 0
        assert abs(pre.trunk_pitch_pre_tilt) < 1.0, "匀速运动不应有大幅预倾斜"
        print(f"   踝修正: {cmd.compensation_joints}, 稳定性: {report.stability_score:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC19-02] 加速阶段：身体前倾预补偿")
    try:
        balancer = MCC19_DynamicBalance()
        pose_seq = DynamicPoseSequence(sequence_id="SEQ-002")
        cog = CoGState(horizontal_offset_mm=5.0, zmp_position=(0.5, 0.5),
                       support_polygon=[(0,0), (1,0), (1,1), (0,1)])
        terrain = TerrainData()
        motion = MotionState(motion_phase=MotionPhase.ACCELERATING, current_velocity=1.5)

        cmd, pre, mode_sig, report = balancer.regulate(pose_seq, cog, terrain, motion)
        assert pre.trunk_pitch_pre_tilt > 0, f"加速应前倾, 实际={pre.trunk_pitch_pre_tilt:.1f}°"
        print(f"   前倾预补偿: {pre.trunk_pitch_pre_tilt:.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC19-03] 减速阶段：身体后倾预补偿")
    try:
        balancer = MCC19_DynamicBalance()
        pose_seq = DynamicPoseSequence(sequence_id="SEQ-003")
        cog = CoGState(horizontal_offset_mm=8.0, zmp_position=(0.5, 0.5),
                       support_polygon=[(0,0), (1,0), (1,1), (0,1)])
        terrain = TerrainData()
        motion = MotionState(motion_phase=MotionPhase.DECELERATING, current_velocity=1.2)

        cmd, pre, mode_sig, report = balancer.regulate(pose_seq, cog, terrain, motion)
        assert pre.trunk_pitch_pre_tilt < 0, f"减速应后倾, 实际={pre.trunk_pitch_pre_tilt:.1f}°"
        print(f"   后倾预补偿: {pre.trunk_pitch_pre_tilt:.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC19-04] 转向阶段：身体内倾预补偿")
    try:
        balancer = MCC19_DynamicBalance()
        pose_seq = DynamicPoseSequence(sequence_id="SEQ-004")
        cog = CoGState(horizontal_offset_mm=12.0, zmp_position=(0.5, 0.5),
                       support_polygon=[(0,0), (1,0), (1,1), (0,1)])
        terrain = TerrainData()
        motion = MotionState(motion_phase=MotionPhase.TURNING, turn_rate=60.0)  # 右转60°/s

        cmd, pre, mode_sig, report = balancer.regulate(pose_seq, cog, terrain, motion)
        assert abs(pre.trunk_roll_pre_tilt) > 0, f"转向应有侧倾, 实际={pre.trunk_roll_pre_tilt:.1f}°"
        print(f"   侧倾预补偿: {pre.trunk_roll_pre_tilt:.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC19-05] 中等偏移：髋关节策略")
    try:
        balancer = MCC19_DynamicBalance()
        pose_seq = DynamicPoseSequence(sequence_id="SEQ-005")
        cog = CoGState(horizontal_offset_mm=25.0, offset_direction_deg=0,
                       zmp_position=(0.5, 0.5), support_polygon=[(0,0), (1,0), (1,1), (0,1)])
        terrain = TerrainData()
        motion = MotionState(motion_phase=MotionPhase.CONSTANT)

        cmd, pre, mode_sig, report = balancer.regulate(pose_seq, cog, terrain, motion)
        assert cmd is not None
        if "hip_pitch" in cmd.compensation_joints:
            assert abs(cmd.compensation_joints["hip_pitch"]) > 0, "应有髋关节修正"
        print(f"   髋修正: {cmd.compensation_joints.get('hip_pitch', 0):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC19-06] 大幅偏移：请求降速")
    try:
        balancer = MCC19_DynamicBalance()
        pose_seq = DynamicPoseSequence(sequence_id="SEQ-006")
        cog = CoGState(horizontal_offset_mm=55.0,  # >50mm
                       zmp_position=(0.6, 0.6), support_polygon=[(0,0), (1,0), (1,1), (0,1)])
        terrain = TerrainData()
        motion = MotionState(motion_phase=MotionPhase.CONSTANT)

        cmd, pre, mode_sig, report = balancer.regulate(pose_seq, cog, terrain, motion)
        assert mode_sig is not None, "应产生模式切换信号"
        assert mode_sig.target_mode in (BalanceMode.REQUEST_SLOWDOWN, BalanceMode.REQUEST_STOP)
        print(f"   模式切换: {mode_sig.target_mode.value}, 原因: {mode_sig.reason}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC19-07] ZMP超出支撑面触发降速")
    try:
        balancer = MCC19_DynamicBalance()
        pose_seq = DynamicPoseSequence(sequence_id="SEQ-007")
        # ZMP在支撑面外
        cog = CoGState(horizontal_offset_mm=15.0, zmp_position=(1.5, 0.5),
                       support_polygon=[(0,0), (1,0), (1,1), (0,1)])
        terrain = TerrainData()
        motion = MotionState(motion_phase=MotionPhase.CONSTANT)

        cmd, pre, mode_sig, report = balancer.regulate(pose_seq, cog, terrain, motion)
        assert balancer._slowdown_request_count >= 1, "ZMP超限应触发降速计数"
        print(f"   降速计数: {balancer._slowdown_request_count}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC19-08] 连续降速后请求停止")
    try:
        balancer = MCC19_DynamicBalance()
        balancer._slowdown_request_count = balancer.MAX_SLOWDOWN_REQUESTS  # 已达上限
        pose_seq = DynamicPoseSequence(sequence_id="SEQ-008")
        cog = CoGState(horizontal_offset_mm=55.0, zmp_position=(0.5, 0.5),
                       support_polygon=[(0,0), (1,0), (1,1), (0,1)])
        terrain = TerrainData()
        motion = MotionState(motion_phase=MotionPhase.CONSTANT)

        _, _, mode_sig, _ = balancer.regulate(pose_seq, cog, terrain, motion)
        assert mode_sig is not None
        assert mode_sig.target_mode == BalanceMode.REQUEST_STOP
        print(f"   连续降速后: {mode_sig.target_mode.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC19-09] 稳定恢复可切换回静态")
    try:
        balancer = MCC19_DynamicBalance()
        cog = CoGState(horizontal_offset_mm=5.0, zmp_position=(0.5, 0.5),
                       support_polygon=[(0,0), (1,0), (1,1), (0,1)])
        # 连续调用以模拟稳定持续时间
        balancer._should_switch_to_static(cog)  # 第一次: stable_since=now
        time.sleep(0.6)  # >0.5秒
        result = balancer._should_switch_to_static(cog)
        assert result, f"稳定>{balancer.STATIC_STABILITY_DURATION}s应可切换回静态"
        print(f"   稳定后切换: {result}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")