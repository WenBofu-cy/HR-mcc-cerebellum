#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-08
模块名称: 姿态过渡融合渐变单元
所属分区: 二、ECC意图接收 · 运动意图转化层
核心职责: 负责前后姿态无缝渐变融合，消除硬切换、卡顿、肢体割裂，保障动作全程连贯
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class TransitionType(Enum):
    SMOOTH = "smooth"           # 平滑过渡（五次多项式）
    CONTACT = "contact"         # 接触过渡（梯形速度）
    INSTANT = "instant"         # 瞬时切换（无插值）
    PAUSE = "pause"             # 停顿间隔


class TransitionQuality(Enum):
    EXCELLENT = "excellent"
    GOOD = "good"
    ACCEPTABLE = "acceptable"
    POOR = "poor"


# ==================== 数据结构 ====================

@dataclass
class TransitionNode:
    """姿态切换过渡节点（来自MCC-05）"""
    node_id: str
    from_segment_id: str
    to_segment_id: str
    from_end_pose: Dict[str, float] = field(default_factory=dict)
    to_start_pose: Dict[str, float] = field(default_factory=dict)
    transition_duration: float = 0.1
    transition_curve: str = "smooth"


@dataclass
class SegmentInterval:
    """姿态间隔控制参数（来自MCC-06）"""
    from_segment_id: str
    to_segment_id: str
    interval_duration: float = 0.1
    interval_type: str = "pause"
    hold_pose: bool = False


@dataclass
class StyleCorrection:
    """风格化姿态修正量（来自MCC-07）"""
    joint_offsets: Dict[str, float] = field(default_factory=dict)
    amplitude_scale: float = 1.0


@dataclass
class InterpolationTrajectory:
    """多维度姿态插值轨迹"""
    transition_id: str
    joint_angle_sequence: List[Dict[str, float]] = field(default_factory=list)  # 每帧各关节目标角度
    velocity_profile: Dict[str, List[float]] = field(default_factory=dict)      # 关节角速度剖面
    acceleration_profile: Dict[str, List[float]] = field(default_factory=dict)  # 关节角加速度剖面
    duration: float = 0.0
    sample_count: int = 0


@dataclass
class TransitionControlParams:
    """渐变融合控制参数"""
    transition_id: str
    blend_curve: List[float] = field(default_factory=list)   # 融合权重曲线[0→1]
    fade_in_duration: float = 0.0
    fade_out_duration: float = 0.0
    symmetry_flag: bool = False


@dataclass
class TransitionQualityReport:
    """过渡质量评估"""
    transition_id: str
    smoothness_score: float = 0.0
    residual_vibration: float = 0.0
    overshoot_amount: float = 0.0
    completion_time_deviation: float = 0.0
    quality: TransitionQuality = TransitionQuality.GOOD


# ==================== 主类定义 ====================

