#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-44
模块名称: 轻度运动自愈调节单元
所属分区: 七、运动数据闭环 · 日志追溯 · 规则管理
核心职责: 无风险轻微运动异常，小脑自主微调修复，无需ECC介入决策。
         仅处理MILD/MODERATE异常，重度异常转交上层处理。
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class AbnormalMotionType(Enum):
    """异常运动类型（从MCC-43接收）"""
    RIGIDITY = "rigidity"
    BALANCE_DISORDER = "balance_disorder"
    COORDINATION_FAILURE = "coordination_failure"
    POSTURE_DISTORTION = "posture_distortion"
    TREMOR = "tremor"


class AbnormalSeverity(Enum):
    """异常严重度"""
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


class HealingStrategy(Enum):
    """自愈策略"""
    RELAX_OSCILLATION = "relax_oscillation"         # 放松抖动/小幅振荡（僵硬）
    REBALANCE_SYNC = "rebalance_sync"               # 重新同步校准（联动弱）
    DAMPING_INCREASE = "damping_increase"           # 增大阻尼（震颤）
    POSTURE_GRADUAL_CORRECT = "posture_gradual_correct"  # 渐进姿态校正（畸变）
    BALANCE_RECOVERY = "balance_recovery"           # 平衡恢复（平衡错乱）


class HealingResult(Enum):
    """自愈结果"""
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


# ==================== 数据结构 ====================

@dataclass
class AbnormalMotionReport:
    """异常运动报告（来自MCC-43）"""
    report_id: str = ""
    abnormal_type: AbnormalMotionType = AbnormalMotionType.RIGIDITY
    severity: AbnormalSeverity = AbnormalSeverity.MILD
    affected_joints: List[str] = field(default_factory=list)
    confidence: float = 0.0
    trigger_conditions: List[str] = field(default_factory=list)


