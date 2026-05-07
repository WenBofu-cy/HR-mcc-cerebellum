#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-49
模块名称: 场景专属姿态模板库
所属分区: 八、小脑外圈 · 独立外挂扩展隔离区
核心职责: 不同场景、社交氛围、交互距离对应的标准站姿、坐姿、行为体态范式。
         不侵入实时运动主闭环、不占用强实时算力、独立存储、弱联动、平行隔离。
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class SceneCategory(Enum):
    """场景类别"""
    FORMAL = "formal"                   # 正式场合
    CASUAL = "casual"                   # 休闲场合
    SERVICE = "service"                 # 服务接待
    PUBLIC = "public"                   # 公共场所
    INTIMATE = "intimate"               # 亲密交互
    CEREMONIAL = "ceremonial"           # 仪式场合
    EDUCATIONAL = "educational"         # 教学场合
    MEDICAL = "medical"                 # 医疗场合
    CUSTOM = "custom"                   # 自定义


class SocialDistance(Enum):
    """社交距离等级"""
    INTIMATE = "intimate"               # 亲密距离 (<0.5m)
    PERSONAL = "personal"               # 个人距离 (0.5-1.2m)
    SOCIAL = "social"                   # 社交距离 (1.2-3.6m)
    PUBLIC = "public"                   # 公共距离 (>3.6m)


class PostureType(Enum):
    """姿态类型"""
    STANDING = "standing"               # 站姿
    SITTING = "sitting"                 # 坐姿
    WAITING = "waiting"                 # 等待姿态
    GREETING = "greeting"               # 问候姿态
    LISTENING = "listening"             # 倾听姿态
    PRESENTING = "presenting"           # 展示姿态


# ==================== 数据结构 ====================

@dataclass
class ScenePosture:
    """场景姿态模板"""
    template_id: str = ""
    name: str = ""
    scene_category: SceneCategory = SceneCategory.CASUAL
    social_distance: SocialDistance = SocialDistance.SOCIAL
    posture_type: PostureType = PostureType.STANDING
    description: str = ""
    # 全身关键关节角度
    joint_angles: Dict[str, float] = field(default_factory=dict)
    # 姿态风格参数
    style_params: Dict[str, float] = field(default_factory=dict)  # tension/openness/lean等
    # 行为约束
    gesture_allowed: bool = True        # 是否允许手势
    head_movement_allowed: bool = True  # 是否允许头部微动
    eye_contact_level: float = 0.7      # 眼神接触程度 [0,1]
    # 出厂预置标记
    is_factory_preset: bool = False
    created_at: float = field(default_factory=time.time)
    tags: List[str] = field(default_factory=list)


@dataclass
class ScenePostureQuery:
    """场景姿态查询条件"""
    scene_category: Optional[SceneCategory] = None
    social_distance: Optional[SocialDistance] = None
    posture_type: Optional[PostureType] = None
    keyword: Optional[str] = None
    max_results: int = 20


# ==================== 出厂预置场景姿态 ====================

