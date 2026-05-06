#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-05
模块名称: 复合动作时序拆解单元
所属分区: 二、ECC意图接收 · 运动意图转化层
核心职责: 把复杂连续行为、组合动作，拆解为时序有序、衔接顺滑、互不冲突的分段姿态序列
"""

from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class TransitionType(Enum):
    SMOOTH = "smooth"           # 平滑过渡
    CONTACT = "contact"         # 接触过渡（如物体放置后释放）
    INSTANT = "instant"         # 瞬时切换（无过渡，如释放后到下一动作）
    PAUSE = "pause"             # 停顿间隔


class SegmentStatus(Enum):
    PENDING = "pending"
    ACTIVE = "active"
    COMPLETED = "completed"
    SKIPPED = "skipped"


# ==================== 数据结构 ====================

@dataclass
class StandardMotionGoal:
    """标准化运动目标定义（来自MCC-04）"""
    goal_id: str
    goal_type: str = ""
    end_effector_pose: Optional[Dict[str, Any]] = None
    force_level: float = 0.5
    speed_level: float = 0.5
    precision_level: float = 0.5
    priority: Any = None
    expected_duration: float = 2.0
    limb_constraints: Dict[str, Any] = field(default_factory=dict)
    style_modifiers: Dict[str, float] = field(default_factory=dict)


@dataclass
class PoseSegment:
    """分段姿态定义"""
    segment_id: str
    start_pose: Dict[str, float] = field(default_factory=dict)     # 起始姿态
    target_pose: Dict[str, float] = field(default_factory=dict)    # 目标姿态
    duration: float = 0.5                                           # 持续时间(秒)
    force_curve: str = "trapezoid"                                  # 力度曲线类型
    speed_curve: str = "S_curve"                                    # 速度曲线类型
    transition_to_next: TransitionType = TransitionType.SMOOTH      # 到下一段的过渡类型
    dependencies: List[str] = field(default_factory=list)           # 依赖的前置分段ID
    can_parallel: bool = False                                      # 是否可与其他分段并行
    parallel_group: str = ""                                        # 并行组标识
    status: SegmentStatus = SegmentStatus.PENDING


@dataclass
class TransitionNode:
    """姿态切换过渡节点"""
    node_id: str
    from_segment_id: str                # 前段ID
    to_segment_id: str                  # 后段ID
    from_end_pose: Dict[str, float] = field(default_factory=dict)   # 前段结束姿态
    to_start_pose: Dict[str, float] = field(default_factory=dict)   # 后段起始姿态
    transition_duration: float = 0.1                                 # 过渡时长(秒)
    transition_curve: str = "smooth"                                 # 过渡曲线类型


@dataclass
class SequencePlan:
    """拆解结果"""
    plan_id: str
    segments: List[PoseSegment] = field(default_factory=list)
    execution_order: List[List[str]] = field(default_factory=list)   # 执行顺序(每层可并行的分段ID列表)
    transitions: List[TransitionNode] = field(default_factory=list)
    total_duration: float = 0.0
    total_segments: int = 0
    warnings: List[str] = field(default_factory=list)


# ==================== 主类定义 ====================

class MCC05_ActionSequencer:
    """
    MCC-05 复合动作时序拆解单元
    
    负责:
    1. 将复合动作按运动学特征拆解为有序分段
    2. 为每段计算最优持续时间和曲线类型
    3. 确定分段间的依赖关系和时序顺序
    4. 标记可并行执行的非冲突分段
    5. 在分段间插入姿态切换过渡节点
    6. 分段数超限时合并相似段
    """
    
    # 分段数上限
    MAX_SEGMENTS = 100
    
    # 姿态突变阈值(度)
    POSE_JUMP_THRESHOLD = 30.0
    
    # 并行分段最大数
    MAX_PARALLEL_SEGMENTS = 4
    
    def __init__(self):
        self.module_id = "MCC-05"
        self._total_planned = 0
        print(f"[{self.module_id}] 复合动作时序拆解单元初始化完成")
    
    # ==================== 核心拆解流程 ====================
    
    def decompose(self, motion_goal: StandardMotionGoal) -> SequencePlan:
        """
        将标准化运动目标拆解为分段姿态序列
        
        Args:
            motion_goal: 来自MCC-04的标准化运动目标
            
        Returns:
            拆解后的序列方案
        """
        self._total_planned += 1
        plan_id = f"SEQ-{uuid.uuid4().hex[:8]}"
        warnings = []
        
        # 根据动作类型生成分段
        segments = self._generate_segments(motion_goal)
        
        # 分段数超限检查
        if len(segments) > self.MAX_SEGMENTS:
            warnings.append(f"分段数{len(segments)}超过上限{self.MAX_SEGMENTS}，合并相似段")
            segments = self._merge_similar_segments(segments)
        
        # 确定执行顺序
        execution_order = self._determine_execution_order(segments)
        
        # 生成过渡节点
        transitions = self._generate_transitions(segments, execution_order)
        
        # 计算总时长
        total_duration = self._calculate_total_duration(segments, transitions)
        
        plan = SequencePlan(
            plan_id=plan_id,
            segments=segments,
            execution_order=execution_order,
            transitions=transitions,
            total_duration=total_duration,
            total_segments=len(segments),
            warnings=warnings
        )
        
        print(f"[{self.module_id}] 拆解完成: {plan_id} | "
              f"{len(segments)}段 | 总时长={total_duration:.2f}s")
        
        return plan
    
    # ==================== 分段生成 ====================
    
    def _generate_segments(self, goal: StandardMotionGoal) -> List[PoseSegment]:
        """根据动作类型生成分段序列"""
        segments = []
        goal_type = goal.goal_type
        
        if goal_type == "grasp":
            segments = self._generate_grasp_sequence(goal)
        elif goal_type == "place":
            segments = self._generate_place_sequence(goal)
        elif goal_type == "locomotion":
            segments = self._generate_locomotion_sequence(goal)
        elif goal_type.startswith("social"):
            segments = self._generate_social_sequence(goal)
        else:
            segments = self._generate_generic_sequence(goal)
        
        return segments
    
    def _generate_grasp_sequence(self, goal: StandardMotionGoal) -> List[PoseSegment]:
        """生成抓取动作序列: 接近→预抓→抓取→抬起"""
        seg_id = f"{goal.goal_id}-S"
        speed = goal.speed_level
        precision = goal.precision_level
        
        # 各段时长与速度和精度相关
        approach_dur = 0.8 / max(0.3, speed)
        pregrasp_dur = 0.3 * precision
        grasp_dur = 0.5 * precision
        lift_dur = 0.4 / max(0.3, speed)
        
        return [
            PoseSegment(segment_id=f"{seg_id}01", duration=approach_dur,
                       speed_curve="trapezoid", transition_to_next=TransitionType.SMOOTH,
                       dependencies=[], can_parallel=False),
            PoseSegment(segment_id=f"{seg_id}02", duration=pregrasp_dur,
                       speed_curve="S_curve", transition_to_next=TransitionType.SMOOTH,
                       dependencies=[f"{seg_id}01"], can_parallel=False),
            PoseSegment(segment_id=f"{seg_id}03", duration=grasp_dur,
                       speed_curve="S_curve", transition_to_next=TransitionType.CONTACT,
                       dependencies=[f"{seg_id}02"], can_parallel=False),
            PoseSegment(segment_id=f"{seg_id}04", duration=lift_dur,
                       speed_curve="trapezoid", transition_to_next=TransitionType.SMOOTH,
                       dependencies=[f"{seg_id}03"], can_parallel=False),
        ]
    
    def _generate_place_sequence(self, goal: StandardMotionGoal) -> List[PoseSegment]:
        """生成放置动作序列: 移动→接近→放置→释放"""
        seg_id = f"{goal.goal_id}-S"
        return [
            PoseSegment(segment_id=f"{seg_id}01", duration=0.6, dependencies=[], can_parallel=False),
            PoseSegment(segment_id=f"{seg_id}02", duration=0.3, dependencies=[f"{seg_id}01"], can_parallel=False),
            PoseSegment(segment_id=f"{seg_id}03", duration=0.4, dependencies=[f"{seg_id}02"], can_parallel=False),
            PoseSegment(segment_id=f"{seg_id}04", duration=0.15, transition_to_next=TransitionType.INSTANT,
                       dependencies=[f"{seg_id}03"], can_parallel=False),
        ]
    
    def _generate_locomotion_sequence(self, goal: StandardMotionGoal) -> List[PoseSegment]:
        """生成移动动作序列（简化）"""
        seg_id = f"{goal.goal_id}-S"
        return [
            PoseSegment(segment_id=f"{seg_id}01", duration=1.0, dependencies=[], can_parallel=False),
        ]
    
    def _generate_social_sequence(self, goal: StandardMotionGoal) -> List[PoseSegment]:
        """生成社交动作序列"""
        seg_id = f"{goal.goal_id}-S"
        return [
            PoseSegment(segment_id=f"{seg_id}01", duration=0.5, speed_curve="sinusoidal",
                       dependencies=[], can_parallel=False),
            PoseSegment(segment_id=f"{seg_id}02", duration=0.8, speed_curve="sinusoidal",
                       dependencies=[f"{seg_id}01"], can_parallel=False),
            PoseSegment(segment_id=f"{seg_id}03", duration=0.5, speed_curve="sinusoidal",
                       dependencies=[f"{seg_id}02"], can_parallel=False),
        ]
    
    def _generate_generic_sequence(self, goal: StandardMotionGoal) -> List[PoseSegment]:
        """生成通用动作序列"""
        seg_id = f"{goal.goal_id}-S"
        return [
            PoseSegment(segment_id=f"{seg_id}01", duration=goal.expected_duration,
                       dependencies=[], can_parallel=False),
        ]
    
    # ==================== 辅助方法 ====================
    
    def _merge_similar_segments(self, segments: List[PoseSegment]) -> List[PoseSegment]:
        """合并相似分段（简化：截断至上限）"""
        return segments[:self.MAX_SEGMENTS]
    
    def _determine_execution_order(self, segments: List[PoseSegment]) -> List[List[str]]:
        """确定分段执行顺序（简化：全部按依赖关系串行）"""
        order = []
        current_batch = []
        
        for seg in segments:
            if not seg.dependencies or all(
                dep not in [s.segment_id for s in segments] or 
                any(sid in [b for batch in order for b in batch] for sid in seg.dependencies)
                for dep in seg.dependencies
            ):
                current_batch.append(seg.segment_id)
            else:
                if current_batch:
                    order.append(current_batch)
                current_batch = [seg.segment_id]
        
        if current_batch:
            order.append(current_batch)
        
        return order if order else [[seg.segment_id for seg in segments]]
    
    def _generate_transitions(self, segments: List[PoseSegment], execution_order: List[List[str]]) -> List[TransitionNode]:
        """生成分段间过渡节点"""
        transitions = []
        flat_order = [sid for batch in execution_order for sid in batch]
        
        for i in range(len(flat_order) - 1):
            from_id = flat_order[i]
            to_id = flat_order[i + 1]
            
            from_seg = next((s for s in segments if s.segment_id == from_id), None)
            to_seg = next((s for s in segments if s.segment_id == to_id), None)
            
            if from_seg and to_seg:
                node = TransitionNode(
                    node_id=f"TR-{uuid.uuid4().hex[:6]}",
                    from_segment_id=from_id,
                    to_segment_id=to_id,
                    transition_duration=0.1,
                    transition_curve="smooth" if from_seg.transition_to_next == TransitionType.SMOOTH else "instant"
                )
                transitions.append(node)
        
        return transitions
    
    def _calculate_total_duration(self, segments: List[PoseSegment], transitions: List[TransitionNode]) -> float:
        """计算总时长"""
        seg_total = sum(s.duration for s in segments)
        trans_total = sum(t.transition_duration for t in transitions)
        return seg_total + trans_total
    
    def get_statistics(self) -> Dict[str, Any]:
        return {"total_planned": self._total_planned}


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-05 复合动作时序拆解单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC05-01] 抓取动作拆解")
    try:
        seq = MCC05_ActionSequencer()
        goal = StandardMotionGoal(goal_id="G001", goal_type="grasp", force_level=0.5, speed_level=0.6, precision_level=0.5)
        plan = seq.decompose(goal)
        assert len(plan.segments) >= 2, f"抓取应拆解为多段, 实际={len(plan.segments)}段"
        assert len(plan.transitions) >= 1, "应有过渡节点"
        assert plan.total_duration > 0, "总时长应>0"
        print(f"   分段: {len(plan.segments)}段, 总时长: {plan.total_duration:.2f}s, 过渡: {len(plan.transitions)}个")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC05-02] 社交动作拆解")
    try:
        seq = MCC05_ActionSequencer()
        goal = StandardMotionGoal(goal_id="G002", goal_type="social_greeting", force_level=0.2, speed_level=0.4, precision_level=0.3)
        plan = seq.decompose(goal)
        assert len(plan.segments) >= 2, f"社交动作应有分段, 实际={len(plan.segments)}段"
        # 社交动作速度曲线应为sinusoidal
        for seg in plan.segments:
            assert seg.speed_curve == "sinusoidal", f"社交动作速度曲线应为sinusoidal, 实际={seg.speed_curve}"
        print(f"   分段: {len(plan.segments)}段, 曲线类型: {plan.segments[0].speed_curve}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC05-03] 执行顺序（依赖关系）")
    try:
        seq = MCC05_ActionSequencer()
        goal = StandardMotionGoal(goal_id="G003", goal_type="place", force_level=0.5, speed_level=0.5, precision_level=0.5)
        plan = seq.decompose(goal)
        assert len(plan.execution_order) >= 1, "应有执行顺序"
        # 所有分段应按依赖关系排列
        flat = [sid for batch in plan.execution_order for sid in batch]
        assert len(flat) == len(plan.segments), "执行顺序应包含所有分段"
        print(f"   执行顺序: {len(plan.execution_order)}层, 扁平化: {len(flat)}段")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")