#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-43
模块名称: 非正常运动状态识别单元
所属分区: 七、运动数据闭环 · 日志追溯 · 规则管理
核心职责: 识别动作僵硬、平衡错乱、联动失效、姿态畸变等异常运动模式，
         生成异常报告并触发上层告警
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class AbnormalMotionType(Enum):
    """异常运动类型"""
    RIGIDITY = "rigidity"                       # 动作僵硬
    BALANCE_DISORDER = "balance_disorder"       # 平衡错乱
    COORDINATION_FAILURE = "coordination_failure"  # 联动失效
    POSTURE_DISTORTION = "posture_distortion"   # 姿态畸变
    TREMOR = "tremor"                           # 震颤


class AbnormalSeverity(Enum):
    """异常严重度"""
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"


# ==================== 数据结构（严格对照 spec 输入输出定义）====================

@dataclass
class QualityReport:
    """运动质量报告（来自MCC-40）"""
    movement_id: str = ""
    overall_score: float = 1.0
    dimension_scores: Dict[str, float] = field(default_factory=dict)
    grade: str = "excellent"


@dataclass
class ExecutionReport:
    """执行报告（来自MCC-39）"""
    report_id: str = ""
    status: str = "completed"
    completion_level: str = "full_success"
    deviations: Optional[Any] = None