def _build_preset_scene_postures() -> Dict[str, ScenePosture]:
    """构建出厂预置的场景姿态模板"""
    presets = {}

    # 1. 正式站姿（商务接待）
    formal_standing = ScenePosture(
        template_id="SCP-P001",
        name="正式商务站姿",
        scene_category=SceneCategory.FORMAL,
        social_distance=SocialDistance.SOCIAL,
        posture_type=PostureType.STANDING,
        description="双脚与肩同宽，双手自然垂于体侧或轻握身前，脊柱中立",
        joint_angles={
            "spine_flexion": 0.0, "neck_flexion": 0.0,
            "shoulder_flexion": 0.0, "elbow_flexion": 10.0,
            "hip_flexion": 0.0, "knee_flexion": 0.0,
        },
        style_params={"tension": 0.6, "openness": 0.5, "lean_forward": 0.0},
        gesture_allowed=True,
        head_movement_allowed=True,
        eye_contact_level=0.8,
        is_factory_preset=True,
        tags=["商务", "正式", "接待", "站立"]
    )
    presets[formal_standing.template_id] = formal_standing

    # 2. 休闲站姿
    casual_standing = ScenePosture(
        template_id="SCP-P002",
        name="休闲放松站姿",
        scene_category=SceneCategory.CASUAL,
        social_distance=SocialDistance.PERSONAL,
        posture_type=PostureType.STANDING,
        description="身体重心略偏一侧，双臂放松，微含胸",
        joint_angles={
            "spine_flexion": 5.0, "neck_flexion": 5.0,
            "shoulder_flexion": -5.0, "elbow_flexion": 15.0,
            "hip_flexion": 5.0, "knee_flexion": 5.0,
        },
        style_params={"tension": 0.3, "openness": 0.6, "lean_forward": 0.0},
        gesture_allowed=True,
        head_movement_allowed=True,
        eye_contact_level=0.5,
        is_factory_preset=True,
        tags=["休闲", "放松", "日常"]
    )
    presets[casual_standing.template_id] = casual_standing

    # 3. 标准坐姿
    sitting = ScenePosture(
        template_id="SCP-P003",
        name="标准端坐",
        scene_category=SceneCategory.FORMAL,
        social_distance=SocialDistance.SOCIAL,
        posture_type=PostureType.SITTING,
        description="臀部坐于椅面前2/3，脊柱直立，手放于大腿或桌面",
        joint_angles={
            "spine_flexion": 0.0, "neck_flexion": 5.0,
            "hip_flexion": 90.0, "knee_flexion": 90.0,
            "shoulder_flexion": 0.0, "elbow_flexion": 90.0,
        },
        style_params={"tension": 0.5, "openness": 0.4, "lean_forward": 0.0},
        gesture_allowed=True,
        head_movement_allowed=True,
        eye_contact_level=0.7,
        is_factory_preset=True,
        tags=["商务", "正式", "坐姿", "会议"]
    )
    presets[sitting.template_id] = sitting

    # 4. 倾听姿态
    listening = ScenePosture(
        template_id="SCP-P004",
        name="积极倾听姿态",
        scene_category=SceneCategory.SERVICE,
        social_distance=SocialDistance.PERSONAL,
        posture_type=PostureType.LISTENING,
        description="上身微前倾，头部微侧，视线专注，双手自然",
        joint_angles={
            "spine_flexion": 10.0, "neck_flexion": 15.0,
            "shoulder_flexion": 0.0, "elbow_flexion": 20.0,
        },
        style_params={"tension": 0.4, "openness": 0.7, "lean_forward": 0.3},
        gesture_allowed=False,
        head_movement_allowed=True,
        eye_contact_level=0.9,
        is_factory_preset=True,
        tags=["服务", "倾听", "关注", "前倾"]
    )
    presets[listening.template_id] = listening

    return presets


# ==================== 主类定义 ====================

