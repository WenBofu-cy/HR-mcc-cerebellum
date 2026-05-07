#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-48
模块名称: 先天躯体本能模板库
所属分区: 八、小脑外圈 · 独立外挂扩展隔离区
核心职责: 固化原生基础体态、天然发力模式、默认联动逻辑，作为底层运动基线。
         不侵入实时运动主闭环、不占用强实时算力、独立存储、弱联动、平行隔离。
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class InnatePatternType(Enum):
    """先天本能模式类型"""
    POSTURE = "posture"                   # 基础体态
    GAIT = "gait"                         # 步态
    REACHING = "reaching"                 # 抓取/够物
    WITHDRAWAL = "withdrawal"             # 回缩/避险
    ORIENTING = "orienting"               # 朝向反射
    RIGHTING = "righting"                 # 翻正反射
    SUPPORT = "support"                   # 支撑反射
    TONIC = "tonic"                       # 张力调节


class InnatePatternTrigger(Enum):
    """本能触发条件"""
    POSTURAL_DISTURBANCE = "postural_disturbance"     # 姿态扰动
    SUDDEN_STIMULUS = "sudden_stimulus"               # 突发刺激
    ENVIRONMENT_CHANGE = "environment_change"           # 环境变化
    LOSS_OF_SUPPORT = "loss_of_support"               # 失去支撑
    BODY_CONTACT = "body_contact"                     # 躯体接触
    VESTIBULAR_INPUT = "vestibular_input"             # 前庭输入


# ==================== 数据结构 ====================

@dataclass
class JointActivation:
    """单关节激活模式"""
    joint_name: str = ""
    activation_curve: str = "linear"       # linear/sigmoid/exponential
    peak_angle_deg: float = 0.0            # 峰值角度(°)
    time_to_peak_ms: float = 100.0         # 达到峰值时间(ms)
    hold_duration_ms: float = 0.0          # 保持时间(ms)
    relaxation_time_ms: float = 200.0      # 松弛时间(ms)


@dataclass
class InnatePattern:
    """先天本能模式定义"""
    pattern_id: str = ""
    name: str = ""
    pattern_type: InnatePatternType = InnatePatternType.POSTURE
    triggers: List[InnatePatternTrigger] = field(default_factory=list)
    description: str = ""
    joint_activations: List[JointActivation] = field(default_factory=list)
    default_force_profile: Dict[str, float] = field(default_factory=dict)  # 关节->力矩(Nm)
    coupling_rules: Dict[str, List[str]] = field(default_factory=dict)     # 联动规则
    priority: int = 5                     # 优先级（0最高）
    is_factory_preset: bool = True
    created_at: float = field(default_factory=time.time)


@dataclass
class InnatePatternQuery:
    """本能模式查询"""
    pattern_type: Optional[InnatePatternType] = None
    trigger: Optional[InnatePatternTrigger] = None
    keyword: Optional[str] = None
    max_results: int = 20


# ==================== 出厂预置本能模板 ====================

