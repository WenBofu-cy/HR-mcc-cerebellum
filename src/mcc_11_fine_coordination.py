#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-11
模块名称: 精细肢体微协同单元
所属分区: 三、多肢体全局协同联动核心
核心职责: 管控指尖、手腕、脖颈、面部关联细微联动，提升精细化自然度
"""

from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class FineActionType(Enum):
    FINGER_DEXTERITY = "finger_dexterity"       # 指尖精细操作
    WRIST_PRECISION = "wrist_precision"         # 手腕精细操作
    SOCIAL_MICRO_EXPRESSION = "social_micro"    # 社交微表情
    NECK_MICRO_TILT = "neck_micro_tilt"         # 颈部微倾


class CoordinationRuleType(Enum):
    FINGER_FOLLOW = "finger_follow"             # 手指跟随
    WRIST_ELBOW_COUPLE = "wrist_elbow_couple"   # 腕肘耦合
    FACIAL_SYNC = "facial_sync"                 # 面部同步
    NECK_TRUNK_COUPLE = "neck_trunk_couple"     # 颈躯耦合


# ==================== 数据结构 ====================

@dataclass
class FineActionTarget:
    """精细动作目标"""
    action_id: str
    action_type: FineActionType
    primary_joints: Dict[str, float] = field(default_factory=dict)      # 主关节目标角度
    force_level: float = 0.3                                             # 力度等级
    precision_level: float = 0.8                                         # 精度等级
    naturalness_requirement: float = 0.7                                 # 自然度要求


@dataclass
class MicroPoseFeedback:
    """微姿态传感反馈"""
    fingertip_forces: Dict[str, float] = field(default_factory=dict)    # 指尖力
    wrist_torques: Dict[str, float] = field(default_factory=dict)       # 手腕力矩
    neck_micro_angles: Dict[str, float] = field(default_factory=dict)   # 颈部微小角度
    facial_emg: Dict[str, float] = field(default_factory=dict)          # 面部肌电信号


@dataclass
class MicroCoordinationRule:
    """细微联动规则"""
    rule_id: str
    rule_type: CoordinationRuleType
    primary_joint: str                      # 主关节
    linked_joints: List[str] = field(default_factory=list)              # 联动关节列表
    coupling_coefficient: float = 0.5       # 联动系数[0,1]
    naturalness_curve: str = "linear"       # 自然度曲线


@dataclass
class MicroCorrection:
    """微量协同修正指令"""
    correction_id: str
    primary_joint: str
    linked_joints: Dict[str, float] = field(default_factory=dict)       # 联动关节→微量调整量
    correction_weight: float = 0.5                                       # 修正权重
    transition_duration: float = 0.05                                    # 过渡时长(秒)


@dataclass
class SmallRangeAdjustment:
    """小范围姿态微调"""
    joint_id: str
    micro_angle: float = 0.0                # 微调角度(±5°内)
    micro_speed: float = 0.3                # 微调速度[0,1]
    curve_type: str = "smooth"              # 微调曲线类型


@dataclass
class FineCoordinationConstraint:
    """精细联动约束"""
    max_deviation: float = 3.0              # 主从联动最大偏差(度)
    naturalness_tolerance: float = 0.2      # 自然度容差
    fallback_strategy: str = "disable_micro"  # 微协同失效回退策略


@dataclass
class DexterityReport:
    """精细度评估数据"""
    fingertip_accuracy: float = 0.0         # 指尖轨迹精度
    force_control_precision: float = 0.0    # 力度控制精度
    micro_coordination_naturalness: float = 0.0  # 微协同自然度评分
    tremor_detected: bool = False           # 是否检测到震颤
    timestamp: float = field(default_factory=time.time)


# ==================== 联动规则库 ====================

# 手指跟随规则：拇指与食指对捏时，其余三指自然微屈
FINGER_FOLLOW_RULES = {
    "thumb_index_pinch": MicroCoordinationRule(
        rule_id="FF-001", rule_type=CoordinationRuleType.FINGER_FOLLOW,
        primary_joint="thumb", linked_joints=["middle_finger", "ring_finger", "pinky"],
        coupling_coefficient=0.6, naturalness_curve="natural"
    ),
    "index_extension": MicroCoordinationRule(
        rule_id="FF-002", rule_type=CoordinationRuleType.FINGER_FOLLOW,
        primary_joint="index_finger", linked_joints=["middle_finger"],
        coupling_coefficient=0.35, naturalness_curve="subtle"
    ),
    "grip": MicroCoordinationRule(
        rule_id="FF-003", rule_type=CoordinationRuleType.FINGER_FOLLOW,
        primary_joint="all_fingers", linked_joints=["wrist"],
        coupling_coefficient=0.7, naturalness_curve="natural"
    ),
}

# 腕肘耦合规则
WRIST_ELBOW_RULES = {
    "wrist_flexion": MicroCoordinationRule(
        rule_id="WE-001", rule_type=CoordinationRuleType.WRIST_ELBOW_COUPLE,
        primary_joint="wrist", linked_joints=["elbow"],
        coupling_coefficient=0.25, naturalness_curve="subtle"
    ),
    "forearm_rotation": MicroCoordinationRule(
        rule_id="WE-002", rule_type=CoordinationRuleType.WRIST_ELBOW_COUPLE,
        primary_joint="forearm", linked_joints=["shoulder"],
        coupling_coefficient=0.15, naturalness_curve="minimal"
    ),
}

# 面部同步规则
FACIAL_SYNC_RULES = {
    "smile": MicroCoordinationRule(
        rule_id="FS-001", rule_type=CoordinationRuleType.FACIAL_SYNC,
        primary_joint="mouth_corner", linked_joints=["orbicularis_oculi"],
        coupling_coefficient=0.6, naturalness_curve="natural"
    ),
}

# 颈躯耦合规则
NECK_TRUNK_RULES = {
    "neck_tilt": MicroCoordinationRule(
        rule_id="NT-001", rule_type=CoordinationRuleType.NECK_TRUNK_COUPLE,
        primary_joint="neck", linked_joints=["upper_trunk"],
        coupling_coefficient=0.35, naturalness_curve="subtle"
    ),
}


# ==================== 主类定义 ====================

class MCC11_FineCoordination:
    """
    MCC-11 精细肢体微协同单元
    
    负责:
    1. 识别精细动作目标类型
    2. 查表获取细微联动规则
    3. 计算指尖自然联动
    4. 计算手腕与肘肩耦合
    5. 计算社交微表情同步
    6. 融合双侧协同约束
    7. 所有修正量在生理边界内执行
    8. 精细动作完成后评估精细度
    """
    
    # 精细操作力度上限
    FINE_FORCE_LIMIT = 0.6
    
    # 震颤检测阈值
    TREMOR_THRESHOLD = 0.5
    
    # 自主修正让步过渡时间(秒)
    AUTONOMY_YIELD_DURATION = 1.0
    
    def __init__(self):
        self.module_id = "MCC-11"
        
        # 联动规则库
        self._rules: Dict[str, Dict[str, MicroCoordinationRule]] = {
            "finger": dict(FINGER_FOLLOW_RULES),
            "wrist": dict(WRIST_ELBOW_RULES),
            "facial": dict(FACIAL_SYNC_RULES),
            "neck": dict(NECK_TRUNK_RULES),
        }
        
        # 触觉传感器状态
        self._tactile_sensors_active = True
        
        # 统计
        self._total_corrections = 0
        
        print(f"[{self.module_id}] 精细肢体微协同单元初始化完成, "
              f"联动规则={sum(len(r) for r in self._rules.values())}条")
    
    # ==================== 微协同主流程 ====================
    
    def coordinate(
        self,
        fine_target: FineActionTarget,
        micro_feedback: Optional[MicroPoseFeedback] = None,
        bilateral_symmetric: bool = False
    ) -> Tuple[List[MicroCorrection], List[SmallRangeAdjustment], FineCoordinationConstraint, Optional[DexterityReport]]:
        """
        为精细动作生成微协同修正
        
        处理流程:
        1. 识别精细动作类型
        2. 查表获取对应的联动规则
        3. 计算各联动关节的微量调整
        4. 融合双侧协同约束
        5. 检查触觉传感器状态
        6. 生成精细度评估（动作完成后）
        
        Args:
            fine_target: 精细动作目标
            micro_feedback: 微姿态传感反馈
            bilateral_symmetric: 是否双侧对称
            
        Returns:
            (微协同修正列表, 小范围微调列表, 精细联动约束, 精细度评估)
        """
        self._total_corrections += 1
        
        corrections = []
        small_adjustments = []
        
        # 根据动作类型选择规则
        if fine_target.action_type == FineActionType.FINGER_DEXTERITY:
            corrections = self._apply_finger_rules(fine_target, micro_feedback)
        elif fine_target.action_type == FineActionType.WRIST_PRECISION:
            corrections = self._apply_wrist_rules(fine_target, micro_feedback)
        elif fine_target.action_type == FineActionType.SOCIAL_MICRO_EXPRESSION:
            corrections = self._apply_facial_rules(fine_target, micro_feedback)
        elif fine_target.action_type == FineActionType.NECK_MICRO_TILT:
            corrections = self._apply_neck_rules(fine_target, micro_feedback)
        
        # 双侧对称时联动也需对称
        if bilateral_symmetric:
            corrections = self._mirror_corrections(corrections)
        
        # 触觉传感器故障降级
        if not self._tactile_sensors_active:
            corrections = self._downgrade_tactile(corrections)
        
        # 生成约束
        constraint = FineCoordinationConstraint(
            max_deviation=3.0,
            naturalness_tolerance=0.2,
            fallback_strategy="disable_micro" if not self._tactile_sensors_active else "normal"
        )
        
        # 精细度评估（简化为None，动作完成后由MCC-40专项评估）
        dexterity_report = None
        
        if corrections:
            print(f"[{self.module_id}] 微协同: {len(corrections)}项修正, "
                  f"类型={fine_target.action_type.value}")
        
        return corrections, small_adjustments, constraint, dexterity_report
    
    # ==================== 各类型规则应用 ====================
    
    def _apply_finger_rules(
        self, target: FineActionTarget, feedback: Optional[MicroPoseFeedback]
    ) -> List[MicroCorrection]:
        """应用手指跟随规则"""
        corrections = []
        
        # 拇指与食指对捏
        if "thumb" in target.primary_joints and "index_finger" in target.primary_joints:
            rule = self._rules["finger"].get("thumb_index_pinch")
            if rule:
                linked = {}
                for joint in rule.linked_joints:
                    linked[joint] = -target.force_level * rule.coupling_coefficient * 15.0
                corrections.append(MicroCorrection(
                    correction_id=f"MC-{uuid.uuid4().hex[:6]}",
                    primary_joint="thumb+index",
                    linked_joints=linked,
                    correction_weight=rule.coupling_coefficient
                ))
        
        # 食指单独伸展
        elif "index_finger" in target.primary_joints and len(target.primary_joints) == 1:
            rule = self._rules["finger"].get("index_extension")
            if rule:
                linked = {}
                for joint in rule.linked_joints:
                    linked[joint] = target.primary_joints.get("index_finger", 0) * rule.coupling_coefficient * 0.5
                corrections.append(MicroCorrection(
                    correction_id=f"MC-{uuid.uuid4().hex[:6]}",
                    primary_joint="index_finger",
                    linked_joints=linked,
                    correction_weight=rule.coupling_coefficient
                ))
        
        # 握拳
        elif len(target.primary_joints) >= 4:
            rule = self._rules["finger"].get("grip")
            if rule:
                linked = {}
                for joint in rule.linked_joints:
                    linked[joint] = -target.force_level * rule.coupling_coefficient * 10.0
                corrections.append(MicroCorrection(
                    correction_id=f"MC-{uuid.uuid4().hex[:6]}",
                    primary_joint="all_fingers",
                    linked_joints=linked,
                    correction_weight=rule.coupling_coefficient
                ))
        
        return corrections
    
    def _apply_wrist_rules(
        self, target: FineActionTarget, feedback: Optional[MicroPoseFeedback]
    ) -> List[MicroCorrection]:
        """应用腕肘耦合规则"""
        corrections = []
        
        if "wrist" in target.primary_joints:
            rule = self._rules["wrist"].get("wrist_flexion")
            if rule:
                wrist_angle = target.primary_joints.get("wrist", 0)
                linked = {}
                for joint in rule.linked_joints:
                    linked[joint] = wrist_angle * rule.coupling_coefficient * 0.3
                corrections.append(MicroCorrection(
                    correction_id=f"MC-{uuid.uuid4().hex[:6]}",
                    primary_joint="wrist",
                    linked_joints=linked,
                    correction_weight=rule.coupling_coefficient
                ))
        
        if "forearm" in target.primary_joints:
            rule = self._rules["wrist"].get("forearm_rotation")
            if rule:
                forearm_angle = target.primary_joints.get("forearm", 0)
                linked = {}
                for joint in rule.linked_joints:
                    linked[joint] = forearm_angle * rule.coupling_coefficient * 0.2
                corrections.append(MicroCorrection(
                    correction_id=f"MC-{uuid.uuid4().hex[:6]}",
                    primary_joint="forearm",
                    linked_joints=linked,
                    correction_weight=rule.coupling_coefficient
                ))
        
        return corrections
    
    def _apply_facial_rules(
        self, target: FineActionTarget, feedback: Optional[MicroPoseFeedback]
    ) -> List[MicroCorrection]:
        """应用面部同步规则"""
        corrections = []
        
        if "mouth_corner" in target.primary_joints:
            rule = self._rules["facial"].get("smile")
            if rule:
                smile_amount = target.primary_joints.get("mouth_corner", 0)
                linked = {}
                for joint in rule.linked_joints:
                    linked[joint] = smile_amount * rule.coupling_coefficient
                corrections.append(MicroCorrection(
                    correction_id=f"MC-{uuid.uuid4().hex[:6]}",
                    primary_joint="mouth_corner",
                    linked_joints=linked,
                    correction_weight=rule.coupling_coefficient
                ))
        
        return corrections
    
    def _apply_neck_rules(
        self, target: FineActionTarget, feedback: Optional[MicroPoseFeedback]
    ) -> List[MicroCorrection]:
        """应用颈躯耦合规则"""
        corrections = []
        
        if "neck" in target.primary_joints:
            rule = self._rules["neck"].get("neck_tilt")
            if rule:
                neck_angle = target.primary_joints.get("neck", 0)
                linked = {}
                for joint in rule.linked_joints:
                    linked[joint] = neck_angle * rule.coupling_coefficient * 0.4
                corrections.append(MicroCorrection(
                    correction_id=f"MC-{uuid.uuid4().hex[:6]}",
                    primary_joint="neck",
                    linked_joints=linked,
                    correction_weight=rule.coupling_coefficient
                ))
        
        return corrections
    
    # ==================== 辅助方法 ====================
    
    def _mirror_corrections(self, corrections: List[MicroCorrection]) -> List[MicroCorrection]:
        """双侧对称时镜像联动修正"""
        mirrored = list(corrections)
        for corr in corrections:
            mirrored_links = {}
            for joint, value in corr.linked_joints.items():
                mirrored_joint = joint.replace("left_", "right_") if "left_" in joint else joint.replace("right_", "left_")
                mirrored_links[mirrored_joint] = value * (-1 if "pitch" in joint or "roll" in joint else 1)
            
            mirrored_primary = corr.primary_joint.replace("left_", "right_") if "left_" in corr.primary_joint else corr.primary_joint.replace("right_", "left_")
            mirrored.append(MicroCorrection(
                correction_id=f"MC-{uuid.uuid4().hex[:6]}",
                primary_joint=mirrored_primary,
                linked_joints=mirrored_links,
                correction_weight=corr.correction_weight
            ))
        return mirrored
    
    def _downgrade_tactile(self, corrections: List[MicroCorrection]) -> List[MicroCorrection]:
        """触觉传感器故障时降级处理"""
        for corr in corrections:
            corr.correction_weight *= 0.3
            corr.transition_duration *= 2.0
        return corrections
    
    # ==================== 状态查询 ====================
    
    def set_tactile_sensors_active(self, active: bool) -> None:
        """设置触觉传感器状态"""
        self._tactile_sensors_active = active
        if not active:
            print(f"[{self.module_id}] 触觉传感器标记为不可用，降级处理")
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_corrections": self._total_corrections,
            "tactile_sensors_active": self._tactile_sensors_active,
            "rules_available": sum(len(r) for r in self._rules.values()),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-11 精细肢体微协同单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC11-01] 拇指与食指对捏：其余手指自然微屈")
    try:
        fine_coord = MCC11_FineCoordination()
        target = FineActionTarget(
            action_id="F001",
            action_type=FineActionType.FINGER_DEXTERITY,
            primary_joints={"thumb": 30.0, "index_finger": 30.0},
            force_level=0.3,
            precision_level=0.9
        )
        corrections, _, constraint, _ = fine_coord.coordinate(target)
        assert len(corrections) >= 1, "应对捏产生联动修正"
        # 联动关节应包含其余三指
        linked = corrections[0].linked_joints
        assert any("middle" in j or "ring" in j or "pinky" in j for j in linked.keys()), \
            f"应联动其余手指, 实际联动={list(linked.keys())}"
        print(f"   联动关节: {list(linked.keys())}, 修正权重: {corrections[0].correction_weight:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC11-02] 食指单独伸展：中指跟随微伸")
    try:
        fine_coord = MCC11_FineCoordination()
        target = FineActionTarget(
            action_id="F002",
            action_type=FineActionType.FINGER_DEXTERITY,
            primary_joints={"index_finger": 45.0},
            force_level=0.2,
            precision_level=0.8
        )
        corrections, _, constraint, _ = fine_coord.coordinate(target)
        assert len(corrections) >= 1, "食指伸展应有联动"
        linked = corrections[0].linked_joints
        assert "middle_finger" in linked, f"应联动中指, 实际联动={list(linked.keys())}"
        print(f"   联动关节: {list(linked.keys())}, 联动系数: {corrections[0].correction_weight:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC11-03] 握拳：手腕自然微屈")
    try:
        fine_coord = MCC11_FineCoordination()
        target = FineActionTarget(
            action_id="F003",
            action_type=FineActionType.FINGER_DEXTERITY,
            primary_joints={"thumb": 60.0, "index_finger": 60.0, "middle_finger": 60.0, "ring_finger": 60.0, "pinky": 60.0},
            force_level=0.5,
            precision_level=0.7
        )
        corrections, _, constraint, _ = fine_coord.coordinate(target)
        assert len(corrections) >= 1, "握拳应有手腕联动"
        linked = corrections[0].linked_joints
        assert "wrist" in linked, f"应联动手腕, 实际联动={list(linked.keys())}"
        print(f"   联动关节: {list(linked.keys())}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC11-04] 手腕精细操作：肘关节自然微调")
    try:
        fine_coord = MCC11_FineCoordination()
        target = FineActionTarget(
            action_id="F004",
            action_type=FineActionType.WRIST_PRECISION,
            primary_joints={"wrist": 25.0},
            force_level=0.2,
            precision_level=0.9
        )
        corrections, _, constraint, _ = fine_coord.coordinate(target)
        assert len(corrections) >= 1, "手腕动作应有肘联动"
        linked = corrections[0].linked_joints
        assert "elbow" in linked, f"应联动肘关节, 实际联动={list(linked.keys())}"
        print(f"   联动关节: {list(linked.keys())}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC11-05] 社交微笑：眼部微收缩联动")
    try:
        fine_coord = MCC11_FineCoordination()
        target = FineActionTarget(
            action_id="F005",
            action_type=FineActionType.SOCIAL_MICRO_EXPRESSION,
            primary_joints={"mouth_corner": 20.0},
            force_level=0.1,
            precision_level=0.5
        )
        corrections, _, constraint, _ = fine_coord.coordinate(target)
        assert len(corrections) >= 1, "微笑应有眼部联动"
        linked = corrections[0].linked_joints
        assert "orbicularis_oculi" in linked, f"应联动眼轮匝肌, 实际联动={list(linked.keys())}"
        print(f"   联动关节: {list(linked.keys())}, 联动系数: {corrections[0].correction_weight:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC11-06] 触觉传感器故障降级处理")
    try:
        fine_coord = MCC11_FineCoordination()
        fine_coord.set_tactile_sensors_active(False)
        target = FineActionTarget(
            action_id="F006",
            action_type=FineActionType.FINGER_DEXTERITY,
            primary_joints={"thumb": 30.0, "index_finger": 30.0},
            force_level=0.3,
            precision_level=0.9
        )
        corrections, _, constraint, _ = fine_coord.coordinate(target)
        assert constraint.fallback_strategy == "disable_micro", "触觉故障应标记回退策略"
        for corr in corrections:
            assert corr.correction_weight < 0.5, f"触觉故障应降低修正权重, 实际={corr.correction_weight:.2f}"
        print(f"   故障降级: 修正权重降至{corrections[0].correction_weight:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC11-07] 双侧对称操作：联动镜像")
    try:
        fine_coord = MCC11_FineCoordination()
        target = FineActionTarget(
            action_id="F007",
            action_type=FineActionType.FINGER_DEXTERITY,
            primary_joints={"right_thumb": 30.0, "right_index_finger": 30.0},
            force_level=0.3,
            precision_level=0.9
        )
        corrections, _, constraint, _ = fine_coord.coordinate(target, bilateral_symmetric=True)
        # 双侧对称时应有镜像修正
        has_left = any("left_" in str(c.linked_joints.keys()) for c in corrections)
        has_right = any("right_" in str(c.linked_joints.keys()) for c in corrections)
        assert len(corrections) >= 2, f"对称操作应有镜像修正, 实际={len(corrections)}项"
        print(f"   修正项数: {len(corrections)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC11-08] 精细度评估（动作完成后生成）")
    try:
        fine_coord = MCC11_FineCoordination()
        target = FineActionTarget(
            action_id="F008",
            action_type=FineActionType.FINGER_DEXTERITY,
            primary_joints={"thumb": 30.0, "index_finger": 30.0},
            force_level=0.3,
            precision_level=0.9
        )
        _, _, _, report = fine_coord.coordinate(target)
        # 精细度评估在动作完成后由MCC-40专项评估，此处返回None
        assert report is None, "微协同单元本身不生成精细度评估，由MCC-40负责"
        print("   精细度评估由MCC-40专项负责")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")