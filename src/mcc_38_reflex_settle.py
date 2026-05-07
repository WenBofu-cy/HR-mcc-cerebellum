#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-38
模块名称: 反射动作平稳收敛单元
所属分区: 六、躯体本能反射 · 应激避险 · 自我保护
核心职责: 应急反射结束后，平缓退出应激状态，回归正常节奏与基准体态，
         避免反射残留与姿态回弹过冲，确保运动连续性与自然度
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class ReflexSettlePhase(Enum):
    """反射收敛阶段（5阶段，按spec顺序）"""
    ACTIVE_REFLEX = "active_reflex"             # 反射进行中（不干预）
    REFLEX_TERMINATED = "reflex_terminated"     # 反射动作刚结束
    DECELERATION = "deceleration"               # 惯性消减
    POSTURE_RECOVERY = "posture_recovery"       # 姿态回归基准
    RHYTHM_RESUME = "rhythm_resume"             # 节奏恢复
    FULLY_SETTLED = "fully_settled"             # 完全收敛


class ReflexResidualType(Enum):
    """反射残余类型"""
    JOINT_STIFFNESS = "joint_stiffness"           # 关节高刚度残留
    RESIDUAL_DEFLECTION = "residual_deflection"   # 残余姿态偏移
    TONE_ASYMMETRY = "tone_asymmetry"             # 张力不对称
    RHYTHM_DISRUPTION = "rhythm_disruption"       # 节奏紊乱


class SettleStrategy(Enum):
    """收敛策略"""
    STIFFNESS_DECAY = "stiffness_decay"           # 刚度指数衰减
    GRADUAL_RECOVERY = "gradual_recovery"         # 渐进姿态恢复
    SYMMETRY_RESTORE = "symmetry_restore"         # 对称性恢复
    RHYTHM_REBALANCE = "rhythm_rebalance"         # 节奏重平衡


# ==================== 数据结构（严格对照 spec 输入输出定义）====================

@dataclass
class ReflexContext:
    """反射上下文（来自MCC-33/34）"""
    reflex_id: str = ""
    reflex_type: str = ""
    affected_joints: List[str] = field(default_factory=list)
    peak_tension: Dict[str, float] = field(default_factory=dict)       # 峰值刚度
    residual_deflection: Dict[str, float] = field(default_factory=dict) # 残余偏移(°)
    is_active: bool = True
    termination_time: float = 0.0