def _build_innate_patterns() -> Dict[str, InnatePattern]:
    """构建出厂预置的先天本能模板"""
    patterns = {}

    # 1. 站立基础体态
    standing = InnatePattern(
        pattern_id="INN-P001",
        name="双足站立基础体态",
        pattern_type=InnatePatternType.POSTURE,
        triggers=[InnatePatternTrigger.ENVIRONMENT_CHANGE],
        description="直立双足站立的基础姿态，维持重心在两足之间",
        joint_activations=[
            JointActivation("hip_flexion", "linear", 0.0, 200, 0, 100),
            JointActivation("knee_flexion", "linear", 5.0, 200, 0, 100),
            JointActivation("ankle_dorsiflexion", "linear", 0.0, 200, 0, 100),
            JointActivation("spine_flexion", "linear", 0.0, 300, 0, 150),
        ],
        default_force_profile={"hip_flexion": 10.0, "knee_flexion": 15.0, "ankle_dorsiflexion": 5.0},
        coupling_rules={"hip_flexion": ["knee_flexion", "ankle_dorsiflexion"]},
        priority=5
    )
    patterns[standing.pattern_id] = standing

    # 2. 行走步态
    walking = InnatePattern(
        pattern_id="INN-P002",
        name="基础双足行走步态",
        pattern_type=InnatePatternType.GAIT,
        triggers=[InnatePatternTrigger.ENVIRONMENT_CHANGE],
        description="基础的双足交替行走步态，包含支撑相和摆动相",
        joint_activations=[
            JointActivation("hip_flexion", "sigmoid", 30.0, 300, 100, 200),
            JointActivation("knee_flexion", "sigmoid", 60.0, 200, 100, 200),
            JointActivation("ankle_dorsiflexion", "linear", 10.0, 250, 0, 150),
        ],
        default_force_profile={"hip_flexion": 20.0, "knee_flexion": 18.0},
        coupling_rules={"hip_flexion": ["knee_flexion"], "knee_flexion": ["ankle_dorsiflexion"]},
        priority=5
    )
    patterns[walking.pattern_id] = walking

    # 3. 够物/抓取
    reaching = InnatePattern(
        pattern_id="INN-P003",
        name="视觉引导够物",
        pattern_type=InnatePatternType.REACHING,
        triggers=[InnatePatternTrigger.SUDDEN_STIMULUS, InnatePatternTrigger.ENVIRONMENT_CHANGE],
        description="基于视觉输入的伸手够物动作，包含手臂伸展和手指预抓握",
        joint_activations=[
            JointActivation("shoulder_flexion", "sigmoid", 45.0, 400, 200, 300),
            JointActivation("elbow_flexion", "linear", 30.0, 300, 100, 200),
            JointActivation("wrist_flexion", "linear", 0.0, 200, 0, 100),
        ],
        default_force_profile={"shoulder_flexion": 8.0, "elbow_flexion": 5.0},
        coupling_rules={"shoulder_flexion": ["elbow_flexion", "wrist_flexion"]},
        priority=4
    )
    patterns[reaching.pattern_id] = reaching

    # 4. 回缩避险
    withdrawal = InnatePattern(
        pattern_id="INN-P004",
        name="快速回缩避险",
        pattern_type=InnatePatternType.WITHDRAWAL,
        triggers=[InnatePatternTrigger.SUDDEN_STIMULUS, InnatePatternTrigger.BODY_CONTACT],
        description="突发触觉或伤害刺激时的快速肢体回缩",
        joint_activations=[
            JointActivation("shoulder_flexion", "exponential", 0.0, 100, 50, 300),
            JointActivation("elbow_flexion", "exponential", 120.0, 80, 50, 250),
        ],
        default_force_profile={"shoulder_flexion": 15.0, "elbow_flexion": 20.0},
        coupling_rules={"shoulder_flexion": ["elbow_flexion"]},
        priority=0  # 最高优先级
    )
    patterns[withdrawal.pattern_id] = withdrawal

    # 5. 翻正反射
    righting = InnatePattern(
        pattern_id="INN-P005",
        name="重心翻正反射",
        pattern_type=InnatePatternType.RIGHTING,
        triggers=[InnatePatternTrigger.POSTURAL_DISTURBANCE, InnatePatternTrigger.LOSS_OF_SUPPORT],
        description="当失去平衡或支撑时，自动调整躯干和头部以恢复直立姿态",
        joint_activations=[
            JointActivation("spine_flexion", "sigmoid", 0.0, 250, 100, 300),
            JointActivation("neck_flexion", "sigmoid", 0.0, 150, 50, 200),
            JointActivation("hip_flexion", "linear", 0.0, 300, 100, 250),
            JointActivation("knee_flexion", "linear", 0.0, 250, 100, 200),
        ],
        default_force_profile={"spine_flexion": 25.0, "hip_flexion": 22.0, "knee_flexion": 20.0},
        coupling_rules={"spine_flexion": ["neck_flexion", "hip_flexion"], "hip_flexion": ["knee_flexion"]},
        priority=1
    )
    patterns[righting.pattern_id] = righting

    return patterns


# ==================== 主类定义 ====================

