#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-04
模块名称: 运动意图标准化适配单元
所属分区: 二、ECC意图接收 · 运动意图转化层
核心职责: 将ECC抽象行为意图、社交姿态、动作目标翻译为小脑可解析的结构化运动诉求
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class IntentType(Enum):
    OPERATE = "operate"           # 操作意图（抓取/放置/按压等）
    MOVE = "move"                 # 移动意图（行走/转向）
    SOCIAL = "social"             # 社交意图（礼仪/姿态表达）
    EMERGENCY = "emergency"       # 紧急意图（急停/避险）


class ActionPriority(Enum):
    P0_EMERGENCY = 0
    P1_HIGH = 1
    P2_NORMAL = 2
    P3_LOW = 3


# ==================== 数据结构 ====================

@dataclass
class ECCIntent:
    """ECC下发的抽象行为意图"""
    intent_id: str
    intent_type: IntentType
    action_desc: str = ""                     # "拿杯子"、"礼貌问候"
    target_object: str = ""
    target_position: Optional[Tuple[float, float, float]] = None
    expected_result: str = ""
    priority: ActionPriority = ActionPriority.P2_NORMAL
    time_constraint: Optional[float] = None    # 期望完成时间(秒)
    safety_labels: List[str] = field(default_factory=list)
    social_params: Dict[str, Any] = field(default_factory=dict)  # 社交场景参数
    emotion_params: Dict[str, Any] = field(default_factory=dict)  # 情绪联动参数
    timestamp: float = field(default_factory=time.time)


@dataclass
class StandardMotionGoal:
    """标准化运动目标定义"""
    goal_id: str
    goal_type: str = ""                        # 操作类型标记
    end_effector_pose: Optional[Dict[str, Any]] = None  # 末端目标位姿
    force_level: float = 0.5                   # 力度等级[0,1]
    speed_level: float = 0.5                   # 速度等级[0,1]
    precision_level: float = 0.5               # 精度要求[0,1]
    priority: ActionPriority = ActionPriority.P2_NORMAL
    expected_duration: float = 2.0             # 期望完成时间(秒)
    limb_constraints: Dict[str, Any] = field(default_factory=dict)  # 肢体执行约束
    style_modifiers: Dict[str, float] = field(default_factory=dict)  # 风格微调参数
    message: str = ""


