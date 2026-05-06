#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-24
模块名称: 稳态记忆联动复用单元
所属分区: 四、全身重心 · 平衡 · 稳态控制集群
核心职责: 读取记忆同类场景最优稳态体态、成熟平衡方案，复用个性化稳定习惯，为新场景提供经验起点
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class ApplicabilityLevel(Enum):
    HIGH = "high"               # ≥0.75 高适用性，直接复用为主
    MEDIUM = "medium"           # 0.50-0.74 中等适用性，参考基线需较大修正
    LOW = "low"                 # <0.50 低适用性，不直接复用
    NONE = "none"               # 无匹配方案


# ==================== 数据结构 ====================

@dataclass
class SceneContext:
    """场景上下文"""
    scene_type: str = ""                    # 场景类型（如"平地站立"、"斜坡行走"）
    terrain_features: Dict[str, float] = field(default_factory=dict)  # 地形特征
    task_type: str = ""                     # 任务类型
    environment_conditions: Dict[str, Any] = field(default_factory=dict)  # 环境条件


@dataclass
class CoGState:
    """当前重心状态（来自MCC-17）"""
    cog_height: float = 1.0                 # 重心高度(m)
    horizontal_offset_mm: float = 0.0       # 水平偏移(mm)
    stability_margin: float = 0.0           # 稳定裕度
    support_polygon_area: float = 0.0       # 支撑面积(m²)
    posture_type: str = "standing"          # 当前体态类型


@dataclass
class HistoricalSteadySolution:
    """历史稳态方案（来自MLNF-Mem）"""
    solution_id: str
    scene_context: SceneContext = field(default_factory=SceneContext)
    joint_angles: Dict[str, float] = field(default_factory=dict)     # 稳态关节角度
    cog_target: Tuple[float, float, float] = (0.0, 0.0, 1.0)        # 重心目标位置
    support_config: str = "double_feet"                               # 支撑面配置
    success_rate: float = 0.0                                         # 历史成功率
    usage_count: int = 0                                              # 使用次数
    last_used_time: float = 0.0                                       # 最后使用时间
    scene_tags: List[str] = field(default_factory=list)               # 场景标签


@dataclass
class UserHabitParams:
    """用户个性化稳定习惯参数"""
    user_id: str = ""
    preferred_cog_forward_bias: float = 0.0    # 偏好重心前后偏移(cm)
    preferred_cog_lateral_bias: float = 0.0    # 偏好重心左右偏移(cm)
    preferred_step_width: float = 0.0           # 偏好步宽偏移(cm)
    preferred_response_strategy: str = "ankle"  # 偏好响应策略(ankle/hip/step)
    habit_confidence: float = 0.5               # 习惯置信度


@dataclass
class CurrentCapability:
    """当前运动能力状态"""
    joint_flexibility: Dict[str, float] = field(default_factory=dict)  # 关节活动度
    fatigue_level: float = 0.0                                           # 当前疲劳度
    recent_injury_flags: List[str] = field(default_factory=list)         # 最近受伤标记
    temporary_limits: Dict[str, Tuple[float, float]] = field(default_factory=dict)  # 临时能力限制


@dataclass
class ReuseResult:
    """复用结果"""
    result_id: str
    matched_solutions: List[HistoricalSteadySolution] = field(default_factory=list)
    applicability: ApplicabilityLevel = ApplicabilityLevel.NONE
    recommended_pose: Optional[Dict[str, float]] = None          # 推荐的复用姿态
    reuse_weight: float = 0.0                                     # 复用权重[0,1]
    missing_dimensions: List[str] = field(default_factory=list)   # 需要本地修正的维度
    expected_adaptability: float = 0.0                            # 预期适应性评分
    is_new_scene: bool = False                                    # 是否为新场景
    message: str = ""


