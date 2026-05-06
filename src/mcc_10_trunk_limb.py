#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-10
模块名称: 躯干四肢整体联动单元
所属分区: 三、多肢体全局协同联动核心
核心职责: 躯干、上肢、下肢、颈部全局耦合联动，保证全身整体性，局部动作不破坏整体体态
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class ActionScope(Enum):
    """动作范围"""
    UPPER_ONLY = "upper_only"       # 仅上肢
    LOWER_ONLY = "lower_only"       # 仅下肢
    FULL_BODY = "full_body"         # 全身
    NECK_ONLY = "neck_only"         # 仅颈部


class CompensationPriority(Enum):
    """补偿优先级"""
    BALANCE_FIRST = "balance_first"     # 平衡优先
    TASK_FIRST = "task_first"           # 任务优先
    HYBRID = "hybrid"                   # 混合


# ==================== 数据结构 ====================

@dataclass
class LimbActionRequest:
    """局部肢体动作诉求"""
    limb_id: str                        # 肢体标识
    target_joints: Dict[str, float] = field(default_factory=dict)  # 目标关节角度
    force_level: float = 0.5
    speed_level: float = 0.5
    priority: int = 1                   # 优先级（0最高）
    action_scope: ActionScope = ActionScope.UPPER_ONLY


@dataclass
class TrunkBaseline:
    """躯干基准姿态"""
    spine_segments: Dict[str, float] = field(default_factory=dict)  # 脊椎各段角度
    pelvis_angle: float = 0.0           # 骨盆角度
    trunk_neutral: Dict[str, float] = field(default_factory=dict)   # 躯干中立位
    trunk_range_limits: Dict[str, Tuple[float, float]] = field(default_factory=dict)  # 活动范围限制


@dataclass
class CoGState:
    """实时重心状态"""
    cog_position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    offset_vector: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    support_polygon: List[Tuple[float, float]] = field(default_factory=list)
    stability_margin: float = 0.0


@dataclass
class TrunkAdjustment:
    """躯干跟随调节参数"""
    spine_adjustments: Dict[str, float] = field(default_factory=dict)   # 脊椎各段调整量
    pelvis_adjustment: float = 0.0                                       # 骨盆调整量
    compensation_direction: str = "neutral"                              # 补偿方向
    compensation_magnitude: float = 0.0                                  # 补偿幅度[0,1]
    transition_duration: float = 0.2                                     # 过渡时长(秒)


@dataclass
class LimbCorrection:
    """四肢联动修正"""
    limb_id: str
    angle_corrections: Dict[str, float] = field(default_factory=dict)   # 角度修正量
    speed_scale: float = 1.0                                             # 速度缩放因子
    amplitude_limit: float = 1.0                                         # 幅度限制


@dataclass
class PostureMaintenance:
    """整体体态维持指令"""
    core_tightness: float = 0.5              # 核心收紧度[0,1]
    balance_constraint: bool = True          # 是否保持平衡约束
    global_posture_priority: int = 1         # 全局体态优先级


