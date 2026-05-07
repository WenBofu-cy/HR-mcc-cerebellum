#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-51
模块名称: 情绪联动姿态库
所属分区: 八、小脑外圈 · 独立外挂扩展隔离区
核心职责: 对接ECC情绪模块，提供匹配情绪的体态张力、放松/紧绷、肢体开放收缩模式。
         不侵入实时运动主闭环、不占用强实时算力、独立存储、弱联动、平行隔离。
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class EmotionCategory(Enum):
    """情绪类别"""
    JOY = "joy"                     # 高兴
    SADNESS = "sadness"             # 悲伤
    ANGER = "anger"                 # 愤怒
    FEAR = "fear"                   # 恐惧
    SURPRISE = "surprise"           # 惊讶
    DISGUST = "disgust"             # 厌恶
    NEUTRAL = "neutral"             # 平静
    TENSION = "tension"             # 紧张
    RELAXATION = "relaxation"       # 放松
    CONFIDENCE = "confidence"       # 自信
    SHYNESS = "shyness"             # 害羞
    FATIGUE = "fatigue"             # 疲惫


class PostureDimension(Enum):
    """姿态维度"""
    TENSION = "tension"                         # 全身张力 [0=瘫软, 1=僵硬]
    OPENNESS = "openness"                       # 肢体开放度 [0=蜷缩, 1=完全展开]
    LEAN_FORWARD = "lean_forward"               # 前倾程度 [-1=后仰, 0=中立, 1=前倾]
    HEAD_HEIGHT = "head_height"                 # 头部高度 [0=低垂, 1=高昂]
    SHOULDER_STATE = "shoulder_state"           # 肩部状态 [0=塌陷, 1=耸起]
    GESTURE_EXPANSION = "gesture_expansion"     # 手势幅度 [0=无, 1=夸张]


# ==================== 数据结构 ====================

@dataclass
class EmotionPostureProfile:
    """情绪-姿态映射配置"""
    profile_id: str = ""
    emotion: EmotionCategory = EmotionCategory.NEUTRAL
    name: str = ""
    description: str = ""
    # 姿态维度参数
    tension: float = 0.5                # [0,1]
    openness: float = 0.5               # [0,1]
    lean_forward: float = 0.0           # [-1,1]
    head_height: float = 0.5            # [0,1]
    shoulder_state: float = 0.5         # [0,1]
    gesture_expansion: float = 0.5      # [0,1]
    # 关节微调偏移（相对基准体态）
    joint_offsets: Dict[str, float] = field(default_factory=dict)
    # 运动风格参数
    movement_speed_scale: float = 1.0   # 速度倍率
    movement_amplitude_scale: float = 1.0  # 幅度倍率
    # 出厂预置标记
    is_factory_preset: bool = False
    created_at: float = field(default_factory=time.time)


@dataclass
class EmotionPostureQuery:
    """情绪姿态查询"""
    emotion: Optional[EmotionCategory] = None
    keyword: Optional[str] = None
    max_results: int = 20


# ==================== 出厂预置情绪姿态映射 ====================