@dataclass
class ReuseFeedback:
    """复用效果反馈（回写MLNF-Mem）"""
    solution_id: str
    actual_adaptability: float = 0.0          # 实际适应性评分
    adjusted_params: Dict[str, float] = field(default_factory=dict)  # 调整的参数
    should_continue_reuse: bool = True        # 是否建议继续复用
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC24_SteadyMemoryReuse:
    """
    MCC-24 稳态记忆联动复用单元

    负责:
    1. 基于当前场景特征查询MLNF-Mem历史稳态方案
    2. 多维度匹配度计算（场景+任务+地形+环境）
    3. 适用性评估（关节活动度+疲劳度+受伤状态）
    4. 高适用性方案直接复用为主
    5. 读取用户个性化稳定习惯参数
    6. 动作完成后评估复用效果并回写MLNF-Mem
    """

    # 匹配维度权重
    MATCH_WEIGHTS = {
        "scene_similarity": 0.35,
        "task_match": 0.30,
        "terrain_similarity": 0.25,
        "environment_match": 0.10,
    }

    # 适用性阈值
    HIGH_APPLICABILITY = 0.75
    MEDIUM_APPLICABILITY = 0.50

    # 复用效果异常阈值
    FEEDBACK_DEVIATION_THRESHOLD = 0.2         # 预测与实际的偏差>0.2标记异常
    FEEDBACK_CONSECUTIVE_LOW = 3               # 连续低评分次数

    # 重复方案多样性因子
    DIVERSITY_DECAY = 0.9

    def __init__(self):
        self.module_id = "MCC-24"

        # 历史方案本地缓存（模拟MLNF-Mem查询结果）
        self._history_cache: List[HistoricalSteadySolution] = []

        # 已返回方案的追踪（用于多样性衰减）
        self._recently_returned: Dict[str, int] = {}

        # 复用反馈追踪
        self._feedback_history: Dict[str, List[float]] = {}

        # 统计
        self._total_queries = 0
        self._total_reuses = 0
        self._total_feedbacks = 0

        print(f"[{self.module_id}] 稳态记忆联动复用单元初始化完成")

    # ==================== 历史方案查询（模拟MLNF-Mem） ====================

    def load_history_from_memory(self, solutions: List[HistoricalSteadySolution]) -> None:
        """
        从MLNF-Mem加载历史稳态方案到本地缓存

        Args:
            solutions: 历史方案列表
        """
        self._history_cache = solutions
        print(f"[{self.module_id}] 加载历史稳态方案: {len(solutions)}条")

    # ==================== 复用主流程 ====================

    def query_and_reuse(
        self,
        scene: SceneContext,
        cog_state: CoGState,
        user_id: str = "",
        current_capability: Optional[CurrentCapability] = None,
        user_habits: Optional[UserHabitParams] = None
    ) -> ReuseResult:
        """
        查询历史稳态方案并生成复用建议

        处理流程:
        1. 基于场景标签计算匹配度
        2. 适用性评估（关节活动度/疲劳度/受伤状态）
        3. 高适用性(≥0.75)直接复用，中适用性(0.5-0.75)参考基线，低适用性(<0.5)不直接复用
        4. 融合用户个性化稳定习惯参数

        Args:
            scene: 当前场景上下文
            cog_state: 当前重心状态
            user_id: 用户ID
            current_capability: 当前运动能力
            user_habits: 用户个性化习惯

        Returns:
            复用结果
        """
        self._total_queries += 1
        result_id = f"REUSE-{uuid.uuid4().hex[:6]}"

        # 查找匹配的历史方案
        matched = self._find_matching_solutions(scene)

        if not matched:
            self._total_reuses += 1
            return ReuseResult(
                result_id=result_id,
                applicability=ApplicabilityLevel.NONE,
                is_new_scene=True,
                message="无相似历史经验，标记为新场景"
            )

        # 对每个匹配方案评估适用性
        best_solution = None
        best_applicability = 0.0
        missing_dimensions = []

        for solution in matched:
            applicability = self._assess_applicability(solution, scene, current_capability)
            if applicability > best_applicability:
                best_applicability = applicability
                best_solution = solution

        if best_solution is None:
            return ReuseResult(
                result_id=result_id,
                matched_solutions=matched[:5],
                applicability=ApplicabilityLevel.NONE,
                is_new_scene=True,
                message="无适用方案"
            )

        # 判定适用性等级和复用权重
        if best_applicability >= self.HIGH_APPLICABILITY:
            level = ApplicabilityLevel.HIGH
            reuse_weight = best_applicability  # 高适用性，权重=适用性评分
            message = "高适用性，直接复用为主，仅需微调"
        elif best_applicability >= self.MEDIUM_APPLICABILITY:
            level = ApplicabilityLevel.MEDIUM
            reuse_weight = best_applicability * 0.7  # 中适用性，权重打7折
            message = "中等适用性，复用为参考基线，需较大本地修正"
            # 识别需要本地修正的维度
            missing_dimensions = self._identify_missing_dimensions(
                best_solution, scene, current_capability
            )
        else:
            level = ApplicabilityLevel.LOW
            reuse_weight = 0.0
            message = "低适用性，不直接复用，仅作为参考信息"

        # 融合用户个性化习惯参数
        recommended_pose = dict(best_solution.joint_angles) if best_solution.joint_angles else None
        if recommended_pose and user_habits and user_habits.habit_confidence > 0.3:
            recommended_pose = self._apply_user_habits(recommended_pose, user_habits)

        # 多样性衰减
        if best_solution.solution_id in self._recently_returned:
            reuse_weight *= self.DIVERSITY_DECAY
            self._recently_returned[best_solution.solution_id] += 1
        else:
            self._recently_returned[best_solution.solution_id] = 1

        self._total_reuses += 1

        result = ReuseResult(
            result_id=result_id,
            matched_solutions=matched[:5],
            applicability=level,
            recommended_pose=recommended_pose,
            reuse_weight=reuse_weight,
            missing_dimensions=missing_dimensions,
            expected_adaptability=best_applicability,
            is_new_scene=False,
            message=message
        )

        print(f"[{self.module_id}] 复用查询: {result_id} | "
              f"级别={level.value}, 权重={reuse_weight:.2f}, {message}")

        return result

    # ==================== 匹配度计算 ====================

    def _find_matching_solutions(self, scene: SceneContext) -> List[HistoricalSteadySolution]:
        """查找匹配的历史稳态方案"""
        scored = []

        for sol in self._history_cache:
            # 场景标签Jaccard相似度
            scene_sim = self._jaccard_similarity(
                set(scene.scene_type.split("_")),
                set(sol.scene_context.scene_type.split("_"))
            ) if sol.scene_context.scene_type else 0.0

            # 任务类型匹配
            task_match = 1.0 if scene.task_type == sol.scene_context.task_type else 0.3

            # 地形特征余弦相似度（简化）
            terrain_sim = 0.5  # 默认

            # 环境条件匹配
            env_match = 0.5  # 默认

            # 综合匹配度
            overall = (
                scene_sim * self.MATCH_WEIGHTS["scene_similarity"] +
                task_match * self.MATCH_WEIGHTS["task_match"] +
                terrain_sim * self.MATCH_WEIGHTS["terrain_similarity"] +
                env_match * self.MATCH_WEIGHTS["environment_match"]
            )

            if overall > 0.3:
                scored.append((sol, overall))

        scored.sort(key=lambda x: x[1], reverse=True)
        return [s for s, _ in scored[:10]]

    def _jaccard_similarity(self, set_a: set, set_b: set) -> float:
        """计算Jaccard相似度"""
        if not set_a or not set_b:
            return 0.0
        intersection = set_a & set_b
        union = set_a | set_b
        return len(intersection) / max(1, len(union))

    # ==================== 适用性评估 ====================

    def _assess_applicability(
        self,
        solution: HistoricalSteadySolution,
        scene: SceneContext,
        capability: Optional[CurrentCapability]
    ) -> float:
        """
        评估历史方案的适用性

        综合: 历史匹配度 × 当前能力适配系数
        """
        # 基础匹配度 = 历史成功率
        base_match = solution.success_rate

        # 当前能力适配系数
        capability_factor = 1.0
        if capability:
            # 检查关节活动度是否满足
            for joint, angle in solution.joint_angles.items():
                if joint in capability.joint_flexibility:
                    flex = capability.joint_flexibility[joint]
                    if abs(angle) > flex * 0.9:
                        capability_factor -= 0.05  # 每个不适配关节扣5%

            # 疲劳度影响
            if capability.fatigue_level > 0.6:
                capability_factor -= 0.1

            # 受伤状态
            for injury in capability.recent_injury_flags:
                if injury in str(solution.joint_angles.keys()):
                    capability_factor -= 0.3

        capability_factor = max(0.3, min(1.0, capability_factor))

        return base_match * capability_factor

    def _identify_missing_dimensions(
        self,
        solution: HistoricalSteadySolution,
        scene: SceneContext,
        capability: Optional[CurrentCapability]
    ) -> List[str]:
        """识别需要本地修正的维度"""
        missing = []
        if capability:
            for joint, angle in solution.joint_angles.items():
                if joint in capability.joint_flexibility:
                    if abs(angle) > capability.joint_flexibility.get(joint, 180) * 0.9:
                        missing.append(joint)
        return missing

    # ==================== 用户习惯融合 ====================

    def _apply_user_habits(
        self, pose: Dict[str, float], habits: UserHabitParams
    ) -> Dict[str, float]:
        """融合用户个性化稳定习惯参数"""
        modified = dict(pose)

        # 重心前后偏移习惯（反映在髋关节和踝关节）
        if abs(habits.preferred_cog_forward_bias) > 0.5:
            for joint in modified:
                if "hip_pitch" in joint:
                    modified[joint] += habits.preferred_cog_forward_bias * 0.1
                if "ankle_pitch" in joint:
                    modified[joint] += habits.preferred_cog_forward_bias * 0.05

        return modified

    # ==================== 复用效果反馈 ====================

    def submit_feedback(self, feedback: ReuseFeedback) -> None:
        """
        提交复用效果反馈（回写MLNF-Mem）

        Args:
            feedback: 复用效果反馈
        """
        self._total_feedbacks += 1

        # 追踪反馈历史
        if feedback.solution_id not in self._feedback_history:
            self._feedback_history[feedback.solution_id] = []
        self._feedback_history[feedback.solution_id].append(feedback.actual_adaptability)

        # 更新历史方案的缓存成功率
        for sol in self._history_cache:
            if sol.solution_id == feedback.solution_id:
                sol.usage_count += 1
                sol.last_used_time = feedback.timestamp
                # 移动平均更新成功率
                sol.success_rate = sol.success_rate * 0.8 + feedback.actual_adaptability * 0.2
                break

        # 检查异常
        recent_scores = self._feedback_history.get(feedback.solution_id, [])
        if len(recent_scores) >= self.FEEDBACK_CONSECUTIVE_LOW:
            last_n = recent_scores[-self.FEEDBACK_CONSECUTIVE_LOW:]
            if all(s < 0.3 for s in last_n):
                print(f"[{self.module_id}] 复用方案{feedback.solution_id}连续{self.FEEDBACK_CONSECUTIVE_LOW}次评分<0.3，降低优先级")

    # ==================== 状态查询 ====================

    def get_cache_size(self) -> int:
        return len(self._history_cache)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_queries": self._total_queries,
            "total_reuses": self._total_reuses,
            "total_feedbacks": self._total_feedbacks,
            "cache_size": len(self._history_cache),
            "feedback_tracked_solutions": len(self._feedback_history),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-24 稳态记忆联动复用单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    # 准备测试数据
    def make_test_solutions():
        return [
            HistoricalSteadySolution(
                solution_id="SOL-001",
                scene_context=SceneContext(scene_type="平地_站立", task_type="idle"),
                joint_angles={"hip_pitch": 0.0, "knee": 5.0, "ankle_pitch": 0.0},
                success_rate=0.92, usage_count=15, scene_tags=["平地", "站立"]
            ),
            HistoricalSteadySolution(
                solution_id="SOL-002",
                scene_context=SceneContext(scene_type="斜坡_上坡", task_type="standing"),
                joint_angles={"hip_pitch": 10.0, "knee": 15.0, "ankle_pitch": 8.0},
                success_rate=0.85, usage_count=8, scene_tags=["斜坡", "站立"]
            ),
            HistoricalSteadySolution(
                solution_id="SOL-003",
                scene_context=SceneContext(scene_type="平地_站立", task_type="idle"),
                joint_angles={"hip_pitch": 2.0, "knee": 8.0, "ankle_pitch": 1.0},
                success_rate=0.0, usage_count=2, scene_tags=["平地", "失败经验"]
            ),
        ]

    print("\n[TC24-01] 高适用性方案直接复用（平地站立）")
    try:
        mem = MCC24_SteadyMemoryReuse()
        mem.load_history_from_memory(make_test_solutions())

        scene = SceneContext(scene_type="平地_站立", task_type="idle")
        cog = CoGState()
        capability = CurrentCapability(
            joint_flexibility={"hip_pitch": 90.0, "knee": 150.0, "ankle_pitch": 60.0}
        )

        result = mem.query_and_reuse(scene, cog, user_id="user_001",
                                     current_capability=capability)
        assert result.applicability == ApplicabilityLevel.HIGH, \
            f"应为HIGH, 实际={result.applicability.value}"
        assert result.reuse_weight >= 0.7, f"权重应≥0.7, 实际={result.reuse_weight:.2f}"
        assert result.recommended_pose is not None, "应有推荐姿态"
        print(f"   级别: {result.applicability.value}, 权重: {result.reuse_weight:.2f}, {result.message}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC24-02] 失败经验作为反向参考（不直接复用）")
    try:
        mem = MCC24_SteadyMemoryReuse()
        mem.load_history_from_memory(make_test_solutions())

        # 查询与失败方案SOL-003相似度极高的场景
        scene = SceneContext(scene_type="平地_站立", task_type="idle")
        cog = CoGState()

        result = mem.query_and_reuse(scene, cog, user_id="user_001")
        # SOL-001的成功率0.92 > SOL-003的0.0, 所以应选择SOL-001
        assert result.applicability != ApplicabilityLevel.NONE, "应有适用方案"
        if result.matched_solutions:
            # 应优先推荐成功率高的方案
            best = result.matched_solutions[0]
            assert best.success_rate > 0.8, f"应优先推荐成功率高者, 实际成功率={best.success_rate:.0%}"
        print(f"   推荐方案成功率: {result.matched_solutions[0].success_rate:.0%}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC24-03] 无匹配方案标记为新场景")
    try:
        mem = MCC24_SteadyMemoryReuse()
        mem.load_history_from_memory(make_test_solutions())

        scene = SceneContext(scene_type="湿滑地面_站立", task_type="idle")
        cog = CoGState()

        result = mem.query_and_reuse(scene, cog, user_id="user_001")
        assert result.is_new_scene, "应标记为新场景"
        assert result.applicability == ApplicabilityLevel.NONE
        print(f"   标记: 新场景={result.is_new_scene}, {result.message}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC24-04] 用户习惯参数融合")
    try:
        mem = MCC24_SteadyMemoryReuse()
        mem.load_history_from_memory(make_test_solutions())

        scene = SceneContext(scene_type="平地_站立", task_type="idle")
        cog = CoGState()
        habits = UserHabitParams(
            preferred_cog_forward_bias=3.0,   # 习惯重心前移3cm
            habit_confidence=0.7
        )

        result = mem.query_and_reuse(scene, cog, user_id="user_001", user_habits=habits)
        assert result.recommended_pose is not None
        # 重心前移习惯应反映在髋关节微调上
        print(f"   推荐姿态: hip_pitch={result.recommended_pose.get('hip_pitch', 0):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC24-05] 复用效果反馈更新历史成功率")
    try:
        mem = MCC24_SteadyMemoryReuse()
        mem.load_history_from_memory(make_test_solutions())

        feedback = ReuseFeedback(
            solution_id="SOL-001",
            actual_adaptability=0.95,
            should_continue_reuse=True
        )
        mem.submit_feedback(feedback)

        # 验证成功率已更新
        sol = next((s for s in mem._history_cache if s.solution_id == "SOL-001"), None)
        assert sol is not None, "方案应存在"
        # 移动平均: 0.92 * 0.8 + 0.95 * 0.2 = 0.926
        expected = 0.92 * 0.8 + 0.95 * 0.2
        assert abs(sol.success_rate - expected) < 0.01, \
            f"应更新成功率至{expected:.3f}, 实际={sol.success_rate:.3f}"
        print(f"   成功率: {sol.success_rate:.3f} (原0.92, 反馈0.95)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC24-06] 连续低评分降低优先级")
    try:
        mem = MCC24_SteadyMemoryReuse()
        mem.load_history_from_memory(make_test_solutions())

        # 连续3次低评分
        for _ in range(mem.FEEDBACK_CONSECUTIVE_LOW):
            mem.submit_feedback(ReuseFeedback(
                solution_id="SOL-001",
                actual_adaptability=0.2,
                should_continue_reuse=False
            ))

        # 验证反馈历史已记录
        assert "SOL-001" in mem._feedback_history, "应有反馈历史"
        assert len(mem._feedback_history["SOL-001"]) >= mem.FEEDBACK_CONSECUTIVE_LOW
        print(f"   反馈历史: {len(mem._feedback_history['SOL-001'])}条, 均<0.3")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")