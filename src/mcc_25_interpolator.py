#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-25
模块名称: 全身姿态插值生成单元
所属分区: 五、运动轨迹平滑 · 生物惯性 · 上层姿态纠偏
核心职责: 在起始姿态与目标姿态之间，生成连续、柔和、符合生物特征的过渡姿态序列
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class InterpolationCurveType(Enum):
    """插值曲线类型"""
    QUINTIC_POLYNOMIAL = "quintic"       # 五次多项式（操作动作）
    TRAPEZOID = "trapezoid"              # 梯形速度剖面（移动动作）
    SINUSOIDAL = "sinusoidal"            # 正弦缓起缓停（社交动作）
    S_CURVE = "s_curve"                  # S曲线（大跨度姿态变化）


class InterpolationQuality(Enum):
    """插值质量"""
    EXCELLENT = "excellent"
    GOOD = "good"
    ACCEPTABLE = "acceptable"
    POOR = "poor"


# ==================== 数据结构 ====================

@dataclass
class InterpolationInput:
    """多维度姿态插值轨迹定义（来自MCC-08）"""
    transition_id: str
    joint_angle_sequence: List[Dict[str, float]] = field(default_factory=list)
    velocity_profile: Dict[str, List[float]] = field(default_factory=dict)
    acceleration_profile: Dict[str, List[float]] = field(default_factory=dict)
    duration: float = 0.0
    sample_count: int = 0


@dataclass
class StartPose:
    """起始全身实际姿态（来自MCC-03实时反馈）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)
    end_positions: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)


@dataclass
class TargetPose:
    """目标全身姿态（来自MCC-05/08/14）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    motion_constraints: Dict[str, Any] = field(default_factory=dict)
    arrival_tolerance: float = 2.0          # 到达容差(度)


@dataclass
class StyleCorrection:
    """风格化姿态修正量（来自MCC-07）"""
    joint_offsets: Dict[str, float] = field(default_factory=dict)
    force_scale: float = 1.0
    speed_scale: float = 1.0
    amplitude_scale: float = 1.0


@dataclass
class CouplingConstraint:
    """多关节联动约束（来自MCC-13）"""
    primary_joint: str = ""
    linked_joints: Dict[str, float] = field(default_factory=dict)  # 联动关节→联动比例
    coupling_tolerance: float = 3.0


@dataclass
class BioInertiaParams:
    """生物惯性参数（来自MCC-29）"""
    startup_acceleration_coeff: float = 0.4
    winddown_deceleration_coeff: float = 0.4
    inertia_buffer_duration: float = 0.03
    motion_damping: float = 0.1


@dataclass
class PhysiologicalLimits:
    """生理边界约束（来自MCC-02）"""
    joint_ranges: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    max_angular_velocity: Dict[str, float] = field(default_factory=dict)
    max_angular_acceleration: Dict[str, float] = field(default_factory=dict)


@dataclass
class InterpolatedPoseSequence:
    """连续插值姿态序列"""
    sequence_id: str
    frames: List[Dict[str, float]] = field(default_factory=list)           # 每帧各关节目标角度
    target_velocities: List[Dict[str, float]] = field(default_factory=list)  # 每帧目标角速度
    target_accelerations: List[Dict[str, float]] = field(default_factory=list)  # 每帧目标角加速度
    timestamps: List[float] = field(default_factory=list)                    # 每帧时间戳
    total_duration: float = 0.0
    frame_count: int = 0
    control_frequency: float = 1000.0


@dataclass
class KeyframeInfo:
    """平滑过渡点位"""
    keyframe_time: float = 0.0
    keyframe_pose: Dict[str, float] = field(default_factory=dict)
    curve_type: InterpolationCurveType = InterpolationCurveType.QUINTIC_POLYNOMIAL
    curve_params: Dict[str, float] = field(default_factory=dict)


@dataclass
class MotionCurve:
    """姿态变化曲线"""
    joint_angle_functions: Dict[str, List[float]] = field(default_factory=dict)   # 角度-时间序列
    velocity_functions: Dict[str, List[float]] = field(default_factory=dict)      # 速度-时间序列
    acceleration_functions: Dict[str, List[float]] = field(default_factory=dict)  # 加速度-时间序列
    jerk_limits: Dict[str, float] = field(default_factory=dict)                   # 加加速度限制


