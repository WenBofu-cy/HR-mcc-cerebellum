#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-13
模块名称: 多关节联动约束单元
所属分区: 三、多肢体全局协同联动核心
核心职责: 管控全身多关节联动逻辑、角度耦合、活动关联，保证联动逻辑自然合理
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class CouplingType(Enum):
    """联动类型"""
    RIGID = "rigid"             # 刚性联动（如锁骨-肩胛骨）
    FLEXIBLE = "flexible"       # 柔性联动（如肩-肘-腕）
    MICRO = "micro"             # 微联动（如颈椎-胸椎）


class FollowMode(Enum):
    """跟随模式"""
    ACTIVE = "active"           # 主动联动（有力矩输出）
    PASSIVE = "passive"         # 被动联动（无力矩，靠组织弹性）


# ==================== 数据结构 ====================

@dataclass
class JointCouplingRule:
    """关节联动规则"""
    rule_id: str
    primary_joint: str                          # 首动关节
    linked_joints: List[str] = field(default_factory=list)       # 联动关节列表
    coupling_ratio: float = 0.4                 # 联动比例
    coupling_direction: str = "same"            # 联动方向(same/opposite/orthogonal)
    coupling_type: CouplingType = CouplingType.FLEXIBLE
    follow_mode: FollowMode = FollowMode.ACTIVE
    tolerance: float = 3.0                      # 联动容差(度)
    description: str = ""


@dataclass
class CouplingInstruction:
    """多关节协同约束参数"""
    instruction_id: str
    primary_joint: str
    linked_joints: Dict[str, float] = field(default_factory=dict)  # 联动关节→联动角度
    coupling_tolerance: float = 3.0
    coupling_priority: int = 1                  # 联动优先级（0最高）


@dataclass
class CouplingCorrection:
    """联动角度修正"""
    joint_id: str
    theoretical_coupling: float = 0.0           # 理论联动角度
    user_habit_offset: float = 0.0              # 用户习惯修正量
    final_coupling: float = 0.0                 # 最终联动角度


@dataclass
class FollowInstruction:
    """关联关节跟随指令"""
    joint_id: str
    target_angle: float = 0.0                   # 跟随目标角度
    follow_speed: float = 0.5                   # 跟随速度[0,1]
    follow_mode: FollowMode = FollowMode.PASSIVE
    transition_duration: float = 0.1            # 联动过渡时长(秒)


@dataclass
class CouplingAnomaly:
    """联动异常检测"""
    joint_id: str
    anomaly_type: str = ""                      # 异常类型
    expected_value: float = 0.0                 # 期望联动值
    actual_value: float = 0.0                   # 实际值
    deviation: float = 0.0                      # 偏差幅度
    severity: str = "LOW"                       # 严重级别
    timestamp: float = field(default_factory=time.time)


# ==================== 联动规则库（出厂预置） ====================

PRESET_COUPLING_RULES: Dict[str, JointCouplingRule] = {
    # 肩关节外展 → 锁骨自动上抬
    "shoulder_clavicle": JointCouplingRule(
        rule_id="JC-001", primary_joint="shoulder_abduction",
        linked_joints=["clavicle_elevation"],
        coupling_ratio=0.4, coupling_direction="same",
        coupling_type=CouplingType.RIGID, follow_mode=FollowMode.ACTIVE,
        tolerance=2.0, description="肩外展→锁骨上抬"
    ),
    # 肩关节前屈>90° → 肩胛骨前伸
    "shoulder_scapula": JointCouplingRule(
        rule_id="JC-002", primary_joint="shoulder_flexion",
        linked_joints=["scapula_protraction"],
        coupling_ratio=0.5, coupling_direction="same",
        coupling_type=CouplingType.RIGID, follow_mode=FollowMode.ACTIVE,
        tolerance=2.0, description="肩前屈>90°→肩胛骨前伸"
    ),
    # 肘关节屈曲 → 腕关节自然微屈
    "elbow_wrist": JointCouplingRule(
        rule_id="JC-003", primary_joint="elbow_flexion",
        linked_joints=["wrist_flexion"],
        coupling_ratio=0.25, coupling_direction="same",
        coupling_type=CouplingType.FLEXIBLE, follow_mode=FollowMode.PASSIVE,
        tolerance=5.0, description="肘屈→腕微屈"
    ),
    # 髋关节前屈 → 腰椎前凸增加
    "hip_lumbar": JointCouplingRule(
        rule_id="JC-004", primary_joint="hip_flexion",
        linked_joints=["lumbar_lordosis"],
        coupling_ratio=0.4, coupling_direction="same",
        coupling_type=CouplingType.FLEXIBLE, follow_mode=FollowMode.PASSIVE,
        tolerance=5.0, description="髋前屈→腰椎前凸"
    ),
    # 膝关节屈曲 → 踝关节背屈
    "knee_ankle": JointCouplingRule(
        rule_id="JC-005", primary_joint="knee_flexion",
        linked_joints=["ankle_dorsiflexion"],
        coupling_ratio=0.3, coupling_direction="same",
        coupling_type=CouplingType.FLEXIBLE, follow_mode=FollowMode.PASSIVE,
        tolerance=5.0, description="膝屈→踝背屈"
    ),
    # 颈椎旋转 → 胸椎同向旋转（向上递减）
    "cervical_thoracic": JointCouplingRule(
        rule_id="JC-006", primary_joint="cervical_rotation",
        linked_joints=["thoracic_rotation"],
        coupling_ratio=0.4, coupling_direction="same",
        coupling_type=CouplingType.MICRO, follow_mode=FollowMode.PASSIVE,
        tolerance=3.0, description="颈旋→胸椎同向旋转"
    ),
}


