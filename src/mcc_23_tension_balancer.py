#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-23
模块名称: 全身肢体张力均衡单元
所属分区: 四、全身重心 · 平衡 · 稳态控制集群
核心职责: 平衡全身躯体张力分布，避免局部僵硬、过度紧绷、体态扭曲变形
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class ActionType(Enum):
    STATIC_STANDING = "static_standing"
    DYNAMIC_MOVING = "dynamic_moving"
    PRECISION_OPERATION = "precision_operation"
    SOCIAL_EXPRESSION = "social_expression"
    EMERGENCY_RESPONSE = "emergency_response"
    WINDING_DOWN = "winding_down"


class EmotionTensionMod(Enum):
    NEUTRAL = "neutral"
    TENSE = "tense"
    RELAXED = "relaxed"


# ==================== 数据结构 ====================

@dataclass
class JointTorqueState:
    """全身关节当前力矩"""
    joint_torques: Dict[str, float] = field(default_factory=dict)
    torque_rate: Dict[str, float] = field(default_factory=dict)
    torque_noise: Dict[str, float] = field(default_factory=dict)


@dataclass
class MuscleFeedback:
    """肢体张力反馈"""
    surface_emg: Dict[str, float] = field(default_factory=dict)
    tendon_tension: Dict[str, float] = field(default_factory=dict)
    muscle_fatigue: Dict[str, float] = field(default_factory=dict)
    local_stiffness: Dict[str, float] = field(default_factory=dict)


@dataclass
class StiffnessDetection:
    """姿态僵硬检测"""
    movement_smoothness: Dict[str, float] = field(default_factory=dict)
    jerk_values: Dict[str, float] = field(default_factory=dict)
    pause_frequency: Dict[str, float] = field(default_factory=dict)
    tremor_flags: Dict[str, bool] = field(default_factory=dict)


@dataclass
class EmotionTensionParams:
    """情绪张力参数"""
    psychological_tension: float = 0.5
    relaxation_coefficient: float = 0.5
    anxiety_induced_tension: float = 0.0


@dataclass
class RelaxationParams:
    """放松调节参数"""
    transition_coefficient: float = 0.3
    tension_release_rate: float = 0.2
    target_resting_tension: float = 0.2


@dataclass
class LoadDistribution:
    """局部载荷状态"""
    limb_forces: Dict[str, float] = field(default_factory=dict)
    load_imbalance: float = 0.0
    overloaded_joints: List[str] = field(default_factory=list)


@dataclass
class TensionRegulation:
    """张力均衡调节指令"""
    regulation_id: str
    joint_target_tensions: Dict[str, float] = field(default_factory=dict)
    current_tensions: Dict[str, float] = field(default_factory=dict)
    adjustment_direction: Dict[str, str] = field(default_factory=dict)
    adjustment_rate: Dict[str, float] = field(default_factory=dict)
    priority: Dict[str, int] = field(default_factory=dict)


@dataclass
class LocalRelaxation:
    """局部放松/收紧微调"""
    joint_id: str
    action: str = "relax"          # relax / tighten
    amount: float = 0.0
    curve_type: str = "smooth"
    transition_duration: float = 0.3


@dataclass
class SoftnessCoefficients:
    """体态柔和系数"""
    global_flexibility: float = 0.5
    limb_flexibility: Dict[str, float] = field(default_factory=dict)
    joint_damping_adjustment: float = 0.0
    endpoint_compliance: float = 0.5
    force_control_mode: str = "hybrid"


@dataclass
class TensionAnomalyAlert:
    """张力异常告警"""
    joint_id: str
    anomaly_type: str = ""
    current_value: float = 0.0
    normal_range: Tuple[float, float] = (0.1, 0.7)
    duration_seconds: float = 0.0
    suggestion: str = ""


@dataclass
class TensionReport:
    """全身张力状态报告"""
    joint_tension_scores: Dict[str, float] = field(default_factory=dict)
    balance_score: float = 0.0
    stiff_risk_joints: List[str] = field(default_factory=list)
    fatigue_trend: Dict[str, str] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


