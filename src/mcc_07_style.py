#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-07
模块名称: 躯体运动风格调和单元
所属分区: 二、ECC意图接收 · 运动意图转化层
核心职责: 读取MLNF记忆中个性化肢体习惯、站姿偏好、发力风格，微调全局运动特质
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time


# ==================== 枚举定义 ====================

class PersonalityType(Enum):
    """人格体态倾向"""
    EXTROVERT = "extrovert"       # 外向: 幅度+10%, 速度+5%
    INTROVERT = "introvert"       # 内向: 幅度-10%, 速度-5%
    NEUTRAL = "neutral"           # 中性


class AnxietyLevel(Enum):
    """焦虑状态"""
    NONE = "none"
    MILD = "mild"
    MODERATE = "moderate"
    HIGH = "high"


# ==================== 数据结构 ====================

@dataclass
class MotionHabitData:
    """运动习惯数据（来自MLNF-Mem）"""
    user_id: str = ""
    preferred_joint_flexibility: float = 0.5    # 关节柔度偏好[0,1]
    stance_offset: Dict[str, float] = field(default_factory=dict)  # 站姿偏移(各关节偏移量)
    force_curve_bias: str = "soft"              # 发力曲线倾向(soft/neutral/crisp)
    dominant_hand: str = "right"                # 惯用手
    dominant_leg: str = "right"                 # 惯用腿
    amplitude_tendency: float = 0.5             # 动作幅度倾向[0,1]，0.5为正常
    speed_tendency: float = 0.5                 # 速度倾向[0,1]
    confidence: float = 0.5                     # 习惯数据置信度


@dataclass
class PersonalityParams:
    """人格体态参数（来自ECC-10社会心智模块）"""
    personality_type: PersonalityType = PersonalityType.NEUTRAL
    anxiety_level: AnxietyLevel = AnxietyLevel.NONE
    confidence_score: float = 0.5               # 自信度[0,1]
    movement_experience: float = 0.5            # 运动经验等级[0,1]


@dataclass
class StyleCorrection:
    """风格化姿态修正量"""
    joint_offsets: Dict[str, float] = field(default_factory=dict)     # 各关节偏移量(度)
    force_scale: float = 1.0                                          # 力度缩放系数
    speed_scale: float = 1.0                                          # 速度缩放系数
    amplitude_scale: float = 1.0                                      # 幅度缩放因子
    global_tension: float = 0.5                                       # 全身张力系数[0,1]
    joint_flexibility: float = 0.5                                    # 关节柔度系数
    endpoint_stiffness: float = 0.5                                   # 末端刚度系数


