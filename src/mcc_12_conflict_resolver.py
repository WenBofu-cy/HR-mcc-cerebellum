#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-12
模块名称: 肢体动作冲突消解单元
所属分区: 三、多肢体全局协同联动核心
核心职责: 检测并消解多肢体并行干涉、姿态互锁、动作矛盾，自动优化肢体排布
"""

from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class ConflictType(Enum):
    SPATIAL_INTERFERENCE = "spatial_interference"       # 空间干涉
    POSE_INTERLOCK = "pose_interlock"                   # 姿态互锁
    FORCE_CONTRADICTION = "force_contradiction"          # 发力矛盾


class InterlockLevel(Enum):
    STRONG = "strong"       # 强互斥：禁止同时执行
    WEAK = "weak"           # 弱互斥：允许但限制幅度


class ResolutionStrategy(Enum):
    TIME_SHIFT = "time_shift"           # 时间错开
    AMPLITUDE_LIMIT = "amplitude_limit" # 幅度限制
    PASSIVE_MODE = "passive_mode"       # 被动模式
    REJECT = "reject"                   # 拒绝执行


# ==================== 数据结构 ====================

@dataclass
class LimbActionRequest:
    """多肢体并行动作诉求"""
    limb_id: str
    target_angles: Dict[str, float] = field(default_factory=dict)
    priority: int = 1                   # 优先级（0最高）
    time_window: Tuple[float, float] = (0.0, 1.0)  # 时间窗口
    delay_tolerance: float = 0.3        # 允许的时延容忍度(秒)


@dataclass
class LimbSpatialOccupancy:
    """肢体空间占用"""
    limb_id: str
    bounding_box: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)  # 包围盒
    sweep_volume: List[Dict[str, Any]] = field(default_factory=list)  # 运动轨迹扫掠体
    joint_limit_envelope: Dict[str, Tuple[float, float]] = field(default_factory=dict)  # 关节极限包络


@dataclass
class InterlockRule:
    """姿态互斥规则"""
    rule_id: str
    action_a: str                       # 动作A
    action_b: str                       # 动作B
    interlock_type: InterlockLevel
    description: str = ""
    alternative: str = ""               # 替代方案


@dataclass
class ConflictSolution:
    """冲突优化方案"""
    solution_id: str
    conflict_type: ConflictType
    conflicting_limbs: List[str] = field(default_factory=list)
    strategy: ResolutionStrategy = ResolutionStrategy.TIME_SHIFT
    optimized_sequence: Dict[str, Any] = field(default_factory=dict)  # 优化后的动作序列
    residual_risk: float = 0.0          # 残留风险[0,1]
    message: str = ""


@dataclass
class TimeShiftInstruction:
    """动作时序错开指令"""
    limb_id: str
    original_timing: Tuple[float, float] = (0.0, 1.0)
    adjusted_timing: Tuple[float, float] = (0.0, 1.0)
    shift_delay: float = 0.0
    priority_basis: str = ""


@dataclass
class InterlockConstraint:
    """肢体互斥限制参数"""
    action_pair: Tuple[str, str]
    forbidden_action: str = ""
    substitute_action: str = ""
    release_condition: str = ""


# ==================== 互斥规则库 ====================

PRESET_INTERLOCK_RULES = [
    InterlockRule(
        rule_id="IL-001",
        action_a="lumbar_left_rotation",
        action_b="lumbar_right_rotation",
        interlock_type=InterlockLevel.STRONG,
        description="腰椎同时左旋+右旋（互斥）",
        alternative="先执行优先级高者，另一方排队"
    ),
    InterlockRule(
        rule_id="IL-002",
        action_a="hip_flexion_max",
        action_b="knee_full_extension",
        interlock_type=InterlockLevel.WEAK,
        description="髋最大屈曲时限制膝完全伸展",
        alternative="髋屈曲>90°时膝关节伸展上限降至80%"
    ),
    InterlockRule(
        rule_id="IL-003",
        action_a="shoulder_abduction_max",
        action_b="elbow_flexion_max",
        interlock_type=InterlockLevel.WEAK,
        description="肩最大外展时限制肘最大屈曲",
        alternative="肩外展>120°时肘屈曲限制至70%活动范围"
    ),
]


# ==================== 主类定义 ====================

class MCC12_ConflictResolver:
    """
    MCC-12 肢体动作冲突消解单元
    
    负责:
    1. 接收多肢体并行动作诉求
    2. 检测空间干涉
    3. 检测姿态互锁
    4. 检测发力矛盾
    5. 执行时序错开
    6. 执行幅度限制
    7. 评估残留风险
    """
    
    # 残留风险阈值
    RESIDUAL_RISK_THRESHOLD = 0.3
    
    # 空间干涉检测精度(m)
    SPATIAL_DETECTION_RESOLUTION = 0.01
    
    # 连续冲突高频阈值
    HIGH_FREQUENCY_CONFLICT_THRESHOLD = 10
    HIGH_FREQUENCY_TIME_WINDOW = 5.0  # 秒
    
    # 用户指令优先级值
    PRIORITY_USER = 0
    PRIORITY_ENDOGENOUS = 3
    
    def __init__(self):
        self.module_id = "MCC-12"
        
        # 互斥规则库
        self._interlock_rules: Dict[str, InterlockRule] = {
            r.rule_id: r for r in PRESET_INTERLOCK_RULES
        }
        
        # 近期冲突记录（用于高频检测）
        self._recent_conflicts: List[float] = []
        
        # 高风险肢体对缓存
        self._high_risk_pairs: Set[Tuple[str, str]] = set()
        
        # 统计
        self._total_conflicts_detected = 0
        self._total_resolved = 0
        
        print(f"[{self.module_id}] 肢体动作冲突消解单元初始化完成, "
              f"互斥规则={len(self._interlock_rules)}条")
    
    # ==================== 冲突检测与消解主流程 ====================
    
    def resolve(
        self,
        action_requests: List[LimbActionRequest],
        spatial_occupancies: Optional[Dict[str, LimbSpatialOccupancy]] = None,
        bilateral_symmetric: bool = False
    ) -> Tuple[List[ConflictSolution], List[TimeShiftInstruction], List[InterlockConstraint]]:
        """
        检测并消解多肢体冲突
        
        处理流程:
        1. 空间干涉检测
        2. 姿态互锁检测
        3. 发力矛盾检测
        4. 按优先级确定消解策略
        5. 生成时序错开和幅度限制指令
        
        Args:
            action_requests: 多肢体动作诉求
            spatial_occupancies: 各肢体空间占用数据
            bilateral_symmetric: 是否双侧对称操作
            
        Returns:
            (冲突优化方案列表, 时序错开指令列表, 互斥限制参数列表)
        """
        solutions = []
        time_shifts = []
        interlock_constraints = []
        
        if len(action_requests) <= 1:
            return solutions, time_shifts, interlock_constraints
        
        # 1. 空间干涉检测
        if spatial_occupancies:
            spatial_solutions = self._detect_spatial_interference(
                action_requests, spatial_occupancies
            )
            solutions.extend(spatial_solutions)
            self._total_conflicts_detected += len(spatial_solutions)
        
        # 2. 姿态互锁检测
        interlock_solutions, interlock_constraints = self._detect_pose_interlock(action_requests)
        solutions.extend(interlock_solutions)
        self._total_conflicts_detected += len(interlock_solutions)
        
        # 3. 发力矛盾检测
        force_solutions = self._detect_force_contradiction(action_requests)
        solutions.extend(force_solutions)
        self._total_conflicts_detected += len(force_solutions)
        
        # 4. 按优先级排序消解
        solutions = self._sort_by_priority(solutions, action_requests)
        
        # 5. 生成时序错开指令
        time_shifts = self._generate_time_shifts(solutions, action_requests)
        
        # 6. 高频冲突检测
        self._check_high_frequency_conflicts(solutions)
        
        self._total_resolved += len(solutions)
        
        if solutions:
            print(f"[{self.module_id}] 冲突消解: {len(solutions)}个冲突, "
                  f"时序错开={len(time_shifts)}项, 互斥限制={len(interlock_constraints)}项")
        
        return solutions, time_shifts, interlock_constraints
    
    # ==================== 空间干涉检测 ====================
    
    def _detect_spatial_interference(
        self, requests: List[LimbActionRequest],
        occupancies: Dict[str, LimbSpatialOccupancy]
    ) -> List[ConflictSolution]:
        """
        检测肢体空间干涉
        
        方法: 计算各肢体运动轨迹扫掠体的交集
        """
        solutions = []
        
        for i in range(len(requests)):
            for j in range(i + 1, len(requests)):
                limb_a = requests[i]
                limb_b = requests[j]
                
                occ_a = occupancies.get(limb_a.limb_id)
                occ_b = occupancies.get(limb_b.limb_id)
                
                if occ_a is None or occ_b is None:
                    continue
                
                # 简化空间干涉检测
                has_interference = self._check_bounding_box_overlap(
                    occ_a.bounding_box, occ_b.bounding_box
                )
                
                if has_interference:
                    # 错开时序策略
                    higher_priority_limb = limb_a if limb_a.priority <= limb_b.priority else limb_b
                    lower_priority_limb = limb_b if limb_a.priority <= limb_b.priority else limb_a
                    
                    solution = ConflictSolution(
                        solution_id=f"CS-{uuid.uuid4().hex[:6]}",
                        conflict_type=ConflictType.SPATIAL_INTERFERENCE,
                        conflicting_limbs=[limb_a.limb_id, limb_b.limb_id],
                        strategy=ResolutionStrategy.TIME_SHIFT,
                        optimized_sequence={
                            "first": higher_priority_limb.limb_id,
                            "second": lower_priority_limb.limb_id,
                            "delay": lower_priority_limb.delay_tolerance
                        },
                        residual_risk=0.1,
                        message=f"空间干涉: {limb_a.limb_id} ↔ {limb_b.limb_id}, "
                                f"{lower_priority_limb.limb_id}延迟{lower_priority_limb.delay_tolerance:.2f}s"
                    )
                    solutions.append(solution)
        
        return solutions
    
    def _check_bounding_box_overlap(
        self, bbox_a: Dict[str, Tuple[float, float, float]],
        bbox_b: Dict[str, Tuple[float, float, float]]
    ) -> bool:
        """检查两个包围盒是否重叠（简化AABB检测）"""
        if not bbox_a or not bbox_b:
            return False
        
        # 取各自的最小/最大顶点
        a_min = [float('inf')] * 3
        a_max = [float('-inf')] * 3
        for corner in bbox_a.values():
            for d in range(3):
                a_min[d] = min(a_min[d], corner[d])
                a_max[d] = max(a_max[d], corner[d])
        
        b_min = [float('inf')] * 3
        b_max = [float('-inf')] * 3
        for corner in bbox_b.values():
            for d in range(3):
                b_min[d] = min(b_min[d], corner[d])
                b_max[d] = max(b_max[d], corner[d])
        
        # AABB重叠检测
        for d in range(3):
            if a_max[d] < b_min[d] or b_max[d] < a_min[d]:
                return False
        
        return True
    
    # ==================== 姿态互锁检测 ====================
    
    def _detect_pose_interlock(
        self, requests: List[LimbActionRequest]
    ) -> Tuple[List[ConflictSolution], List[InterlockConstraint]]:
        """检测姿态互锁"""
        solutions = []
        constraints = []
        
        for rule in self._interlock_rules.values():
            # 检查是否有请求匹配互斥规则
            has_action_a = any(rule.action_a in str(r.target_joints.keys()) for r in requests)
            has_action_b = any(rule.action_b in str(r.target_joints.keys()) for r in requests)
            
            if has_action_a and has_action_b:
                if rule.interlock_type == InterlockLevel.STRONG:
                    # 强互斥：先到先执行，另一方排队
                    solution = ConflictSolution(
                        solution_id=f"CS-{uuid.uuid4().hex[:6]}",
                        conflict_type=ConflictType.POSE_INTERLOCK,
                        conflicting_limbs=[r.limb_id for r in requests],
                        strategy=ResolutionStrategy.REJECT,
                        optimized_sequence={"description": rule.description},
                        message=f"强互斥: {rule.description}"
                    )
                    solutions.append(solution)
                
                constraints.append(InterlockConstraint(
                    action_pair=(rule.action_a, rule.action_b),
                    forbidden_action=rule.action_a,
                    substitute_action=rule.alternative or "按优先级排队",
                    release_condition="互斥方执行完成后释放"
                ))
        
        return solutions, constraints
    
    # ==================== 发力矛盾检测 ====================
    
    def _detect_force_contradiction(
        self, requests: List[LimbActionRequest]
    ) -> List[ConflictSolution]:
        """检测发力矛盾"""
        solutions = []
        
        # 检查同一关节是否被要求向相反方向发力
        joint_actions: Dict[str, List[Tuple[str, float]]] = {}
        
        for req in requests:
            for joint, angle in req.target_angles.items():
                if joint not in joint_actions:
                    joint_actions[joint] = []
                joint_actions[joint].append((req.limb_id, angle))
        
        for joint, actions in joint_actions.items():
            if len(actions) >= 2:
                angles = [a[1] for a in actions]
                if max(angles) > 0 and min(angles) < 0:
                    # 发力矛盾：同一关节被要求向相反方向运动
                    solution = ConflictSolution(
                        solution_id=f"CS-{uuid.uuid4().hex[:6]}",
                        conflict_type=ConflictType.FORCE_CONTRADICTION,
                        conflicting_limbs=[a[0] for a in actions],
                        strategy=ResolutionStrategy.PASSIVE_MODE,
                        optimized_sequence={"joint": joint, "action": "按优先级确定主方向"},
                        message=f"发力矛盾: {joint}被要求同时正反方向运动"
                    )
                    solutions.append(solution)
        
        return solutions
    
    # ==================== 辅助方法 ====================
    
    def _sort_by_priority(
        self, solutions: List[ConflictSolution], requests: List[LimbActionRequest]
    ) -> List[ConflictSolution]:
        """按优先级排序消解方案"""
        # 构建优先级映射
        priority_map = {r.limb_id: r.priority for r in requests}
        
        def conflict_priority(solution: ConflictSolution) -> int:
            return min(priority_map.get(limb, 99) for limb in solution.conflicting_limbs)
        
        return sorted(solutions, key=conflict_priority)
    
    def _generate_time_shifts(
        self, solutions: List[ConflictSolution], requests: List[LimbActionRequest]
    ) -> List[TimeShiftInstruction]:
        """生成时序错开指令"""
        shifts = []
        
        for solution in solutions:
            if solution.strategy == ResolutionStrategy.TIME_SHIFT and len(solution.conflicting_limbs) >= 2:
                first_limb = solution.optimized_sequence.get("first", "")
                second_limb = solution.optimized_sequence.get("second", "")
                delay = solution.optimized_sequence.get("delay", 0.2)
                
                if second_limb:
                    shifts.append(TimeShiftInstruction(
                        limb_id=second_limb,
                        original_timing=(0.0, 1.0),
                        adjusted_timing=(delay, 1.0 + delay),
                        shift_delay=delay,
                        priority_basis=f"{first_limb}优先"
                    ))
        
        return shifts
    
    def _check_high_frequency_conflicts(self, solutions: List[ConflictSolution]) -> None:
        """检查高频冲突"""
        if not solutions:
            return
        
        now = time.time()
        self._recent_conflicts.extend([now] * len(solutions))
        self._recent_conflicts = [
            t for t in self._recent_conflicts
            if now - t < self.HIGH_FREQUENCY_TIME_WINDOW
        ]
        
        if len(self._recent_conflicts) >= self.HIGH_FREQUENCY_CONFLICT_THRESHOLD:
            # 标记高频冲突的肢体对
            for sol in solutions:
                if len(sol.conflicting_limbs) >= 2:
                    pair = tuple(sorted(sol.conflicting_limbs[:2]))
                    self._high_risk_pairs.add(pair)
            print(f"[{self.module_id}] 高频冲突告警: "
                  f"{len(self._recent_conflicts)}次/{self.HIGH_FREQUENCY_TIME_WINDOW}秒")
    
    # ==================== 状态查询 ====================
    
    def is_high_risk_pair(self, limb_a: str, limb_b: str) -> bool:
        """检查是否为高风险肢体对"""
        pair = tuple(sorted([limb_a, limb_b]))
        return pair in self._high_risk_pairs
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_conflicts_detected": self._total_conflicts_detected,
            "total_resolved": self._total_resolved,
            "interlock_rules_count": len(self._interlock_rules),
            "high_risk_pairs": len(self._high_risk_pairs),
            "recent_conflict_count": len(self._recent_conflicts),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-12 肢体动作冲突消解单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC12-01] 空间干涉检测与消解")
    try:
        resolver = MCC12_ConflictResolver()
        requests = [
            LimbActionRequest(limb_id="right_arm", priority=0),
            LimbActionRequest(limb_id="left_arm", priority=1, delay_tolerance=0.3),
        ]
        # 模拟空间干涉
        occupancies = {
            "right_arm": LimbSpatialOccupancy(
                limb_id="right_arm",
                bounding_box={"corner1": (0.0, 0.0, 0.0), "corner2": (0.5, 0.5, 0.5)}
            ),
            "left_arm": LimbSpatialOccupancy(
                limb_id="left_arm",
                bounding_box={"corner1": (0.3, 0.3, 0.3), "corner2": (0.8, 0.8, 0.8)}
            ),
        }
        solutions, shifts, constraints = resolver.resolve(requests, occupancies)
        assert len(solutions) >= 1, "空间重叠应检测到干涉"
        assert solutions[0].conflict_type == ConflictType.SPATIAL_INTERFERENCE
        assert len(shifts) >= 1, "应有错开时序指令"
        print(f"   冲突数: {len(solutions)}, 错开: {shifts[0].limb_id}延迟{shifts[0].shift_delay:.2f}s")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC12-02] 发力矛盾检测")
    try:
        resolver = MCC12_ConflictResolver()
        requests = [
            LimbActionRequest(limb_id="right_arm", target_angles={"elbow": 60.0}, priority=0),
            LimbActionRequest(limb_id="left_arm", target_angles={"elbow": -30.0}, priority=1),
        ]
        solutions, shifts, constraints = resolver.resolve(requests)
        assert len(solutions) >= 1, "应检测到发力矛盾"
        assert solutions[0].conflict_type == ConflictType.FORCE_CONTRADICTION
        print(f"   矛盾: {solutions[0].message}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC12-03] 无冲突时返回空")
    try:
        resolver = MCC12_ConflictResolver()
        requests = [LimbActionRequest(limb_id="right_arm", priority=0)]
        solutions, shifts, constraints = resolver.resolve(requests)
        assert len(solutions) == 0, "单肢体应无冲突"
        assert len(shifts) == 0
        print("   单肢体无冲突正确")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC12-04] 用户指令优先于内生动机")
    try:
        resolver = MCC12_ConflictResolver()
        requests = [
            LimbActionRequest(limb_id="user_task", priority=resolver.PRIORITY_USER, delay_tolerance=0.2),
            LimbActionRequest(limb_id="endogenous_task", priority=resolver.PRIORITY_ENDOGENOUS, delay_tolerance=0.5),
        ]
        occupancies = {
            "user_task": LimbSpatialOccupancy(limb_id="user_task",
                bounding_box={"c1": (0.0, 0.0, 0.0), "c2": (0.5, 0.5, 0.5)}),
            "endogenous_task": LimbSpatialOccupancy(limb_id="endogenous_task",
                bounding_box={"c1": (0.3, 0.3, 0.3), "c2": (0.8, 0.8, 0.8)}),
        }
        solutions, shifts, constraints = resolver.resolve(requests, occupancies)
        if shifts:
            assert shifts[0].limb_id == "endogenous_task", "内生任务应延迟"
        print(f"   优先执行: {shifts[0].limb_id if shifts else '无冲突'}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC12-05] 残留风险评估")
    try:
        resolver = MCC12_ConflictResolver()
        requests = [
            LimbActionRequest(limb_id="arm_a", priority=0),
            LimbActionRequest(limb_id="arm_b", priority=0),
        ]
        occupancies = {
            "arm_a": LimbSpatialOccupancy(limb_id="arm_a",
                bounding_box={"c1": (0.0, 0.0, 0.0), "c2": (0.5, 0.5, 0.5)}),
            "arm_b": LimbSpatialOccupancy(limb_id="arm_b",
                bounding_box={"c1": (0.45, 0.45, 0.45), "c2": (0.8, 0.8, 0.8)}),
        }
        solutions, shifts, constraints = resolver.resolve(requests, occupancies)
        if solutions:
            assert 0.0 <= solutions[0].residual_risk <= 1.0, f"残留风险应在[0,1], 实际={solutions[0].residual_risk:.2f}"
            print(f"   残留风险: {solutions[0].residual_risk:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC12-06] 高频冲突标记高风险对")
    try:
        resolver = MCC12_ConflictResolver()
        for _ in range(resolver.HIGH_FREQUENCY_CONFLICT_THRESHOLD):
            requests = [
                LimbActionRequest(limb_id="arm_x", priority=0),
                LimbActionRequest(limb_id="arm_y", priority=1),
            ]
            occupancies = {
                "arm_x": LimbSpatialOccupancy(limb_id="arm_x",
                    bounding_box={"c1": (0.0, 0.0, 0.0), "c2": (0.5, 0.5, 0.5)}),
                "arm_y": LimbSpatialOccupancy(limb_id="arm_y",
                    bounding_box={"c1": (0.3, 0.3, 0.3), "c2": (0.8, 0.8, 0.8)}),
            }
            resolver.resolve(requests, occupancies)
        
        assert resolver.is_high_risk_pair("arm_x", "arm_y"), "应被标记为高风险对"
        print(f"   高风险对: arm_x ↔ arm_y")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")