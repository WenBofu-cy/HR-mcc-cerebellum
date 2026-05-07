#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-53
模块名称: 休息舒缓体态库
所属分区: 八、小脑外圈 · 独立外挂扩展隔离区
核心职责: 待机、放松、低消耗状态专属舒缓体态，降低躯体紧绷，提升自然生命感。
         不侵入实时运动主闭环、不占用强实时算力、独立存储、弱联动、平行隔离。
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class RestPostureType(Enum):
    """休息姿态类型"""
    STANDBY = "standby"                 # 待机站立
    RELAXED_STAND = "relaxed_stand"     # 放松站立
    REST_SIT = "rest_sit"               # 休息坐姿
    POWER_SAVE = "power_save"           # 节能模式（最低功耗）
    LEAN_WALL = "lean_wall"             # 靠墙休息
    RECLINED = "reclined"               # 半躺


class RestLevel(Enum):
    """休息深度"""
    LIGHT = "light"                     # 轻度放松（随时可激活）
    MODERATE = "moderate"               # 中度放松（短暂恢复）
    DEEP = "deep"                       # 深度放松（长时间休息）


# ==================== 数据结构 ====================

@dataclass
class RestPostureProfile:
    """休息姿态配置"""
    profile_id: str = ""
    name: str = ""
    posture_type: RestPostureType = RestPostureType.STANDBY
    rest_level: RestLevel = RestLevel.LIGHT
    description: str = ""
    # 全身关节角度（相对基准）
    joint_angles: Dict[str, float] = field(default_factory=dict)
    # 张力参数
    global_tension: float = 0.3             # 全身张力 [0=完全瘫软, 1=最大紧绷]
    joint_stiffness_scale: float = 0.2      # 关节刚度缩放
    damping_scale: float = 0.8              # 阻尼缩放（越大越松）
    # 姿态特征
    head_orientation: str = "forward"       # 头部朝向
    gaze_direction: str = "horizon"         # 视线方向
    breathing_pattern: str = "relaxed"      # 模拟呼吸模式
    # 功耗
    estimated_power_save_pct: float = 0.0   # 预计节能百分比
    wakeup_time_ms: float = 200.0           # 唤醒时间(ms)
    # 出厂预置
    is_factory_preset: bool = False
    created_at: float = field(default_factory=time.time)
    tags: List[str] = field(default_factory=list)


@dataclass
class RestPostureQuery:
    """休息姿态查询"""
    posture_type: Optional[RestPostureType] = None
    rest_level: Optional[RestLevel] = None
    keyword: Optional[str] = None
    max_results: int = 20


@dataclass
class RestPostureCommand:
    """休息姿态执行指令"""
    profile_id: str = ""
    profile_name: str = ""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    global_tension: float = 0.3
    joint_stiffness_scale: float = 0.2
    damping_scale: float = 0.8
    estimated_power_save_pct: float = 0.0


# ==================== 出厂预置休息姿态 ====================

