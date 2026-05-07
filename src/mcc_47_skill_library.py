#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-47
模块名称: 高阶复杂运动技能库
所属分区: 八、小脑外圈 · 独立外挂扩展隔离区
核心职责: 存储后天习得成套连贯动作、组合体态、社交礼仪动作模板，按需调用。
         不侵入实时运动主闭环、不占用强实时算力、独立存储、弱联动、平行隔离。
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class SkillCategory(Enum):
    """技能分类"""
    SPORTS = "sports"                       # 体育运动
    DANCE = "dance"                         # 舞蹈
    MARTIAL_ARTS = "martial_arts"           # 武术
    SOCIAL_ETIQUETTE = "social_etiquette"   # 社交礼仪
    TOOL_OPERATION = "tool_operation"       # 工具操作
    CRAFT = "craft"                         # 手工艺
    MUSIC_PERFORMANCE = "music_performance" # 音乐演奏
    CUSTOM = "custom"                       # 自定义


class SkillDifficulty(Enum):
    """技能难度"""
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    EXPERT = "expert"


# ==================== 数据结构 ====================

@dataclass
class MotionSegment:
    """动作段定义"""
    segment_id: str = ""
    joint_targets: Dict[str, float] = field(default_factory=dict)     # 关节目标角度
    duration_ms: float = 500.0                                         # 持续时间
    transition_type: str = "smooth"                                    # 过渡类型
    velocity_scale: float = 1.0                                        # 速度倍率


@dataclass
class SkillTemplate:
    """技能模板"""
    skill_id: str = ""
    name: str = ""
    category: SkillCategory = SkillCategory.CUSTOM
    difficulty: SkillDifficulty = SkillDifficulty.BEGINNER
    description: str = ""
    segments: List[MotionSegment] = field(default_factory=list)        # 动作段序列
    prerequisites: List[str] = field(default_factory=list)             # 前置技能ID
    tags: List[str] = field(default_factory=list)                      # 标签
    is_factory_preset: bool = False                                    # 是否出厂预置
    created_at: float = field(default_factory=time.time)
    last_used: float = 0.0
    use_count: int = 0


@dataclass
class SkillQuery:
    """技能查询条件"""
    category: Optional[SkillCategory] = None
    difficulty: Optional[SkillDifficulty] = None
    tags: Optional[List[str]] = None
    keyword: Optional[str] = None
    max_results: int = 20


@dataclass
class SkillCallResult:
    """技能调用结果"""
    skill_id: str = ""
    skill_name: str = ""
    segments: List[MotionSegment] = field(default_factory=list)
    total_duration_ms: float = 0.0
    estimated_energy_cost: float = 0.0


# ==================== 出厂预置技能 ====================

def _build_preset_skills() -> Dict[str, SkillTemplate]:
    """构建出厂预置的社交礼仪动作模板"""
    presets = {}

    # 握手动作
    handshake = SkillTemplate(
        skill_id="SKL-P001",
        name="标准握手",
        category=SkillCategory.SOCIAL_ETIQUETTE,
        difficulty=SkillDifficulty.BEGINNER,
        description="标准商务握手礼仪",
        segments=[
            MotionSegment(
                segment_id="reach",
                joint_targets={"shoulder_flexion": 30.0, "elbow_flexion": 120.0},
                duration_ms=500.0
            ),
            MotionSegment(
                segment_id="grip",
                joint_targets={"elbow_flexion": 115.0},
                duration_ms=200.0
            ),
            MotionSegment(
                segment_id="shake",
                joint_targets={"elbow_flexion": 110.0},
                duration_ms=600.0
            ),
            MotionSegment(
                segment_id="release",
                joint_targets={"shoulder_flexion": 10.0, "elbow_flexion": 30.0},
                duration_ms=400.0
            ),
        ],
        tags=["社交", "商务", "握手"],
        is_factory_preset=True
    )
    presets[handshake.skill_id] = handshake

    # 鞠躬动作
    bow = SkillTemplate(
        skill_id="SKL-P002",
        name="标准鞠躬",
        category=SkillCategory.SOCIAL_ETIQUETTE,
        difficulty=SkillDifficulty.BEGINNER,
        description="标准15度鞠躬礼",
        segments=[
            MotionSegment(
                segment_id="bow_down",
                joint_targets={"spine_flexion": 15.0},
                duration_ms=800.0,
                velocity_scale=0.5
            ),
            MotionSegment(
                segment_id="hold",
                joint_targets={"spine_flexion": 15.0},
                duration_ms=500.0
            ),
            MotionSegment(
                segment_id="rise",
                joint_targets={"spine_flexion": 0.0},
                duration_ms=800.0,
                velocity_scale=0.5
            ),
        ],
        tags=["社交", "礼仪", "鞠躬"],
        is_factory_preset=True
    )
    presets[bow.skill_id] = bow

    return presets


