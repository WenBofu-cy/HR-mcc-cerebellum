#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-39
模块名称: 运动执行闭环反馈单元
所属分区: 七、运动数据闭环 · 日志追溯 · 规则管理
核心职责: 汇总每一套协同动作完整执行结果，形成上层运动闭环，
         判定动作目标达成情况，生成统一回执反馈给ECC与记忆系统
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class ExecutionStatus(Enum):
    """执行状态"""
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    PARTIALLY_COMPLETED = "partially_completed"
    ABORTED = "aborted"
    FAILED = "failed"
    INTERRUPTED = "interrupted"


class CompletionLevel(Enum):
    """目标达成等级"""
    FULL_SUCCESS = "full_success"               # 完全达成（偏差<阈值）
    ACCEPTABLE_DEVIATION = "acceptable_deviation"  # 可接受偏差
    SIGNIFICANT_DEVIATION = "significant_deviation"  # 显著偏差
    FAILED = "failed"                           # 未达成


# ==================== 数据结构（严格对照 spec 输入输出定义）====================

@dataclass
class MotionIntent:
    """运动意图（来自ECC-02/04或MCC-04）"""
    intent_id: str = ""
    description: str = ""
    target_joints: Dict[str, float] = field(default_factory=dict)       # 目标关节角度
    target_end_effectors: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)  # 目标末端位置
    timing_constraints: Dict[str, float] = field(default_factory=dict)  # 时间约束
    priority: int = 5
    source_module: str = "ECC"


@dataclass
class MotorCommand:
    """最终下发给硬件的运动指令（由MCC下发）"""
    command_id: str = ""
    intent_id: str = ""
    joint_targets: Dict[str, float] = field(default_factory=dict)
    torque_limits: Dict[str, float] = field(default_factory=dict)
    velocity_limits: Dict[str, float] = field(default_factory=dict)
    duration_ms: float = 0.0