@dataclass
class CurrentJointState:
    """当前关节状态（来自MCC-03）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_torques: Dict[str, float] = field(default_factory=dict)
    joint_stiffness: Dict[str, float] = field(default_factory=dict)


@dataclass
class JointComfortZone:
    """关节舒适区（来自MCC-35/MCC-54）"""
    joint_name: str = ""
    comfort_min: float = -30.0
    comfort_max: float = 30.0
    max_torque_nm: float = 50.0
    max_temperature_c: float = 60.0


@dataclass
class SelfHealingCommand:
    """自愈指令（输出）"""
    command_id: str = ""
    strategy: HealingStrategy = HealingStrategy.RELAX_OSCILLATION
    joint_adjustments: Dict[str, Dict[str, float]] = field(default_factory=dict)
    healing_duration_ms: float = 500.0
    max_adjustment_deg: float = 5.0               # 最大调整幅度限制
    damping_increment: float = 0.0                 # 阻尼增量
    timestamp: float = field(default_factory=time.time)


@dataclass
class SelfHealingReport:
    """自愈结果报告（输出）"""
    report_id: str = ""
    original_abnormal_id: str = ""
    strategy_used: HealingStrategy = HealingStrategy.RELAX_OSCILLATION
    result: HealingResult = HealingResult.SUCCESS
    recovery_score: float = 1.0                   # 恢复程度[0,1]
    residual_deviation_deg: float = 0.0
    consecutive_failures: int = 0
    timestamp: float = field(default_factory=time.time)


# ==================== 自愈参数阈值 ====================

MAX_ADJUSTMENT_AMPLITUDE_DEG = 5.0      # 最大调整幅度(°)
MAX_DAMPING_INCREMENT = 0.3             # 最大阻尼增量
MAX_CONSECUTIVE_FAILURES = 3            # 连续失败3次升级告警

# 振荡放松参数
RELAX_OSCILLATION_AMPLITUDE = 2.0       # 放松振荡幅度(°)
RELAX_OSCILLATION_FREQ = 2.0            # 放松振荡频率(Hz)


# ==================== 主类定义 ====================

class MCC44_SelfHealingController:
    """
    MCC-44 轻度运动自愈调节单元

    负责:
    1. 接收MCC-43的异常报告，仅处理MILD/MODERATE异常
    2. 重度异常(SEVERE)不处理，转交上层
    3. 根据异常类型选择自愈策略
    4. 生成微调指令（调整幅度受限<5°，阻尼增量<0.3）
    5. 执行后验证恢复效果
    6. 连续3次自愈失败升级至MCC-43告警
    """

    def __init__(self):
        self.module_id = "MCC-44"

        # 各异常类型的连续失败计数
        self._failure_counts: Dict[str, int] = {}  # 异常类型→失败次数

        # 自愈历史
        self._healing_history: List[SelfHealingReport] = []

        # 统计
        self._total_healings = 0
        self._total_failures = 0

        print(f"[{self.module_id}] 轻度运动自愈调节单元初始化完成")

    # ==================== 自愈主接口 ====================

    def attempt_self_healing(
        self,
        abnormal_report: AbnormalMotionReport,
        current_state: CurrentJointState,
        comfort_zones: Optional[Dict[str, JointComfortZone]] = None
    ) -> Tuple[Optional[SelfHealingCommand], SelfHealingReport]:
        """
        尝试对异常进行自愈调节

        Args:
            abnormal_report: 异常报告（来自MCC-43）
            current_state: 当前关节状态
            comfort_zones: 关节舒适区配置

        Returns:
            (自愈指令, 自愈报告)
            - 严重异常时自愈指令为None
        """
        # 重度异常不处理
        if abnormal_report.severity == AbnormalSeverity.SEVERE:
            report = SelfHealingReport(
                report_id=f"SHR-{uuid.uuid4().hex[:6]}",
                original_abnormal_id=abnormal_report.report_id,
                strategy=HealingStrategy.RELAX_OSCILLATION,
                result=HealingResult.FAILED,
                recovery_score=0.0
            )
            print(f"[{self.module_id}] 重度异常不处理: {abnormal_report.abnormal_type.value}")
            return None, report

        self._total_healings += 1

        # 选择自愈策略
        strategy = self._select_strategy(abnormal_report.abnormal_type)

        # 生成自愈指令
        command = self._generate_healing_command(
            strategy, abnormal_report, current_state, comfort_zones
        )

        # 模拟执行后验证（此处为骨架，实际由MCC-39/40提供反馈）
        result, recovery_score = self._simulate_healing_result(
            abnormal_report.abnormal_type, strategy
        )

        # 更新失败计数
        failure_key = abnormal_report.abnormal_type.value
        if result == HealingResult.SUCCESS:
            self._failure_counts[failure_key] = 0
        else:
            self._failure_counts[failure_key] = self._failure_counts.get(failure_key, 0) + 1
            if self._failure_counts[failure_key] >= MAX_CONSECUTIVE_FAILURES:
                self._total_failures += 1
                print(f"[{self.module_id}] 连续{MAX_CONSECUTIVE_FAILURES}次自愈失败: {failure_key}")

        # 生成自愈报告
        report = SelfHealingReport(
            report_id=f"SHR-{uuid.uuid4().hex[:6]}",
            original_abnormal_id=abnormal_report.report_id,
            strategy_used=strategy,
            result=result,
            recovery_score=recovery_score,
            consecutive_failures=self._failure_counts.get(failure_key, 0)
        )

        self._healing_history.append(report)
        if len(self._healing_history) > 50:
            self._healing_history = self._healing_history[-50:]

        print(f"[{self.module_id}] 自愈: {strategy.value} | 结果={result.value}, "
              f"恢复度={recovery_score:.2f}")

        return command, report

    # ==================== 策略选择 ====================

    def _select_strategy(self, abnormal_type: AbnormalMotionType) -> HealingStrategy:
        """根据异常类型选择自愈策略"""
        strategy_map = {
            AbnormalMotionType.RIGIDITY: HealingStrategy.RELAX_OSCILLATION,
            AbnormalMotionType.TREMOR: HealingStrategy.DAMPING_INCREASE,
            AbnormalMotionType.COORDINATION_FAILURE: HealingStrategy.REBALANCE_SYNC,
            AbnormalMotionType.POSTURE_DISTORTION: HealingStrategy.POSTURE_GRADUAL_CORRECT,
            AbnormalMotionType.BALANCE_DISORDER: HealingStrategy.BALANCE_RECOVERY,
        }
        return strategy_map.get(abnormal_type, HealingStrategy.RELAX_OSCILLATION)

    # ==================== 自愈指令生成 ====================

    def _generate_healing_command(
        self,
        strategy: HealingStrategy,
        abnormal: AbnormalMotionReport,
        state: CurrentJointState,
        comfort_zones: Optional[Dict[str, JointComfortZone]]
    ) -> SelfHealingCommand:
        """生成微调自愈指令"""
        command_id = f"SHC-{uuid.uuid4().hex[:6]}"
        joint_adjustments = {}
        damping = 0.0
        duration = 500.0

        for joint in abnormal.affected_joints:
            if joint not in state.joint_angles:
                continue

            current_angle = state.joint_angles[joint]

            if strategy == HealingStrategy.RELAX_OSCILLATION:
                # 小幅振荡放松关节
                joint_adjustments[joint] = {
                    "type": "oscillation",
                    "amplitude_deg": RELAX_OSCILLATION_AMPLITUDE,
                    "frequency_hz": RELAX_OSCILLATION_FREQ,
                    "center_angle": current_angle
                }
                duration = 800.0

            elif strategy == HealingStrategy.DAMPING_INCREASE:
                # 增大阻尼抑制震颤
                damping = 0.2
                joint_adjustments[joint] = {
                    "type": "damping",
                    "stiffness_increase": damping
                }

            elif strategy == HealingStrategy.REBALANCE_SYNC:
                # 重新同步联动
                joint_adjustments[joint] = {
                    "type": "sync_calibration",
                    "target_angle": current_angle
                }

            elif strategy == HealingStrategy.POSTURE_GRADUAL_CORRECT:
                # 渐进校正：向舒适区中点移动，幅度<5°
                target = current_angle
                if comfort_zones and joint in comfort_zones:
                    zone = comfort_zones[joint]
                    mid = (zone.comfort_min + zone.comfort_max) / 2
                    delta = mid - current_angle
                    # 限制单次调整幅度
                    delta = max(-MAX_ADJUSTMENT_AMPLITUDE_DEG, min(MAX_ADJUSTMENT_AMPLITUDE_DEG, delta))
                    target = current_angle + delta

                joint_adjustments[joint] = {
                    "type": "gradual_correction",
                    "target_angle": target,
                    "delta_deg": target - current_angle
                }

            elif strategy == HealingStrategy.BALANCE_RECOVERY:
                # 小幅重心微调
                joint_adjustments[joint] = {
                    "type": "balance_micro_adjustment",
                    "delta_deg": 1.0
                }

        return SelfHealingCommand(
            command_id=command_id,
            strategy=strategy,
            joint_adjustments=joint_adjustments,
            healing_duration_ms=duration,
            max_adjustment_deg=MAX_ADJUSTMENT_AMPLITUDE_DEG,
            damping_increment=damping
        )

    # ==================== 模拟验证 ====================

    def _simulate_healing_result(
        self, abnormal_type: AbnormalMotionType, strategy: HealingStrategy
    ) -> Tuple[HealingResult, float]:
        """模拟自愈执行后的验证结果（实际应接收MCC-40反馈）"""
        # 这是一个骨架，实际生产环境会对接MCC-40质量报告
        # 简化：策略匹配则成功率较高
        strategy_effectiveness = {
            (AbnormalMotionType.RIGIDITY, HealingStrategy.RELAX_OSCILLATION): 0.85,
            (AbnormalMotionType.TREMOR, HealingStrategy.DAMPING_INCREASE): 0.80,
            (AbnormalMotionType.COORDINATION_FAILURE, HealingStrategy.REBALANCE_SYNC): 0.75,
            (AbnormalMotionType.POSTURE_DISTORTION, HealingStrategy.POSTURE_GRADUAL_CORRECT): 0.70,
            (AbnormalMotionType.BALANCE_DISORDER, HealingStrategy.BALANCE_RECOVERY): 0.80,
        }

        effectiveness = strategy_effectiveness.get((abnormal_type, strategy), 0.6)

        if effectiveness >= 0.8:
            return HealingResult.SUCCESS, effectiveness
        elif effectiveness >= 0.6:
            return HealingResult.PARTIAL, effectiveness
        else:
            return HealingResult.FAILED, effectiveness

    # ==================== 连续失败检查 ====================

    def should_escalate(self, abnormal_type: AbnormalMotionType) -> bool:
        """检查是否应升级告警（连续3次失败）"""
        count = self._failure_counts.get(abnormal_type.value, 0)
        return count >= MAX_CONSECUTIVE_FAILURES

    # ==================== 状态查询 ====================

    def get_failure_counts(self) -> Dict[str, int]:
        return dict(self._failure_counts)

    def get_recent_healings(self, count: int = 10) -> List[SelfHealingReport]:
        return self._healing_history[-count:] if self._healing_history else []

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_healings": self._total_healings,
            "total_failures": self._total_failures,
            "failure_counts": dict(self._failure_counts),
            "history_size": len(self._healing_history),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-44 轻度运动自愈调节单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    comfort_zones = {
        "shoulder_flexion": JointComfortZone(
            joint_name="shoulder_flexion",
            comfort_min=0.0, comfort_max=90.0
        ),
        "elbow_flexion": JointComfortZone(
            joint_name="elbow_flexion",
            comfort_min=20.0, comfort_max=120.0
        ),
    }

    print("\n[TC44-01] 轻度僵硬→生成放松指令")
    try:
        healer = MCC44_SelfHealingController()
        abnormal = AbnormalMotionReport(
            report_id="ABN-001",
            abnormal_type=AbnormalMotionType.RIGIDITY,
            severity=AbnormalSeverity.MILD,
            affected_joints=["elbow_flexion", "shoulder_flexion"]
        )
        state = CurrentJointState(
            joint_angles={"elbow_flexion": 90.0, "shoulder_flexion": 30.0},
            joint_stiffness={"elbow_flexion": 0.6, "shoulder_flexion": 0.5}
        )
        cmd, report = healer.attempt_self_healing(abnormal, state, comfort_zones)
        assert cmd is not None, "轻度异常应生成自愈指令"
        assert cmd.strategy == HealingStrategy.RELAX_OSCILLATION
        assert "elbow_flexion" in cmd.joint_adjustments
        print(f"   策略={cmd.strategy.value}, 关节={list(cmd.joint_adjustments.keys())}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC44-02] 重度异常→拒绝自愈并返回空指令")
    try:
        healer = MCC44_SelfHealingController()
        abnormal = AbnormalMotionReport(
            report_id="ABN-002",
            abnormal_type=AbnormalMotionType.RIGIDITY,
            severity=AbnormalSeverity.SEVERE,
            affected_joints=["elbow_flexion"]
        )
        state = CurrentJointState(joint_angles={"elbow_flexion": 90.0})
        cmd, report = healer.attempt_self_healing(abnormal, state)
        assert cmd is None, "重度异常应拒绝自愈"
        assert report.result == HealingResult.FAILED
        print(f"   拒绝自愈: 严重度={abnormal.severity.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC44-03] 震颤→增大阻尼指令")
    try:
        healer = MCC44_SelfHealingController()
        abnormal = AbnormalMotionReport(
            report_id="ABN-003",
            abnormal_type=AbnormalMotionType.TREMOR,
            severity=AbnormalSeverity.MODERATE,
            affected_joints=["elbow_flexion"]
        )
        state = CurrentJointState(joint_angles={"elbow_flexion": 90.0})
        cmd, report = healer.attempt_self_healing(abnormal, state)
        assert cmd is not None
        assert cmd.strategy == HealingStrategy.DAMPING_INCREASE
        assert cmd.damping_increment > 0
        print(f"   阻尼增量={cmd.damping_increment:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC44-04] 姿态畸变→渐进校正（幅度≤5°）")
    try:
        healer = MCC44_SelfHealingController()
        abnormal = AbnormalMotionReport(
            report_id="ABN-004",
            abnormal_type=AbnormalMotionType.POSTURE_DISTORTION,
            severity=AbnormalSeverity.MODERATE,
            affected_joints=["shoulder_flexion"]
        )
        state = CurrentJointState(joint_angles={"shoulder_flexion": 60.0})
        cmd, report = healer.attempt_self_healing(abnormal, state, comfort_zones)
        assert cmd is not None
        assert cmd.strategy == HealingStrategy.POSTURE_GRADUAL_CORRECT
        # 舒适区中点=45°，当前60°，delta=-15°，限制为-5°
        shoulder_adj = cmd.joint_adjustments.get("shoulder_flexion", {})
        delta = shoulder_adj.get("delta_deg", 0)
        assert abs(delta) <= 5.0, f"校正幅度应≤5°, 实际={delta}"
        print(f"   校正方向={delta:+.1f}°, 目标={shoulder_adj.get('target_angle', 0):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC44-05] 连续3次自愈失败→触发升级标志")
    try:
        healer = MCC44_SelfHealingController()
        abnormal = AbnormalMotionReport(
            report_id="ABN-005",
            abnormal_type=AbnormalMotionType.COORDINATION_FAILURE,
            severity=AbnormalSeverity.MODERATE,
            affected_joints=["elbow_flexion"]
        )
        state = CurrentJointState(joint_angles={"elbow_flexion": 90.0})

        # 连续3次自愈
        for _ in range(3):
            healer.attempt_self_healing(abnormal, state)

        # 第3次后检查
        assert healer.should_escalate(AbnormalMotionType.COORDINATION_FAILURE), \
            "连续3次失败应触发升级"
        print(f"   失败计数={healer.get_failure_counts()}, 应升级={healer.should_escalate(abnormal.abnormal_type)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")