def _build_preset_emotion_profiles() -> Dict[str, EmotionProfile]:
    """构建出厂预置的情绪-姿态映射"""
    presets = {}

    # 1. 高兴
    joy = EmotionPostureProfile(
        profile_id="EMO-P001",
        emotion=EmotionCategory.JOY,
        name="高兴",
        description="肢体开放舒展，头部高昂，手势幅度大",
        tension=0.4, openness=0.9, lean_forward=0.0,
        head_height=0.8, shoulder_state=0.4, gesture_expansion=0.9,
        movement_speed_scale=1.2, movement_amplitude_scale=1.3,
        joint_offsets={"spine_flexion": 5.0, "shoulder_flexion": 10.0},
        is_factory_preset=True
    )
    presets[joy.profile_id] = joy

    # 2. 悲伤
    sadness = EmotionPostureProfile(
        profile_id="EMO-P002",
        emotion=EmotionCategory.SADNESS,
        name="悲伤",
        description="肢体蜷缩内收，头部低垂，动作迟缓",
        tension=0.3, openness=0.2, lean_forward=-0.1,
        head_height=0.2, shoulder_state=0.2, gesture_expansion=0.1,
        movement_speed_scale=0.6, movement_amplitude_scale=0.5,
        joint_offsets={"spine_flexion": -10.0, "neck_flexion": -15.0},
        is_factory_preset=True
    )
    presets[sadness.profile_id] = sadness

    # 3. 愤怒
    anger = EmotionPostureProfile(
        profile_id="EMO-P003",
        emotion=EmotionCategory.ANGER,
        name="愤怒",
        description="全身张力高，身体前倾，肩部耸起，动作果断有力",
        tension=0.9, openness=0.6, lean_forward=0.3,
        head_height=0.7, shoulder_state=0.8, gesture_expansion=0.7,
        movement_speed_scale=1.4, movement_amplitude_scale=1.1,
        joint_offsets={"shoulder_elevation": 15.0, "spine_flexion": 5.0},
        is_factory_preset=True
    )
    presets[anger.profile_id] = anger

    # 4. 恐惧
    fear = EmotionPostureProfile(
        profile_id="EMO-P004",
        emotion=EmotionCategory.FEAR,
        name="恐惧",
        description="身体僵直或微缩，肩部耸起护颈，动作犹豫",
        tension=0.8, openness=0.3, lean_forward=-0.2,
        head_height=0.4, shoulder_state=0.9, gesture_expansion=0.2,
        movement_speed_scale=0.5, movement_amplitude_scale=0.4,
        joint_offsets={"shoulder_elevation": 20.0, "neck_flexion": -10.0, "elbow_flexion": 15.0},
        is_factory_preset=True
    )
    presets[fear.profile_id] = fear

    # 5. 惊讶
    surprise = EmotionPostureProfile(
        profile_id="EMO-P005",
        emotion=EmotionCategory.SURPRISE,
        name="惊讶",
        description="身体短暂僵住，头部微抬，双臂微张",
        tension=0.6, openness=0.7, lean_forward=0.1,
        head_height=0.7, shoulder_state=0.5, gesture_expansion=0.6,
        movement_speed_scale=0.3, movement_amplitude_scale=0.8,
        is_factory_preset=True
    )
    presets[surprise.profile_id] = surprise

    # 6. 平静
    neutral = EmotionPostureProfile(
        profile_id="EMO-P006",
        emotion=EmotionCategory.NEUTRAL,
        name="平静",
        description="自然放松的中立姿态，各维度居中",
        tension=0.5, openness=0.5, lean_forward=0.0,
        head_height=0.5, shoulder_state=0.5, gesture_expansion=0.5,
        movement_speed_scale=1.0, movement_amplitude_scale=1.0,
        is_factory_preset=True
    )
    presets[neutral.profile_id] = neutral

    # 7. 自信
    confidence = EmotionPostureProfile(
        profile_id="EMO-P007",
        emotion=EmotionCategory.CONFIDENCE,
        name="自信",
        description="挺胸抬头，肢体舒展，动作稳健有力",
        tension=0.6, openness=0.8, lean_forward=0.0,
        head_height=0.9, shoulder_state=0.3, gesture_expansion=0.8,
        movement_speed_scale=1.1, movement_amplitude_scale=1.2,
        joint_offsets={"spine_flexion": 5.0, "shoulder_flexion": -5.0},
        is_factory_preset=True
    )
    presets[confidence.profile_id] = confidence

    # 8. 疲惫
    fatigue = EmotionPostureProfile(
        profile_id="EMO-P008",
        emotion=EmotionCategory.FATIGUE,
        name="疲惫",
        description="全身张力低，身体微前倾，动作缓慢",
        tension=0.2, openness=0.3, lean_forward=-0.1,
        head_height=0.3, shoulder_state=0.1, gesture_expansion=0.2,
        movement_speed_scale=0.5, movement_amplitude_scale=0.4,
        joint_offsets={"spine_flexion": -5.0, "neck_flexion": -10.0},
        is_factory_preset=True
    )
    presets[fatigue.profile_id] = fatigue

    return presets


# ==================== 主类定义 ====================