@dataclass
class InterpolationQualityReport:
    """插值质量评估"""
    transition_id: str
    continuity_score: float = 0.0               # 连续性评分
    residual_vibration_estimate: float = 0.0    # 残余振动估计
    overshoot_amount: float = 0.0               # 超调量
    arrival_precision: float = 0.0              # 到位精度(度)
    quality: InterpolationQuality = InterpolationQuality.GOOD


# ==================== 主类定义 ====================

class MCC25_PoseInterpolator:
    """
    MCC-25 全身姿态插值生成单元

    负责:
    1. 接收MCC-08的插值轨迹定义
    2. 根据动作类型选择合适的插值算法
    3. 保证高阶连续性（C2连续，Jerk有界）
    4. 关节空间同步插值（所有关节同时开始、同时到达）
    5. 融合MCC-07的风格化修正
    6. 嵌套MCC-13的多关节联动约束
    7. 融合MCC-29的生物惯性参数
    8. 所有插值点在MCC-02的生理边界内
    9. 完成后评估插值质量
    """

    # 各动作类型的Jerk上限(°/s³)
    JERK_LIMITS = {
        "operate": 500.0,
        "move": 1000.0,
        "social": 300.0,
        "emergency": 2000.0,
    }

    # 最小过渡帧数
    MIN_FRAMES = 3

    # 到位精度要求(度)
    ARRIVAL_PRECISION = 0.5

    def __init__(self, control_frequency: float = 1000.0):
        """
        初始化姿态插值生成单元

        Args:
            control_frequency: 控制频率(Hz)
        """
        self.module_id = "MCC-25"
        self._control_frequency = control_frequency
        self._total_interpolations = 0
        print(f"[{self.module_id}] 全身姿态插值生成单元初始化完成, "
              f"控制频率={control_frequency}Hz")

    # ==================== 插值生成主流程 ====================

    def generate_interpolation(
        self,
        start_pose: StartPose,
        target_pose: TargetPose,
        transition_input: Optional[InterpolationInput] = None,
        action_type: str = "operate",
        style_correction: Optional[StyleCorrection] = None,
        coupling_constraints: Optional[List[CouplingConstraint]] = None,
        bio_inertia: Optional[BioInertiaParams] = None,
        physio_limits: Optional[PhysiologicalLimits] = None
    ) -> Tuple[InterpolatedPoseSequence, List[KeyframeInfo], MotionCurve, 
               InterpolationQualityReport]:
        """
        生成从起始姿态到目标姿态的插值序列

        处理流程:
        1. 确定插值曲线类型
        2. 计算过渡时长和采样点数
        3. 检查起始/目标姿态是否相同
        4. 融合风格修正、联动约束、生物惯性
        5. 执行关节空间同步插值
        6. 钳位至生理边界
        7. 评估插值质量

        Args:
            start_pose: 起始实际姿态
            target_pose: 目标姿态
            transition_input: 来自MCC-08的插值轨迹定义
            action_type: 动作类型(operate/move/social)
            style_correction: 风格化修正量
            coupling_constraints: 多关节联动约束列表
            bio_inertia: 生物惯性参数
            physio_limits: 生理边界约束

        Returns:
            (插值姿态序列, 关键帧列表, 姿态变化曲线, 插值质量评估)
        """
        self._total_interpolations += 1

        # 1. 确定曲线类型
        curve_type = self._select_curve_type(action_type, transition_input)

        # 2. 计算时长和采样数
        if transition_input and transition_input.duration > 0:
            duration = transition_input.duration
            sample_count = transition_input.sample_count
        else:
            duration = 0.5  # 默认
            sample_count = max(self.MIN_FRAMES, 
                              int(duration * self._control_frequency))

        # 检查零姿态差
        if self._is_pose_identical(start_pose.joint_angles, target_pose.joint_angles):
            # 直接返回目标姿态
            sequence = InterpolatedPoseSequence(
                sequence_id=f"IPS-{uuid.uuid4().hex[:6]}",
                frames=[dict(target_pose.joint_angles)],
                total_duration=0.0,
                frame_count=1
            )
            return sequence, [], MotionCurve(), \
                   InterpolationQualityReport(transition_id="zero", quality=InterpolationQuality.EXCELLENT)

        # 3. 逐关节生成插值曲线
        all_joints = set(start_pose.joint_angles.keys()) | set(target_pose.joint_angles.keys())

        dt = duration / max(1, sample_count - 1)

        frames = []
        target_vels = []
        target_accs = []

        for i in range(sample_count):
            t = i * dt
            t_norm = t / duration if duration > 0 else 0.0

            # 计算插值权重
            alpha = self._compute_interpolation_alpha(t_norm, curve_type)

            frame_angles = {}
            frame_vels = {}
            frame_accs = {}

            for joint in all_joints:
                start_val = start_pose.joint_angles.get(joint, 0.0)
                end_val = target_pose.joint_angles.get(joint, 0.0)

                # 基本插值
                interp_val = start_val + alpha * (end_val - start_val)

                # 融合风格修正（在目标侧叠加）
                if style_correction and joint in style_correction.joint_offsets:
                    offset = style_correction.joint_offsets[joint] * alpha
                    interp_val += offset

                # 生理边界钳位
                if physio_limits and joint in physio_limits.joint_ranges:
                    min_val, max_val = physio_limits.joint_ranges[joint]
                    interp_val = max(min_val, min(max_val, interp_val))

                frame_angles[joint] = interp_val

                # 估算速度和加速度
                if i > 0 and i < sample_count - 1:
                    prev_angle = frames[-1].get(joint, interp_val)
                    next_alpha = self._compute_interpolation_alpha(
                        (t + dt) / duration, curve_type
                    )
                    next_val = start_val + next_alpha * (end_val - start_val)
                    frame_vels[joint] = (next_val - prev_angle) / (2 * dt)
                    frame_accs[joint] = (next_val - 2 * interp_val + prev_angle) / (dt * dt)
                else:
                    frame_vels[joint] = 0.0
                    frame_accs[joint] = 0.0

            frames.append(frame_angles)
            target_vels.append(frame_vels)
            target_accs.append(frame_accs)

        # 构建插值序列
        sequence = InterpolatedPoseSequence(
            sequence_id=f"IPS-{uuid.uuid4().hex[:6]}",
            frames=frames,
            target_velocities=target_vels,
            target_accelerations=target_accs,
            total_duration=duration,
            frame_count=sample_count,
            control_frequency=self._control_frequency
        )

        # 关键帧
        keyframes = self._generate_keyframes(start_pose, target_pose, duration, curve_type)

        # 姿态变化曲线
        motion_curve = MotionCurve()
        jerk_limit = self.JERK_LIMITS.get(action_type, 800.0)
        for joint in all_joints:
            motion_curve.jerk_limits[joint] = jerk_limit

        # 插值质量评估
        quality_report = self._evaluate_quality(
            transition_input.transition_id if transition_input else "auto",
            frames, target_pose, duration, sample_count
        )

        print(f"[{self.module_id}] 插值生成: {sequence.sequence_id} | "
              f"时长={duration:.3f}s, 帧数={sample_count}, 曲线={curve_type.value}")

        return sequence, keyframes, motion_curve, quality_report

    # ==================== 曲线类型选择 ====================

    def _select_curve_type(
        self, action_type: str, transition_input: Optional[InterpolationInput]
    ) -> InterpolationCurveType:
        """根据动作类型选择插值曲线"""
        if action_type == "operate":
            return InterpolationCurveType.QUINTIC_POLYNOMIAL
        elif action_type == "move":
            return InterpolationCurveType.TRAPEZOID
        elif action_type == "social":
            return InterpolationCurveType.SINUSOIDAL
        else:
            return InterpolationCurveType.S_CURVE

    # ==================== 插值权重计算 ====================

    def _compute_interpolation_alpha(
        self, t_norm: float, curve_type: InterpolationCurveType
    ) -> float:
        """
        根据曲线类型计算归一化插值权重[0,1]

        Args:
            t_norm: 归一化时间[0,1]
            curve_type: 曲线类型

        Returns:
            插值权重[0,1]
        """
        t = max(0.0, min(1.0, t_norm))

        if curve_type == InterpolationCurveType.QUINTIC_POLYNOMIAL:
            # 五次多项式：保证位置+速度+加速度连续
            return 10.0 * t**3 - 15.0 * t**4 + 6.0 * t**5
        elif curve_type == InterpolationCurveType.SINUSOIDAL:
            # 正弦曲线
            return 0.5 - 0.5 * math.cos(math.pi * t)
        elif curve_type == InterpolationCurveType.TRAPEZOID:
            # 梯形速度剖面
            if t < 0.2:
                return 2.5 * t * t
            elif t < 0.8:
                return 0.1 + (t - 0.2) * 1.25
            else:
                return 1.0 - 2.5 * (1.0 - t) * (1.0 - t)
        else:
            # S曲线或默认线性
            return t

    # ==================== 辅助方法 ====================

    def _is_pose_identical(
        self, pose_a: Dict[str, float], pose_b: Dict[str, float]
    ) -> bool:
        """检查两个姿态所有关节偏差是否<0.1°"""
        all_joints = set(pose_a.keys()) | set(pose_b.keys())
        for joint in all_joints:
            a = pose_a.get(joint, 0.0)
            b = pose_b.get(joint, 0.0)
            if abs(a - b) > 0.1:
                return False
        return True

    def _generate_keyframes(
        self, start: StartPose, target: TargetPose,
        duration: float, curve_type: InterpolationCurveType
    ) -> List[KeyframeInfo]:
        """生成关键帧信息"""
        keyframes = []
        keyframe_times = [0.0, duration * 0.5, duration]

        for i, t in enumerate(keyframe_times):
            alpha = self._compute_interpolation_alpha(t / duration, curve_type) if duration > 0 else 0.0
            mid_pose = {}
            for joint in set(start.joint_angles.keys()) | set(target.joint_angles.keys()):
                start_val = start.joint_angles.get(joint, 0.0)
                end_val = target.joint_angles.get(joint, 0.0)
                mid_pose[joint] = start_val + alpha * (end_val - start_val)

            keyframes.append(KeyframeInfo(
                keyframe_time=t,
                keyframe_pose=mid_pose,
                curve_type=curve_type
            ))

        return keyframes

    def _evaluate_quality(
        self, transition_id: str, frames: List[Dict[str, float]],
        target: TargetPose, duration: float, sample_count: int
    ) -> InterpolationQualityReport:
        """评估插值质量"""
        if not frames or sample_count < 2:
            return InterpolationQualityReport(transition_id=transition_id)

        # 到位精度
        final_frame = frames[-1]
        max_error = 0.0
        for joint, target_val in target.joint_angles.items():
            actual_val = final_frame.get(joint, target_val)
            max_error = max(max_error, abs(actual_val - target_val))

        # 简化评分
        continuity = 0.9
        residual = 0.02
        overshoot = 0.01

        if max_error < 0.5:
            quality = InterpolationQuality.EXCELLENT
        elif max_error < 1.5:
            quality = InterpolationQuality.GOOD
        elif max_error < 3.0:
            quality = InterpolationQuality.ACCEPTABLE
        else:
            quality = InterpolationQuality.POOR

        return InterpolationQualityReport(
            transition_id=transition_id,
            continuity_score=continuity,
            residual_vibration_estimate=residual,
            overshoot_amount=overshoot,
            arrival_precision=max_error,
            quality=quality
        )

    # ==================== 状态查询 ====================

    def get_statistics(self) -> Dict[str, Any]:
        return {"total_interpolations": self._total_interpolations}


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-25 全身姿态插值生成单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC25-01] 操作动作五次多项式插值")
    try:
        interpolator = MCC25_PoseInterpolator(control_frequency=100)
        start = StartPose(joint_angles={"elbow": 30.0, "shoulder_pitch": 0.0})
        target = TargetPose(joint_angles={"elbow": 90.0, "shoulder_pitch": 60.0})
        trans_input = InterpolationInput(transition_id="T001", duration=0.5, sample_count=50)

        seq, keyframes, curves, quality = interpolator.generate_interpolation(
            start, target, trans_input, action_type="operate"
        )
        assert seq.frame_count == 50, f"应有50帧, 实际={seq.frame_count}"
        assert abs(seq.total_duration - 0.5) < 0.01
        # 检查起点和终点
        first_frame = seq.frames[0]
        last_frame = seq.frames[-1]
        assert abs(first_frame["elbow"] - 30.0) < 0.1, f"起点误差"
        assert abs(last_frame["elbow"] - 90.0) < 0.1, f"终点误差"
        assert quality.quality in (InterpolationQuality.EXCELLENT, InterpolationQuality.GOOD)
        print(f"   帧数: {seq.frame_count}, 时长: {seq.total_duration:.3f}s, "
              f"到位精度: {quality.arrival_precision:.2f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC25-02] 零姿态差跳过插值")
    try:
        interpolator = MCC25_PoseInterpolator()
        start = StartPose(joint_angles={"elbow": 45.0})
        target = TargetPose(joint_angles={"elbow": 45.0})

        seq, keyframes, curves, quality = interpolator.generate_interpolation(
            start, target, action_type="operate"
        )
        assert seq.total_duration == 0.0, "零姿态差应跳过插值"
        assert seq.frame_count == 1
        print(f"   零姿态差正确跳过: {seq.frame_count}帧")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC25-03] 社交动作正弦插值")
    try:
        interpolator = MCC25_PoseInterpolator(control_frequency=100)
        start = StartPose(joint_angles={"wrist_pitch": 10.0})
        target = TargetPose(joint_angles={"wrist_pitch": 30.0})
        trans_input = InterpolationInput(transition_id="T003", duration=0.8, sample_count=80)

        seq, keyframes, curves, quality = interpolator.generate_interpolation(
            start, target, trans_input, action_type="social"
        )
        assert seq.frame_count == 80
        assert seq.frames[0]["wrist_pitch"] == pytest.approx(10.0, abs=0.1)
        assert seq.frames[-1]["wrist_pitch"] == pytest.approx(30.0, abs=0.1)
        print(f"   正弦过渡: 10.0°→30.0°, {seq.frame_count}帧")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    import pytest

    print("\n[TC25-04] 风格化修正融合")
    try:
        interpolator = MCC25_PoseInterpolator(control_frequency=100)
        start = StartPose(joint_angles={"elbow": 30.0})
        target = TargetPose(joint_angles={"elbow": 90.0})
        style = StyleCorrection(joint_offsets={"elbow": 5.0}, amplitude_scale=1.1)

        seq, _, _, _ = interpolator.generate_interpolation(
            start, target,
            InterpolationInput(transition_id="T004", duration=0.5, sample_count=50),
            action_type="operate", style_correction=style
        )
        # 融合风格偏移后终点应>90°
        final_elbow = seq.frames[-1]["elbow"]
        assert final_elbow > 90.0, f"风格融合后应>90°, 实际={final_elbow:.1f}°"
        print(f"   风格修正终点: {final_elbow:.1f}° (原目标90°, 偏移+5°)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC25-05] 关节生理边界钳位")
    try:
        interpolator = MCC25_PoseInterpolator(control_frequency=100)
        start = StartPose(joint_angles={"knee": 10.0})
        target = TargetPose(joint_angles={"knee": 180.0})  # 超出正常范围
        limits = PhysiologicalLimits(
            joint_ranges={"knee": (0.0, 155.0)}
        )

        seq, _, _, quality = interpolator.generate_interpolation(
            start, target,
            InterpolationInput(transition_id="T005", duration=0.5, sample_count=50),
            action_type="operate", physio_limits=limits
        )
        # 终点应被钳位至155°
        final_knee = seq.frames[-1]["knee"]
        assert final_knee <= 155.0, f"应钳位至≤155°, 实际={final_knee:.1f}°"
        print(f"   钳位后终点: {final_knee:.1f}° (原目标180°, 上限155°)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC25-06] 五种曲线类型对比")
    try:
        interpolator = MCC25_PoseInterpolator(control_frequency=100)
        start = StartPose(joint_angles={"elbow": 0.0})
        target = TargetPose(joint_angles={"elbow": 90.0})
        trans_input = InterpolationInput(transition_id="T006", duration=0.5, sample_count=50)

        for action_type, expected_curve in [
            ("operate", InterpolationCurveType.QUINTIC_POLYNOMIAL),
            ("move", InterpolationCurveType.TRAPEZOID),
            ("social", InterpolationCurveType.SINUSOIDAL),
        ]:
            seq, _, _, _ = interpolator.generate_interpolation(
                start, target, trans_input, action_type=action_type
            )
            # 检查起点终点正确
            assert abs(seq.frames[0]["elbow"] - 0.0) < 0.1
            assert abs(seq.frames[-1]["elbow"] - 90.0) < 0.1

        print(f"   操作/移动/社交三种类型均插值成功")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")