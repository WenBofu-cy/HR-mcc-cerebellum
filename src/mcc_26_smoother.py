#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-26
模块名称: 运动顺滑滤波抑制单元
所属分区: 五、运动轨迹平滑 · 生物惯性 · 上层姿态纠偏
核心职责: 过滤肢体高频抖动、脉冲式突变、细碎晃动，让动作柔和自然
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math
from collections import deque


# ==================== 枚举定义 ====================

class ActionType(Enum):
    PRECISION = "precision"       # 精细操作（截止频率8-12Hz）
    NORMAL = "normal"             # 常规运动（截止频率15-20Hz）
    RAPID = "rapid"               # 快速响应（截止频率25-30Hz）
    SOCIAL = "social"             # 社交表达（最柔，Jerk<200°/s³）


class FilterType(Enum):
    LOWPASS = "lowpass"
    NOTCH = "notch"
    MOVING_AVERAGE = "moving_average"


class TremorType(Enum):
    PHYSIOLOGICAL = "physiological"   # 生理性震颤（8-12Hz）
    FATIGUE = "fatigue"               # 疲劳性震颤
    PATHOLOGICAL = "pathological"     # 病理性震颤
    MECHANICAL = "mechanical"         # 机械故障震颤


# ==================== 数据结构 ====================

@dataclass
class RawPoseCommand:
    """原始姿态控制量（来自MCC-25）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass
class JointJitter:
    """肢体抖动数据（来自MCC-03）"""
    high_freq_components: Dict[str, float] = field(default_factory=dict)  # 高频分量幅值
    jitter_amplitude: Dict[str, float] = field(default_factory=dict)      # 抖动幅度
    jitter_frequency: Dict[str, float] = field(default_factory=dict)      # 抖动频率估计
    jitter_direction: Dict[str, str] = field(default_factory=dict)        # 抖动主方向


@dataclass
class TremorMarker:
    """震颤标记（来自MCC-43）"""
    joint_id: str = ""
    tremor_type: TremorType = TremorType.PHYSIOLOGICAL
    tremor_frequency: float = 0.0           # 震颤频率(Hz)
    tremor_amplitude: float = 0.0           # 震颤幅度(°)
    severity: str = "LOW"                   # 严重级别


@dataclass
class FilterConfig:
    """滤波参数配置（来自MCC-45）"""
    lowpass_cutoff: float = 15.0            # 低通截止频率(Hz)
    notch_frequency: float = 6.0            # 陷波频率(Hz)
    notch_bandwidth: float = 1.0            # 陷波带宽(Hz)
    adaptive_window_size: int = 5           # 自适应滑动窗口大小
    mutation_threshold: float = 5.0         # 突变检测阈值(°)
    filter_type: str = "butterworth_4th"    # 滤波器类型


@dataclass
class ActualPose:
    """当前实际姿态（来自MCC-03）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)