class MCC49_ScenePostureLibrary:
    """
    MCC-49 场景专属姿态模板库

    负责:
    1. 存储管理不同场景下的标准姿态模板
    2. 按场景类别/社交距离/姿态类型查询
    3. 支持自定义场景姿态注册
    4. 出厂预置姿态只读保护
    5. 输出完整关节角度与风格参数供小脑执行
    """

    def __init__(self):
        self.module_id = "MCC-49"

        # 姿态模板存储
        self._postures: Dict[str, ScenePosture] = _build_preset_scene_postures()

        # 统计
        self._total_queries = 0
        self._total_calls = 0

        print(f"[{self.module_id}] 场景专属姿态模板库初始化完成 "
              f"(预置{len(self._postures)}项姿态模板)")

    # ==================== 查询接口 ====================

    def query_postures(self, query: ScenePostureQuery) -> List[ScenePosture]:
        """
        按条件查询姿态模板

        Args:
            query: 查询条件

        Returns:
            匹配的姿态模板列表
        """
        self._total_queries += 1
        results = []

        for posture in self._postures.values():
            if query.scene_category and posture.scene_category != query.scene_category:
                continue
            if query.social_distance and posture.social_distance != query.social_distance:
                continue
            if query.posture_type and posture.posture_type != query.posture_type:
                continue
            if query.keyword:
                kw = query.keyword.lower()
                if kw not in posture.name.lower() and kw not in posture.description.lower():
                    if not any(kw in tag.lower() for tag in posture.tags):
                        continue

            results.append(posture)
            if len(results) >= query.max_results:
                break

        return results

    def get_posture_by_id(self, template_id: str) -> Optional[ScenePosture]:
        """根据ID获取姿态模板"""
        return self._postures.get(template_id)

    def list_by_category(self, category: SceneCategory) -> List[ScenePosture]:
        """按场景类别列出所有姿态"""
        return [p for p in self._postures.values() if p.scene_category == category]

    # ==================== 调用接口 ====================

    def get_posture_for_scene(
        self,
        scene_category: SceneCategory,
        social_distance: SocialDistance,
        posture_type: Optional[PostureType] = None
    ) -> Optional[ScenePosture]:
        """
        根据场景获取最匹配的姿态模板

        Args:
            scene_category: 场景类别
            social_distance: 社交距离
            posture_type: 姿态类型（可选）

        Returns:
            最匹配的姿态模板
        """
        # 精确匹配
        candidates = [
            p for p in self._postures.values()
            if p.scene_category == scene_category and p.social_distance == social_distance
        ]
        if posture_type:
            candidates = [p for p in candidates if p.posture_type == posture_type]

        if candidates:
            self._total_calls += 1
            return candidates[0]  # 返回第一个匹配

        # 放宽距离约束
        candidates = [
            p for p in self._postures.values()
            if p.scene_category == scene_category
        ]
        if candidates:
            self._total_calls += 1
            return candidates[0]

        return None

    # ==================== 注册接口 ====================

    def register_posture(self, posture: ScenePosture) -> Tuple[bool, str]:
        """
        注册自定义场景姿态

        Args:
            posture: 姿态模板

        Returns:
            (成功标志, 消息)
        """
        if posture.template_id in self._postures:
            return False, f"模板ID '{posture.template_id}' 已存在"

        if not posture.joint_angles:
            return False, "姿态模板必须包含至少一个关节角度定义"

        posture.is_factory_preset = False
        posture.created_at = time.time()
        self._postures[posture.template_id] = posture

        print(f"[{self.module_id}] 新姿态模板注册: {posture.template_id} ({posture.name})")
        return True, f"姿态模板 '{posture.name}' 注册成功"

    # ==================== 删除接口 ====================

    def delete_posture(self, template_id: str) -> Tuple[bool, str]:
        """
        删除姿态模板（仅非出厂预置）

        Args:
            template_id: 模板ID

        Returns:
            (成功标志, 消息)
        """
        posture = self._postures.get(template_id)
        if not posture:
            return False, f"模板ID '{template_id}' 不存在"

        if posture.is_factory_preset:
            return False, f"出厂预置姿态 '{posture.name}' 不可删除"

        del self._postures[template_id]
        print(f"[{self.module_id}] 姿态模板已删除: {template_id}")
        return True, f"姿态模板 '{posture.name}' 已删除"

    # ==================== 状态查询 ====================

    def get_all_postures(self) -> Dict[str, ScenePosture]:
        return dict(self._postures)

    def get_posture_count(self) -> int:
        return len(self._postures)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_postures": len(self._postures),
            "preset_count": sum(1 for p in self._postures.values() if p.is_factory_preset),
            "custom_count": sum(1 for p in self._postures.values() if not p.is_factory_preset),
            "total_queries": self._total_queries,
            "total_calls": self._total_calls,
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-49 场景专属姿态模板库 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC49-01] 按场景类别查询→返回正式姿态")
    try:
        lib = MCC49_ScenePostureLibrary()
        query = ScenePostureQuery(scene_category=SceneCategory.FORMAL)
        results = lib.query_postures(query)
        assert len(results) >= 2, f"应至少有2个正式姿态, 实际={len(results)}"
        assert all(p.scene_category == SceneCategory.FORMAL for p in results)
        print(f"   正式姿态数: {len(results)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC49-02] 根据场景获取匹配姿态→返回最优匹配")
    try:
        lib = MCC49_ScenePostureLibrary()
        posture = lib.get_posture_for_scene(
            SceneCategory.FORMAL,
            SocialDistance.SOCIAL,
            PostureType.SITTING
        )
        assert posture is not None
        assert posture.posture_type == PostureType.SITTING
        print(f"   匹配: {posture.name}, 类型={posture.posture_type.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC49-03] 注册自定义姿态→成功")
    try:
        lib = MCC49_ScenePostureLibrary()
        custom = ScenePosture(
            template_id="SCP-C001",
            name="展厅讲解站姿",
            scene_category=SceneCategory.EDUCATIONAL,
            social_distance=SocialDistance.SOCIAL,
            posture_type=PostureType.PRESENTING,
            description="面向观众，一手自然抬起示意展品",
            joint_angles={
                "spine_flexion": 0.0, "shoulder_flexion": 45.0, "elbow_flexion": 120.0
            },
            tags=["教育", "讲解", "展示"]
        )
        ok, msg = lib.register_posture(custom)
        assert ok, f"注册应成功: {msg}"
        assert lib.get_posture_by_id("SCP-C001") is not None
        print(f"   注册: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC49-04] 删除自定义姿态→成功")
    try:
        lib = MCC49_ScenePostureLibrary()
        lib.register_posture(ScenePosture(
            template_id="SCP-C002", name="临时姿态",
            scene_category=SceneCategory.CUSTOM,
            social_distance=SocialDistance.PERSONAL,
            posture_type=PostureType.STANDING,
            joint_angles={"spine_flexion": 0.0}
        ))
        ok, msg = lib.delete_posture("SCP-C002")
        assert ok, f"删除应成功: {msg}"
        assert lib.get_posture_by_id("SCP-C002") is None
        print(f"   删除: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC49-05] 删除预置姿态→拒绝")
    try:
        lib = MCC49_ScenePostureLibrary()
        ok, msg = lib.delete_posture("SCP-P001")
        assert not ok, "预置模板应不可删除"
        assert "不可删除" in msg
        print(f"   拒绝: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")