def _build_preset_rest_postures() -> Dict[str, RestPostureProfile]:
    """构建出厂预置休息姿态"""
    presets = {}

    # 待机站立
    standby = RestPostureProfile(
        profile_id="RST-P001",
        name="待机站立",
        posture_type=RestPostureType.STANDBY,
        rest_level=RestLevel.LIGHT,
        description="双脚与肩同宽，双臂自然垂放，微屈膝，重心在两足间，随时可激活",
        joint_angles={
            "spine_flexion": 0.0, "neck_flexion": 0.0,
            "shoulder_flexion": 0.0, "elbow_flexion": 5.0,
            "hip_flexion": 0.0, "knee_flexion": 5.0,
            "ankle_dorsiflexion": 0.0
        },
        global_tension=0.3, joint_stiffness_scale=0.3,
        damping_scale=0.7, estimated_power_save_pct=30.0,
        wakeup_time_ms=150.0,
        is_factory_preset=True,
        tags=["待机", "站立", "快速唤醒"]
    )
    presets[standby.profile_id] = standby

    # 放松站立
    relaxed_stand = RestPostureProfile(
        profile_id="RST-P002",
        name="放松站立",
        posture_type=RestPostureType.RELAXED_STAND,
        rest_level=RestLevel.MODERATE,
        description="身体微后倾，重心偏向一侧，双手自然交握或插袋，头部微垂",
        joint_angles={
            "spine_flexion": 5.0, "neck_flexion": 10.0,
            "shoulder_flexion": -5.0, "elbow_flexion": 15.0,
            "hip_flexion": 5.0, "knee_flexion": 8.0,
        },
        global_tension=0.2, joint_stiffness_scale=0.2,
        damping_scale=0.8, estimated_power_save_pct=40.0,
        wakeup_time_ms=250.0,
        is_factory_preset=True,
        tags=["放松", "站立", "社交等待"]
    )
    presets[relaxed_stand.profile_id] = relaxed_stand

    # 休息坐姿
    rest_sit = RestPostureProfile(
        profile_id="RST-P003",
        name="休息坐姿",
        posture_type=RestPostureType.REST_SIT,
        rest_level=RestLevel.MODERATE,
        description="臀部坐于椅面，脊柱后靠，双手放大腿，头部微仰或微垂",
        joint_angles={
            "spine_flexion": -5.0, "neck_flexion": 5.0,
            "hip_flexion": 85.0, "knee_flexion": 85.0,
            "shoulder_flexion": 0.0, "elbow_flexion": 60.0,
        },
        global_tension=0.15, joint_stiffness_scale=0.15,
        damping_scale=0.85, estimated_power_save_pct=50.0,
        wakeup_time_ms=300.0,
        is_factory_preset=True,
        tags=["坐姿", "休息", "节能"]
    )
    presets[rest_sit.profile_id] = rest_sit

    # 节能模式
    power_save = RestPostureProfile(
        profile_id="RST-P004",
        name="深度节能模式",
        posture_type=RestPostureType.POWER_SAVE,
        rest_level=RestLevel.DEEP,
        description="关节锁定在最低功耗位置，仅维持关键传感器与通信，需较长唤醒时间",
        joint_angles={
            "spine_flexion": 0.0, "neck_flexion": 0.0,
            "shoulder_flexion": 0.0, "elbow_flexion": 10.0,
            "hip_flexion": 0.0, "knee_flexion": 3.0,
            "ankle_dorsiflexion": 0.0
        },
        global_tension=0.05, joint_stiffness_scale=0.05,
        damping_scale=0.95, estimated_power_save_pct=80.0,
        wakeup_time_ms=800.0,
        is_factory_preset=True,
        tags=["节能", "深度", "长期待机"]
    )
    presets[power_save.profile_id] = power_save

    return presets


# ==================== 主类定义 ====================