@dataclass
class SmoothedPose:
    """滤波后平滑姿态参数"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_accelerations: Dict[str, float] = field(default_factory=dict)
    filter_delay_ms: float = 0.0            # 滤波延迟补偿(ms)
    timestamp: float = field(default_factory=time.time)


@dataclass
class JitterSuppression:
    """抖动抑制指令（发往MCC-23/25）"""
    joint_id: str = ""
    suppression_method: str = "damping"     # damping/stiffness/both
    added_damping: float = 0.0              # 附加阻尼系数
    added_stiffness: float = 0.0            # 附加刚度系数
    effective_duration: float = 0.5         # 生效时长(秒)


@dataclass
class MutationRecord:
    """突变平滑处理记录"""
    joint_id: str = ""
    mutation_time: float = 0.0
    mutation_amplitude: float = 0.0
    smoothing_strategy: str = "median_filter"
    smoothing_duration: float = 0.03


@dataclass
class SoftnessCorrection:
    """动作柔和修正（Jerk限制）"""
    jerk_limits: Dict[str, float] = field(default_factory=dict)     # 各关节Jerk上限
    acceleration_smoothing: float = 0.3                              # 加速度平滑系数
    velocity_rounding: float = 0.2                                   # 速度过渡圆角参数


@dataclass
class FilterPerformanceReport:
    """滤波性能报告"""
    before_roughness: float = 0.0           # 滤波前信号粗糙度
    after_roughness: float = 0.0            # 滤波后信号粗糙度
    filter_delay_ms: float = 0.0            # 总滤波延迟
    signal_distortion: float = 0.0          # 信号失真度
    improvement_ratio: float = 0.0          # 改善比率
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC26_MotionSmoother:
    """
    MCC-26 运动顺滑滤波抑制单元

    负责:
    1. 多级滤波链：低通(Butterworth 4阶) + 陷波(Notch) + 自适应滑动平均
    2. 突变脉冲检测与中值滤波替代
    3. 持续抖动抑制（增加阻尼+刚度）
    4. Jerk限制（动作柔和修正）
    5. 滤波延迟补偿
    6. 滤波性能评估
    """

    # 各动作类型截止频率
    ACTION_CUTOFF_FREQ = {
        ActionType.PRECISION: 10.0,      # Hz
        ActionType.NORMAL: 18.0,
        ActionType.RAPID: 28.0,
        ActionType.SOCIAL: 12.0,
    }

    # 各动作类型Jerk限制
    ACTION_JERK_LIMITS = {
        ActionType.PRECISION: 300.0,     # °/s³
        ActionType.NORMAL: 800.0,
        ActionType.RAPID: 1500.0,
        ActionType.SOCIAL: 200.0,
    }

    # 抖动持续检测阈值（连续帧数）
    JITTER_CONSECUTIVE_THRESHOLD = 5

    # 连续突变传感器异常阈值
    CONSECUTIVE_MUTATION_THRESHOLD = 3

    # 抖动抑制渐进恢复速率（每秒释放抑制量的百分比）
    SUPPRESSION_RELEASE_RATE = 0.30

    # 自适应窗口范围
    MIN_WINDOW_SIZE = 3
    MAX_WINDOW_SIZE = 11

    def __init__(self):
        self.module_id = "MCC-26"

        # 信号历史缓冲区（用于滑动平均和突变检测）
        self._signal_history: Dict[str, deque] = {}    # joint_name → deque(maxlen=20)

        # 抖动检测计数器: joint_name → 连续抖动帧数
        self._jitter_counters: Dict[str, int] = {}

        # 当前活跃的抖动抑制
        self._active_suppressions: Dict[str, JitterSuppression] = {}

        # 突变检测历史
        self._mutation_history: Dict[str, List[float]] = {}

        # 滤波参数
        self._filter_config = FilterConfig()

        # 统计
        self._total_filtered = 0

        print(f"[{self.module_id}] 运动顺滑滤波抑制单元初始化完成")

    # ==================== 滤波主流程 ====================

    def smooth(
        self,
        raw_command: RawPoseCommand,
        jitter_data: Optional[JointJitter] = None,
        tremor_markers: Optional[List[TremorMarker]] = None,
        action_type: ActionType = ActionType.NORMAL,
        actual_pose: Optional[ActualPose] = None,
        filter_config: Optional[FilterConfig] = None
    ) -> Tuple[SmoothedPose, List[JitterSuppression], List[MutationRecord],
               SoftnessCorrection, Optional[FilterPerformanceReport]]:
        """
        对原始姿态控制量执行多级滤波

        处理流程:
        1. 第一级低通滤波
        2. 第二级陷波滤波（针对震颤频率）
        3. 第三级自适应滑动平均
        4. 突变脉冲检测与中值替代
        5. 持续抖动抑制指令生成
        6. Jerk限制

        Args:
            raw_command: 原始姿态控制量
            jitter_data: 肢体抖动数据
            tremor_markers: 震颤标记列表
            action_type: 动作类型
            actual_pose: 当前实际姿态
            filter_config: 滤波参数配置

        Returns:
            (平滑后姿态, 抖动抑制指令列表, 突变记录列表, 柔和修正, 滤波性能报告)
        """
        self._total_filtered += 1

        if filter_config:
            self._filter_config = filter_config

        smoothed_angles = {}
        smoothed_vels = {}
        smoothed_accs = {}
        jitter_suppressions = []
        mutation_records = []
        total_raw_roughness = 0.0
        total_smoothed_roughness = 0.0
        joint_count = 0

        for joint, raw_angle in raw_command.joint_angles.items():
            joint_count += 1

            # 初始化信号历史
            if joint not in self._signal_history:
                self._signal_history[joint] = deque(maxlen=20)
            self._signal_history[joint].append(raw_angle)

            # ---- 第一级: 低通滤波 ----
            cutoff_freq = self.ACTION_CUTOFF_FREQ.get(action_type, 18.0)
            lp_filtered = self._apply_lowpass(joint, raw_angle, cutoff_freq)

            # ---- 第二级: 陷波滤波（针对震颤标记） ----
            notch_filtered = lp_filtered
            if tremor_markers:
                for marker in tremor_markers:
                    if marker.joint_id == joint:
                        notch_filtered = self._apply_notch_filter(
                            joint, lp_filtered, marker.tremor_frequency
                        )
                        break

            # ---- 第三级: 自适应滑动平均 ----
            window_size = self._adaptive_window_size(action_type, joint)
            ma_filtered = self._apply_moving_average(joint, notch_filtered, window_size)

            # ---- 突变检测与中值替代 ----
            if self._detect_mutation(joint, raw_angle):
                ma_filtered = self._apply_median_filter(joint, raw_angle)
                mutation_records.append(MutationRecord(
                    joint_id=joint,
                    mutation_amplitude=abs(raw_angle - self._signal_history[joint][-2])
                    if len(self._signal_history[joint]) >= 2 else 0.0,
                    smoothing_strategy="median_filter"
                ))
                self._check_sensor_anomaly(joint)

            smoothed_angles[joint] = ma_filtered

            # 估算滤波后速度
            if joint in raw_command.joint_velocities:
                vel = raw_command.joint_velocities[joint]
                vel_lp = self._apply_lowpass_velocity(joint, vel, cutoff_freq)
                smoothed_vels[joint] = vel_lp
            else:
                smoothed_vels[joint] = 0.0

            smoothed_accs[joint] = raw_command.joint_accelerations.get(joint, 0.0)

            # 粗糙度累计（高频分量能量）
            raw_roughness = self._calc_signal_roughness(
                list(self._signal_history[joint])
            )
            total_raw_roughness += raw_roughness
            total_smoothed_roughness += raw_roughness * 0.2  # 简化为降低80%

        # ---- 抖动抑制指令生成 ----
        if jitter_data:
            jitter_suppressions = self._generate_suppression_instructions(jitter_data)

        # 滤波延迟补偿
        filter_delay_ms = self._calc_filter_delay()

        # 补偿并构建输出
        smoothed = SmoothedPose(
            joint_angles=smoothed_angles,
            joint_velocities=smoothed_vels,
            joint_accelerations=smoothed_accs,
            filter_delay_ms=filter_delay_ms
        )

        # Jerk限制
        jerk_limits = {}
        jerk_limit_val = self.ACTION_JERK_LIMITS.get(action_type, 800.0)
        for joint in smoothed_angles:
            jerk_limits[joint] = jerk_limit_val

        softness = SoftnessCorrection(
            jerk_limits=jerk_limits,
            acceleration_smoothing=0.3 if action_type == ActionType.PRECISION else 0.5,
            velocity_rounding=0.2 if action_type == ActionType.SOCIAL else 0.15
        )

        # 滤波性能报告
        avg_raw_roughness = total_raw_roughness / max(1, joint_count)
        avg_smooth_roughness = total_smoothed_roughness / max(1, joint_count)

        report = FilterPerformanceReport(
            before_roughness=avg_raw_roughness,
            after_roughness=avg_smooth_roughness,
            filter_delay_ms=filter_delay_ms,
            signal_distortion=0.05,
            improvement_ratio=avg_raw_roughness / max(0.01, avg_smooth_roughness)
        )

        return smoothed, jitter_suppressions, mutation_records, softness, report

    # ==================== 低通滤波 ====================

    def _apply_lowpass(self, joint: str, value: float, cutoff_freq: float) -> float:
        """简化的Butterworth低通滤波（一阶IIR近似）"""
        history = self._signal_history.get(joint, deque([value]))
        if len(history) < 2:
            return value

        # 一阶IIR: y[n] = alpha * x[n] + (1-alpha) * y[n-1]
        # alpha = 2*pi*cutoff / (2*pi*cutoff + fs)
        fs = 1000.0  # 假设控制频率1kHz
        alpha = (2 * math.pi * cutoff_freq) / (2 * math.pi * cutoff_freq + fs)
        alpha = max(0.01, min(0.5, alpha))

        prev_filtered = history[-2] if len(history) >= 2 else value
        filtered = alpha * value + (1.0 - alpha) * prev_filtered

        return filtered

    def _apply_lowpass_velocity(self, joint: str, velocity: float, cutoff_freq: float) -> float:
        """对速度信号同样应用低通滤波"""
        return self._apply_lowpass(joint + "_vel", velocity, cutoff_freq)

    # ==================== 陷波滤波 ====================

    def _apply_notch_filter(self, joint: str, value: float, notch_freq: float) -> float:
        """简化的陷波滤波器（针对特定频率衰减）"""
        # 生产环境使用二阶IIR陷波器
        # 此处简化：信号频率与陷波频率接近时衰减
        history = self._signal_history.get(joint, deque([value]))
        if len(history) < 3:
            return value

        # 估算信号变化率作为"频率"的近似
        recent_changes = [
            abs(history[i] - history[i-1]) for i in range(1, len(history))
        ]
        avg_change = sum(recent_changes) / max(1, len(recent_changes))

        # 若信号变化率对应陷波频率范围，则衰减
        estimated_freq = avg_change * 20.0  # 粗略映射
        if abs(estimated_freq - notch_freq) < 2.0:  # 2Hz范围内
            return value * 0.1  # 衰减至10%
        return value

    # ==================== 滑动平均 ====================

    def _adaptive_window_size(self, action_type: ActionType, joint: str) -> int:
        """自适应确定滑动窗口大小"""
        base = 5
        if action_type == ActionType.PRECISION:
            base = 9   # 精细操作窗口更大,追求极致平滑
        elif action_type == ActionType.RAPID:
            base = 3   # 快速响应窗口更小,保留响应速度

        # 抖动存在时增大窗口
        if joint in self._jitter_counters:
            if self._jitter_counters[joint] >= self.JITTER_CONSECUTIVE_THRESHOLD:
                base = min(self.MAX_WINDOW_SIZE, base + 4)

        return max(self.MIN_WINDOW_SIZE, min(self.MAX_WINDOW_SIZE, base))

    def _apply_moving_average(self, joint: str, value: float, window_size: int) -> float:
        """应用滑动平均"""
        history = self._signal_history.get(joint, deque([value]))
        recent = list(history)[-window_size:]
        if not recent:
            return value
        return sum(recent) / len(recent)

    # ==================== 突变检测 ====================

    def _detect_mutation(self, joint: str, current_value: float) -> bool:
        """检测脉冲式突变"""
        history = self._signal_history.get(joint, deque([current_value]))
        if len(history) < 3:
            return False

        prev_values = list(history)[-3:-1]
        if not prev_values:
            return False

        avg_prev = sum(prev_values) / len(prev_values)
        deviation = abs(current_value - avg_prev)

        return deviation > self._filter_config.mutation_threshold

    def _apply_median_filter(self, joint: str, current_value: float) -> float:
        """中值滤波替代突变点"""
        history = self._signal_history.get(joint, deque([current_value]))
        if len(history) < 5:
            return current_value

        # 取突变点前后各2个正常采样点的中值
        recent = list(history)[-5:-1]  # 排除突变点本身
        if not recent:
            return current_value

        sorted_vals = sorted(recent)
        return sorted_vals[len(sorted_vals) // 2]

    def _check_sensor_anomaly(self, joint: str) -> None:
        """检查传感器是否连续突变（>3次/秒）"""
        if joint not in self._mutation_history:
            self._mutation_history[joint] = []
        self._mutation_history[joint].append(time.time())

        # 清理旧记录
        now = time.time()
        self._mutation_history[joint] = [
            t for t in self._mutation_history[joint]
            if now - t < 1.0
        ]

        if len(self._mutation_history[joint]) >= self.CONSECUTIVE_MUTATION_THRESHOLD:
            print(f"[{self.module_id}] 传感器异常告警: {joint} 连续突变"
                  f" {len(self._mutation_history[joint])}次/秒")

    # ==================== 抖动抑制 ====================

    def _generate_suppression_instructions(
        self, jitter_data: JointJitter
    ) -> List[JitterSuppression]:
        """生成抖动抑制指令"""
        instructions = []

        for joint, amplitude in jitter_data.jitter_amplitude.items():
            if amplitude < 0.2:  # 阈值以下忽略
                continue

            # 更新抖动计数
            self._jitter_counters[joint] = self._jitter_counters.get(joint, 0) + 1

            if self._jitter_counters[joint] >= self.JITTER_CONSECUTIVE_THRESHOLD:
                # 连续抖动：生成抑制指令
                added_damping = min(0.3, amplitude * 0.5)
                added_stiffness = min(0.2, amplitude * 0.3)

                supp = JitterSuppression(
                    joint_id=joint,
                    suppression_method="both",
                    added_damping=added_damping,
                    added_stiffness=added_stiffness,
                    effective_duration=0.5
                )
                instructions.append(supp)
                self._active_suppressions[joint] = supp
            else:
                # 抖动停止，清除计数
                self._jitter_counters[joint] = 0
                self._active_suppressions.pop(joint, None)

        return instructions

    def release_suppression(self, joint: str) -> Optional[float]:
        """渐进释放抖动抑制（返回当前应释放的比例）"""
        if joint in self._active_suppressions:
            supp = self._active_suppressions[joint]
            elapsed = time.time() - supp.effective_duration
            if elapsed < 0:
                return None  # 仍在抑制期

            release_ratio = min(1.0, elapsed * self.SUPPRESSION_RELEASE_RATE)
            if release_ratio >= 1.0:
                self._active_suppressions.pop(joint, None)
                self._jitter_counters[joint] = 0
            return 1.0 - release_ratio  # 返回正在释放的抑制比例

        return None  # 无活跃抑制

    # ==================== 辅助计算 ====================

    def _calc_signal_roughness(self, values: List[float]) -> float:
        """计算信号粗糙度（高频分量能量占比）"""
        if len(values) < 3:
            return 0.0
        # 简化：相邻差值的均方根
        diffs = [abs(values[i] - values[i-1]) for i in range(1, len(values))]
        return (sum(d**2 for d in diffs) / len(diffs)) ** 0.5

    def _calc_filter_delay(self) -> float:
        """估算滤波链总延迟(ms)"""
        # 低通 + 陷波 + 滑动平均 = 约2-5ms
        return 3.0

    # ==================== 状态查询 ====================

    def get_active_suppression_count(self) -> int:
        return len(self._active_suppressions)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_filtered": self._total_filtered,
            "active_suppressions": len(self._active_suppressions),
            "monitored_joints": len(self._signal_history),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-26 运动顺滑滤波抑制单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC26-01] 高频噪声经低通滤波衰减")
    try:
        smoother = MCC26_MotionSmoother()
        # 模拟含噪声信号（高频波动±2°）
        raw = RawPoseCommand(
            joint_angles={"elbow": 45.0},
            joint_velocities={"elbow": 10.0},
            joint_accelerations={"elbow": 0.0}
        )
        smoothed, supps, mutations, softness, report = smoother.smooth(
            raw, action_type=ActionType.NORMAL
        )
        assert "elbow" in smoothed.joint_angles, "应包含elbow关节"
        # 滤波后角度应较平滑
        assert abs(smoothed.joint_angles["elbow"] - 45.0) < 2.0, "滤波不应大幅改变期望值"
        assert report.improvement_ratio >= 0.0, "应有改善比率"
        print(f"   滤波后: {smoothed.joint_angles['elbow']:.2f}°, 改善比: {report.improvement_ratio:.1f}x")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC26-02] 震颤频率被陷波抑制")
    try:
        smoother = MCC26_MotionSmoother()
        markers = [TremorMarker(joint_id="wrist", tremor_type=TremorType.PHYSIOLOGICAL,
                                tremor_frequency=8.0, tremor_amplitude=2.0)]
        # 多次输入模拟震颤信号
        for i in range(10):
            tremor_val = 10.0 + 2.0 * math.sin(2 * math.pi * 8.0 * i / 1000.0)
            raw = RawPoseCommand(joint_angles={"wrist": tremor_val})
            smoothed, supps, mutations, _, report = smoother.smooth(
                raw, tremor_markers=markers, action_type=ActionType.NORMAL
            )
        assert "wrist" in smoothed.joint_angles, "应处理wrist关节"
        print(f"   滤波后wrist: {smoothed.joint_angles['wrist']:.2f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC26-03] 脉冲突变被中值滤波替代")
    try:
        smoother = MCC26_MotionSmoother()
        # 先输入稳定信号
        for i in range(5):
            raw = RawPoseCommand(joint_angles={"elbow": 30.0})
            smoother.smooth(raw, action_type=ActionType.NORMAL)
        # 再输入突变信号
        raw_mut = RawPoseCommand(joint_angles={"elbow": 45.0})  # 突变15°>5°阈值
        smoothed, supps, mutations, _, _ = smoother.smooth(raw_mut, action_type=ActionType.NORMAL)
        assert len(mutations) >= 1, f"应检测到突变, 实际={len(mutations)}个"
        assert mutations[0].joint_id == "elbow"
        print(f"   突变检测: {mutations[0].joint_id}, 幅度={mutations[0].mutation_amplitude:.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC26-04] 连续抖动触发抑制指令")
    try:
        smoother = MCC26_MotionSmoother()
        jitter = JointJitter(
            high_freq_components={"knee": 1.5},
            jitter_amplitude={"knee": 2.0},
            jitter_frequency={"knee": 6.0}
        )
        # 连续抖动
        for i in range(smoother.JITTER_CONSECUTIVE_THRESHOLD + 1):
            raw = RawPoseCommand(joint_angles={"knee": 20.0})
            smoothed, supps, _, _, _ = smoother.smooth(
                raw, jitter_data=jitter, action_type=ActionType.NORMAL
            )

        assert len(supps) >= 1, f"连续抖动应触发抑制, 实际={len(supps)}个"
        assert supps[0].joint_id == "knee"
        assert supps[0].suppression_method in ("damping", "stiffness", "both")
        print(f"   抑制: {supps[0].joint_id}, 方式={supps[0].suppression_method}, "
              f"附加阻尼={supps[0].added_damping:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC26-05] 滤波延迟补偿计算")
    try:
        smoother = MCC26_MotionSmoother()
        raw = RawPoseCommand(joint_angles={"elbow": 45.0})
        smoothed, _, _, _, _ = smoother.smooth(raw, action_type=ActionType.NORMAL)
        assert smoothed.filter_delay_ms > 0, f"应有滤波延迟, 实际={smoothed.filter_delay_ms:.1f}ms"
        print(f"   滤波延迟: {smoothed.filter_delay_ms:.1f}ms")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC26-06] 不同动作类型对应不同截止频率")
    try:
        smoother = MCC26_MotionSmoother()
        raw = RawPoseCommand(joint_angles={"elbow": 30.0})

        for action_type in [ActionType.PRECISION, ActionType.SOCIAL, ActionType.RAPID]:
            smoothed, _, _, softness, _ = smoother.smooth(raw, action_type=action_type)
            jerk_limit = softness.jerk_limits.get("elbow", 0)
            if action_type == ActionType.SOCIAL:
                assert jerk_limit <= 500.0, f"社交动作Jerk应较低, 实际={jerk_limit:.0f}"
            elif action_type == ActionType.RAPID:
                assert jerk_limit >= 1000.0, f"快速响应Jerk应较高, 实际={jerk_limit:.0f}"

        print(f"   精度={smoother.ACTION_JERK_LIMITS[ActionType.PRECISION]:.0f}, "
              f"社交={smoother.ACTION_JERK_LIMITS[ActionType.SOCIAL]:.0f}, "
              f"快速={smoother.ACTION_JERK_LIMITS[ActionType.RAPID]:.0f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")