@dataclass
class HardwareFeedback:
    """硬件实际执行反馈（来自编码器/力矩传感器）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_torques: Dict[str, float] = field(default_factory=dict)
    end_effector_positions: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)
    execution_duration_ms: float = 0.0
    error_flags: List[str] = field(default_factory=list)


@dataclass
class ExecutionDeviation:
    """执行偏差分析"""
    joint_angle_errors: Dict[str, float] = field(default_factory=dict)   # 角度误差(°)
    position_errors: Dict[str, float] = field(default_factory=dict)      # 末端位置误差(m)
    timing_error_ms: float = 0.0
    max_angle_error: float = 0.0
    avg_angle_error: float = 0.0


@dataclass
class ExecutionReport:
    """单次运动执行报告（输出）"""
    report_id: str = ""
    intent_id: str = ""
    command_id: str = ""
    status: ExecutionStatus = ExecutionStatus.COMPLETED
    completion_level: CompletionLevel = CompletionLevel.FULL_SUCCESS
    deviations: Optional[ExecutionDeviation] = None
    error_messages: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)


@dataclass
class MotorFeedbackSummary:
    """运动闭环回执（发往ECC/记忆）"""
    summary_id: str = ""
    total_intents: int = 0
    completed: int = 0
    failed: int = 0
    aborted: int = 0
    overall_quality: float = 1.0             # 整体质量[0,1]
    trend: str = "stable"
    recent_reports: List[ExecutionReport] = field(default_factory=list)


# ==================== 阈值常量 ====================

FULL_SUCCESS_ANGLE_ERR_DEG = 2.0         # 完全成功角度偏差
ACCEPTABLE_ANGLE_ERR_DEG = 5.0           # 可接受角度偏差
FULL_SUCCESS_POSITION_ERR_M = 0.01       # 完全成功位置偏差
ACCEPTABLE_POSITION_ERR_M = 0.03         # 可接受位置偏差

SUMMARY_BATCH_SIZE = 10                   # 每10条报告触发一次汇总


# ==================== 主类定义 ====================

class MCC39_ExecutionFeedback:
    """
    MCC-39 运动执行闭环反馈单元

    负责:
    1. 接收运动意图与下发的运动指令
    2. 接收硬件实际执行反馈
    3. 对比意图与实际，计算执行偏差
    4. 判定目标达成等级
    5. 生成单次执行报告
    6. 批量汇总生成闭环回执，发送给ECC和MLNF-Mem
    7. 识别执行趋势（改善/稳定/恶化）
    """

    def __init__(self):
        self.module_id = "MCC-39"

        self._active_intents: Dict[str, MotionIntent] = {}
        self._active_commands: Dict[str, MotorCommand] = {}

        self._reports: List[ExecutionReport] = []
        self._summaries: List[MotorFeedbackSummary] = []

        self._total_reports = 0
        self._total_completed = 0
        self._total_failed = 0
        self._total_aborted = 0

        print(f"[{self.module_id}] 运动执行闭环反馈单元初始化完成")

    # ==================== 意图与指令登记 ====================

    def register_intent(self, intent: MotionIntent) -> None:
        """登记运动意图"""
        self._active_intents[intent.intent_id] = intent

    def register_command(self, command: MotorCommand) -> None:
        """登记下发的运动指令"""
        self._active_commands[command.command_id] = command

    # ==================== 执行反馈处理主接口 ====================

    def process_feedback(
        self,
        intent: MotionIntent,
        command: MotorCommand,
        feedback: HardwareFeedback,
        expected_duration_ms: float = 0.0
    ) -> ExecutionReport:
        """
        处理单次运动执行反馈，生成执行报告

        Args:
            intent: 原始运动意图
            command: 下发的运动指令
            feedback: 硬件实际执行反馈
            expected_duration_ms: 预期执行时长

        Returns:
            执行报告
        """
        report_id = f"EXR-{uuid.uuid4().hex[:6]}"

        # 1. 计算偏差
        deviations = self._calculate_deviations(intent, command, feedback, expected_duration_ms)

        # 2. 判定执行状态
        status = self._determine_status(feedback)

        # 3. 判定达成等级
        completion_level = self._assess_completion(deviations, feedback.error_flags)

        # 4. 生成警告和建议
        warnings = self._generate_warnings(deviations)
        suggestions = self._generate_suggestions(deviations, completion_level)

        # 5. 构建报告
        report = ExecutionReport(
            report_id=report_id,
            intent_id=intent.intent_id,
            command_id=command.command_id,
            status=status,
            completion_level=completion_level,
            deviations=deviations,
            error_messages=feedback.error_flags,
            warnings=warnings,
            suggestions=suggestions
        )

        # 6. 存储与统计
        self._reports.append(report)
        self._total_reports += 1
        if status == ExecutionStatus.COMPLETED:
            self._total_completed += 1
        elif status == ExecutionStatus.FAILED:
            self._total_failed += 1
        elif status == ExecutionStatus.ABORTED:
            self._total_aborted += 1

        # 清理已完成的意图/指令
        self._active_intents.pop(intent.intent_id, None)
        self._active_commands.pop(command.command_id, None)

        print(f"[{self.module_id}] 报告: {report_id} | 状态={status.value}, "
              f"达成={completion_level.value}, 最大角度误差={deviations.max_angle_error:.2f}°")

        return report

    # ==================== 偏差计算 ====================

    def _calculate_deviations(
        self,
        intent: MotionIntent,
        command: MotorCommand,
        feedback: HardwareFeedback,
        expected_duration_ms: float
    ) -> ExecutionDeviation:
        """计算意图与实际执行之间的偏差"""
        deviation = ExecutionDeviation()

        # 角度误差
        for joint, target in intent.target_joints.items():
            actual = feedback.joint_angles.get(joint, 0.0)
            error = abs(actual - target)
            deviation.joint_angle_errors[joint] = error

        # 末端位置误差
        for ee_name, target_pos in intent.target_end_effectors.items():
            actual_pos = feedback.end_effector_positions.get(ee_name, (0.0, 0.0, 0.0))
            pos_error = math.sqrt(
                (actual_pos[0] - target_pos[0])**2 +
                (actual_pos[1] - target_pos[1])**2 +
                (actual_pos[2] - target_pos[2])**2
            )
            deviation.position_errors[ee_name] = pos_error

        # 时间误差
        deviation.timing_error_ms = abs(feedback.execution_duration_ms - expected_duration_ms)

        # 汇总统计
        if deviation.joint_angle_errors:
            deviation.max_angle_error = max(deviation.joint_angle_errors.values())
            deviation.avg_angle_error = sum(deviation.joint_angle_errors.values()) / len(deviation.joint_angle_errors)

        return deviation

    # ==================== 状态判定 ====================

    def _determine_status(self, feedback: HardwareFeedback) -> ExecutionStatus:
        """根据硬件反馈判定执行状态"""
        if not feedback.error_flags:
            return ExecutionStatus.COMPLETED

        error_lower = [e.lower() for e in feedback.error_flags]
        if any("aborted" in e for e in error_lower):
            return ExecutionStatus.ABORTED
        elif any("interrupted" in e for e in error_lower):
            return ExecutionStatus.INTERRUPTED
        elif any("failed" in e or "error" in e for e in error_lower):
            return ExecutionStatus.FAILED
        else:
            return ExecutionStatus.COMPLETED

    # ==================== 达成等级判定 ====================

    def _assess_completion(
        self,
        deviations: ExecutionDeviation,
        error_flags: List[str]
    ) -> CompletionLevel:
        """判定目标达成等级"""
        # 有致命错误标记则失败
        critical_errors = ["collision", "overload", "joint_lock", "lost_power"]
        if any(any(ce in ef.lower() for ef in error_flags) for ce in critical_errors):
            return CompletionLevel.FAILED

        max_angle = deviations.max_angle_error
        max_pos = max(deviations.position_errors.values()) if deviations.position_errors else 0.0

        if max_angle <= FULL_SUCCESS_ANGLE_ERR_DEG and max_pos <= FULL_SUCCESS_POSITION_ERR_M:
            return CompletionLevel.FULL_SUCCESS
        elif max_angle <= ACCEPTABLE_ANGLE_ERR_DEG and max_pos <= ACCEPTABLE_POSITION_ERR_M:
            return CompletionLevel.ACCEPTABLE_DEVIATION
        elif error_flags:
            return CompletionLevel.FAILED
        else:
            return CompletionLevel.SIGNIFICANT_DEVIATION

    # ==================== 警告与建议 ====================

    def _generate_warnings(self, deviations: ExecutionDeviation) -> List[str]:
        """生成执行警告"""
        warnings = []
        for joint, error in deviations.joint_angle_errors.items():
            if error > ACCEPTABLE_ANGLE_ERR_DEG * 1.5:
                warnings.append(f"{joint}: 角度偏差过大 ({error:.2f}°)")
        if deviations.timing_error_ms > 200.0:
            warnings.append(f"执行时间偏差 {deviations.timing_error_ms:.0f}ms")
        return warnings

    def _generate_suggestions(
        self, deviations: ExecutionDeviation, level: CompletionLevel
    ) -> List[str]:
        """生成改进建议"""
        suggestions = []
        if level == CompletionLevel.SIGNIFICANT_DEVIATION:
            for joint, error in deviations.joint_angle_errors.items():
                if error > ACCEPTABLE_ANGLE_ERR_DEG:
                    suggestions.append(f"检查{joint}传动系统或重新校准")
        elif level == CompletionLevel.ACCEPTABLE_DEVIATION:
            suggestions.append("建议进行预防性校准")
        elif level == CompletionLevel.FAILED:
            suggestions.append("紧急检查硬件状态，查看错误标志")
        return suggestions

    # ==================== 汇总回执 ====================

    def generate_summary(self, force: bool = False) -> Optional[MotorFeedbackSummary]:
        """
        生成运动闭环汇总回执
        当积累足够报告或强制汇总时，输出给ECC和MLNF-Mem
        """
        if not force and len(self._reports) < SUMMARY_BATCH_SIZE:
            return None

        recent = self._reports[-SUMMARY_BATCH_SIZE:] if not force else self._reports[-20:]
        total = len(recent)
        if total == 0:
            return None

        completed = sum(1 for r in recent if r.status == ExecutionStatus.COMPLETED)
        failed = sum(1 for r in recent if r.status == ExecutionStatus.FAILED)
        aborted = sum(1 for r in recent if r.status == ExecutionStatus.ABORTED)

        # 整体质量评分（完全成功1.0，可接受0.8，显著偏差0.5，失败0.0）
        quality_scores = {
            CompletionLevel.FULL_SUCCESS: 1.0,
            CompletionLevel.ACCEPTABLE_DEVIATION: 0.8,
            CompletionLevel.SIGNIFICANT_DEVIATION: 0.5,
            CompletionLevel.FAILED: 0.0
        }
        overall_quality = sum(
            quality_scores.get(r.completion_level, 0.0) for r in recent
        ) / total

        # 趋势判断
        prev = self._summaries[-1] if self._summaries else None
        trend = "stable"
        if prev:
            if overall_quality < prev.overall_quality - 0.1:
                trend = "deteriorating"
            elif overall_quality > prev.overall_quality + 0.1:
                trend = "improving"

        summary = MotorFeedbackSummary(
            summary_id=f"MFS-{uuid.uuid4().hex[:6]}",
            total_intents=total,
            completed=completed,
            failed=failed,
            aborted=aborted,
            overall_quality=round(overall_quality, 3),
            recent_reports=recent,
            trend=trend
        )
        self._summaries.append(summary)
        if len(self._summaries) > 100:
            self._summaries = self._summaries[-100:]

        print(f"[{self.module_id}] 汇总回执: {summary.summary_id} | "
              f"质量={overall_quality:.2f}, 趋势={trend}, 完成={completed}/{total}")

        return summary

    # ==================== 状态查询 ====================

    def get_recent_reports(self, count: int = 10) -> List[ExecutionReport]:
        return self._reports[-count:] if self._reports else []

    def get_latest_summary(self) -> Optional[MotorFeedbackSummary]:
        return self._summaries[-1] if self._summaries else None

    def get_active_intents(self) -> Dict[str, MotionIntent]:
        return dict(self._active_intents)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_reports": self._total_reports,
            "total_completed": self._total_completed,
            "total_failed": self._total_failed,
            "total_aborted": self._total_aborted,
            "active_intents": len(self._active_intents),
            "stored_summaries": len(self._summaries),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-39 运动执行闭环反馈单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC39-01] 完全达成：所有偏差在阈值内")
    try:
        fb = MCC39_ExecutionFeedback()
        intent = MotionIntent(
            intent_id="INT-001",
            description="reach forward",
            target_joints={"shoulder_flexion": 30.0, "elbow_flexion": 90.0},
            target_end_effectors={"right_hand": (0.4, 0.0, 1.0)}
        )
        command = MotorCommand(
            command_id="CMD-001", intent_id="INT-001",
            joint_targets={"shoulder_flexion": 30.0, "elbow_flexion": 90.0}
        )
        feedback = HardwareFeedback(
            joint_angles={"shoulder_flexion": 30.5, "elbow_flexion": 89.5},
            execution_duration_ms=150.0
        )
        report = fb.process_feedback(intent, command, feedback, expected_duration_ms=150.0)
        assert report.completion_level == CompletionLevel.FULL_SUCCESS
        print(f"   达成: {report.completion_level.value}, 误差={report.deviations.max_angle_error:.2f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC39-02] 可接受偏差：角度误差在阈值内")
    try:
        fb = MCC39_ExecutionFeedback()
        intent = MotionIntent(
            intent_id="INT-002",
            target_joints={"knee_flexion": 60.0}
        )
        command = MotorCommand(command_id="CMD-002", intent_id="INT-002",
                               joint_targets={"knee_flexion": 60.0})
        feedback = HardwareFeedback(
            joint_angles={"knee_flexion": 63.0}, execution_duration_ms=200.0
        )
        report = fb.process_feedback(intent, command, feedback, expected_duration_ms=200.0)
        assert report.completion_level == CompletionLevel.ACCEPTABLE_DEVIATION
        print(f"   达成: {report.completion_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC39-03] 显著偏差：角度误差过大")
    try:
        fb = MCC39_ExecutionFeedback()
        intent = MotionIntent(intent_id="INT-003", target_joints={"elbow_flexion": 90.0})
        command = MotorCommand(command_id="CMD-003", intent_id="INT-003",
                               joint_targets={"elbow_flexion": 90.0})
        feedback = HardwareFeedback(
            joint_angles={"elbow_flexion": 105.0}, execution_duration_ms=180.0
        )
        report = fb.process_feedback(intent, command, feedback, expected_duration_ms=180.0)
        assert report.completion_level == CompletionLevel.SIGNIFICANT_DEVIATION
        assert len(report.suggestions) > 0
        print(f"   达成: {report.completion_level.value}, 建议={report.suggestions}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC39-04] 执行失败：硬件错误标记")
    try:
        fb = MCC39_ExecutionFeedback()
        intent = MotionIntent(intent_id="INT-004", target_joints={"hip_flexion": 30.0})
        command = MotorCommand(command_id="CMD-004", intent_id="INT-004")
        feedback = HardwareFeedback(
            joint_angles={"hip_flexion": 45.0},
            error_flags=["overload", "lost_power"]
        )
        report = fb.process_feedback(intent, command, feedback, expected_duration_ms=500.0)
        assert report.completion_level == CompletionLevel.FAILED
        assert report.status == ExecutionStatus.FAILED
        print(f"   状态: {report.status.value}, 达成={report.completion_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC39-05] 汇总回执：生成统计摘要")
    try:
        fb = MCC39_ExecutionFeedback()
        for i in range(15):
            intent = MotionIntent(intent_id=f"INT-{i}", target_joints={"joint": float(i)})
            command = MotorCommand(command_id=f"CMD-{i}", intent_id=f"INT-{i}")
            feedback = HardwareFeedback(joint_angles={"joint": float(i) + 1.0})
            fb.process_feedback(intent, command, feedback, expected_duration_ms=100.0)
        summary = fb.generate_summary(force=True)
        assert summary is not None
        assert summary.total_intents > 0
        assert 0.0 <= summary.overall_quality <= 1.0
        print(f"   汇总: 总意图={summary.total_intents}, 质量={summary.overall_quality:.2f}, 趋势={summary.trend}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC39-06] 意图与指令登记与清理")
    try:
        fb = MCC39_ExecutionFeedback()
        intent = MotionIntent(intent_id="INT-REG")
        command = MotorCommand(command_id="CMD-REG", intent_id="INT-REG")
        fb.register_intent(intent)
        fb.register_command(command)
        assert "INT-REG" in fb._active_intents
        assert "CMD-REG" in fb._active_commands
        feedback = HardwareFeedback(joint_angles={})
        fb.process_feedback(intent, command, feedback)
        assert "INT-REG" not in fb._active_intents
        assert "CMD-REG" not in fb._active_commands
        print("   登记与清理: 正常")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")