@dataclass
class IntentParseError:
    """意图解析异常报告"""
    original_intent_id: str
    error_reason: str = ""
    suggestion: str = ""
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC04_IntentAdapter:
    """
    MCC-04 运动意图标准化适配单元
    
    负责:
    1. 接收ECC抽象行为意图
    2. 将语义意图翻译为小脑运动目标
    3. 解析目标对象位置（若缺失则查询世界模型）
    4. 融合社交姿态和情绪体态参数
    5. 附加安全约束和肢体执行限制
    6. 设定动作优先级标记
    """
    
    # 意图解析超时(秒)
    POSITION_QUERY_TIMEOUT = 0.5
    
    # 连续解析失败阈值
    MAX_PARSE_FAILURES = 3
    
    def __init__(self):
        self.module_id = "MCC-04"
        
        # 解析统计
        self._total_parsed = 0
        self._total_failed = 0
        self._consecutive_failures = 0
        
        # 当前活跃的标准化目标（用于中断/抢占管理）
        self._active_goals: Dict[str, StandardMotionGoal] = {}
        
        print(f"[{self.module_id}] 运动意图标准化适配单元初始化完成")
    
    # ==================== 意图解析 ====================
    
    def parse_intent(self, intent: ECCIntent) -> Optional[StandardMotionGoal]:
        """
        将ECC抽象意图解析为标准化运动目标
        
        处理流程:
        1. 提取意图类型和动作描述
        2. 翻译为小脑内部结构化参数
        3. 确定末端目标位姿
        4. 融合社交/情绪参数
        5. 附加约束条件
        6. 设定优先级
        
        Args:
            intent: ECC下发的抽象意图
            
        Returns:
            标准化运动目标, 解析失败返回None
        """
        self._total_parsed += 1
        
        # 意图类型映射
        goal_type = self._map_intent_type(intent)
        
        # 力度和速度等级估计
        force_level = self._estimate_force_level(intent)
        speed_level = self._estimate_speed_level(intent)
        precision_level = self._estimate_precision(intent)
        
        # 末端目标位姿
        end_effector_pose = None
        if intent.target_position:
            end_effector_pose = {
                "position": intent.target_position,
                "orientation": (0.0, 0.0, 0.0, 1.0)  # 默认朝向
            }
        elif intent.target_object:
            # 缺少目标位置, 需要查询世界模型
            end_effector_pose = self._query_object_position(intent.target_object)
            if end_effector_pose is None:
                self._total_failed += 1
                self._consecutive_failures += 1
                self._check_failure_threshold(intent.intent_id)
                return None
        
        # 构建标准化目标
        goal = StandardMotionGoal(
            goal_id=f"GOAL-{uuid.uuid4().hex[:8]}",
            goal_type=goal_type,
            end_effector_pose=end_effector_pose,
            force_level=force_level,
            speed_level=speed_level,
            precision_level=precision_level,
            priority=intent.priority,
            expected_duration=intent.time_constraint or 2.0,
            limb_constraints=self._build_limb_constraints(intent),
            style_modifiers=self._build_style_modifiers(intent),
            message=f"解析成功: {intent.action_desc}"
        )
        
        # 社交/情绪参数融合
        if intent.intent_type == IntentType.SOCIAL:
            goal = self._apply_social_params(goal, intent.social_params)
        if intent.emotion_params:
            goal = self._apply_emotion_params(goal, intent.emotion_params)
        
        # 更新状态
        self._active_goals[goal.goal_id] = goal
        self._consecutive_failures = 0
        
        print(f"[{self.module_id}] 意图解析: {intent.action_desc} → {goal.goal_id} "
              f"(F={goal.force_level:.1f}, S={goal.speed_level:.1f}, P={goal.precision_level:.1f})")
        
        return goal
    
    # ==================== 内部参数估计 ====================
    
    def _map_intent_type(self, intent: ECCIntent) -> str:
        """将ECC意图类型映射为小脑内部动作类型标记"""
        if intent.intent_type == IntentType.EMERGENCY:
            return "emergency"
        if intent.intent_type == IntentType.SOCIAL:
            return intent.social_params.get("gesture_type", "social_general")
        if intent.intent_type == IntentType.MOVE:
            return "locomotion"
        # OPERATE
        action_lower = intent.action_desc.lower()
        if any(kw in action_lower for kw in ["抓", "拿", "取", "握", "grasp", "pick"]):
            return "grasp"
        elif any(kw in action_lower for kw in ["放", "置", "place", "put"]):
            return "place"
        elif any(kw in action_lower for kw in ["推", "push"]):
            return "push"
        elif any(kw in action_lower for kw in ["拉", "pull"]):
            return "pull"
        elif any(kw in action_lower for kw in ["按", "press"]):
            return "press"
        else:
            return "operate_general"
    
    def _estimate_force_level(self, intent: ECCIntent) -> float:
        """估计所需力度等级[0,1]"""
        # 根据动作类型和安全标签估计
        base_force = 0.5
        if intent.intent_type == IntentType.SOCIAL:
            return 0.2  # 社交动作力度轻柔
        if intent.intent_type == IntentType.EMERGENCY:
            return 0.9
        if "易碎" in intent.safety_labels or "fragile" in intent.safety_labels:
            return 0.25
        if "重物" in intent.action_desc or "heavy" in intent.action_desc.lower():
            return 0.8
        return base_force
    
    def _estimate_speed_level(self, intent: ECCIntent) -> float:
        """估计所需速度等级[0,1]"""
        if intent.intent_type == IntentType.EMERGENCY:
            return 1.0
        if intent.intent_type == IntentType.SOCIAL:
            # 社交动作速度来自社交参数
            return intent.social_params.get("pace", 0.4)
        if intent.priority == ActionPriority.P1_HIGH:
            return 0.7
        return 0.5
    
    def _estimate_precision(self, intent: ECCIntent) -> float:
        """估计精度要求[0,1]"""
        if intent.intent_type == IntentType.SOCIAL:
            return 0.3
        if "精密" in intent.action_desc or "precise" in intent.action_desc.lower():
            return 0.9
        if any(kw in intent.action_desc for kw in ["插", "穿", "拧"]):
            return 0.85
        return 0.5
    
    def _build_limb_constraints(self, intent: ECCIntent) -> Dict[str, Any]:
        """构建肢体执行约束"""
        constraints = {}
        # 安全约束
        constraints["forbidden_actions"] = intent.safety_labels
        if "易碎" in intent.safety_labels:
            constraints["force_upper_limit"] = 0.3
            constraints["speed_upper_limit"] = 0.4
        # 社交约束
        if intent.intent_type == IntentType.SOCIAL:
            etiquette_level = intent.social_params.get("etiquette_level", "NORMAL")
            if etiquette_level == "HIGH":
                constraints["amplitude_limit"] = 0.6
                constraints["speed_upper_limit"] = 0.4
            
        return constraints
    
    def _build_style_modifiers(self, intent: ECCIntent) -> Dict[str, float]:
        """构建风格微调参数"""
        modifiers = {"force_scale": 1.0, "speed_scale": 1.0, "amplitude_scale": 1.0}
        
        if intent.emotion_params:
            emotion = intent.emotion_params.get("emotion", "neutral")
            intensity = intent.emotion_params.get("intensity", 0.5)
            
            if emotion == "happy":
                modifiers["amplitude_scale"] = 1.0 + 0.15 * intensity
                modifiers["speed_scale"] = 1.0 + 0.1 * intensity
            elif emotion == "sad":
                modifiers["amplitude_scale"] = 1.0 - 0.2 * intensity
                modifiers["speed_scale"] = 1.0 - 0.2 * intensity
            elif emotion == "angry":
                modifiers["force_scale"] = 1.0 + 0.3 * intensity
                modifiers["speed_scale"] = 1.0 + 0.2 * intensity
        
        return modifiers
    
    def _apply_social_params(self, goal: StandardMotionGoal, social_params: Dict[str, Any]) -> StandardMotionGoal:
        """融合社交姿态参数"""
        etiquette = social_params.get("etiquette_level", "NORMAL")
        if etiquette == "HIGH":
            goal.speed_level = min(goal.speed_level, 0.4)
            goal.limb_constraints["social_distance"] = social_params.get("distance", 1.2)
            goal.precision_level = max(goal.precision_level, 0.5)  # 正式场合对动作精度也有要求
        elif etiquette == "LOW":
            goal.speed_level = max(goal.speed_level, 0.6)  # 随意场合可以自然速度
        return goal
    
    def _apply_emotion_params(self, goal: StandardMotionGoal, emotion_params: Dict[str, Any]) -> StandardMotionGoal:
        """融合情绪体态参数"""
        emotion = emotion_params.get("emotion", "neutral")
        intensity = emotion_params.get("intensity", 0.5)
        
        if emotion == "happy":
            goal.style_modifiers["amplitude_scale"] = 1.0 + 0.15 * intensity
            goal.style_modifiers["speed_scale"] = 1.0 + 0.1 * intensity
        elif emotion == "sad":
            goal.style_modifiers["amplitude_scale"] = 1.0 - 0.2 * intensity
            goal.style_modifiers["speed_scale"] = 1.0 - 0.2 * intensity
        elif emotion == "angry":
            goal.style_modifiers["force_scale"] = 1.0 + 0.3 * intensity
            goal.style_modifiers["speed_scale"] = 1.0 + 0.2 * intensity
        elif emotion == "fearful":
            goal.style_modifiers["amplitude_scale"] = 1.0 - 0.3 * intensity
            goal.style_modifiers["speed_scale"] = 1.0 + 0.1 * intensity
        
        return goal
    
    def _query_object_position(self, object_name: str) -> Optional[Dict[str, Any]]:
        """
        查询目标物体位置（模拟世界模型查询）
        实际系统中通过直连查询59号世界模型库
        """
        # 模拟返回
        if object_name:
            return {
                "position": (1.0, 0.5, 0.8),
                "orientation": (0.0, 0.0, 0.0, 1.0)
            }
        return None
    
    def _check_failure_threshold(self, intent_id: str) -> None:
        """检查连续解析失败是否达到阈值"""
        if self._consecutive_failures >= self.MAX_PARSE_FAILURES:
            print(f"[{self.module_id}] 连续{self.MAX_PARSE_FAILURES}次解析失败，上报告警")
    
    # ==================== 抢占管理 ====================
    
    def handle_preemption(self, new_intent: ECCIntent, current_goal_id: str) -> Tuple[bool, Optional[StandardMotionGoal]]:
        """
        处理意图抢占
        
        Args:
            new_intent: 新出现的更高优先级意图
            current_goal_id: 当前正在执行的目标ID
            
        Returns:
            (是否需要抢占, 被中断后保存的当前目标状态)
        """
        current_goal = self._active_goals.get(current_goal_id)
        if current_goal is None:
            return False, None
        
        # P0_EMERGENCY 无条件抢占所有
        if new_intent.priority == ActionPriority.P0_EMERGENCY:
            print(f"[{self.module_id}] 紧急意图抢占: {current_goal_id}")
            return True, current_goal
        
        # 新意图优先级更高 → 抢占
        if new_intent.priority.value < current_goal.priority.value:
            print(f"[{self.module_id}] 高优先级意图抢占: {current_goal_id}")
            return True, current_goal
        
        return False, None
    
    # ==================== 状态查询 ====================
    
    def get_active_goal(self, goal_id: str) -> Optional[StandardMotionGoal]:
        return self._active_goals.get(goal_id)
    
    def clear_goal(self, goal_id: str) -> None:
        if goal_id in self._active_goals:
            del self._active_goals[goal_id]
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_parsed": self._total_parsed,
            "total_failed": self._total_failed,
            "consecutive_failures": self._consecutive_failures,
            "active_goals": len(self._active_goals),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-04 运动意图标准化适配单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC04-01] 操作意图解析（含目标位置）")
    try:
        adapter = MCC04_IntentAdapter()
        intent = ECCIntent(
            intent_id="INT-001",
            intent_type=IntentType.OPERATE,
            action_desc="拿取杯子",
            target_object="杯子",
            target_position=(1.2, 0.8, 0.5),
            priority=ActionPriority.P1_HIGH
        )
        goal = adapter.parse_intent(intent)
        assert goal is not None, "应成功解析"
        assert goal.goal_type == "grasp", f"应为grasp, 实际={goal.goal_type}"
        assert goal.force_level > 0.2
        assert goal.speed_level > 0.4
        print(f"   目标ID: {goal.goal_id}, 类型: {goal.goal_type}, 力度: {goal.force_level:.2f}, 速度: {goal.speed_level:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC04-02] 社交意图解析")
    try:
        adapter = MCC04_IntentAdapter()
        intent = ECCIntent(
            intent_id="INT-002",
            intent_type=IntentType.SOCIAL,
            action_desc="礼貌问候",
            priority=ActionPriority.P2_NORMAL,
            social_params={"etiquette_level": "HIGH", "gesture_type": "greeting", "distance": 1.2}
        )
        goal = adapter.parse_intent(intent)
        assert goal is not None, "应成功解析"
        assert goal.force_level < 0.3, "社交动作力度应轻柔"
        assert goal.speed_level <= 0.4, "高礼仪级别应限制速度"
        print(f"   目标ID: {goal.goal_id}, 类型: {goal.goal_type}, 力度: {goal.force_level:.2f}, 速度: {goal.speed_level:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC04-03] 紧急意图抢占")
    try:
        adapter = MCC04_IntentAdapter()
        normal_intent = ECCIntent(
            intent_id="INT-NORMAL",
            intent_type=IntentType.OPERATE,
            action_desc="拿杯子",
            target_position=(1.0, 0.5, 0.8),
            priority=ActionPriority.P2_NORMAL
        )
        emergency_intent = ECCIntent(
            intent_id="INT-EMERG",
            intent_type=IntentType.EMERGENCY,
            action_desc="紧急停止",
            priority=ActionPriority.P0_EMERGENCY
        )
        normal_goal = adapter.parse_intent(normal_intent)
        should_preempt, saved = adapter.handle_preemption(emergency_intent, normal_goal.goal_id)
        assert should_preempt, "紧急意图应触发抢占"
        assert saved is not None, "应保存被中断的目标"
        print(f"   抢占触发: {should_preempt}, 保存目标: {saved.goal_id}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC04-04] 情绪参数融合")
    try:
        adapter = MCC04_IntentAdapter()
        intent = ECCIntent(
            intent_id="INT-EMOTION",
            intent_type=IntentType.OPERATE,
            action_desc="挥手",
            target_position=(0.0, 1.5, 0.3),
            priority=ActionPriority.P2_NORMAL,
            emotion_params={"emotion": "happy", "intensity": 0.8}
        )
        goal = adapter.parse_intent(intent)
        assert goal is not None, "应成功解析"
        assert goal.style_modifiers["amplitude_scale"] > 1.0, "高兴应增加幅度"
        assert goal.style_modifiers["speed_scale"] > 1.0, "高兴应增加速度"
        print(f"   幅度缩放: {goal.style_modifiers['amplitude_scale']:.2f}, 速度缩放: {goal.style_modifiers['speed_scale']:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")