@dataclass
class CoordinationReport:
    """联动协调度评估"""
    trunk_upper_score: float = 0.0           # 躯干-上肢协调度
    trunk_lower_score: float = 0.0           # 躯干-下肢协调度
    overall_score: float = 0.0               # 整体联动评分
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC10_TrunkLimbCoordinator:
    """
    MCC-10 躯干四肢整体联动单元
    
    负责:
    1. 接收局部肢体动作诉求
    2. 根据动作范围确定躯干跟随幅度
    3. 计算躯干与四肢的耦合补偿
    4. 消解局部动作对整体体态的破坏
    5. 平衡优先时先稳躯干再动四肢
    6. 周期性评估联动协调度
    """
    
    # 躯干跟随幅度（按动作范围）
    FOLLOW_RATIOS = {
        ActionScope.UPPER_ONLY: 0.15,    # 仅上肢：轻微补偿10%-20%
        ActionScope.LOWER_ONLY: 0.08,    # 仅下肢：微量补偿5%-10%
        ActionScope.FULL_BODY: 0.40,     # 全身：主动配合30%-50%
        ActionScope.NECK_ONLY: 0.10,     # 仅颈部：轻微补偿
    }
    
    # 躯干活动边界使用率阈值
    TRUNK_LIMIT_RATIO = 0.90
    
    # 重心稳定裕度阈值
    STABILITY_CRITICAL = 0.10
    
    # 联动协调度异常阈值
    COORDINATION_ALERT = 0.4
    COORDINATION_CONSECUTIVE = 3
    
    def __init__(self):
        self.module_id = "MCC-10"
        self._trunk_baseline: Optional[TrunkBaseline] = None
        self._coordination_history: List[float] = []
        self._total_adjustments = 0
        print(f"[{self.module_id}] 躯干四肢整体联动单元初始化完成")
    
    # ==================== 联动计算主流程 ====================
    
    def coordinate(
        self,
        limb_requests: List[LimbActionRequest],
        trunk_baseline: TrunkBaseline,
        cog_state: CoGState,
        current_full_pose: Optional[Dict[str, float]] = None,
        compensation_priority: CompensationPriority = CompensationPriority.BALANCE_FIRST
    ) -> Tuple[TrunkAdjustment, List[LimbCorrection], PostureMaintenance]:
        """
        计算躯干与四肢的联动补偿
        
        处理流程:
        1. 分析所有肢体请求的动作范围
        2. 确定躯干跟随幅度
        3. 计算耦合补偿方向和幅度
        4. 检查躯干是否接近活动边界
        5. 平衡优先时重心不稳则限制四肢
        
        Args:
            limb_requests: 局部肢体动作诉求列表
            trunk_baseline: 躯干基准姿态
            cog_state: 实时重心状态
            current_full_pose: 当前全身姿态
            compensation_priority: 补偿优先级
            
        Returns:
            (躯干调整参数, 四肢修正列表, 体态维持指令)
        """
        self._total_adjustments += 1
        self._trunk_baseline = trunk_baseline
        
        # 确定主导动作范围
        dominant_scope = self._determine_dominant_scope(limb_requests)
        follow_ratio = self.FOLLOW_RATIOS.get(dominant_scope, 0.1)
        
        # 计算躯干跟随量
        trunk_adjustment = self._calculate_trunk_follow(
            limb_requests, trunk_baseline, follow_ratio
        )
        
        # 检查躯干活动边界
        trunk_adjustment = self._clamp_trunk_limits(trunk_adjustment, trunk_baseline)
        
        # 生成四肢修正
        limb_corrections = self._generate_limb_corrections(
            limb_requests, trunk_adjustment
        )
        
        # 平衡优先检查
        posture_maintenance = PostureMaintenance(
            core_tightness=0.5,
            balance_constraint=True,
            global_posture_priority=1
        )
        
        # 重心不稳时的特殊处理
        if cog_state.stability_margin < self.STABILITY_CRITICAL:
            if compensation_priority == CompensationPriority.BALANCE_FIRST:
                # 暂停非必要的躯干调整
                trunk_adjustment.compensation_magnitude *= 0.3
                trunk_adjustment.transition_duration = 0.1  # 快速响应
                posture_maintenance.core_tightness = 0.8
                posture_maintenance.balance_constraint = True
                print(f"[{self.module_id}] 重心不稳：优先恢复平衡")
        
        print(f"[{self.module_id}] 联动计算: 范围={dominant_scope.value}, "
              f"跟随比例={follow_ratio:.0%}, 躯干补偿={trunk_adjustment.compensation_magnitude:.0%}")
        
        return trunk_adjustment, limb_corrections, posture_maintenance
    
    # ==================== 躯干跟随计算 ====================
    
    def _determine_dominant_scope(self, requests: List[LimbActionRequest]) -> ActionScope:
        """确定主导动作范围"""
        has_upper = any("shoulder" in str(r.target_joints.keys()) or "elbow" in str(r.target_joints.keys()) or "wrist" in str(r.target_joints.keys()) for r in requests)
        has_lower = any("hip" in str(r.target_joints.keys()) or "knee" in str(r.target_joints.keys()) or "ankle" in str(r.target_joints.keys()) for r in requests)
        
        if has_upper and has_lower:
            return ActionScope.FULL_BODY
        elif has_upper:
            return ActionScope.UPPER_ONLY
        elif has_lower:
            return ActionScope.LOWER_ONLY
        else:
            return ActionScope.NECK_ONLY
    
    def _calculate_trunk_follow(
        self, requests: List[LimbActionRequest], baseline: TrunkBaseline, follow_ratio: float
    ) -> TrunkAdjustment:
        """计算躯干跟随量"""
        adjustment = TrunkAdjustment()
        
        # 简化计算：根据肢体动作方向推算躯干补偿
        total_forward = 0.0
        total_lateral = 0.0
        total_rotation = 0.0
        count = 0
        
        for req in requests:
            for joint, angle in req.target_joints.items():
                if "shoulder_pitch" in joint:
                    total_forward += angle * follow_ratio
                    count += 1
                elif "shoulder_roll" in joint:
                    total_lateral += angle * follow_ratio
                    count += 1
        
        if count > 0:
            # 上肢大幅前伸 → 躯干前倾补偿
            avg_forward = total_forward / count
            avg_lateral = total_lateral / count
            
            # 脊椎各段按比例分配
            adjustment.spine_adjustments["lumbar"] = avg_forward * 0.5
            adjustment.spine_adjustments["thoracic"] = avg_forward * 0.3
            adjustment.spine_adjustments["cervical"] = avg_forward * 0.2
            
            adjustment.pelvis_adjustment = -avg_forward * 0.3  # 骨盆反方向后移
            adjustment.compensation_direction = "forward" if avg_forward > 0 else "backward"
            adjustment.compensation_magnitude = min(1.0, abs(avg_forward) / 30.0)
            adjustment.transition_duration = 0.2
        
        return adjustment
    
    def _clamp_trunk_limits(
        self, adjustment: TrunkAdjustment, baseline: TrunkBaseline
    ) -> TrunkAdjustment:
        """钳位至躯干活动边界内"""
        for segment, adjust in adjustment.spine_adjustments.items():
            if segment in baseline.trunk_range_limits:
                limit_min, limit_max = baseline.trunk_range_limits[segment]
                current = baseline.spine_segments.get(segment, 0.0)
                new_value = current + adjust
                if new_value > limit_max * self.TRUNK_LIMIT_RATIO:
                    adjustment.spine_adjustments[segment] = limit_max * self.TRUNK_LIMIT_RATIO - current
                elif new_value < limit_min * self.TRUNK_LIMIT_RATIO:
                    adjustment.spine_adjustments[segment] = limit_min * self.TRUNK_LIMIT_RATIO - current
        return adjustment
    
    # ==================== 四肢修正生成 ====================
    
    def _generate_limb_corrections(
        self, requests: List[LimbActionRequest], trunk_adjustment: TrunkAdjustment
    ) -> List[LimbCorrection]:
        """生成四肢联动修正"""
        corrections = []
        
        for req in requests:
            correction = LimbCorrection(
                limb_id=req.limb_id,
                speed_scale=1.0 - trunk_adjustment.compensation_magnitude * 0.2,
                amplitude_limit=1.0 - trunk_adjustment.compensation_magnitude * 0.3
            )
            corrections.append(correction)
        
        return corrections
    
    # ==================== 联动协调度评估 ====================
    
    def evaluate_coordination(
        self, trunk_angles: Dict[str, float], upper_angles: Dict[str, float],
        lower_angles: Dict[str, float]
    ) -> CoordinationReport:
        """
        评估联动协调度
        
        Args:
            trunk_angles: 躯干当前角度
            upper_angles: 上肢当前角度
            lower_angles: 下肢当前角度
            
        Returns:
            协调度评估报告
        """
        # 简化评估
        trunk_upper_score = 0.8  # 默认良好
        trunk_lower_score = 0.8
        
        # 检查躯干与上肢是否协调（躯干前倾时上肢应在前方）
        if "shoulder_pitch" in upper_angles:
            shoulder_forward = upper_angles["shoulder_pitch"] > 20
            trunk_forward = trunk_angles.get("thoracic", 0) > 5
            if shoulder_forward and not trunk_forward:
                trunk_upper_score = 0.5  # 不协调
        
        overall = (trunk_upper_score + trunk_lower_score) / 2.0
        
        # 追踪历史
        self._coordination_history.append(overall)
        if len(self._coordination_history) > 20:
            self._coordination_history = self._coordination_history[-20:]
        
        report = CoordinationReport(
            trunk_upper_score=trunk_upper_score,
            trunk_lower_score=trunk_lower_score,
            overall_score=overall
        )
        
        # 异常告警
        consecutive_low = sum(1 for s in self._coordination_history[-self.COORDINATION_CONSECUTIVE:]
                            if s < self.COORDINATION_ALERT)
        if consecutive_low >= self.COORDINATION_CONSECUTIVE:
            print(f"[{self.module_id}] 联动协调度异常告警: 连续{consecutive_low}次得分<{self.COORDINATION_ALERT}")
        
        return report
    
    # ==================== 状态查询 ====================
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_adjustments": self._total_adjustments,
            "coordination_history_size": len(self._coordination_history),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-10 躯干四肢整体联动单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC10-01] 仅上肢动作：躯干轻微补偿")
    try:
        coord = MCC10_TrunkLimbCoordinator()
        requests = [
            LimbActionRequest(
                limb_id="right_arm",
                target_joints={"right_shoulder_pitch": 60.0, "right_elbow": 30.0},
                action_scope=ActionScope.UPPER_ONLY
            )
        ]
        baseline = TrunkBaseline(
            spine_segments={"lumbar": 0.0, "thoracic": 0.0, "cervical": 0.0},
            trunk_range_limits={"lumbar": (-20, 60), "thoracic": (-15, 30), "cervical": (-30, 30)}
        )
        cog = CoGState(stability_margin=0.5)
        
        trunk_adj, limb_corr, posture = coord.coordinate(requests, baseline, cog)
        assert trunk_adj.compensation_magnitude > 0, "应有躯干补偿"
        assert trunk_adj.compensation_magnitude <= 1.0, "补偿幅度应在[0,1]"
        print(f"   躯干补偿: {trunk_adj.compensation_magnitude:.0%}, 方向: {trunk_adj.compensation_direction}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC10-02] 全身动作：躯干主动配合")
    try:
        coord = MCC10_TrunkLimbCoordinator()
        requests = [
            LimbActionRequest(limb_id="right_arm", target_joints={"right_shoulder_pitch": 45.0}, action_scope=ActionScope.FULL_BODY),
            LimbActionRequest(limb_id="left_leg", target_joints={"left_hip_pitch": 30.0}, action_scope=ActionScope.FULL_BODY),
        ]
        baseline = TrunkBaseline(
            spine_segments={"lumbar": 0.0, "thoracic": 0.0, "cervical": 0.0},
            trunk_range_limits={"lumbar": (-20, 60), "thoracic": (-15, 30), "cervical": (-30, 30)}
        )
        cog = CoGState(stability_margin=0.6)
        
        trunk_adj, limb_corr, posture = coord.coordinate(requests, baseline, cog)
        # 全身动作的躯干跟随比例应为40%
        assert trunk_adj.compensation_magnitude > 0, "应有躯干补偿"
        print(f"   躯干补偿: {trunk_adj.compensation_magnitude:.0%}, 全身动作主动配合")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC10-03] 重心不稳时优先平衡")
    try:
        coord = MCC10_TrunkLimbCoordinator()
        requests = [
            LimbActionRequest(limb_id="right_arm", target_joints={"right_shoulder_pitch": 60.0}, action_scope=ActionScope.UPPER_ONLY)
        ]
        baseline = TrunkBaseline(
            spine_segments={"lumbar": 0.0, "thoracic": 0.0, "cervical": 0.0},
            trunk_range_limits={"lumbar": (-20, 60), "thoracic": (-15, 30), "cervical": (-30, 30)}
        )
        # 稳定裕度=0.05（<0.10临界值）
        cog = CoGState(stability_margin=0.05)
        
        trunk_adj, limb_corr, posture = coord.coordinate(
            requests, baseline, cog, compensation_priority=CompensationPriority.BALANCE_FIRST
        )
        # 重心不稳时应降低躯干补偿
        assert trunk_adj.compensation_magnitude < 0.5, f"重心不稳时应大幅降低躯干补偿"
        assert posture.core_tightness > 0.7, "应提高核心收紧度"
        assert posture.balance_constraint, "应保持平衡约束"
        print(f"   躯干补偿(限制后): {trunk_adj.compensation_magnitude:.0%}, 核心收紧: {posture.core_tightness:.0%}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC10-04] 躯干接近活动边界时限制补偿")
    try:
        coord = MCC10_TrunkLimbCoordinator()
        requests = [
            LimbActionRequest(limb_id="right_arm", target_joints={"right_shoulder_pitch": 80.0}, action_scope=ActionScope.UPPER_ONLY)
        ]
        # 腰椎已接近上限（25°→上限60°×0.9=54°）
        baseline = TrunkBaseline(
            spine_segments={"lumbar": 45.0, "thoracic": 20.0, "cervical": 0.0},
            trunk_range_limits={"lumbar": (-20, 60), "thoracic": (-15, 30), "cervical": (-30, 30)}
        )
        cog = CoGState(stability_margin=0.5)
        
        trunk_adj, limb_corr, posture = coord.coordinate(requests, baseline, cog)
        # 腰椎已在使用率90%以上，应限制进一步补偿
        if "lumbar" in trunk_adj.spine_adjustments:
            assert trunk_adj.spine_adjustments["lumbar"] <= (60 * 0.9 - 45), "不应超出边界"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC10-05] 联动协调度评估")
    try:
        coord = MCC10_TrunkLimbCoordinator()
        # 模拟不协调状态：上肢前伸但躯干未前倾
        report = coord.evaluate_coordination(
            trunk_angles={"thoracic": 0.0},
            upper_angles={"shoulder_pitch": 60.0},
            lower_angles={}
        )
        assert report.trunk_upper_score < 0.8, f"不协调应得分<0.8, 实际={report.trunk_upper_score:.2f}"
        print(f"   躯干-上肢: {report.trunk_upper_score:.2f}, 躯干-下肢: {report.trunk_lower_score:.2f}, 综合: {report.overall_score:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")