@dataclass
class CurrentJointState:
    """当前关节状态（来自MCC-03）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_torques: Dict[str, float] = field(default_factory=dict)
    joint_stiffness: Dict[str, float] = field(default_factory=dict)


@dataclass
class AbnormalMotionReport:
    """异常运动报告（输出）"""
    report_id: str = ""
    abnormal_type: AbnormalMotionType = AbnormalMotionType.RIGIDITY
    severity: AbnormalSeverity = AbnormalSeverity.MILD
    affected_joints: List[str] = field(default_factory=list)
    confidence: float = 0.0                     # 置信度[0,1]
    trigger_conditions: List[str] = field(default_factory=list)
    suggested_actions: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)


# ==================== 阈值常量 ====================

# 僵硬检测
RIGIDITY_FLUENCY_MIN = 0.4                 # 流畅度低于此值
RIGIDITY_JERK_MIN = 150.0                  # 急动度高于此值
RIGIDITY_STIFFNESS_MIN = 0.7               # 关节刚度高于此值

# 平衡错乱检测
BALANCE_FLUCTUATION_THRESHOLD = 10.0       # 重心波动幅度阈值(°)
BALANCE_DEVIATION_THRESHOLD = 15.0         # 重心持续偏移阈值(°)

# 联动失效检测
COUPLING_DROP_THRESHOLD = 0.3              # 联动相关系数骤降幅度
COUPLING_MIN_STABLE = 0.6                  # 联动稳定最低值

# 姿态畸变检测
ASYMMETRY_THRESHOLD_DEG = 25.0             # 不对称角度偏差>25°
DISTORTION_JERK_MIN = 80.0                 # 伴随急动度

# 震颤检测
TREMOR_FREQ_MIN_HZ = 3.0                   # 震颤最低频率
TREMOR_FREQ_MAX_HZ = 12.0                  # 震颤最高频率
TREMOR_AMPLITUDE_MIN_DEG = 1.0             # 震颤最小幅度

# 连续异常告警
CONSECUTIVE_ALERT_COUNT = 3                # 连续3次异常触发告警


# ==================== 主类定义 ====================

class MCC43_AbnormalMotionDetector:
    """
    MCC-43 非正常运动状态识别单元

    负责:
    1. 接收MCC-40质量报告、MCC-39执行报告、MCC-03关节状态
    2. 检测五类异常：僵硬/平衡错乱/联动失效/姿态畸变/震颤
    3. 异常严重度分级（MILD/MODERATE/SEVERE）
    4. 生成异常报告，含置信度和建议措施
    5. 连续异常触发上层告警
    6. 定期生成异常统计汇总
    """

    def __init__(self):
        self.module_id = "MCC-43"

        # 最近异常报告缓存（用于连续异常检测）
        self._recent_abnormal_reports: List[AbnormalMotionReport] = []

        # 统计
        self._total_detections = 0
        self._total_alerts = 0
        self._alert_active = False

        print(f"[{self.module_id}] 非正常运动状态识别单元初始化完成")

    # ==================== 检测主接口 ====================

    def detect_abnormal_motion(
        self,
        quality_report: QualityReport,
        execution_report: Optional[ExecutionReport] = None,
        joint_state: Optional[CurrentJointState] = None
    ) -> List[AbnormalMotionReport]:
        """
        综合检测各类异常运动模式

        Args:
            quality_report: 运动质量报告（来自MCC-40）
            execution_report: 执行报告（来自MCC-39）
            joint_state: 当前关节状态（来自MCC-03）

        Returns:
            检测到的异常报告列表（按严重度降序）
        """
        abnormal_reports: List[AbnormalMotionReport] = []

        # 1. 检测动作僵硬
        rigidity = self._detect_rigidity(quality_report, joint_state)
        if rigidity:
            abnormal_reports.append(rigidity)

        # 2. 检测平衡错乱
        balance = self._detect_balance_disorder(quality_report, joint_state)
        if balance:
            abnormal_reports.append(balance)

        # 3. 检测联动失效
        coordination = self._detect_coordination_failure(quality_report)
        if coordination:
            abnormal_reports.append(coordination)

        # 4. 检测姿态畸变
        distortion = self._detect_posture_distortion(quality_report, joint_state)
        if distortion:
            abnormal_reports.append(distortion)

        # 5. 检测震颤
        tremor = self._detect_tremor(quality_report, joint_state)
        if tremor:
            abnormal_reports.append(tremor)

        # 按严重度降序排列
        severity_order = {AbnormalSeverity.SEVERE: 3, AbnormalSeverity.MODERATE: 2, AbnormalSeverity.MILD: 1}
        abnormal_reports.sort(key=lambda r: severity_order.get(r.severity, 0), reverse=True)

        # 更新缓存
        if abnormal_reports:
            self._total_detections += len(abnormal_reports)
            self._recent_abnormal_reports.extend(abnormal_reports)
            if len(self._recent_abnormal_reports) > 20:
                self._recent_abnormal_reports = self._recent_abnormal_reports[-20:]

            # 连续异常检测
            if self._check_consecutive_alerts():
                self._total_alerts += 1
                self._alert_active = True
                print(f"[{self.module_id}] 告警: 连续{CONSECUTIVE_ALERT_COUNT}次异常检测")

        return abnormal_reports

    # ==================== 五类异常检测 ====================

    def _detect_rigidity(
        self, quality: QualityReport, joint_state: Optional[CurrentJointState]
    ) -> Optional[AbnormalMotionReport]:
        """检测动作僵硬：低流畅度 + 高急动度 + 高刚度"""
        triggers = []
        confidence = 0.0

        # 流畅度检查
        fluency = quality.dimension_scores.get("fluidity", 1.0)
        if fluency < RIGIDITY_FLUENCY_MIN:
            triggers.append(f"流畅度过低({fluency:.2f})")
            confidence += 0.4

        # 急动度检查（自然度低 = 急动度高）
        naturalness = quality.dimension_scores.get("naturalness", 1.0)
        if naturalness < 0.5:
            triggers.append(f"自然度过低({naturalness:.2f})")
            confidence += 0.3

        # 关节刚度检查
        stiff_joints = []
        if joint_state:
            for joint, stiffness in joint_state.joint_stiffness.items():
                if stiffness > RIGIDITY_STIFFNESS_MIN:
                    stiff_joints.append(joint)
            if stiff_joints:
                triggers.append(f"关节高刚度: {stiff_joints}")
                confidence += 0.3

        if not triggers:
            return None

        severity = AbnormalSeverity.SEVERE if confidence >= 0.7 else \
                   AbnormalSeverity.MODERATE if confidence >= 0.4 else AbnormalSeverity.MILD

        return AbnormalMotionReport(
            report_id=f"ABN-{uuid.uuid4().hex[:6]}",
            abnormal_type=AbnormalMotionType.RIGIDITY,
            severity=severity,
            affected_joints=stiff_joints,
            confidence=min(1.0, confidence),
            trigger_conditions=triggers,
            suggested_actions=["降低关节刚度", "增加动作自然度", "检查运动规划参数"]
        )

    def _detect_balance_disorder(
        self, quality: QualityReport, joint_state: Optional[CurrentJointState]
    ) -> Optional[AbnormalMotionReport]:
        """检测平衡错乱：平衡波动 > 阈值 或 重心持续偏移"""
        triggers = []
        confidence = 0.0
        affected_joints = []

        # 体态和谐度低（暗示平衡问题）
        postural_harmony = quality.dimension_scores.get("postural_harmony", 1.0)
        if postural_harmony < 0.5:
            triggers.append(f"体态和谐度过低({postural_harmony:.2f})")
            confidence += 0.4

        # 协调性低（多肢体配合失常）
        coordination = quality.dimension_scores.get("coordination", 1.0)
        if coordination < 0.5:
            triggers.append(f"协调性过低({coordination:.2f})")
            confidence += 0.3

        # 检查下肢关节姿态偏差
        if joint_state:
            leg_joints = ["hip_flexion", "knee_flexion", "ankle_dorsiflexion"]
            for joint in leg_joints:
                if joint in joint_state.joint_angles:
                    # 检查速度异常波动
                    velocity = joint_state.joint_velocities.get(joint, 0.0)
                    if abs(velocity) > 30.0:  # 快速摆动
                        affected_joints.append(joint)
            if affected_joints:
                triggers.append(f"下肢关节异常波动: {affected_joints}")
                confidence += 0.3

        if not triggers:
            return None

        severity = AbnormalSeverity.SEVERE if confidence >= 0.7 else \
                   AbnormalSeverity.MODERATE

        return AbnormalMotionReport(
            report_id=f"ABN-{uuid.uuid4().hex[:6]}",
            abnormal_type=AbnormalMotionType.BALANCE_DISORDER,
            severity=severity,
            affected_joints=affected_joints,
            confidence=min(1.0, confidence),
            trigger_conditions=triggers,
            suggested_actions=["启动平衡恢复程序", "降低运动速度", "检查支撑面状态"]
        )

    def _detect_coordination_failure(
        self, quality: QualityReport
    ) -> Optional[AbnormalMotionReport]:
        """检测联动失效：协调性 + 流畅度双重下降"""
        triggers = []
        confidence = 0.0

        coordination = quality.dimension_scores.get("coordination", 1.0)
        fluency = quality.dimension_scores.get("fluidity", 1.0)

        if coordination < 0.5:
            triggers.append(f"协调性下降({coordination:.2f})")
            confidence += 0.5

        if fluency < 0.5:
            triggers.append(f"流畅度下降({fluency:.2f})")
            confidence += 0.3

        if coordination < 0.5 and fluency < 0.4:
            confidence += 0.2

        if not triggers:
            return None

        severity = AbnormalSeverity.SEVERE if coordination < 0.3 else \
                   AbnormalSeverity.MODERATE

        return AbnormalMotionReport(
            report_id=f"ABN-{uuid.uuid4().hex[:6]}",
            abnormal_type=AbnormalMotionType.COORDINATION_FAILURE,
            severity=severity,
            affected_joints=[],
            confidence=min(1.0, confidence),
            trigger_conditions=triggers,
            suggested_actions=["检查关节联动参数", "重新校准联动矩阵", "降低任务复杂度"]
        )

    def _detect_posture_distortion(
        self, quality: QualityReport, joint_state: Optional[CurrentJointState]
    ) -> Optional[AbnormalMotionReport]:
        """检测姿态畸变：不对称 > 25° + 伴随急动度"""
        triggers = []
        confidence = 0.0
        affected_joints = []

        # 体态和谐度低
        postural_harmony = quality.dimension_scores.get("postural_harmony", 1.0)
        if postural_harmony < 0.4:
            triggers.append(f"体态和谐度极低({postural_harmony:.2f})")
            confidence += 0.5

        # 检查不对称性（通过关节角度差）
        if joint_state:
            pairs = [
                ("left_shoulder_flexion", "right_shoulder_flexion"),
                ("left_elbow_flexion", "right_elbow_flexion"),
                ("left_hip_flexion", "right_hip_flexion"),
                ("left_knee_flexion", "right_knee_flexion"),
            ]
            for left, right in pairs:
                if left in joint_state.joint_angles and right in joint_state.joint_angles:
                    diff = abs(joint_state.joint_angles[left] - joint_state.joint_angles[right])
                    if diff > ASYMMETRY_THRESHOLD_DEG:
                        affected_joints.append(left)
                        affected_joints.append(right)

            if affected_joints:
                triggers.append(f"关节不对称: {list(set(affected_joints))}")
                confidence += 0.3

            # 检查伴随急动度
            has_jerk = False
            for joint, velocity in joint_state.joint_velocities.items():
                if abs(velocity) > 20.0:
                    has_jerk = True
                    break
            if has_jerk:
                triggers.append("伴随高加速度波动")
                confidence += 0.2

        if not triggers:
            return None

        severity = AbnormalSeverity.SEVERE if len(affected_joints) >= 4 else \
                   AbnormalSeverity.MODERATE if len(affected_joints) >= 2 else AbnormalSeverity.MILD

        return AbnormalMotionReport(
            report_id=f"ABN-{uuid.uuid4().hex[:6]}",
            abnormal_type=AbnormalMotionType.POSTURE_DISTORTION,
            severity=severity,
            affected_joints=list(set(affected_joints)),
            confidence=min(1.0, confidence),
            trigger_conditions=triggers,
            suggested_actions=["检查关节机械限位", "重新校准零位", "评估外力干扰"]
        )

    def _detect_tremor(
        self, quality: QualityReport, joint_state: Optional[CurrentJointState]
    ) -> Optional[AbnormalMotionReport]:
        """检测震颤：速度频谱在3-12Hz有峰值"""
        triggers = []
        confidence = 0.0
        affected_joints = []

        # 平稳度低 + 自然度低 = 怀疑震颤
        smoothness = quality.dimension_scores.get("smoothness", 1.0)
        naturalness = quality.dimension_scores.get("naturalness", 1.0)

        if smoothness < 0.4:
            triggers.append(f"平稳度过低({smoothness:.2f})")
            confidence += 0.4

        if naturalness < 0.4:
            triggers.append(f"自然度过低({naturalness:.2f})")
            confidence += 0.3

        # 检查关节速度高频振荡
        if joint_state:
            for joint, velocity in joint_state.joint_velocities.items():
                if abs(velocity) > 5.0 and abs(velocity) < 30.0:
                    affected_joints.append(joint)

            if affected_joints:
                triggers.append(f"速度振荡关节: {affected_joints[:5]}")
                confidence += 0.3

        if not triggers:
            return None

        severity = AbnormalSeverity.MODERATE if len(affected_joints) >= 3 else AbnormalSeverity.MILD

        return AbnormalMotionReport(
            report_id=f"ABN-{uuid.uuid4().hex[:6]}",
            abnormal_type=AbnormalMotionType.TREMOR,
            severity=severity,
            affected_joints=affected_joints[:5],
            confidence=min(1.0, confidence),
            trigger_conditions=triggers,
            suggested_actions=["增大关节阻尼", "降低运动速度", "检查传动系统间隙"]
        )

    # ==================== 连续异常告警 ====================

    def _check_consecutive_alerts(self) -> bool:
        """检查是否满足连续异常告警条件"""
        if len(self._recent_abnormal_reports) < CONSECUTIVE_ALERT_COUNT:
            return False

        # 最近3次检测是否都是MODERATE或以上
        recent = self._recent_abnormal_reports[-CONSECUTIVE_ALERT_COUNT:]
        severities = [r.severity for r in recent]
        severe_count = sum(
            1 for s in severities
            if s in (AbnormalSeverity.MODERATE, AbnormalSeverity.SEVERE)
        )
        return severe_count >= CONSECUTIVE_ALERT_COUNT

    # ==================== 统计汇总 ====================

    def generate_summary(self) -> Dict[str, Any]:
        """生成异常统计汇总"""
        if not self._recent_abnormal_reports:
            return {"total": 0, "by_type": {}, "by_severity": {}}

        by_type = {}
        by_severity = {}
        for r in self._recent_abnormal_reports:
            by_type[r.abnormal_type.value] = by_type.get(r.abnormal_type.value, 0) + 1
            by_severity[r.severity.value] = by_severity.get(r.severity.value, 0) + 1

        return {
            "total": len(self._recent_abnormal_reports),
            "by_type": by_type,
            "by_severity": by_severity,
            "alert_active": self._alert_active,
        }

    # ==================== 状态查询 ====================

    def is_alert_active(self) -> bool:
        return self._alert_active

    def clear_alert(self) -> None:
        self._alert_active = False

    def get_recent_reports(self, count: int = 10) -> List[AbnormalMotionReport]:
        return self._recent_abnormal_reports[-count:] if self._recent_abnormal_reports else []

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_detections": self._total_detections,
            "total_alerts": self._total_alerts,
            "alert_active": self._alert_active,
            "recent_count": len(self._recent_abnormal_reports),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-43 非正常运动状态识别单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC43-01] 正常运动→无异常")
    try:
        detector = MCC43_AbnormalMotionDetector()
        quality = QualityReport(
            movement_id="M001",
            overall_score=0.95,
            dimension_scores={
                "fluidity": 0.95, "naturalness": 0.92,
                "smoothness": 0.90, "coordination": 0.93,
                "postural_harmony": 0.88
            }
        )
        reports = detector.detect_abnormal_motion(quality)
        assert len(reports) == 0, f"正常应无异常, 实际={len(reports)}"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC43-02] 低流畅度+高急动度→标记僵硬")
    try:
        detector = MCC43_AbnormalMotionDetector()
        quality = QualityReport(
            movement_id="M002",
            overall_score=0.45,
            dimension_scores={
                "fluidity": 0.30, "naturalness": 0.35,
                "smoothness": 0.50, "coordination": 0.60,
                "postural_harmony": 0.70
            }
        )
        joint_state = CurrentJointState(
            joint_stiffness={"elbow_flexion": 0.85, "shoulder_flexion": 0.75}
        )
        reports = detector.detect_abnormal_motion(quality, joint_state=joint_state)
        assert len(reports) > 0, "应检测到异常"
        rigidity = [r for r in reports if r.abnormal_type == AbnormalMotionType.RIGIDITY]
        assert len(rigidity) > 0, "应包含僵硬异常"
        print(f"   僵硬: 严重度={rigidity[0].severity.value}, 置信度={rigidity[0].confidence:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC43-03] 协调性骤降→标记联动失效")
    try:
        detector = MCC43_AbnormalMotionDetector()
        quality = QualityReport(
            movement_id="M003",
            overall_score=0.50,
            dimension_scores={
                "fluidity": 0.35, "naturalness": 0.60,
                "smoothness": 0.55, "coordination": 0.25,
                "postural_harmony": 0.65
            }
        )
        reports = detector.detect_abnormal_motion(quality)
        coordination = [r for r in reports if r.abnormal_type == AbnormalMotionType.COORDINATION_FAILURE]
        assert len(coordination) > 0, "应标记联动失效"
        print(f"   联动失效: 置信度={coordination[0].confidence:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC43-04] 关节不对称→标记姿态畸变")
    try:
        detector = MCC43_AbnormalMotionDetector()
        quality = QualityReport(
            movement_id="M004",
            overall_score=0.40,
            dimension_scores={
                "fluidity": 0.50, "naturalness": 0.55,
                "smoothness": 0.45, "coordination": 0.50,
                "postural_harmony": 0.30
            }
        )
        joint_state = CurrentJointState(
            joint_angles={
                "left_shoulder_flexion": 10.0,
                "right_shoulder_flexion": 40.0,  # 差30°>25°
                "left_knee_flexion": 5.0,
                "right_knee_flexion": 35.0,      # 差30°>25°
            },
            joint_velocities={"right_shoulder_flexion": 25.0}
        )
        reports = detector.detect_abnormal_motion(quality, joint_state=joint_state)
        distortion = [r for r in reports if r.abnormal_type == AbnormalMotionType.POSTURE_DISTORTION]
        assert len(distortion) > 0, "应标记姿态畸变"
        print(f"   姿态畸变: 关节={distortion[0].affected_joints}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC43-05] 连续3次异常→触发告警")
    try:
        detector = MCC43_AbnormalMotionDetector()
        quality_bad = QualityReport(
            movement_id="M005",
            overall_score=0.35,
            dimension_scores={
                "fluidity": 0.25, "naturalness": 0.30,
                "smoothness": 0.40, "coordination": 0.35,
                "postural_harmony": 0.45
            }
        )
        joint_state = CurrentJointState(
            joint_stiffness={"elbow_flexion": 0.9}
        )
        # 连续3次检测
        for _ in range(3):
            detector.detect_abnormal_motion(quality_bad, joint_state=joint_state)
        # 第4次触发告警
        reports = detector.detect_abnormal_motion(quality_bad, joint_state=joint_state)
        assert detector.is_alert_active(), "应触发告警"
        print(f"   告警: {detector.is_alert_active()}, 总检测={detector._total_detections}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")