class MCC51_EmotionPostureLibrary:
    """
    MCC-51 情绪联动姿态库

    负责:
    1. 存储情绪与体态参数的映射关系
    2. 提供按情绪类别查询体态配置
    3. 支持自定义情绪姿态配置注册
    4. 出厂预置配置只读保护
    5. 输出体态张力/开放度/前倾等具体参数
    """

    def __init__(self):
        self.module_id = "MCC-51"

        # 情绪姿态存储
        self._profiles: Dict[str, EmotionPostureProfile] = _build_preset_emotion_profiles()

        # 统计
        self._total_queries = 0
        self._total_calls = 0

        print(f"[{self.module_id}] 情绪联动姿态库初始化完成 "
              f"(预置{len(self._profiles)}项情绪姿态)")

    # ==================== 查询接口 ====================

    def get_profile_by_emotion(self, emotion: EmotionCategory) -> Optional[EmotionPostureProfile]:
        """
        根据情绪获取姿态配置

        Args:
            emotion: 情绪类别

        Returns:
            匹配的姿态配置
        """
        self._total_queries += 1
        for profile in self._profiles.values():
            if profile.emotion == emotion:
                self._total_calls += 1
                return profile
        return None

    def get_profile_by_id(self, profile_id: str) -> Optional[EmotionPostureProfile]:
        """根据ID获取配置"""
        return self._profiles.get(profile_id)

    def query_profiles(self, query: EmotionPostureQuery) -> List[EmotionPostureProfile]:
        """
        按条件查询情绪姿态

        Args:
            query: 查询条件

        Returns:
            匹配的姿态配置列表
        """
        results = []
        for profile in self._profiles.values():
            if query.emotion and profile.emotion != query.emotion:
                continue
            if query.keyword:
                kw = query.keyword.lower()
                if kw not in profile.name.lower() and kw not in profile.description.lower():
                    continue
            results.append(profile)
            if len(results) >= query.max_results:
                break
        return results

    def list_all_emotions(self) -> List[EmotionCategory]:
        """列出所有已配置的情绪类别"""
        return list(set(p.emotion for p in self._profiles.values()))

    # ==================== 混合情绪 ====================

    def blend_profiles(
        self,
        primary: EmotionCategory,
        secondary: EmotionCategory,
        blend_ratio: float = 0.3
    ) -> Optional[EmotionPostureProfile]:
        """
        混合两种情绪生成过渡姿态

        Args:
            primary: 主导情绪
            secondary: 次要情绪
            blend_ratio: 次要情绪权重 [0,1]

        Returns:
            混合后的姿态配置
        """
        p1 = self.get_profile_by_emotion(primary)
        p2 = self.get_profile_by_emotion(secondary)

        if not p1:
            return p2
        if not p2:
            return p1

        r = max(0.0, min(1.0, blend_ratio))
        return EmotionPostureProfile(
            profile_id=f"EMO-BLD-{uuid.uuid4().hex[:6]}",
            emotion=primary,
            name=f"{p1.name}+{p2.name}",
            description=f"混合{p1.name}({1-r:.0%})与{p2.name}({r:.0%})",
            tension=p1.tension * (1 - r) + p2.tension * r,
            openness=p1.openness * (1 - r) + p2.openness * r,
            lean_forward=p1.lean_forward * (1 - r) + p2.lean_forward * r,
            head_height=p1.head_height * (1 - r) + p2.head_height * r,
            shoulder_state=p1.shoulder_state * (1 - r) + p2.shoulder_state * r,
            gesture_expansion=p1.gesture_expansion * (1 - r) + p2.gesture_expansion * r,
            movement_speed_scale=p1.movement_speed_scale * (1 - r) + p2.movement_speed_scale * r,
            movement_amplitude_scale=p1.movement_amplitude_scale * (1 - r) + p2.movement_amplitude_scale * r,
            is_factory_preset=False
        )

    # ==================== 注册接口 ====================

    def register_profile(self, profile: EmotionPostureProfile) -> Tuple[bool, str]:
        """
        注册自定义情绪姿态配置

        Args:
            profile: 姿态配置

        Returns:
            (成功标志, 消息)
        """
        if profile.profile_id in self._profiles:
            return False, f"配置ID '{profile.profile_id}' 已存在"

        profile.is_factory_preset = False
        profile.created_at = time.time()
        self._profiles[profile.profile_id] = profile

        print(f"[{self.module_id}] 新情绪姿态注册: {profile.profile_id} ({profile.name})")
        return True, f"情绪姿态 '{profile.name}' 注册成功"

    # ==================== 删除接口 ====================

    def delete_profile(self, profile_id: str) -> Tuple[bool, str]:
        """
        删除情绪姿态配置（仅非出厂预置）

        Args:
            profile_id: 配置ID

        Returns:
            (成功标志, 消息)
        """
        profile = self._profiles.get(profile_id)
        if not profile:
            return False, f"配置ID '{profile_id}' 不存在"

        if profile.is_factory_preset:
            return False, f"出厂预置配置 '{profile.name}' 不可删除"

        del self._profiles[profile_id]
        print(f"[{self.module_id}] 情绪姿态已删除: {profile_id}")
        return True, f"情绪姿态 '{profile.name}' 已删除"

    # ==================== 状态查询 ====================

    def get_all_profiles(self) -> Dict[str, EmotionPostureProfile]:
        return dict(self._profiles)

    def get_profile_count(self) -> int:
        return len(self._profiles)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_profiles": len(self._profiles),
            "preset_count": sum(1 for p in self._profiles.values() if p.is_factory_preset),
            "custom_count": sum(1 for p in self._profiles.values() if not p.is_factory_preset),
            "total_queries": self._total_queries,
            "total_calls": self._total_calls,
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-51 情绪联动姿态库 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC51-01] 查询高兴→返回舒展姿态")
    try:
        lib = MCC51_EmotionPostureLibrary()
        profile = lib.get_profile_by_emotion(EmotionCategory.JOY)
        assert profile is not None
        assert profile.openness > 0.8, "高兴应高开放度"
        assert profile.head_height > 0.5, "高兴应高头位"
        print(f"   高兴: 开放度={profile.openness}, 头高={profile.head_height}, "
              f"速度={profile.movement_speed_scale}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC51-02] 查询恐惧→返回收缩姿态")
    try:
        lib = MCC51_EmotionPostureLibrary()
        profile = lib.get_profile_by_emotion(EmotionCategory.FEAR)
        assert profile is not None
        assert profile.openness < 0.5, "恐惧应低开放度"
        assert profile.shoulder_state > 0.7, "恐惧应耸肩"
        print(f"   恐惧: 开放度={profile.openness}, 耸肩={profile.shoulder_state}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC51-03] 混合情绪→生成过渡姿态")
    try:
        lib = MCC51_EmotionPostureLibrary()
        blended = lib.blend_profiles(EmotionCategory.NEUTRAL, EmotionCategory.JOY, 0.5)
        assert blended is not None
        assert 0.4 < blended.tension < 0.6, "混合张力应在中间"
        print(f"   混合(平静50%+高兴50%): 张力={blended.tension:.2f}, "
              f"开放度={blended.openness:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC51-04] 注册自定义情绪→成功")
    try:
        lib = MCC51_EmotionPostureLibrary()
        custom = EmotionPostureProfile(
            profile_id="EMO-C001",
            emotion=EmotionCategory.SHYNESS,
            name="害羞",
            description="身体微侧，低头，手势收敛",
            tension=0.4, openness=0.2, lean_forward=0.0,
            head_height=0.3, shoulder_state=0.4, gesture_expansion=0.1,
            movement_speed_scale=0.7, movement_amplitude_scale=0.5
        )
        ok, msg = lib.register_profile(custom)
        assert ok
        result = lib.get_profile_by_emotion(EmotionCategory.SHYNESS)
        assert result is not None
        assert result.name == "害羞"
        print(f"   注册: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC51-05] 删除预置配置→拒绝")
    try:
        lib = MCC51_EmotionPostureLibrary()
        ok, msg = lib.delete_profile("EMO-P001")
        assert not ok
        assert "不可删除" in msg
        print(f"   拒绝: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")