# ==================== 动作类型→目标张力基线 ====================

ACTION_TENSION_BASELINES = {
    ActionType.STATIC_STANDING: {
        "global": 0.20, "support_leg": 0.35, "swing_leg": 0.15, "core": 0.30, "arms": 0.15
    },
    ActionType.DYNAMIC_MOVING: {
        "global": 0.40, "support_leg": 0.55, "swing_leg": 0.15, "core": 0.55, "arms": 0.20
    },
    ActionType.PRECISION_OPERATION: {
        "global": 0.40, "operating_limb_end": 0.70, "non_operating_limb": 0.15, "core": 0.45
    },
    ActionType.SOCIAL_EXPRESSION: {
        "global": 0.20, "face": 0.15, "upper_body": 0.25, "core": 0.25
    },
    ActionType.EMERGENCY_RESPONSE: {
        "global": 0.75, "core": 0.85, "support_limbs": 0.80, "non_essential": 0.40
    },
    ActionType.WINDING_DOWN: {
        "global": 0.20, "transition_to_rest": 0.15
    },
}


# ==================== 主类定义 ====================

class MCC23_TensionBalancer:
    """
    MCC-23 全身肢体张力均衡单元

    负责:
    1. 监测全身关节力矩和肌张力
    2. 构建张力分布图，计算均衡度
    3. 根据动作类型设定目标张力基线
    4. 检测局部张力异常（过度紧绷/松弛/失衡）
    5. 融合情绪参数调节全身张力
    6. 疲劳保护与力控/位置控制模式切换
    7. 输出张力均衡调节指令和体态柔和系数
    """

    # 张力异常判定阈值
    OVER_TENSION_THRESHOLD = 0.3       # 超过基线+0.3=过度紧绷
    UNDER_TENSION_THRESHOLD = 0.2      # 低于基线-0.2=过度松弛
    BILATERAL_IMBALANCE_THRESHOLD = 0.3 # 双侧差异>0.3=失衡

    # 全局均衡度告警阈值
    BALANCE_ALERT_THRESHOLD = 0.4
    BALANCE_ALERT_CONSECUTIVE = 3

    # 过载保护参数
    OVERLOAD_TENSION = 0.7
    OVERLOAD_DURATION = 30.0            # 秒

    # 力控模式切换最小间隔(秒)
    MODE_SWITCH_MIN_INTERVAL = 2.0

    # 震荡抑制锁定时间(秒)
    OSCILLATION_LOCK_TIME = 0.5

    def __init__(self):
        self.module_id = "MCC-23"

        # 当前各关节张力评分: joint_name → 0-1
        self._tension_scores: Dict[str, float] = {}

        # 张力评分历史（用于均衡度计算和震荡检测）
        self._tension_history: List[Dict[str, float]] = []

        # 均衡度历史（用于告警）
        self._balance_history: List[float] = []

        # 各关节过载起始时间
        self._overload_start_times: Dict[str, float] = {}

        # 力控模式切换时间追踪
        self._last_mode_switch_time: float = 0.0
        self._current_force_mode: str = "hybrid"

        # 张力锁定（防震荡）
        self._tension_locked: bool = False
        self._tension_lock_until: float = 0.0

        # 肌电传感器状态
        self._emg_sensors_active: bool = True

        # 统计
        self._total_regulations = 0
        self._total_anomalies = 0

        print(f"[{self.module_id}] 全身肢体张力均衡单元初始化完成")

    # ==================== 张力均衡主流程 ====================

    def balance(
        self,
        torque_state: JointTorqueState,
        muscle_feedback: Optional[MuscleFeedback],
        stiffness_detection: Optional[StiffnessDetection],
        emotion_params: Optional[EmotionTensionParams],
        action_type: ActionType,
        relaxation_params: Optional[RelaxationParams],
        load_distribution: Optional[LoadDistribution],
        force_sensors_available: bool = True
    ) -> Tuple[List[TensionRegulation], List[LocalRelaxation], 
               SoftnessCoefficients, Optional[TensionReport]]:
        """
        平衡全身张力分布

        处理流程:
        1. 根据关节力矩更新张力评分
        2. 依据动作类型确定目标张力基线
        3. 检测局部张力异常（过紧/过松/失衡）
        4. 融合情绪参数
        5. 检查疲劳保护
        6. 生成调节指令

        Args:
            torque_state: 关节力矩数据
            muscle_feedback: 肌张力反馈
            stiffness_detection: 僵硬检测
            emotion_params: 情绪参数
            action_type: 动作类型
            relaxation_params: 放松参数
            load_distribution: 载荷分布
            force_sensors_available: 力传感器是否可用

        Returns:
            (张力调节指令列表, 局部微调列表, 柔和系数, 张力状态报告)
        """
        self._total_regulations += 1

        # 更新张力评分
        self._update_tension_scores(torque_state, muscle_feedback)

        # 获取目标基线
        baselines = ACTION_TENSION_BASELINES.get(action_type, 
                                                  ACTION_TENSION_BASELINES[ActionType.STATIC_STANDING])

        # 情绪调制
        if emotion_params:
            baselines = self._apply_emotion_modulation(
                dict(baselines), emotion_params
            )

        # 收势阶段：过渡至静息张力
        if relaxation_params and action_type == ActionType.WINDING_DOWN:
            baselines = self._apply_relaxation_transition(baselines, relaxation_params)

        regulations = []
        local_relaxations = []

        # 逐关节检查张力异常
        for joint, current_tension in self._tension_scores.items():
            baseline = baselines.get("global", 0.3)

            # 针对特定关节的基线调整
            if "knee" in joint or "ankle" in joint:
                if action_type == ActionType.STATIC_STANDING:
                    baseline = baselines.get("support_leg", baseline)
            elif "elbow" in joint or "wrist" in joint:
                if action_type == ActionType.PRECISION_OPERATION:
                    baseline = baselines.get("operating_limb_end", baseline)

            # 检测异常
            diff = current_tension - baseline

            if diff > self.OVER_TENSION_THRESHOLD:
                # 过度紧绷
                self._total_anomalies += 1
                target = baseline + self.OVER_TENSION_THRESHOLD * 0.5
                regulations.append(TensionRegulation(
                    regulation_id=f"TR-{uuid.uuid4().hex[:6]}",
                    joint_target_tensions={joint: target},
                    current_tensions={joint: current_tension},
                    adjustment_direction={joint: "decrease"},
                    adjustment_rate={joint: 0.3},
                    priority={joint: 0}
                ))
                local_relaxations.append(LocalRelaxation(
                    joint_id=joint, action="relax",
                    amount=diff * 0.5, transition_duration=0.5
                ))

            elif diff < -self.UNDER_TENSION_THRESHOLD and self._is_support_chain(joint):
                # 支撑链上过度松弛
                self._total_anomalies += 1
                target = baseline - self.UNDER_TENSION_THRESHOLD * 0.5
                regulations.append(TensionRegulation(
                    regulation_id=f"TR-{uuid.uuid4().hex[:6]}",
                    joint_target_tensions={joint: target},
                    current_tensions={joint: current_tension},
                    adjustment_direction={joint: "increase"},
                    adjustment_rate={joint: 0.2},
                    priority={joint: 1}
                ))

        # 疲劳保护检查
        self._check_overload_protection(load_distribution)

        # 计算均衡度和柔和系数
        balance_score = self._calculate_balance_score()
        softness = self._calculate_softness_coefficients(action_type, baselines)

        # 生成张力状态报告
        report = None
        if self._total_regulations % 10 == 0:  # 每10次生成一次
            report = TensionReport(
                joint_tension_scores=dict(self._tension_scores),
                balance_score=balance_score,
                stiff_risk_joints=self._detect_stiff_risk_joints(),
                fatigue_trend=self._detect_fatigue_trends()
            )

        # 均衡度历史追踪与告警
        self._balance_history.append(balance_score)
        if len(self._balance_history) > 20:
            self._balance_history = self._balance_history[-20:]

        consecutive_low = sum(1 for s in self._balance_history[-self.BALANCE_ALERT_CONSECUTIVE:]
                            if s < self.BALANCE_ALERT_THRESHOLD)
        if consecutive_low >= self.BALANCE_ALERT_CONSECUTIVE:
            print(f"[{self.module_id}] 全局张力均衡度告警: 连续{consecutive_low}次<{self.BALANCE_ALERT_THRESHOLD}")

        return regulations, local_relaxations, softness, report

    # ==================== 张力评分更新 ====================

    def _update_tension_scores(
        self, torque_state: JointTorqueState, muscle_feedback: Optional[MuscleFeedback]
    ) -> None:
        """将关节力矩映射为0-1张力评分"""
        for joint, torque in torque_state.joint_torques.items():
            max_torque = 100.0  # 默认最大力矩
            score = min(1.0, abs(torque) / max_torque)
            self._tension_scores[joint] = score

        # 融合肌电数据（如有）
        if muscle_feedback and self._emg_sensors_active:
            for joint, emg in muscle_feedback.surface_emg.items():
                emg_score = min(1.0, emg / 1.0)
                if joint in self._tension_scores:
                    self._tension_scores[joint] = (self._tension_scores[joint] + emg_score) / 2.0

    # ==================== 情绪调制 ====================

    def _apply_emotion_modulation(
        self, baselines: Dict[str, float], emotion: EmotionTensionParams
    ) -> Dict[str, float]:
        """融合情绪参数调制张力基线"""
        modulated = dict(baselines)

        tension_shift = emotion.psychological_tension * 0.15 - 0.05  # -0.05~+0.10
        anxiety_shift = emotion.anxiety_induced_tension * 0.15

        for key in modulated:
            modulated[key] += tension_shift + anxiety_shift
            modulated[key] = max(0.05, min(0.90, modulated[key]))

        return modulated

    def _apply_relaxation_transition(
        self, baselines: Dict[str, float], relaxation: RelaxationParams
    ) -> Dict[str, float]:
        """收势阶段过渡至静息张力"""
        relaxed = {}
        for key, value in baselines.items():
            relaxed[key] = value + (relaxation.target_resting_tension - value) * relaxation.transition_coefficient
        return relaxed

    # ==================== 疲劳保护 ====================

    def _check_overload_protection(self, load_distribution: Optional[LoadDistribution]) -> None:
        """检查关节过载并保护"""
        if load_distribution is None:
            return

        now = time.time()
        for joint in load_distribution.overloaded_joints:
            if joint in self._tension_scores:
                tension = self._tension_scores[joint]
                if tension > self.OVERLOAD_TENSION:
                    if joint not in self._overload_start_times:
                        self._overload_start_times[joint] = now
                    elif now - self._overload_start_times[joint] > self.OVERLOAD_DURATION:
                        # 降低该关节张力基线
                        self._tension_scores[joint] *= 0.7
                        print(f"[{self.module_id}] 过载保护: {joint} 张力降至{self._tension_scores[joint]:.2f}")
                else:
                    self._overload_start_times.pop(joint, None)

    # ==================== 辅助判定 ====================

    def _is_support_chain(self, joint: str) -> bool:
        """判断关节是否在支撑链上"""
        support_keywords = ["hip", "knee", "ankle", "spine", "lumbar", "pelvis"]
        return any(kw in joint for kw in support_keywords)

    def _calculate_balance_score(self) -> float:
        """计算全身张力均衡度: 1 - 各关节张力的标准差"""
        if len(self._tension_scores) < 2:
            return 1.0

        values = list(self._tension_scores.values())
        mean_tension = sum(values) / len(values)
        variance = sum((v - mean_tension)**2 for v in values) / len(values)
        std_dev = variance ** 0.5

        return max(0.0, 1.0 - std_dev * 2.0)

    def _calculate_softness_coefficients(
        self, action_type: ActionType, baselines: Dict[str, float]
    ) -> SoftnessCoefficients:
        """计算体态柔和系数"""
        global_flex = 0.7 - baselines.get("global", 0.3) * 0.6

        if action_type == ActionType.PRECISION_OPERATION:
            force_mode = "position_control"
            endpoint_compliance = 0.2
        elif action_type == ActionType.SOCIAL_EXPRESSION:
            force_mode = "force_control"
            endpoint_compliance = 0.8
        else:
            force_mode = "hybrid"
            endpoint_compliance = 0.5

        return SoftnessCoefficients(
            global_flexibility=global_flex,
            force_control_mode=force_mode,
            endpoint_compliance=endpoint_compliance,
            joint_damping_adjustment=0.5 - baselines.get("global", 0.3) * 0.4
        )

    def _detect_stiff_risk_joints(self) -> List[str]:
        """检测僵硬风险关节"""
        stiff_joints = []
        for joint, tension in self._tension_scores.items():
            if tension > 0.7:
                stiff_joints.append(joint)
        return stiff_joints

    def _detect_fatigue_trends(self) -> Dict[str, str]:
        """检测疲劳趋势"""
        trends = {}
        for joint, tension in self._tension_scores.items():
            if tension > 0.6:
                trends[joint] = "rising" if tension > 0.8 else "stable_high"
        return trends

    # ==================== 状态查询 ====================

    def set_emg_sensors_active(self, active: bool) -> None:
        self._emg_sensors_active = active

    def get_tension_score(self, joint: str) -> float:
        return self._tension_scores.get(joint, 0.3)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_regulations": self._total_regulations,
            "total_anomalies": self._total_anomalies,
            "monitored_joints": len(self._tension_scores),
            "emg_sensors_active": self._emg_sensors_active,
            "balance_history_size": len(self._balance_history),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-23 全身肢体张力均衡单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC23-01] 静态站立：张力在正常范围内无需调节")
    try:
        balancer = MCC23_TensionBalancer()
        torque = JointTorqueState(joint_torques={"knee": 25.0, "hip": 20.0, "elbow": 5.0})
        regulations, locals_relax, softness, report = balancer.balance(
            torque_state=torque,
            muscle_feedback=None,
            stiffness_detection=None,
            emotion_params=None,
            action_type=ActionType.STATIC_STANDING,
            relaxation_params=None,
            load_distribution=None
        )
        # 正常范围内可能无调节指令
        assert softness is not None, "应返回柔和系数"
        assert 0.0 <= softness.global_flexibility <= 1.0
        print(f"   调节指令: {len(regulations)}项, 柔和度: {softness.global_flexibility:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC23-02] 检测过度紧绷：调节指令非空")
    try:
        balancer = MCC23_TensionBalancer()
        # 膝关节张力偏高
        torque = JointTorqueState(joint_torques={"knee": 70.0, "hip": 30.0, "elbow": 10.0})
        balancer._tension_scores = {"knee": 0.75, "hip": 0.35, "elbow": 0.15}

        regulations, locals_relax, softness, report = balancer.balance(
            torque_state=torque,
            muscle_feedback=None,
            stiffness_detection=None,
            emotion_params=None,
            action_type=ActionType.STATIC_STANDING,
            relaxation_params=None,
            load_distribution=None
        )
        # 膝关节0.75 - 基线0.20 = 0.55 > 0.3，应触发调节
        knee_regs = [r for r in regulations if "knee" in r.joint_target_tensions]
        assert len(knee_regs) >= 1, f"膝关节过紧应触发调节, 实际={len(knee_regs)}项"
        print(f"   膝关节调节: {len(knee_regs)}项, 张力: {balancer._tension_scores.get('knee', 0):.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC23-03] 情绪焦虑局部紧张：肩部放松调节")
    try:
        balancer = MCC23_TensionBalancer()
        torque = JointTorqueState(joint_torques={"shoulder_pitch": 65.0, "hip": 25.0})
        balancer._tension_scores = {"shoulder_pitch": 0.75, "hip": 0.30}
        emotion = EmotionTensionParams(psychological_tension=0.7, anxiety_induced_tension=0.4)

        regulations, locals_relax, softness, report = balancer.balance(
            torque_state=torque,
            muscle_feedback=None,
            stiffness_detection=None,
            emotion_params=emotion,
            action_type=ActionType.STATIC_STANDING,
            relaxation_params=None,
            load_distribution=None
        )
        shoulder_regs = [r for r in regulations if "shoulder" in r.joint_target_tensions]
        assert len(shoulder_regs) >= 1 or any("shoulder" in lr.joint_id for lr in locals_relax), \
            "肩部紧张应有调节"
        print(f"   肩部调节: 指令{len(shoulder_regs)}项")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC23-04] 关节过载保护触发")
    try:
        balancer = MCC23_TensionBalancer()
        balancer._tension_scores = {"knee": 0.80}
        load = LoadDistribution(overloaded_joints=["knee"])
        balancer._overload_start_times["knee"] = time.time() - balancer.OVERLOAD_DURATION - 1.0

        torque = JointTorqueState(joint_torques={"knee": 80.0})
        regulations, _, _, _ = balancer.balance(
            torque_state=torque,
            muscle_feedback=None,
            stiffness_detection=None,
            emotion_params=None,
            action_type=ActionType.STATIC_STANDING,
            relaxation_params=None,
            load_distribution=load
        )
        assert balancer._tension_scores["knee"] < 0.80, f"过载保护应降低张力, 实际={balancer._tension_scores['knee']:.2f}"
        print(f"   过载保护后张力: {balancer._tension_scores['knee']:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC23-05] 均衡度告警检测")
    try:
        balancer = MCC23_TensionBalancer()
        balancer._tension_scores = {"joint_a": 0.8, "joint_b": 0.1, "joint_c": 0.7, "joint_d": 0.2}
        # 填充均衡度历史
        for _ in range(balancer.BALANCE_ALERT_CONSECUTIVE):
            score = balancer._calculate_balance_score()
            balancer._balance_history.append(score)

        torque = JointTorqueState(joint_torques={"joint_a": 80.0, "joint_b": 10.0, "joint_c": 70.0, "joint_d": 20.0})
        regulations, _, _, _ = balancer.balance(
            torque_state=torque,
            muscle_feedback=None,
            stiffness_detection=None,
            emotion_params=None,
            action_type=ActionType.STATIC_STANDING,
            relaxation_params=None,
            load_distribution=None
        )
        # 均衡度应偏低
        if balancer._balance_history:
            assert balancer._balance_history[-1] < 0.6, f"严重失衡应得分<0.6, 实际={balancer._balance_history[-1]:.2f}"
        print(f"   均衡度: {balancer._calculate_balance_score():.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC23-06] 收势阶段过渡至静息张力")
    try:
        balancer = MCC23_TensionBalancer()
        torque = JointTorqueState(joint_torques={"knee": 30.0, "hip": 25.0})
        balancer._tension_scores = {"knee": 0.45, "hip": 0.35}
        relaxation = RelaxationParams(target_resting_tension=0.15, transition_coefficient=0.4)

        regulations, _, softness, report = balancer.balance(
            torque_state=torque,
            muscle_feedback=None,
            stiffness_detection=None,
            emotion_params=None,
            action_type=ActionType.WINDING_DOWN,
            relaxation_params=relaxation,
            load_distribution=None
        )
        assert softness.global_flexibility > 0.5, "收势阶段应偏柔和"
        print(f"   柔和度: {softness.global_flexibility:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")