# ==================== 主类定义 ====================

class MCC13_JointCoupling:
    """
    MCC-13 多关节联动约束单元

    负责:
    1. 管理出厂预置的关节联动规则库
    2. 根据首动关节计算关联关节的理论联动角度
    3. 融合用户个性化联动偏差
    4. 确定联动容差和跟随模式
    5. 实时比对期望与实际联动值
    6. 检测联动异常
    """

    # 首动关节最小运动幅度(度) — 低于此值跳过联动计算
    MIN_PRIMARY_MOVEMENT = 2.0

    # 联动偏差持续异常周期数阈值
    ANOMALY_CONSECUTIVE_THRESHOLD = 3

    def __init__(self):
        self.module_id = "MCC-13"

        # 联动规则库（出厂预置 + 用户自定义）
        self._coupling_rules: Dict[str, JointCouplingRule] = dict(PRESET_COUPLING_RULES)

        # 用户个性化联动偏差: joint_id → offset(度)
        self._user_coupling_offsets: Dict[str, float] = {}

        # 联动偏差历史追踪: joint_id → [(timestamp, deviation)]
        self._deviation_history: Dict[str, List[Tuple[float, float]]] = {}

        # 统计
        self._total_calculations = 0
        self._total_anomalies = 0

        print(f"[{self.module_id}] 多关节联动约束单元初始化完成, "
              f"联动规则={len(self._coupling_rules)}条")

    # ==================== 联动计算主流程 ====================

    def calculate_coupling(
        self,
        primary_joint: str,
        primary_angle_change: float,
        current_linked_angles: Optional[Dict[str, float]] = None,
        user_habit_data: Optional[Dict[str, float]] = None,
        physiological_limits: Optional[Dict[str, Tuple[float, float]]] = None
    ) -> Tuple[Optional[CouplingInstruction], List[CouplingCorrection], List[FollowInstruction]]:
        """
        根据首动关节的运动计算联动关节的跟随角度

        处理流程:
        1. 查找首动关节对应的联动规则
        2. 检查首动关节运动幅度是否达阈值
        3. 计算各联动关节的理论联动角度
        4. 融合用户习惯偏移量
        5. 钳位至生理边界内
        6. 生成联动指令和跟随指令

        Args:
            primary_joint: 首动关节名称
            primary_angle_change: 首动关节角度变化量(度)
            current_linked_angles: 联动关节当前角度
            user_habit_data: 用户个性化联动偏差
            physiological_limits: 关节生理活动范围

        Returns:
            (联动指令, 联动角度修正列表, 跟随指令列表)
        """
        self._total_calculations += 1

        # 运动幅度过小，跳过联动计算
        if abs(primary_angle_change) < self.MIN_PRIMARY_MOVEMENT:
            return None, [], []

        # 查找匹配的联动规则
        rule = self._find_coupling_rule(primary_joint)
        if rule is None:
            return None, [], []

        # 计算联动角度
        coupling_corrections = []
        follow_instructions = []
        linked_angles = {}

        for linked_joint in rule.linked_joints:
            # 理论联动角度 = 首动角度变化 × 联动比例 × 方向系数
            direction_coeff = 1.0 if rule.coupling_direction == "same" else -1.0
            theoretical_coupling = primary_angle_change * rule.coupling_ratio * direction_coeff

            # 融合用户习惯偏移
            user_offset = user_habit_data.get(linked_joint, 0.0) if user_habit_data else 0.0
            final_coupling = theoretical_coupling + user_offset

            # 钳位至生理边界
            if physiological_limits and linked_joint in physiological_limits:
                limit_min, limit_max = physiological_limits[linked_joint]
                current_angle = current_linked_angles.get(linked_joint, 0.0) if current_linked_angles else 0.0
                new_angle = current_angle + final_coupling
                if new_angle > limit_max:
                    final_coupling = limit_max - current_angle
                    print(f"[{self.module_id}] {linked_joint}联动钳位: 目标{new_angle:.1f}°→限制{limit_max:.1f}°")
                elif new_angle < limit_min:
                    final_coupling = limit_min - current_angle
                    print(f"[{self.module_id}] {linked_joint}联动钳位: 目标{new_angle:.1f}°→限制{limit_min:.1f}°")

            linked_angles[linked_joint] = final_coupling

            # 联动角度修正记录
            coupling_corrections.append(CouplingCorrection(
                joint_id=linked_joint,
                theoretical_coupling=theoretical_coupling,
                user_habit_offset=user_offset,
                final_coupling=final_coupling
            ))

            # 生成跟随指令
            follow_instructions.append(FollowInstruction(
                joint_id=linked_joint,
                target_angle=final_coupling,
                follow_speed=0.5 if rule.coupling_type == CouplingType.FLEXIBLE else 0.8,
                follow_mode=rule.follow_mode
            ))

        # 生成联动指令
        instruction = CouplingInstruction(
            instruction_id=f"CPL-{uuid.uuid4().hex[:6]}",
            primary_joint=primary_joint,
            linked_joints=linked_angles,
            coupling_tolerance=rule.tolerance
        )

        return instruction, coupling_corrections, follow_instructions

    # ==================== 规则查询 ====================

    def _find_coupling_rule(self, primary_joint: str) -> Optional[JointCouplingRule]:
        """
        查找首动关节对应的联动规则

        匹配策略: 先精确匹配，再模糊匹配（关节名称包含关系）
        """
        # 精确匹配
        for rule in self._coupling_rules.values():
            if rule.primary_joint == primary_joint:
                return rule

        # 模糊匹配
        for rule in self._coupling_rules.values():
            if primary_joint in rule.primary_joint or rule.primary_joint in primary_joint:
                return rule

        return None

    # ==================== 联动异常检测 ====================

    def detect_anomaly(
        self,
        expected_coupling: Dict[str, float],
        actual_angles: Dict[str, float],
        rule_tolerance: float = 3.0
    ) -> List[CouplingAnomaly]:
        """
        检测联动异常：实际联动值与期望值偏差超过容差

        Args:
            expected_coupling: 期望的联动角度
            actual_angles: 实际的联动角度
            rule_tolerance: 联动容差(度)

        Returns:
            联动异常列表
        """
        anomalies = []
        now = time.time()

        for joint_id, expected in expected_coupling.items():
            actual = actual_angles.get(joint_id, 0.0)
            deviation = abs(actual - expected)

            if deviation > rule_tolerance:
                # 确定严重级别
                if deviation > rule_tolerance * 3:
                    severity = "HIGH"
                elif deviation > rule_tolerance * 2:
                    severity = "MEDIUM"
                else:
                    severity = "LOW"

                anomaly = CouplingAnomaly(
                    joint_id=joint_id,
                    anomaly_type="coupling_deviation",
                    expected_value=expected,
                    actual_value=actual,
                    deviation=deviation,
                    severity=severity
                )
                anomalies.append(anomaly)

                # 追踪偏差历史
                if joint_id not in self._deviation_history:
                    self._deviation_history[joint_id] = []
                self._deviation_history[joint_id].append((now, deviation))

                # 清理旧记录（保留最近5秒）
                self._deviation_history[joint_id] = [
                    (t, d) for t, d in self._deviation_history[joint_id]
                    if now - t < 5.0
                ]

        # 检查是否有持续异常的关节
        for joint_id, history in self._deviation_history.items():
            if len(history) >= self.ANOMALY_CONSECUTIVE_THRESHOLD:
                recent_deviations = [d for _, d in history[-self.ANOMALY_CONSECUTIVE_THRESHOLD:]]
                if all(d > rule_tolerance for d in recent_deviations):
                    self._total_anomalies += 1
                    print(f"[{self.module_id}] 联动持续异常: {joint_id}, "
                          f"连续{self.ANOMALY_CONSECUTIVE_THRESHOLD}次偏差>容差")

        return anomalies

    # ==================== 用户习惯管理 ====================

    def update_user_habit_offsets(self, offsets: Dict[str, float]) -> None:
        """
        更新用户个性化联动偏差

        Args:
            offsets: 关节→偏移量(度)
        """
        for joint_id, offset in offsets.items():
            self._user_coupling_offsets[joint_id] = offset
        print(f"[{self.module_id}] 用户联动习惯更新: {len(offsets)}项")

    def add_coupling_rule(self, rule: JointCouplingRule) -> bool:
        """
        添加用户自定义联动规则

        Args:
            rule: 新联动规则

        Returns:
            是否添加成功
        """
        if rule.rule_id in self._coupling_rules:
            print(f"[{self.module_id}] 规则已存在: {rule.rule_id}")
            return False

        self._coupling_rules[rule.rule_id] = rule
        print(f"[{self.module_id}] 新增联动规则: {rule.rule_id} - {rule.description}")
        return True

    # ==================== 状态查询 ====================

    def get_coupling_rule(self, primary_joint: str) -> Optional[JointCouplingRule]:
        """查询指定首动关节的联动规则"""
        return self._find_coupling_rule(primary_joint)

    def get_all_rules(self) -> Dict[str, JointCouplingRule]:
        """获取全部联动规则"""
        return dict(self._coupling_rules)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_calculations": self._total_calculations,
            "total_anomalies": self._total_anomalies,
            "coupling_rules_count": len(self._coupling_rules),
            "user_offsets_count": len(self._user_coupling_offsets),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-13 多关节联动约束单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC13-01] 肩关节外展联动锁骨上抬")
    try:
        coupling = MCC13_JointCoupling()
        instruction, corrections, follows = coupling.calculate_coupling(
            primary_joint="shoulder_abduction",
            primary_angle_change=45.0  # 肩外展45°
        )
        assert instruction is not None, "应生成联动指令"
        assert "clavicle_elevation" in instruction.linked_joints, "应联动锁骨上抬"
        # 联动角度 = 45 × 0.4 = 18°
        expected_coupling = 45.0 * 0.4
        actual_coupling = instruction.linked_joints["clavicle_elevation"]
        assert abs(actual_coupling - expected_coupling) < 0.1, \
            f"联动角度应为{expected_coupling:.1f}°, 实际={actual_coupling:.1f}°"
        # 刚性联动容差=2.0
        assert instruction.coupling_tolerance == 2.0, f"刚性联动容差应为2.0°, 实际={instruction.coupling_tolerance}°"
        print(f"   联动角度: {actual_coupling:.1f}° (45°×0.4), 容差: ±{instruction.coupling_tolerance}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC13-02] 肘关节屈曲联动腕微屈（柔性联动）")
    try:
        coupling = MCC13_JointCoupling()
        instruction, corrections, follows = coupling.calculate_coupling(
            primary_joint="elbow_flexion",
            primary_angle_change=60.0  # 肘关节屈曲60°
        )
        assert instruction is not None, "应生成联动指令"
        assert "wrist_flexion" in instruction.linked_joints, "应联动腕关节"
        # 联动角度 = 60 × 0.25 = 15°
        expected_coupling = 60.0 * 0.25
        actual_coupling = instruction.linked_joints["wrist_flexion"]
        assert abs(actual_coupling - expected_coupling) < 0.1
        # 柔性联动跟随模式应为PASSIVE
        assert follows[0].follow_mode == FollowMode.PASSIVE, "柔性联动应为被动模式"
        print(f"   联动角度: {actual_coupling:.1f}° (60°×0.25), 模式: {follows[0].follow_mode.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC13-03] 膝关节屈曲联动踝关节背屈")
    try:
        coupling = MCC13_JointCoupling()
        instruction, corrections, follows = coupling.calculate_coupling(
            primary_joint="knee_flexion",
            primary_angle_change=45.0
        )
        assert instruction is not None, "应生成联动指令"
        assert "ankle_dorsiflexion" in instruction.linked_joints
        expected = 45.0 * 0.3  # 13.5°
        actual = instruction.linked_joints["ankle_dorsiflexion"]
        assert abs(actual - expected) < 0.1
        print(f"   联动角度: {actual:.1f}° (45°×0.3)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC13-04] 运动幅度过小跳过联动计算")
    try:
        coupling = MCC13_JointCoupling()
        instruction, corrections, follows = coupling.calculate_coupling(
            primary_joint="shoulder_abduction",
            primary_angle_change=1.5  # < 2.0°阈值
        )
        assert instruction is None, f"运动幅度<{coupling.MIN_PRIMARY_MOVEMENT}°应跳过联动"
        print(f"   运动1.5° < {coupling.MIN_PRIMARY_MOVEMENT}°阈值，跳过联动")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC13-05] 未定义首动关节返回空")
    try:
        coupling = MCC13_JointCoupling()
        instruction, corrections, follows = coupling.calculate_coupling(
            primary_joint="unknown_joint_name",
            primary_angle_change=30.0
        )
        assert instruction is None, "未定义关节应返回空"
        print("   未定义关节返回空正确")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC13-06] 联动异常检测（偏差超容差）")
    try:
        coupling = MCC13_JointCoupling()
        expected = {"clavicle_elevation": 18.0, "wrist_flexion": 12.0}
        actual = {"clavicle_elevation": 21.0, "wrist_flexion": 8.0}  # 锁骨偏差3° > 2°容差
        anomalies = coupling.detect_anomaly(expected, actual, rule_tolerance=2.0)
        assert len(anomalies) >= 1, f"应检测到异常, 实际={len(anomalies)}个"
        assert anomalies[0].joint_id == "clavicle_elevation"
        print(f"   异常: {anomalies[0].joint_id}, 偏差={anomalies[0].deviation:.1f}°, 严重度={anomalies[0].severity}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC13-07] 联动超出关节范围自动钳位")
    try:
        coupling = MCC13_JointCoupling()
        limits = {"clavicle_elevation": (-5.0, 20.0)}
        current = {"clavicle_elevation": 18.0}
        # 联动角度=40×0.4=16°, 当前18°+16°=34° > 上限20°
        instruction, corrections, follows = coupling.calculate_coupling(
            primary_joint="shoulder_abduction",
            primary_angle_change=40.0,
            current_linked_angles=current,
            physiological_limits=limits
        )
        assert instruction is not None
        # 钳位后联动角度 = 20° - 18° = 2°
        clamped = instruction.linked_joints.get("clavicle_elevation", 0)
        assert clamped < 16.0, f"应被钳位, 原始16.0°, 钳位后={clamped:.1f}°"
        print(f"   原始联动: 16.0°, 钳位后: {clamped:.1f}° (上限20°, 当前18°)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC13-08] 用户习惯偏移量融合")
    try:
        coupling = MCC13_JointCoupling()
        user_habit = {"wrist_flexion": 3.0}  # 用户手腕习惯多屈3°
        instruction, corrections, follows = coupling.calculate_coupling(
            primary_joint="elbow_flexion",
            primary_angle_change=60.0,
            user_habit_data=user_habit
        )
        # 理论=60×0.25=15°, 加用户偏移3° = 18°
        expected = 60.0 * 0.25 + 3.0
        actual = instruction.linked_joints.get("wrist_flexion", 0)
        assert abs(actual - expected) < 0.1, f"应融合用户习惯, 期望={expected:.1f}°, 实际={actual:.1f}°"
        print(f"   理论: {60.0*0.25:.1f}°, 用户偏移: +3.0°, 最终: {actual:.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC13-09] 添加用户自定义联动规则")
    try:
        coupling = MCC13_JointCoupling()
        before = len(coupling._coupling_rules)
        new_rule = JointCouplingRule(
            rule_id="JC-CUSTOM-001",
            primary_joint="wrist_pronation",
            linked_joints=["elbow_medial_rotation"],
            coupling_ratio=0.2,
            coupling_direction="same",
            coupling_type=CouplingType.MICRO,
            follow_mode=FollowMode.PASSIVE,
            tolerance=3.0,
            description="腕旋前→肘微内旋"
        )
        assert coupling.add_coupling_rule(new_rule), "应添加成功"
        assert len(coupling._coupling_rules) == before + 1
        print(f"   规则数: {before} → {len(coupling._coupling_rules)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC13-10] 联动异常历史追踪与持续告警")
    try:
        coupling = MCC13_JointCoupling()
        # 模拟连续3次偏差超容差
        for i in range(coupling.ANOMALY_CONSECUTIVE_THRESHOLD):
            expected = {"clavicle_elevation": 18.0}
            actual = {"clavicle_elevation": 18.0 + 4.0 * (i + 1)}  # 偏差逐步增大
            anomalies = coupling.detect_anomaly(expected, actual, rule_tolerance=2.0)
        assert coupling._total_anomalies >= 1, f"应有持续异常告警, 实际异常数={coupling._total_anomalies}"
        print(f"   累计异常告警数: {coupling._total_anomalies}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")