@dataclass
class CurrentJointState:
    """当前关节状态（来自MCC-03直连）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_torques: Dict[str, float] = field(default_factory=dict)
    joint_stiffness: Dict[str, float] = field(default_factory=dict)


@dataclass
class BaselinePosture:
    """基准体态（来自MCC-14）"""
    neutral_angles: Dict[str, float] = field(default_factory=dict)
    neutral_stiffness: Dict[str, float] = field(default_factory=dict)
    symmetry_pairs: Dict[str, str] = field(default_factory=dict)


@dataclass
class RhythmState:
    """节奏状态（来自MCC-06）"""
    current_bpm: float = 60.0
    target_bpm: float = 60.0
    disruption_level: float = 0.0               # 节奏紊乱程度[0,1]


@dataclass
class SettleCommand:
    """收敛指令（输出）"""
    command_id: str = ""
    stiffness_decay: Dict[str, float] = field(default_factory=dict)   # 关节→目标刚度
    angle_recovery: Dict[str, float] = field(default_factory=dict)    # 关节→目标角度
    velocity_limits: Dict[str, float] = field(default_factory=dict)   # 关节→速度限制
    rhythm_adjustment: float = 0.0                                     # 节奏调整量
    total_settle_time_ms: float = 500.0
    can_be_interrupted: bool = True


@dataclass
class SettleProgress:
    """收敛进度（输出）"""
    phase: ReflexSettlePhase = ReflexSettlePhase.ACTIVE_REFLEX
    progress_pct: float = 0.0
    residual_stiffness: Dict[str, float] = field(default_factory=dict)
    remaining_deflection: Dict[str, float] = field(default_factory=dict)
    rhythm_recovery_pct: float = 0.0
    is_settled: bool = False


@dataclass
class SettleHistoryEntry:
    """收敛历史（输出，用于趋势分析）"""
    entry_id: str = ""
    reflex_id: str = ""
    settle_duration_ms: float = 0.0
    max_residual_deflection_deg: float = 0.0
    settle_quality: float = 1.0                 # 收敛质量[0,1]
    was_interrupted: bool = False


# ==================== 收敛参数阈值 ====================

# 刚度衰减
INITIAL_STIFFNESS_DECAY_FACTOR = 0.6           # 每步衰减至60%
MIN_STIFFNESS_FACTOR = 0.1                     # 最终为目标刚度的10%

# 残余偏移收敛
RESIDUAL_DEFLECTION_THRESHOLD_DEG = 1.5        # 残余偏移<1.5°=收敛完成
MAX_RECOVERY_VELOCITY_DEG_S = 20.0             # 最大恢复速度(°/s)

# 不对称检测
ASYMMETRY_ANGLE_THRESHOLD = 5.0                # 对称关节角度偏差>5°
ASYMMETRY_STIFFNESS_RATIO = 2.0                # 刚度比>2=不对称

# 节奏恢复
RHYTHM_DISRUPTION_HIGH = 0.7                   # 严重节奏紊乱
RHYTHM_RAMP_STEPS = 5                          # 节奏分5步恢复

# 收敛时间
MAX_SETTLE_TIME_MS = 2000.0                    # 最大收敛时间
FORCE_SETTLE_AFTER_MS = 1500.0                 # 超过此时间强制完成


# ==================== 主类定义 ====================

class MCC38_ReflexSettleController:
    """
    MCC-38 反射动作平稳收敛单元

    负责:
    1. 监听来自MCC-33/34的反射结束信号
    2. 检测反射残余：关节高刚度、残余偏移、张力不对称、节奏紊乱
    3. 分阶段执行收敛：惯性消减→姿态恢复→节奏恢复
    4. 刚度指数衰减、姿态渐进回正、振荡阻尼
    5. 主动检测不对称并引入对称性恢复
    6. 收敛完成后通知MCC-32节奏切回、MCC-14体态更新
    7. 收敛质量评估：残余偏差、收敛时长、最终刚度
    """

    def __init__(self):
        self.module_id = "MCC-38"

        self._active_reflex: Optional[ReflexContext] = None
        self._settle_phase = ReflexSettlePhase.FULLY_SETTLED
        self._settle_progress: Optional[SettleProgress] = None
        self._baseline: Optional[BaselinePosture] = None

        self._settle_history: List[SettleHistoryEntry] = []

        self._total_settles = 0
        self._total_interruptions = 0

        print(f"[{self.module_id}] 反射动作平稳收敛单元初始化完成")

    # ==================== 收敛主接口（严格按 spec 处理流程）====================

    def process_settle(
        self,
        reflex_context: ReflexContext,
        current_state: CurrentJointState,
        baseline: Optional[BaselinePosture] = None,
        rhythm_state: Optional[RhythmState] = None,
        new_reflex_triggered: bool = False
    ) -> Tuple[Optional[SettleCommand], SettleProgress]:
        """
        处理一次收敛周期

        处理流程（按spec）:
        1. 检查是否有新反射触发 → 打断当前收敛
        2. 反射仍活跃 → 保持不干预
        3. 反射刚结束 → 进入收敛
        4. 残余检测：刚度→偏移→不对称→节奏
        5. 根据阶段生成收敛指令
        6. 收敛完成判定

        Args:
            reflex_context: 反射上下文
            current_state: 当前关节状态
            baseline: 基准体态
            rhythm_state: 节奏状态
            new_reflex_triggered: 是否触发了新反射

        Returns:
            (收敛指令, 收敛进度)
        """
        # 更新基准
        if baseline:
            self._baseline = baseline

        # 1. 新反射触发→打断当前收敛
        if new_reflex_triggered and self._settle_phase not in (
            ReflexSettlePhase.ACTIVE_REFLEX, ReflexSettlePhase.FULLY_SETTLED
        ):
            self._total_interruptions += 1
            self._settle_phase = ReflexSettlePhase.ACTIVE_REFLEX
            return None, SettleProgress(phase=ReflexSettlePhase.ACTIVE_REFLEX)

        # 2. 反射仍活跃→不干预
        if reflex_context.is_active:
            self._settle_phase = ReflexSettlePhase.ACTIVE_REFLEX
            self._active_reflex = reflex_context
            return None, SettleProgress(phase=ReflexSettlePhase.ACTIVE_REFLEX)

        # 3. 已完全收敛且无新反射
        if self._settle_phase == ReflexSettlePhase.FULLY_SETTLED and not self._active_reflex:
            return None, SettleProgress(phase=ReflexSettlePhase.FULLY_SETTLED, is_settled=True)

        # 反射已终止，开始/继续收敛
        self._active_reflex = reflex_context
        self._total_settles += 1

        # 4. 残余检测
        residual_type = self._detect_residuals(reflex_context, current_state)

        # 5. 确定阶段并生成指令
        phase = self._determine_phase(residual_type, current_state)
        command = self._generate_settle_command(phase, reflex_context, current_state, rhythm_state)

        # 6. 计算进度
        progress = self._calculate_progress(phase, reflex_context, current_state)

        self._settle_phase = phase
        self._settle_progress = progress

        # 收敛完成→记录历史
        if progress.is_settled:
            self._record_history(reflex_context, current_state, progress)

        return command, progress

    # ==================== 残余检测 ====================

    def _detect_residuals(
        self, reflex: ReflexContext, state: CurrentJointState
    ) -> ReflexResidualType:
        """按优先级检测反射残余类型"""
        # 1. 关节高刚度残留
        for joint in reflex.affected_joints:
            stiffness = state.joint_stiffness.get(joint, 0.0)
            if stiffness > 0.5:
                return ReflexResidualType.JOINT_STIFFNESS

        # 2. 残余姿态偏移
        if self._baseline:
            for joint in reflex.affected_joints:
                if joint in self._baseline.neutral_angles and joint in state.joint_angles:
                    diff = abs(state.joint_angles[joint] - self._baseline.neutral_angles[joint])
                    if diff > RESIDUAL_DEFLECTION_THRESHOLD_DEG:
                        return ReflexResidualType.RESIDUAL_DEFLECTION

        # 3. 张力不对称
        if self._baseline and self._baseline.symmetry_pairs:
            for left, right in self._baseline.symmetry_pairs.items():
                if left in state.joint_angles and right in state.joint_angles:
                    angle_diff = abs(state.joint_angles[left] - state.joint_angles[right])
                    if angle_diff > ASYMMETRY_ANGLE_THRESHOLD:
                        return ReflexResidualType.TONE_ASYMMETRY
                    sl = state.joint_stiffness.get(left, 0.1)
                    sr = state.joint_stiffness.get(right, 0.1)
                    if max(sl, sr) / (min(sl, sr) + 1e-6) > ASYMMETRY_STIFFNESS_RATIO:
                        return ReflexResidualType.TONE_ASYMMETRY

        return ReflexResidualType.RHYTHM_DISRUPTION

    # ==================== 阶段确定 ====================

    def _determine_phase(
        self, residual_type: ReflexResidualType, state: CurrentJointState
    ) -> ReflexSettlePhase:
        """根据残余类型确定收敛阶段"""
        if residual_type == ReflexResidualType.JOINT_STIFFNESS:
            return ReflexSettlePhase.DECELERATION
        elif residual_type in (ReflexResidualType.RESIDUAL_DEFLECTION, ReflexResidualType.TONE_ASYMMETRY):
            return ReflexSettlePhase.POSTURE_RECOVERY
        else:
            return ReflexSettlePhase.RHYTHM_RESUME

    # ==================== 收敛指令生成 ====================

    def _generate_settle_command(
        self,
        phase: ReflexSettlePhase,
        reflex: ReflexContext,
        state: CurrentJointState,
        rhythm: Optional[RhythmState]
    ) -> Optional[SettleCommand]:
        """根据阶段生成收敛指令"""
        command_id = f"STL-{uuid.uuid4().hex[:6]}"
        stiffness_decay = {}
        angle_recovery = {}
        velocity_limits = {}
        rhythm_adjust = 0.0
        total_time = 500.0

        for joint in reflex.affected_joints:
            if joint not in state.joint_angles:
                continue

            if phase == ReflexSettlePhase.DECELERATION:
                # 刚度指数衰减
                current_k = state.joint_stiffness.get(joint, 1.0)
                target_k = current_k * INITIAL_STIFFNESS_DECAY_FACTOR
                if self._baseline and joint in self._baseline.neutral_stiffness:
                    min_k = self._baseline.neutral_stiffness[joint]
                    target_k = max(target_k, min_k)
                stiffness_decay[joint] = target_k
                velocity_limits[joint] = MAX_RECOVERY_VELOCITY_DEG_S * 0.5
                total_time = 300.0

            elif phase == ReflexSettlePhase.POSTURE_RECOVERY:
                # 渐进姿态恢复
                if self._baseline and joint in self._baseline.neutral_angles:
                    target = self._baseline.neutral_angles[joint]
                    current = state.joint_angles[joint]
                    # 渐进：向目标移动40%
                    angle_recovery[joint] = current + (target - current) * 0.4
                velocity_limits[joint] = MAX_RECOVERY_VELOCITY_DEG_S
                total_time = 500.0

            elif phase == ReflexSettlePhase.RHYTHM_RESUME:
                # 节奏恢复
                if rhythm and rhythm.disruption_level > RHYTHM_DISRUPTION_HIGH:
                    rhythm_adjust = (rhythm.target_bpm - rhythm.current_bpm) / RHYTHM_RAMP_STEPS
                total_time = 400.0

        # 超过最大收敛时间则强制完成
        if self._active_reflex and self._active_reflex.termination_time > 0:
            elapsed = (time.time() - self._active_reflex.termination_time) * 1000
            if elapsed > FORCE_SETTLE_AFTER_MS:
                # 强制完成：刚度设最小、角度设基准
                for joint in reflex.affected_joints:
                    if joint in state.joint_angles:
                        stiffness_decay[joint] = self._baseline.neutral_stiffness.get(joint, 0.1) if self._baseline else 0.1
                        if self._baseline and joint in self._baseline.neutral_angles:
                            angle_recovery[joint] = self._baseline.neutral_angles[joint]

        return SettleCommand(
            command_id=command_id,
            stiffness_decay=stiffness_decay,
            angle_recovery=angle_recovery,
            velocity_limits=velocity_limits,
            rhythm_adjustment=rhythm_adjust,
            total_settle_time_ms=total_time,
            can_be_interrupted=(phase != ReflexSettlePhase.FULLY_SETTLED)
        )

    # ==================== 进度计算 ====================

    def _calculate_progress(
        self, phase: ReflexSettlePhase, reflex: ReflexContext, state: CurrentJointState
    ) -> SettleProgress:
        """计算收敛进度"""
        progress = SettleProgress(phase=phase)

        # 残余刚度
        for joint in reflex.affected_joints:
            stiffness = state.joint_stiffness.get(joint, 0.0)
            progress.residual_stiffness[joint] = stiffness

        # 残余偏差
        if self._baseline:
            for joint in reflex.affected_joints:
                if joint in state.joint_angles and joint in self._baseline.neutral_angles:
                    dev = abs(state.joint_angles[joint] - self._baseline.neutral_angles[joint])
                    progress.remaining_deflection[joint] = dev

        # 进度百分比
        if phase == ReflexSettlePhase.DECELERATION:
            max_k = max(progress.residual_stiffness.values()) if progress.residual_stiffness else 1.0
            progress.progress_pct = max(0.0, (1.0 - max_k) * 100.0)
        elif phase == ReflexSettlePhase.POSTURE_RECOVERY:
            max_d = max(progress.remaining_deflection.values()) if progress.remaining_deflection else 0.0
            if max_d > 0:
                progress.progress_pct = max(0.0, (1.0 - max_d / max(1.0, RESIDUAL_DEFLECTION_THRESHOLD_DEG * 2)) * 100.0)
                progress.progress_pct = min(99.0, progress.progress_pct)
            else:
                progress.progress_pct = 50.0
        else:
            progress.progress_pct = 50.0

        # 判定完全收敛
        max_deflection = max(progress.remaining_deflection.values()) if progress.remaining_deflection else 0.0
        max_stiffness = max(progress.residual_stiffness.values()) if progress.residual_stiffness else 0.0
        if max_deflection <= RESIDUAL_DEFLECTION_THRESHOLD_DEG and max_stiffness <= 0.2:
            progress.is_settled = True
            progress.progress_pct = 100.0
            progress.phase = ReflexSettlePhase.FULLY_SETTLED

        return progress

    # ==================== 历史记录 ====================

    def _record_history(
        self, reflex: ReflexContext, state: CurrentJointState, progress: SettleProgress
    ) -> None:
        """记录收敛历史"""
        settle_duration = (time.time() - reflex.termination_time) * 1000 if reflex.termination_time > 0 else 0.0
        max_d = max(progress.remaining_deflection.values()) if progress.remaining_deflection else 0.0

        entry = SettleHistoryEntry(
            entry_id=f"HST-{uuid.uuid4().hex[:6]}",
            reflex_id=reflex.reflex_id,
            settle_duration_ms=settle_duration,
            max_residual_deflection_deg=max_d,
            settle_quality=1.0 if max_d <= RESIDUAL_DEFLECTION_THRESHOLD_DEG else 0.5
        )
        self._settle_history.append(entry)
        if len(self._settle_history) > 50:
            self._settle_history = self._settle_history[-50:]

    # ==================== 状态查询 ====================

    def is_settled(self) -> bool:
        return self._settle_phase == ReflexSettlePhase.FULLY_SETTLED

    def get_current_phase(self) -> ReflexSettlePhase:
        return self._settle_phase

    def get_progress(self) -> Optional[SettleProgress]:
        return self._settle_progress

    def set_baseline(self, baseline: BaselinePosture) -> None:
        self._baseline = baseline

    def force_settle(self) -> None:
        """强制完成收敛"""
        self._settle_phase = ReflexSettlePhase.FULLY_SETTLED
        self._settle_progress = SettleProgress(
            phase=ReflexSettlePhase.FULLY_SETTLED,
            progress_pct=100.0,
            is_settled=True
        )

    def get_history(self) -> List[SettleHistoryEntry]:
        return self._settle_history[-20:] if self._settle_history else []

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_settles": self._total_settles,
            "total_interruptions": self._total_interruptions,
            "current_phase": self._settle_phase.value,
            "is_settled": self.is_settled(),
            "history_size": len(self._settle_history),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-38 反射动作平稳收敛单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    baseline = BaselinePosture(
        neutral_angles={"shoulder_flexion": 30.0, "elbow_flexion": 90.0, "knee_flexion": 5.0},
        neutral_stiffness={"shoulder_flexion": 0.08, "elbow_flexion": 0.1, "knee_flexion": 0.1},
        symmetry_pairs={"left_shoulder_flexion": "right_shoulder_flexion"}
    )

    print("\n[TC38-01] 反射活跃→不干预")
    try:
        controller = MCC38_ReflexSettleController()
        reflex = ReflexContext(
            reflex_id="R001", reflex_type="tactile_contact",
            affected_joints=["elbow_flexion"], is_active=True
        )
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 120.0},
            joint_stiffness={"elbow_flexion": 1.0}
        )
        cmd, progress = controller.process_settle(reflex, state)
        assert cmd is None, "活跃反射不应生成指令"
        assert progress.phase == ReflexSettlePhase.ACTIVE_REFLEX
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC38-02] 反射刚结束高刚度→生成衰减指令")
    try:
        controller = MCC38_ReflexSettleController()
        controller.set_baseline(baseline)
        reflex = ReflexContext(
            reflex_id="R002", reflex_type="full_body_curl",
            affected_joints=["elbow_flexion", "shoulder_flexion"],
            is_active=False, termination_time=time.time()
        )
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 120.0, "shoulder_flexion": 45.0},
            joint_stiffness={"elbow_flexion": 0.8, "shoulder_flexion": 0.7}
        )
        cmd, progress = controller.process_settle(reflex, state, baseline=baseline)
        assert cmd is not None, "高刚度应生成衰减指令"
        assert len(cmd.stiffness_decay) > 0
        assert progress.phase == ReflexSettlePhase.DECELERATION
        print(f"   衰减关节: {list(cmd.stiffness_decay.keys())} → "
              f"{list(cmd.stiffness_decay.values())}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC38-03] 残余偏移→姿态恢复")
    try:
        controller = MCC38_ReflexSettleController()
        controller.set_baseline(baseline)
        reflex = ReflexContext(
            reflex_id="R003", reflex_type="directional_avoidance",
            affected_joints=["shoulder_flexion"],
            is_active=False, termination_time=time.time() - 0.5
        )
        state = CurrentJointState(
            joint_angles={"shoulder_flexion": 60.0},   # 偏离基准30°
            joint_stiffness={"shoulder_flexion": 0.05}  # 刚度已低
        )
        cmd, progress = controller.process_settle(reflex, state, baseline=baseline)
        assert progress.phase == ReflexSettlePhase.POSTURE_RECOVERY
        assert cmd is not None and len(cmd.angle_recovery) > 0
        print(f"   目标角度: {cmd.angle_recovery}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC38-04] 收敛完成判定")
    try:
        controller = MCC38_ReflexSettleController()
        controller.set_baseline(baseline)
        reflex = ReflexContext(
            reflex_id="R004", reflex_type="head_protection",
            affected_joints=["elbow_flexion"],
            is_active=False, termination_time=time.time() - 2.0
        )
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 90.5},   # 偏差0.5°<1.5°
            joint_stiffness={"elbow_flexion": 0.08}  # 刚度低
        )
        cmd, progress = controller.process_settle(reflex, state, baseline=baseline)
        assert progress.is_settled, "应判定为完全收敛"
        print(f"   收敛: {progress.is_settled}, 偏差={progress.remaining_deflection}, "
              f"刚度={progress.residual_stiffness}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC38-05] 新反射打断收敛")
    try:
        controller = MCC38_ReflexSettleController()
        controller.set_baseline(baseline)
        reflex = ReflexContext(
            reflex_id="R005", affected_joints=["elbow_flexion"],
            is_active=False, termination_time=time.time()
        )
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 100.0},
            joint_stiffness={"elbow_flexion": 0.7}
        )
        # 第一帧：进入收敛
        cmd1, prog1 = controller.process_settle(reflex, state, baseline=baseline)
        assert prog1.phase != ReflexSettlePhase.ACTIVE_REFLEX
        # 第二帧：新反射触发打断
        cmd2, prog2 = controller.process_settle(reflex, state, baseline=baseline, new_reflex_triggered=True)
        assert prog2.phase == ReflexSettlePhase.ACTIVE_REFLEX, "应被打断回活跃反射状态"
        print(f"   打断后阶段: {prog2.phase.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC38-06] 强制收敛")
    try:
        controller = MCC38_ReflexSettleController()
        controller.force_settle()
        assert controller.is_settled()
        assert controller.get_current_phase() == ReflexSettlePhase.FULLY_SETTLED
        print(f"   强制收敛: {controller.is_settled()}, 阶段={controller.get_current_phase().value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")