class MCC48_InnateTemplateLibrary:
    """
    MCC-48 先天躯体本能模板库

    负责:
    1. 存储管理出厂预置的先天本能模式（基础体态/步态/够物/回缩/翻正等）
    2. 提供按类型/触发条件查询接口
    3. 支持自定义本能模式注册（非预置）
    4. 出厂预置模式只读保护
    5. 输出本能模式的关节激活时序和默认发力参数
    """

    def __init__(self):
        self.module_id = "MCC-48"

        # 本能模式存储
        self._patterns: Dict[str, InnatePattern] = _build_innate_patterns()

        # 统计
        self._total_queries = 0
        self._total_calls = 0

        print(f"[{self.module_id}] 先天躯体本能模板库初始化完成 "
              f"(预置{len(self._patterns)}项本能模式)")

    # ==================== 查询接口 ====================

    def query_patterns(self, query: InnatePatternQuery) -> List[InnatePattern]:
        """
        按条件查询本能模式

        Args:
            query: 查询条件

        Returns:
            匹配的本能模式列表
        """
        self._total_queries += 1
        results = []

        for pattern in self._patterns.values():
            if query.pattern_type and pattern.pattern_type != query.pattern_type:
                continue
            if query.trigger:
                if query.trigger not in pattern.triggers:
                    continue
            if query.keyword:
                kw = query.keyword.lower()
                if kw not in pattern.name.lower() and kw not in pattern.description.lower():
                    continue

            results.append(pattern)
            if len(results) >= query.max_results:
                break

        return results

    def get_pattern_by_id(self, pattern_id: str) -> Optional[InnatePattern]:
        """根据ID获取本能模式"""
        return self._patterns.get(pattern_id)

    def list_by_type(self, pattern_type: InnatePatternType) -> List[InnatePattern]:
        """按类型列出所有本能模式"""
        return [p for p in self._patterns.values() if p.pattern_type == pattern_type]

    def list_by_trigger(self, trigger: InnatePatternTrigger) -> List[InnatePattern]:
        """按触发条件列出所有本能模式"""
        return [p for p in self._patterns.values() if trigger in p.triggers]

    # ==================== 调用接口 ====================

    def activate_pattern(self, pattern_id: str) -> Optional[InnatePattern]:
        """
        激活本能模式，返回完整模式定义

        Args:
            pattern_id: 模式ID

        Returns:
            本能模式定义，供小脑内核调度
        """
        pattern = self._patterns.get(pattern_id)
        if pattern:
            self._total_calls += 1
        return pattern

    # ==================== 注册接口 ====================

    def register_pattern(self, pattern: InnatePattern) -> Tuple[bool, str]:
        """
        注册自定义本能模式

        Args:
            pattern: 本能模式定义

        Returns:
            (成功标志, 消息)
        """
        if pattern.pattern_id in self._patterns:
            return False, f"模式ID '{pattern.pattern_id}' 已存在"

        if not pattern.joint_activations:
            return False, "必须包含至少一个关节激活定义"

        pattern.is_factory_preset = False
        pattern.created_at = time.time()
        self._patterns[pattern.pattern_id] = pattern

        print(f"[{self.module_id}] 新本能模式注册: {pattern.pattern_id}")
        return True, f"模式 '{pattern.name}' 注册成功"

    # ==================== 删除接口 ====================

    def delete_pattern(self, pattern_id: str) -> Tuple[bool, str]:
        """
        删除本能模式（仅非出厂预置）

        Args:
            pattern_id: 模式ID

        Returns:
            (成功标志, 消息)
        """
        pattern = self._patterns.get(pattern_id)
        if not pattern:
            return False, f"模式ID '{pattern_id}' 不存在"

        if pattern.is_factory_preset:
            return False, f"出厂预置模式 '{pattern.name}' 不可删除"

        del self._patterns[pattern_id]
        print(f"[{self.module_id}] 本能模式已删除: {pattern_id}")
        return True, f"模式 '{pattern.name}' 已删除"

    # ==================== 状态查询 ====================

    def get_all_patterns(self) -> Dict[str, InnatePattern]:
        return dict(self._patterns)

    def get_pattern_count(self) -> int:
        return len(self._patterns)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_patterns": len(self._patterns),
            "preset_count": sum(1 for p in self._patterns.values() if p.is_factory_preset),
            "custom_count": sum(1 for p in self._patterns.values() if not p.is_factory_preset),
            "total_queries": self._total_queries,
            "total_calls": self._total_calls,
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-48 先天躯体本能模板库 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC48-01] 按类型查询→返回体态类模式")
    try:
        lib = MCC48_InnateTemplateLibrary()
        query = InnatePatternQuery(pattern_type=InnatePatternType.POSTURE)
        results = lib.query_patterns(query)
        assert len(results) >= 1, f"应至少1个站立体态, 实际={len(results)}"
        assert all(p.pattern_type == InnatePatternType.POSTURE for p in results)
        print(f"   体态模式数: {len(results)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC48-02] 按触发条件查询→返回匹配模式")
    try:
        lib = MCC48_InnateTemplateLibrary()
        results = lib.list_by_trigger(InnatePatternTrigger.SUDDEN_STIMULUS)
        assert len(results) >= 1, "突发刺激应至少匹配回缩或够物模式"
        # 验证所有结果确实包含该触发条件
        for p in results:
            assert InnatePatternTrigger.SUDDEN_STIMULUS in p.triggers
        print(f"   突发刺激匹配模式数: {len(results)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC48-03] 激活模式→返回完整定义")
    try:
        lib = MCC48_InnateTemplateLibrary()
        pattern = lib.activate_pattern("INN-P001")
        assert pattern is not None
        assert pattern.pattern_type == InnatePatternType.POSTURE
        assert len(pattern.joint_activations) >= 3
        print(f"   激活: {pattern.name}, 关节数={len(pattern.joint_activations)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC48-04] 注册自定义模式→成功")
    try:
        lib = MCC48_InnateTemplateLibrary()
        new_pattern = InnatePattern(
            pattern_id="INN-C001",
            name="自定义平衡反应",
            pattern_type=InnatePatternType.RIGHTING,
            triggers=[InnatePatternTrigger.POSTURAL_DISTURBANCE],
            description="自定义的平衡恢复模式",
            joint_activations=[
                JointActivation("spine_flexion", "linear", 0.0, 200)
            ]
        )
        ok, msg = lib.register_pattern(new_pattern)
        assert ok, f"注册应成功: {msg}"
        assert lib.get_pattern_by_id("INN-C001") is not None
        print(f"   注册: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC48-05] 删除预置模式→拒绝")
    try:
        lib = MCC48_InnateTemplateLibrary()
        ok, msg = lib.delete_pattern("INN-P001")
        assert not ok, "预置模式应不可删除"
        assert "不可删除" in msg
        print(f"   拒绝: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")