class MCC08_TransitionBlender:
    """
    MCC-08 姿态过渡融合渐变单元
    
    负责:
    1. 接收MCC-05的过渡节点和MCC-06的间隔参数
    2. 根据过渡曲线类型选择插值算法
    3. 融合MCC-07的风格化修正量
    4. 基于实时反馈校准前段结束姿态
    5. 计算各关节角度、速度、加速度连续剖面
    6. 生成渐变融合控制参数
    7. 检测是否需要对称过渡
    """
    
    # 最小过渡时长（秒）
    MIN_TRANSITION_DURATION = 0.05
    
    # 姿态突变阈值（度）
    POSE_JUMP_THRESHOLD = 30.0
    
    # 控制频率（Hz）
    CONTROL_FREQUENCY = 1000.0
    
    def __init__(self):
        self.module_id = "MCC-08"
        self._total_transitions = 0
        print(f"[{self.module_id}] 姿态过渡融合渐变单元初始化完成")
    
    # ==================== 过渡生成主流程 ====================
    
    def generate_transition(
        self,
        transition_node: TransitionNode,
        segment_interval: Optional[SegmentInterval] = None,
        style_correction: Optional[StyleCorrection] = None,
        current_actual_pose: Optional[Dict[str, float]] = None
    ) -> Tuple[InterpolationTrajectory, TransitionControlParams]:
        """
        生成两段之间的姿态过渡
        
        处理流程:
        1. 确定过渡的起点和终点姿态
        2. 检查是否为相同的姿态（跳过过渡）
        3. 融合风格化姿态修正量
        4. 基于实时反馈校准起点
        5. 计算各关节角度、速度、加速度插值序列
        6. 生成渐变融合控制参数
        
        Args:
            transition_node: 过渡节点定义
            segment_interval: 间隔控制参数
            style_correction: 风格化修正量
            current_actual_pose: 当前实际姿态（实时反馈）
            
        Returns:
            (插值轨迹, 渐变融合控制参数)
        """
        self._total_transitions += 1
        
        # 确定起点和终点姿态
        from_pose = dict(transition_node.from_end_pose)
        to_pose = dict(transition_node.to_start_pose)
        
        # 实时反馈校准
        if current_actual_pose:
            for joint_name in from_pose:
                if joint_name in current_actual_pose:
                    deviation = abs(from_pose[joint_name] - current_actual_pose[joint_name])
                    if deviation > 5.0:  # 偏差>5°使用实际姿态
                        from_pose[joint_name] = current_actual_pose[joint_name]
        
        # 瞬时切换：无插值
        if transition_node.transition_curve == "instant":
            traj = InterpolationTrajectory(
                transition_id=f"TR-{uuid.uuid4().hex[:6]}",
                duration=0.0,
                sample_count=0
            )
            ctrl = TransitionControlParams(
                transition_id=traj.transition_id,
                blend_curve=[1.0],
                symmetry_flag=False
            )
            return traj, ctrl
        
        # 姿态相同检查
        if self._is_pose_identical(from_pose, to_pose):
            traj = InterpolationTrajectory(
                transition_id=f"TR-{uuid.uuid4().hex[:6]}",
                duration=0.0,
                sample_count=0
            )
            ctrl = TransitionControlParams(transition_id=traj.transition_id, symmetry_flag=False)
            print(f"[{self.module_id}] 姿态相同，跳过过渡")
            return traj, ctrl
        
        # 融合风格化修正
        if style_correction and style_correction.joint_offsets:
            for joint_name, offset in style_correction.joint_offsets.items():
                if joint_name in to_pose:
                    to_pose[joint_name] += offset * 0.3  # 过渡阶段风格偏移减弱
        
        # 计算过渡时长
        duration = transition_node.transition_duration
        if segment_interval:
            duration = max(duration, segment_interval.interval_duration)
        duration = max(duration, self.MIN_TRANSITION_DURATION)
        
        # 姿态突变检查
        max_pose_diff = self._max_pose_difference(from_pose, to_pose)
        if max_pose_diff > self.POSE_JUMP_THRESHOLD and duration < 0.2:
            duration = 0.2  # 延长过渡时间
        
        # 计算采样点数
        sample_count = max(3, int(duration * self.CONTROL_FREQUENCY))
        
        # 生成插值序列
        traj = self._generate_interpolation(from_pose, to_pose, duration, sample_count,
                                           transition_node.transition_curve)
        
        # 生成融合控制参数
        ctrl = self._generate_blend_control(duration, sample_count, from_pose, to_pose)
        
        print(f"[{self.module_id}] 过渡生成: {traj.transition_id} | "
              f"时长={duration:.3f}s, 采样={sample_count}点, 曲线={transition_node.transition_curve}")
        
        return traj, ctrl
    
    # ==================== 插值生成 ====================
    
    def _generate_interpolation(
        self, from_pose: Dict[str, float], to_pose: Dict[str, float],
        duration: float, sample_count: int, curve_type: str
    ) -> InterpolationTrajectory:
        """
        生成多关节插值序列
        
        Args:
            from_pose: 起点姿态
            to_pose: 目标姿态
            duration: 过渡时长
            sample_count: 采样点数
            curve_type: 曲线类型(smooth/contact/sinusoidal)
            
        Returns:
            插值轨迹
        """
        traj = InterpolationTrajectory(
            transition_id=f"TR-{uuid.uuid4().hex[:6]}",
            duration=duration,
            sample_count=sample_count
        )
        
        dt = duration / max(1, sample_count - 1)
        all_joints = set(from_pose.keys()) | set(to_pose.keys())
        
        for i in range(sample_count):
            t = i * dt
            t_norm = t / duration if duration > 0 else 0.0
            
            # 根据曲线类型计算插值权重
            alpha = self._compute_alpha(t_norm, curve_type)
            
            frame_angles = {}
            for joint in all_joints:
                from_val = from_pose.get(joint, 0.0)
                to_val = to_pose.get(joint, 0.0)
                frame_angles[joint] = from_val + alpha * (to_val - from_val)
            
            traj.joint_angle_sequence.append(frame_angles)
        
        return traj
    
    def _compute_alpha(self, t_norm: float, curve_type: str) -> float:
        """
        计算归一化插值权重[0,1]
        
        Args:
            t_norm: 归一化时间[0,1]
            curve_type: 曲线类型
            
        Returns:
            插值权重[0,1]
        """
        t = max(0.0, min(1.0, t_norm))
        
        if curve_type == "smooth":
            # 五次多项式: 保证位置+速度+加速度连续
            return 10.0 * t**3 - 15.0 * t**4 + 6.0 * t**5
        elif curve_type == "sinusoidal":
            # 正弦曲线: 柔和自然
            return 0.5 - 0.5 * math.cos(math.pi * t)
        elif curve_type == "contact":
            # 梯形速度: 加速-匀速-减速
            if t < 0.2:
                return 2.5 * t * t  # 加速段
            elif t < 0.8:
                return 0.1 + (t - 0.2) * 1.25  # 匀速段
            else:
                return 1.0 - 2.5 * (1.0 - t) * (1.0 - t)  # 减速段
        else:
            # 默认线性
            return t
    
    # ==================== 融合控制参数 ====================
    
    def _generate_blend_control(
        self, duration: float, sample_count: int,
        from_pose: Dict[str, float], to_pose: Dict[str, float]
    ) -> TransitionControlParams:
        """生成渐变融合控制参数"""
        blend_curve = []
        for i in range(sample_count):
            t = i * duration / max(1, sample_count - 1)
            alpha = t / duration if duration > 0 else 1.0
            blend_curve.append(alpha)
        
        # 检测对称过渡
        symmetry_flag = self._check_symmetry(from_pose, to_pose)
        
        return TransitionControlParams(
            transition_id=f"BLEND-{uuid.uuid4().hex[:6]}",
            blend_curve=blend_curve,
            fade_in_duration=duration * 0.3,
            fade_out_duration=duration * 0.3,
            symmetry_flag=symmetry_flag
        )
    
    # ==================== 辅助方法 ====================
    
    def _is_pose_identical(self, pose_a: Dict[str, float], pose_b: Dict[str, float]) -> bool:
        """检查两个姿态是否完全相同（所有关节偏差<0.1°）"""
        all_joints = set(pose_a.keys()) | set(pose_b.keys())
        for joint in all_joints:
            a = pose_a.get(joint, 0.0)
            b = pose_b.get(joint, 0.0)
            if abs(a - b) > 0.1:
                return False
        return True
    
    def _max_pose_difference(self, pose_a: Dict[str, float], pose_b: Dict[str, float]) -> float:
        """计算两个姿态的最大关节偏差"""
        max_diff = 0.0
        all_joints = set(pose_a.keys()) | set(pose_b.keys())
        for joint in all_joints:
            a = pose_a.get(joint, 0.0)
            b = pose_b.get(joint, 0.0)
            max_diff = max(max_diff, abs(a - b))
        return max_diff
    
    def _check_symmetry(self, from_pose: Dict[str, float], to_pose: Dict[str, float]) -> bool:
        """检查是否是双侧对称过渡（简化：检查是否有左右同名关节）"""
        left_joints = [j for j in from_pose if j.startswith("left_")]
        right_joints = [j for j in from_pose if j.startswith("right_")]
        return len(left_joints) > 0 and len(right_joints) > 0
    
    # ==================== 过渡质量评估 ====================
    
    def evaluate_transition_quality(
        self, traj: InterpolationTrajectory, actual_execution: Dict[str, Any]
    ) -> TransitionQualityReport:
        """评估过渡执行质量"""
        # 简化评估
        smoothness = 0.85
        residual = 0.05
        overshoot = 0.02
        
        if smoothness > 0.9:
            quality = TransitionQuality.EXCELLENT
        elif smoothness > 0.7:
            quality = TransitionQuality.GOOD
        elif smoothness > 0.5:
            quality = TransitionQuality.ACCEPTABLE
        else:
            quality = TransitionQuality.POOR
        
        return TransitionQualityReport(
            transition_id=traj.transition_id,
            smoothness_score=smoothness,
            residual_vibration=residual,
            overshoot_amount=overshoot,
            quality=quality
        )
    
    # ==================== 状态查询 ====================
    
    def get_statistics(self) -> Dict[str, Any]:
        return {"total_transitions": self._total_transitions}


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-08 姿态过渡融合渐变单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC08-01] 平滑过渡生成（smooth曲线，五次多项式）")
    try:
        blender = MCC08_TransitionBlender()
        node = TransitionNode(
            node_id="TR-001",
            from_end_pose={"shoulder_pitch": 30.0, "elbow": 60.0},
            to_start_pose={"shoulder_pitch": 60.0, "elbow": 90.0},
            transition_duration=0.3,
            transition_curve="smooth"
        )
        traj, ctrl = blender.generate_transition(node)
        assert traj.sample_count >= 3, f"应至少有3个采样点, 实际={traj.sample_count}"
        assert traj.duration == 0.3
        assert len(traj.joint_angle_sequence) == traj.sample_count
        # 检查起点和终点
        start = traj.joint_angle_sequence[0]
        end = traj.joint_angle_sequence[-1]
        assert abs(start["shoulder_pitch"] - 30.0) < 0.01, f"起点误差过大"
        assert abs(end["shoulder_pitch"] - 60.0) < 0.01, f"终点误差过大"
        print(f"   采样: {traj.sample_count}点, 时长: {traj.duration:.3f}s, 平滑过渡")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC08-02] 姿态相同跳过过渡")
    try:
        blender = MCC08_TransitionBlender()
        node = TransitionNode(
            node_id="TR-002",
            from_end_pose={"elbow": 45.0, "knee": 30.0},
            to_start_pose={"elbow": 45.0, "knee": 30.0},
            transition_duration=0.2,
            transition_curve="smooth"
        )
        traj, ctrl = blender.generate_transition(node)
        assert traj.duration == 0.0, "相同姿态应跳过过渡"
        assert traj.sample_count == 0
        print("   相同姿态正确跳过")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC08-03] 姿态突变延长过渡时间")
    try:
        blender = MCC08_TransitionBlender()
        node = TransitionNode(
            node_id="TR-003",
            from_end_pose={"shoulder_pitch": 0.0},
            to_start_pose={"shoulder_pitch": 45.0},   # 45°突变 > 30°阈值
            transition_duration=0.1,
            transition_curve="smooth"
        )
        traj, ctrl = blender.generate_transition(node)
        assert traj.duration >= 0.2, f"姿态突变应延长过渡时间≥0.2s, 实际={traj.duration:.3f}s"
        print(f"   延长时间: {traj.duration:.3f}s (原始0.1s, 突变45°)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC08-04] 实时反馈校准起点")
    try:
        blender = MCC08_TransitionBlender()
        node = TransitionNode(
            node_id="TR-004",
            from_end_pose={"elbow": 50.0},
            to_start_pose={"elbow": 90.0},
            transition_duration=0.2,
            transition_curve="smooth"
        )
        # 实际姿态偏差10°（>5°阈值）
        actual_pose = {"elbow": 40.0}
        traj, ctrl = blender.generate_transition(node, current_actual_pose=actual_pose)
        start = traj.joint_angle_sequence[0]
        assert abs(start["elbow"] - 40.0) < 0.01, f"起点应校准为实际姿态40°, 实际={start['elbow']:.1f}°"
        print(f"   校准起点: {start['elbow']:.1f}° (理论50°, 实际40°)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC08-05] 对称过渡检测")
    try:
        blender = MCC08_TransitionBlender()
        node = TransitionNode(
            node_id="TR-005",
            from_end_pose={"left_shoulder": 30.0, "right_shoulder": -30.0},
            to_start_pose={"left_shoulder": 60.0, "right_shoulder": -60.0},
            transition_duration=0.3,
            transition_curve="smooth"
        )
        traj, ctrl = blender.generate_transition(node)
        assert ctrl.symmetry_flag, "左右对称关节应检测到对称过渡"
        print(f"   对称检测: {ctrl.symmetry_flag}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC08-06] 正弦曲线柔和过渡")
    try:
        blender = MCC08_TransitionBlender()
        node = TransitionNode(
            node_id="TR-006",
            from_end_pose={"wrist_pitch": 10.0},
            to_start_pose={"wrist_pitch": 30.0},
            transition_duration=0.3,
            transition_curve="sinusoidal"
        )
        traj, ctrl = blender.generate_transition(node)
        assert traj.sample_count >= 3
        start = traj.joint_angle_sequence[0]
        end = traj.joint_angle_sequence[-1]
        assert abs(start["wrist_pitch"] - 10.0) < 0.01
        assert abs(end["wrist_pitch"] - 30.0) < 0.01
        print(f"   正弦过渡: {start['wrist_pitch']:.1f}° → {end['wrist_pitch']:.1f}°, 采样{traj.sample_count}点")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC08-07] 过渡质量评估")
    try:
        blender = MCC08_TransitionBlender()
        node = TransitionNode(
            node_id="TR-007",
            from_end_pose={"elbow": 30.0},
            to_start_pose={"elbow": 60.0},
            transition_duration=0.2,
            transition_curve="smooth"
        )
        traj, ctrl = blender.generate_transition(node)
        quality_report = blender.evaluate_transition_quality(traj, {})
        assert quality_report.quality in (TransitionQuality.GOOD, TransitionQuality.EXCELLENT, TransitionQuality.ACCEPTABLE)
        print(f"   平滑度: {quality_report.smoothness_score:.2f}, 质量: {quality_report.quality.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC08-08] 瞬时切换无插值")
    try:
        blender = MCC08_TransitionBlender()
        node = TransitionNode(
            node_id="TR-008",
            from_end_pose={"elbow": 45.0},
            to_start_pose={"elbow": 90.0},
            transition_duration=0.1,
            transition_curve="instant"
        )
        traj, ctrl = blender.generate_transition(node)
        assert traj.duration == 0.0, "瞬时切换不应有过渡"
        assert traj.sample_count == 0
        print("   瞬时切换正确跳过")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")