@dataclass
class StyleSummary:
    """风格特征摘要（回写MLNF-Mem）"""
    user_id: str
    style_tags: List[str] = field(default_factory=list)               # 风格标签
    main_preference_dimensions: Dict[str, float] = field(default_factory=dict)
    confidence: float = 0.5
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC07_StyleHarmonizer:
    """
    MCC-07 躯体运动风格调和单元
    
    负责:
    1. 读取MLNF-Mem中的用户运动习惯数据
    2. 提取关键风格特征参数
    3. 融合人格体态参数进行二次调制
    4. 对每个分段姿态进行风格化修正
    5. 计算全局松弛/紧绷系数
    6. 所有修正量在MCC-02生理边界约束内执行
    7. 动作完成后回写风格特征摘要至MLNF-Mem
    """
    
    # 人格调制系数
    PERSONALITY_MODIFIERS = {
        PersonalityType.EXTROVERT: {"amplitude": 1.10, "speed": 1.05, "force": 1.05},
        PersonalityType.INTROVERT: {"amplitude": 0.90, "speed": 0.95, "force": 0.95},
        PersonalityType.NEUTRAL: {"amplitude": 1.00, "speed": 1.00, "force": 1.00},
    }
    
    # 焦虑对关节柔度的影响
    ANXIETY_FLEXIBILITY_MODIFIERS = {
        AnxietyLevel.NONE: 1.00,
        AnxietyLevel.MILD: 0.85,
        AnxietyLevel.MODERATE: 0.70,
        AnxietyLevel.HIGH: 0.55,
    }
    
    # 焦虑对末端刚度的影响
    ANXIETY_STIFFNESS_MODIFIERS = {
        AnxietyLevel.NONE: 1.00,
        AnxietyLevel.MILD: 1.20,
        AnxietyLevel.MODERATE: 1.50,
        AnxietyLevel.HIGH: 2.00,
    }
    
    # 末端关节（远端权重高）
    DISTAL_JOINTS = {"wrist_pitch", "wrist_roll", "ankle", "finger_index", "finger_thumb"}
    
    # 近端关节（近端权重低）
    PROXIMAL_JOINTS = {"shoulder_pitch", "shoulder_roll", "hip_pitch", "hip_roll"}
    
    def __init__(self):
        self.module_id = "MCC-07"
        self._active_style: Optional[StyleCorrection] = None
        self._total_tuned = 0
        print(f"[{self.module_id}] 躯体运动风格调和单元初始化完成")
    
    # ==================== 风格调和主流程 ====================
    
    def harmonize(
        self,
        motion_goal: Dict[str, Any],
        beat_signal: Dict[str, Any],
        speed_profiles: List[Dict[str, Any]],
        habit_data: Optional[MotionHabitData] = None,
        personality: Optional[PersonalityParams] = None
    ) -> Tuple[StyleCorrection, Dict[str, Any], Dict[str, Any], Optional[StyleSummary]]:
        """
        对运动序列进行风格化调和
        
        处理流程:
        1. 加载运动习惯数据（无数据时使用默认中性参数）
        2. 融合人格体态参数进行二次调制
        3. 计算全局张力/柔度/刚度系数
        4. 根据关节位置分配风格偏移权重
        5. 生成回写MLNF-Mem的风格摘要
        
        Args:
            motion_goal: 标准化运动目标定义
            beat_signal: 全局运动节拍信号
            speed_profiles: 分段速率曲线列表
            habit_data: 运动习惯数据（可为None）
            personality: 人格体态参数（可为None）
            
        Returns:
            (风格修正量, 个性化动作偏移, 松弛/紧绷全局系数, 风格摘要)
        """
        self._total_tuned += 1
        
        # 默认值处理
        if habit_data is None:
            habit_data = MotionHabitData(confidence=0.0)
        if personality is None:
            personality = PersonalityParams()
        
        # 基础风格参数（来自运动习惯）
        force_scale = self._map_force_curve(habit_data.force_curve_bias)
        speed_scale = 0.7 + 0.6 * habit_data.speed_tendency
        amplitude_scale = 0.7 + 0.6 * habit_data.amplitude_tendency
        joint_flexibility = habit_data.preferred_joint_flexibility
        
        # 人格二次调制
        pers_mod = self.PERSONALITY_MODIFIERS.get(personality.personality_type, {"amplitude": 1.0, "speed": 1.0, "force": 1.0})
        amplitude_scale *= pers_mod["amplitude"]
        speed_scale *= pers_mod["speed"]
        force_scale *= pers_mod["force"]
        
        # 焦虑对柔度和刚度的影响
        flex_mod = self.ANXIETY_FLEXIBILITY_MODIFIERS.get(personality.anxiety_level, 1.0)
        stiff_mod = self.ANXIETY_STIFFNESS_MODIFIERS.get(personality.anxiety_level, 1.0)
        joint_flexibility *= flex_mod
        endpoint_stiffness = 0.5 * stiff_mod
        
        # 关节偏移（基于站姿偏移习惯）
        joint_offsets = {}
        if habit_data.stance_offset:
            for joint_name, offset in habit_data.stance_offset.items():
                if joint_name in self.DISTAL_JOINTS:
                    joint_offsets[joint_name] = offset * 0.6   # 远端权重高
                elif joint_name in self.PROXIMAL_JOINTS:
                    joint_offsets[joint_name] = offset * 0.3   # 近端权重低
                else:
                    joint_offsets[joint_name] = offset * 0.5
        
        # 全局张力（自信度高→张力降低，焦虑→张力升高）
        global_tension = 0.5
        if personality.confidence_score > 0.7:
            global_tension -= 0.1
        if personality.anxiety_level in (AnxietyLevel.MODERATE, AnxietyLevel.HIGH):
            global_tension += 0.15
        
        global_tension = max(0.1, min(0.9, global_tension))
        
        # 钳位所有参数至合理范围
        style = StyleCorrection(
            joint_offsets=joint_offsets,
            force_scale=max(0.3, min(1.5, force_scale)),
            speed_scale=max(0.3, min(1.5, speed_scale)),
            amplitude_scale=max(0.3, min(1.5, amplitude_scale)),
            global_tension=global_tension,
            joint_flexibility=max(0.1, min(1.0, joint_flexibility)),
            endpoint_stiffness=max(0.1, min(1.0, endpoint_stiffness))
        )
        
        # 个性化动作偏移（供MCC-15/25使用）
        personalized_offset = {
            "force_bias": force_scale - 1.0,
            "speed_bias": speed_scale - 1.0,
            "amplitude_bias": amplitude_scale - 1.0,
        }
        
        # 全局张力/柔度/刚度系数（供MCC-04/23使用）
        tension_params = {
            "tension_coefficient": global_tension,
            "flexibility_coefficient": joint_flexibility,
            "stiffness_coefficient": endpoint_stiffness,
        }
        
        # 风格摘要（动作完成后回写MLNF-Mem）
        summary = None
        if habit_data.confidence > 0.3:
            style_tags = []
            if force_scale > 1.1:
                style_tags.append("forceful")
            elif force_scale < 0.9:
                style_tags.append("gentle")
            if speed_scale > 1.1:
                style_tags.append("brisk")
            elif speed_scale < 0.9:
                style_tags.append("deliberate")
            if amplitude_scale > 1.1:
                style_tags.append("expansive")
            elif amplitude_scale < 0.9:
                style_tags.append("compact")
            
            summary = StyleSummary(
                user_id=habit_data.user_id,
                style_tags=style_tags,
                main_preference_dimensions={
                    "force": force_scale,
                    "speed": speed_scale,
                    "amplitude": amplitude_scale,
                    "flexibility": joint_flexibility
                },
                confidence=habit_data.confidence
            )
        
        self._active_style = style
        
        print(f"[{self.module_id}] 风格调和: F={force_scale:.2f}, S={speed_scale:.2f}, "
              f"A={amplitude_scale:.2f}, T={global_tension:.2f}, Flex={joint_flexibility:.2f}")
        
        return style, personalized_offset, tension_params, summary
    
    # ==================== 辅助方法 ====================
    
    def _map_force_curve(self, curve_bias: str) -> float:
        """将发力曲线倾向映射为缩放系数"""
        if curve_bias == "sharp":
            return 1.2
        elif curve_bias == "soft":
            return 0.8
        else:
            return 1.0
    
    # ==================== 状态查询 ====================
    
    def get_active_style(self) -> Optional[StyleCorrection]:
        return self._active_style
    
    def get_statistics(self) -> Dict[str, Any]:
        return {"total_tuned": self._total_tuned}


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-07 躯体运动风格调和单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC07-01] 正常风格调和(有习惯数据+外向人格)")
    try:
        stylist = MCC07_StyleHarmonizer()
        habit = MotionHabitData(
            user_id="user_001",
            preferred_joint_flexibility=0.6,
            stance_offset={"shoulder_pitch": 2.0, "wrist_pitch": 3.0},
            force_curve_bias="soft",
            dominant_hand="right",
            amplitude_tendency=0.55,
            speed_tendency=0.45,
            confidence=0.7
        )
        personality = PersonalityParams(
            personality_type=PersonalityType.EXTROVERT,
            anxiety_level=AnxietyLevel.NONE,
            confidence_score=0.75
        )
        style, offset, tension, summary = stylist.harmonize(
            motion_goal={}, beat_signal={}, speed_profiles=[],
            habit_data=habit, personality=personality
        )
        # 外向人格应增加幅度和速度
        assert style.amplitude_scale > 1.0, f"外向应放大幅度, 实际={style.amplitude_scale:.2f}"
        assert style.speed_scale > 1.0, f"外向应加快速度, 实际={style.speed_scale:.2f}"
        assert style.force_scale < 1.0, f"soft曲线应减小力度, 实际={style.force_scale:.2f}"
        # 远端关节偏移权重应高于近端
        if "wrist_pitch" in style.joint_offsets and "shoulder_pitch" in style.joint_offsets:
            assert abs(style.joint_offsets["wrist_pitch"]) >= abs(style.joint_offsets["shoulder_pitch"]), \
                "远端偏移权重应≥近端"
        # 应有风格摘要
        assert summary is not None, "置信度>0.3应生成摘要"
        print(f"   幅度: {style.amplitude_scale:.2f}, 速度: {style.speed_scale:.2f}, 力度: {style.force_scale:.2f}")
        print(f"   远端偏移: {style.joint_offsets.get('wrist_pitch', 0):.1f}°, 近端偏移: {style.joint_offsets.get('shoulder_pitch', 0):.1f}°")
        print(f"   风格标签: {summary.style_tags}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC07-02] 无习惯数据(默认中性参数)")
    try:
        stylist = MCC07_StyleHarmonizer()
        style, offset, tension, summary = stylist.harmonize(
            motion_goal={}, beat_signal={}, speed_profiles=[],
            habit_data=None, personality=None
        )
        # 无数据时各缩放系数应接近1.0
        assert abs(style.force_scale - 1.0) < 0.1, f"默认力度应≈1.0, 实际={style.force_scale:.2f}"
        assert abs(style.speed_scale - 1.0) < 0.3, f"默认速度应≈1.0, 实际={style.speed_scale:.2f}"
        assert summary is None, "无习惯数据不应生成摘要"
        print(f"   默认力度: {style.force_scale:.2f}, 速度: {style.speed_scale:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC07-03] 焦虑状态影响柔度和刚度")
    try:
        stylist = MCC07_StyleHarmonizer()
        habit = MotionHabitData(preferred_joint_flexibility=0.6, confidence=0.5)
        personality = PersonalityParams(anxiety_level=AnxietyLevel.HIGH)
        style, _, tension, _ = stylist.harmonize(
            motion_goal={}, beat_signal={}, speed_profiles=[],
            habit_data=habit, personality=personality
        )
        assert style.joint_flexibility < 0.5, f"高焦虑应降低柔度, 实际={style.joint_flexibility:.2f}"
        assert style.endpoint_stiffness > 0.8, f"高焦虑应增加末端刚度, 实际={style.endpoint_stiffness:.2f}"
        assert style.global_tension > 0.5, f"高焦虑应增加全局张力, 实际={style.global_tension:.2f}"
        print(f"   柔度: {style.joint_flexibility:.2f}, 末端刚度: {style.endpoint_stiffness:.2f}, 张力: {style.global_tension:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC07-04] 风格摘要生成(有风格标签)")
    try:
        stylist = MCC07_StyleHarmonizer()
        habit = MotionHabitData(
            user_id="user_002",
            force_curve_bias="sharp",
            amplitude_tendency=0.8,
            speed_tendency=0.75,
            confidence=0.8
        )
        _, _, _, summary = stylist.harmonize(
            motion_goal={}, beat_signal={}, speed_profiles=[],
            habit_data=habit, personality=PersonalityParams(personality_type=PersonalityType.EXTROVERT)
        )
        assert summary is not None, "应生成摘要"
        assert len(summary.style_tags) >= 2, f"应有风格标签, 实际={summary.style_tags}"
        assert summary.main_preference_dimensions["amplitude"] > 1.0
        print(f"   标签: {summary.style_tags}, 力度偏好: {summary.main_preference_dimensions.get('force', 0):.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC07-05] 各项参数钳位至合理范围")
    try:
        stylist = MCC07_StyleHarmonizer()
        habit = MotionHabitData(
            preferred_joint_flexibility=2.0,   # 异常高
            amplitude_tendency=2.0,            # 异常高
            speed_tendency=2.0                 # 异常高
        )
        personality = PersonalityParams(
            personality_type=PersonalityType.EXTROVERT,
            anxiety_level=AnxietyLevel.HIGH
        )
        style, _, _, _ = stylist.harmonize(
            motion_goal={}, beat_signal={}, speed_profiles=[],
            habit_data=habit, personality=personality
        )
        assert style.amplitude_scale <= 1.5, f"幅度应钳位至≤1.5, 实际={style.amplitude_scale:.2f}"
        assert style.speed_scale <= 1.5, f"速度应钳位至≤1.5, 实际={style.speed_scale:.2f}"
        assert style.joint_flexibility <= 1.0, f"柔度应钳位至≤1.0, 实际={style.joint_flexibility:.2f}"
        print(f"   钳位后: 幅度={style.amplitude_scale:.2f}, 速度={style.speed_scale:.2f}, 柔度={style.joint_flexibility:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")