class MCC53_RestPostureLibrary:
    """
    MCC-53 休息舒缓体态库

    负责:
    1. 存储管理多种休息/舒缓体态配置
    2. 提供按类型/休息深度查询接口
    3. 支持自定义休息姿态注册
    4. 出厂预置姿态只读保护
    5. 输出标准化休息姿态执行指令
    """

    def __init__(self):
        self.module_id = "MCC-53"

        # 休息姿态存储
        self._profiles: Dict[str, RestPostureProfile] = _build_preset_rest_postures()

        # 统计
        self._total_queries = 0
        self._total_calls = 0

        print(f"[{self.module_id}] 休息舒缓体态库初始化完成 "
              f"(预置{len(self._profiles)}项姿态)")

    # ==================== 查询接口 ====================

    def get_profile_by_type(self, posture_type: RestPostureType) -> Optional[RestPostureProfile]:
        """根据休息类型获取配置"""
        self._total_queries += 1
        for profile in self._profiles.values():
            if profile.posture_type == posture_type:
                self._total_calls += 1
                return profile
        return None

    def get_profile_by_id(self, profile_id: str) -> Optional[RestPostureProfile]:
        """根据ID获取配置"""
        return self._profiles.get(profile_id)

    def query_profiles(self, query: RestPostureQuery) -> List[RestPostureProfile]:
        """按条件查询休息姿态"""
        results = []
        for profile in self._profiles.values():
            if query.posture_type and profile.posture_type != query.posture_type:
                continue
            if query.rest_level and profile.rest_level != query.rest_level:
                continue
            if query.keyword:
                kw = query.keyword.lower()
                if kw not in profile.name.lower() and kw not in profile.description.lower():
                    if not any(kw in tag.lower() for tag in profile.tags):
                        continue
            results.append(profile)
            if len(results) >= query.max_results:
                break
        return results

    def get_best_for_rest_level(self, rest_level: RestLevel) -> Optional[RestPostureProfile]:
        """根据休息深度推荐最佳姿态"""
        # 优先精确匹配，其次选择同级或更浅的
        candidates = [p for p in self._profiles.values() if p.rest_level == rest_level]
        if candidates:
            return candidates[0]

        # 选择更浅的休息级别
        level_order = {RestLevel.LIGHT: 0, RestLevel.MODERATE: 1, RestLevel.DEEP: 2}
        target = level_order.get(rest_level, 0)
        candidates = [p for p in self._profiles.values() if level_order.get(p.rest_level, 0) <= target]
        if candidates:
            return min(candidates, key=lambda p: target - level_order.get(p.rest_level, 0))
        return None

    # ==================== 指令生成 ====================

    def generate_command(self, profile_id: str) -> Optional[RestPostureCommand]:
        """
        生成休息姿态执行指令

        Args:
            profile_id: 休息姿态ID

        Returns:
            标准化指令
        """
        profile = self._profiles.get(profile_id)
        if not profile:
            return None

        self._total_calls += 1
        return RestPostureCommand(
            profile_id=profile.profile_id,
            profile_name=profile.name,
            joint_angles=dict(profile.joint_angles),
            global_tension=profile.global_tension,
            joint_stiffness_scale=profile.joint_stiffness_scale,
            damping_scale=profile.damping_scale,
            estimated_power_save_pct=profile.estimated_power_save_pct
        )

    # ==================== 注册接口 ====================

    def register_profile(self, profile: RestPostureProfile) -> Tuple[bool, str]:
        """注册自定义休息姿态"""
        if profile.profile_id in self._profiles:
            return False, f"配置ID '{profile.profile_id}' 已存在"

        profile.is_factory_preset = False
        profile.created_at = time.time()
        self._profiles[profile.profile_id] = profile

        print(f"[{self.module_id}] 新休息姿态注册: {profile.profile_id} ({profile.name})")
        return True, f"休息姿态 '{profile.name}' 注册成功"

    # ==================== 删除接口 ====================

    def delete_profile(self, profile_id: str) -> Tuple[bool, str]:
        """删除休息姿态（仅非出厂预置）"""
        profile = self._profiles.get(profile_id)
        if not profile:
            return False, f"配置ID '{profile_id}' 不存在"

        if profile.is_factory_preset:
            return False, f"出厂预置姿态 '{profile.name}' 不可删除"

        del self._profiles[profile_id]
        print(f"[{self.module_id}] 休息姿态已删除: {profile_id}")
        return True, f"休息姿态 '{profile.name}' 已删除"

    # ==================== 状态查询 ====================

    def get_all_profiles(self) -> Dict[str, RestPostureProfile]:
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
    print("MCC-53 休息舒缓体态库 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC53-01] 查询待机站立→返回快速唤醒姿态")
    try:
        lib = MCC53_RestPostureLibrary()
        profile = lib.get_profile_by_type(RestPostureType.STANDBY)
        assert profile is not None
        assert profile.wakeup_time_ms < 200, "待机应快速唤醒"
        print(f"   待机: 节能{profile.estimated_power_save_pct}%, 唤醒{profile.wakeup_time_ms}ms")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC53-02] 查询深度节能→返回最低功耗")
    try:
        lib = MCC53_RestPostureLibrary()
        profile = lib.get_profile_by_type(RestPostureType.POWER_SAVE)
        assert profile is not None
        assert profile.estimated_power_save_pct > 70, "深度节能应>70%"
        assert profile.wakeup_time_ms > 500, "深度节能唤醒应较慢"
        print(f"   节能: {profile.estimated_power_save_pct}%, 唤醒{profile.wakeup_time_ms}ms")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC53-03] 根据休息深度推荐→返回匹配姿态")
    try:
        lib = MCC53_RestPostureLibrary()
        profile = lib.get_best_for_rest_level(RestLevel.DEEP)
        assert profile is not None
        assert profile.rest_level == RestLevel.DEEP
        print(f"   推荐: {profile.name}, 级别={profile.rest_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC53-04] 生成休息指令→输出完整参数")
    try:
        lib = MCC53_RestPostureLibrary()
        cmd = lib.generate_command("RST-P003")
        assert cmd is not None
        assert cmd.global_tension == 0.15
        assert cmd.estimated_power_save_pct == 50.0
        print(f"   指令: 张力={cmd.global_tension}, 节能={cmd.estimated_power_save_pct}%")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC53-05] 注册自定义休息姿态→成功")
    try:
        lib = MCC53_RestPostureLibrary()
        custom = RestPostureProfile(
            profile_id="RST-C001",
            name="靠墙休息",
            posture_type=RestPostureType.LEAN_WALL,
            rest_level=RestLevel.MODERATE,
            description="背靠墙壁，双手抱胸",
            joint_angles={"spine_flexion": -10.0, "shoulder_flexion": 0.0, "elbow_flexion": 80.0},
            global_tension=0.1, joint_stiffness_scale=0.1,
            damping_scale=0.9, estimated_power_save_pct=60.0,
            wakeup_time_ms=400.0
        )
        ok, msg = lib.register_profile(custom)
        assert ok
        assert lib.get_profile_by_id("RST-C001") is not None
        print(f"   注册: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC53-06] 删除预置姿态→拒绝")
    try:
        lib = MCC53_RestPostureLibrary()
        ok, msg = lib.delete_profile("RST-P001")
        assert not ok
        assert "不可删除" in msg
        print(f"   拒绝: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")