# ==================== 主类定义 ====================

class MCC47_SkillLibrary:
    """
    MCC-47 高阶复杂运动技能库

    负责:
    1. 存储管理后天习得的成套连贯动作技能
    2. 提供按类别/难度/标签/关键词查询接口
    3. 支持新技能注册入库
    4. 支持技能删除（仅非出厂预置）
    5. 出厂预置技能只读保护
    6. 技能使用统计
    """

    def __init__(self):
        self.module_id = "MCC-47"

        # 技能存储
        self._skills: Dict[str, SkillTemplate] = _build_preset_skills()

        # 统计
        self._total_queries = 0
        self._total_calls = 0

        print(f"[{self.module_id}] 高阶复杂运动技能库初始化完成 "
              f"(预置{len(self._skills)}项技能)")

    # ==================== 查询接口 ====================

    def query_skills(self, query: SkillQuery) -> List[SkillTemplate]:
        """
        按条件查询技能

        Args:
            query: 查询条件

        Returns:
            匹配的技能列表
        """
        self._total_queries += 1
        results = []

        for skill in self._skills.values():
            # 类别过滤
            if query.category and skill.category != query.category:
                continue

            # 难度过滤
            if query.difficulty and skill.difficulty != query.difficulty:
                continue

            # 标签过滤
            if query.tags:
                if not any(t in skill.tags for t in query.tags):
                    continue

            # 关键词搜索
            if query.keyword:
                kw = query.keyword.lower()
                if kw not in skill.name.lower() and kw not in skill.description.lower():
                    if not any(kw in tag.lower() for tag in skill.tags):
                        continue

            results.append(skill)

            if len(results) >= query.max_results:
                break

        return results

    def get_skill_by_id(self, skill_id: str) -> Optional[SkillTemplate]:
        """根据ID获取技能"""
        return self._skills.get(skill_id)

    def list_by_category(self, category: SkillCategory) -> List[SkillTemplate]:
        """按类别列出所有技能"""
        return [s for s in self._skills.values() if s.category == category]

    # ==================== 调用接口 ====================

    def call_skill(self, skill_id: str, speed_scale: float = 1.0) -> Optional[SkillCallResult]:
        """
        调用技能，返回动作段序列

        Args:
            skill_id: 技能ID
            speed_scale: 速度倍率

        Returns:
            技能调用结果
        """
        skill = self._skills.get(skill_id)
        if not skill:
            return None

        # 更新使用统计
        skill.last_used = time.time()
        skill.use_count += 1
        self._total_calls += 1

        # 应用速度倍率
        segments = []
        for seg in skill.segments:
            adjusted = MotionSegment(
                segment_id=seg.segment_id,
                joint_targets=dict(seg.joint_targets),
                duration_ms=seg.duration_ms / speed_scale,
                transition_type=seg.transition_type,
                velocity_scale=seg.velocity_scale * speed_scale
            )
            segments.append(adjusted)

        total_duration = sum(s.duration_ms for s in segments)

        return SkillCallResult(
            skill_id=skill.skill_id,
            skill_name=skill.name,
            segments=segments,
            total_duration_ms=total_duration,
            estimated_energy_cost=total_duration * 0.01  # 简化估算
        )

    # ==================== 写入接口 ====================

    def register_skill(self, skill: SkillTemplate) -> Tuple[bool, str]:
        """
        注册新技能

        Args:
            skill: 技能模板

        Returns:
            (成功标志, 消息)
        """
        if skill.skill_id in self._skills:
            return False, f"技能ID '{skill.skill_id}' 已存在"

        if not skill.segments:
            return False, "技能必须包含至少一个动作段"

        skill.is_factory_preset = False
        skill.created_at = time.time()
        self._skills[skill.skill_id] = skill

        print(f"[{self.module_id}] 新技能注册: {skill.skill_id} ({skill.name})")
        return True, f"技能 '{skill.name}' 注册成功"

    # ==================== 删除接口 ====================

    def delete_skill(self, skill_id: str) -> Tuple[bool, str]:
        """
        删除技能（仅非出厂预置）

        Args:
            skill_id: 技能ID

        Returns:
            (成功标志, 消息)
        """
        skill = self._skills.get(skill_id)
        if not skill:
            return False, f"技能ID '{skill_id}' 不存在"

        if skill.is_factory_preset:
            return False, f"出厂预置技能 '{skill.name}' 不可删除"

        del self._skills[skill_id]
        print(f"[{self.module_id}] 技能已删除: {skill_id}")
        return True, f"技能 '{skill.name}' 已删除"

    # ==================== 批量操作 ====================

    def get_all_skills(self) -> Dict[str, SkillTemplate]:
        """获取所有技能"""
        return dict(self._skills)

    def get_skill_count(self) -> int:
        return len(self._skills)

    def get_popular_skills(self, count: int = 10) -> List[SkillTemplate]:
        """获取最常用技能"""
        sorted_skills = sorted(
            self._skills.values(),
            key=lambda s: s.use_count,
            reverse=True
        )
        return sorted_skills[:count]

    # ==================== 状态查询 ====================

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_skills": len(self._skills),
            "preset_count": sum(1 for s in self._skills.values() if s.is_factory_preset),
            "custom_count": sum(1 for s in self._skills.values() if not s.is_factory_preset),
            "total_queries": self._total_queries,
            "total_calls": self._total_calls,
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-47 高阶复杂运动技能库 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC47-01] 按类别查询→返回社交礼仪技能")
    try:
        lib = MCC47_SkillLibrary()
        query = SkillQuery(category=SkillCategory.SOCIAL_ETIQUETTE)
        results = lib.query_skills(query)
        assert len(results) >= 2, f"应至少有2个社交技能, 实际={len(results)}"
        assert all(s.category == SkillCategory.SOCIAL_ETIQUETTE for s in results)
        print(f"   社交技能数: {len(results)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC47-02] 注册新技能→成功入库")
    try:
        lib = MCC47_SkillLibrary()
        new_skill = SkillTemplate(
            skill_id="SKL-C001",
            name="自定义挥手",
            category=SkillCategory.SOCIAL_ETIQUETTE,
            description="友好挥手动作",
            segments=[
                MotionSegment(
                    segment_id="wave",
                    joint_targets={"shoulder_flexion": 90.0, "elbow_flexion": 45.0},
                    duration_ms=1000.0
                )
            ],
            tags=["社交", "挥手"]
        )
        ok, msg = lib.register_skill(new_skill)
        assert ok, f"注册应成功: {msg}"
        assert lib.get_skill_by_id("SKL-C001") is not None
        print(f"   注册: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC47-03] 调用技能→返回动作段序列")
    try:
        lib = MCC47_SkillLibrary()
        result = lib.call_skill("SKL-P001", speed_scale=1.0)
        assert result is not None, "应返回调用结果"
        assert len(result.segments) == 4, f"握手应有4段, 实际={len(result.segments)}"
        assert result.total_duration_ms > 0
        print(f"   技能={result.skill_name}, 段数={len(result.segments)}, "
              f"总时长={result.total_duration_ms:.0f}ms")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC47-04] 删除自定义技能→成功")
    try:
        lib = MCC47_SkillLibrary()
        # 先注册
        lib.register_skill(SkillTemplate(
            skill_id="SKL-C002", name="临时技能",
            category=SkillCategory.CUSTOM,
            segments=[MotionSegment(segment_id="test")]
        ))
        assert lib.get_skill_by_id("SKL-C002") is not None
        # 再删除
        ok, msg = lib.delete_skill("SKL-C002")
        assert ok, f"删除应成功: {msg}"
        assert lib.get_skill_by_id("SKL-C002") is None
        print(f"   删除: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC47-05] 删除预置技能→拒绝")
    try:
        lib = MCC47_SkillLibrary()
        ok, msg = lib.delete_skill("SKL-P001")
        assert not ok, "预置技能应不可删除"
        assert "不可删除" in msg
        print(f"   拒绝: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC47-06] 按关键词搜索→匹配标签和名称")
    try:
        lib = MCC47_SkillLibrary()
        query = SkillQuery(keyword="握手")
        results = lib.query_skills(query)
        assert len(results) >= 1
        assert any("握手" in s.name for s in results)
        print(f"   搜索'握手': {len(results)}个结果")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")