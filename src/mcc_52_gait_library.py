#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-52
模块名称: 个性化步态特征库
所属分区: 八、小脑外圈 · 独立外挂扩展隔离区
核心职责: 存储专属行走风格、步频、步幅、落脚节奏、躯体晃动特征，形成独有人格行走。
         不侵入实时运动主闭环、不占用强实时算力、独立存储、弱联动、平行隔离。
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class GaitStyle(Enum):
    """步态风格"""
    NORMAL = "normal"               # 正常步态
    BRISK = "brisk"                 # 轻快
    SLOW = "slow"                   # 缓步
    CONFIDENT = "confident"         # 自信（大步流星）
    CAUTIOUS = "cautious"           # 谨慎
    TIRED = "tired"                 # 疲惫
    ELEGANT = "elegant"             # 优雅
    HURRIED = "hurried"             # 匆忙


class FootStrikeType(Enum):
    """落脚类型"""
    HEEL_STRIKE = "heel_strike"     # 脚跟先着地
    MIDFOOT = "midfoot"             # 全脚掌
    FOREFOOT = "forefoot"           # 前脚掌


# ==================== 数据结构 ====================

@dataclass
class GaitProfile:
    """个性化步态配置"""
    profile_id: str = ""
    name: str = ""
    style: GaitStyle = GaitStyle.NORMAL
    description: str = ""
    # 步态时空参数
    step_frequency: float = 1.8         # 步频 (步/秒)
    step_length: float = 0.6            # 步幅 (m)
    step_width: float = 0.10            # 步宽 (m)
    step_height: float = 0.05           # 抬脚高度 (m)
    # 躯干运动
    trunk_sway_amplitude: float = 0.03  # 躯干左右晃动幅度 (m)
    trunk_forward_lean: float = 0.0     # 躯干前倾角度 (°)
    # 手臂摆动
    arm_swing_amplitude: float = 10.0   # 手臂摆动幅度 (°)
    arm_swing_symmetry: float = 1.0    # 左右对称性 [0-1]
    # 脚着地方式
    foot_strike: FootStrikeType = FootStrikeType.HEEL_STRIKE
    # 节奏与停顿
    double_support_ratio: float = 0.2  # 双支撑相占比
    cadence_variability: float = 0.05  # 步频变异性（越小越稳定）
    # 个性参数
    personality_traits: Dict[str, float] = field(default_factory=dict)  # 个性化微调
    # 出厂预置标记
    is_factory_preset: bool = False
    created_at: float = field(default_factory=time.time)
    tags: List[str] = field(default_factory=list)


@dataclass
class GaitQuery:
    """步态查询条件"""
    style: Optional[GaitStyle] = None
    keyword: Optional[str] = None
    max_results: int = 20


@dataclass
class GaitCommand:
    """步态执行指令（输出给步态控制器）"""
    profile_id: str = ""
    profile_name: str = ""
    step_frequency: float = 1.8
    step_length: float = 0.6
    step_width: float = 0.10
    step_height: float = 0.05
    trunk_sway_amplitude: float = 0.03
    trunk_forward_lean: float = 0.0
    arm_swing_amplitude: float = 10.0
    arm_swing_symmetry: float = 1.0
    foot_strike: FootStrikeType = FootStrikeType.HEEL_STRIKE
    double_support_ratio: float = 0.2
    cadence_variability: float = 0.05


# ==================== 出厂预置步态 ====================

def _build_preset_gaits() -> Dict[str, GaitProfile]:
    """构建出厂预置步态配置"""
    presets = {}

    # 正常步态
    normal = GaitProfile(
        profile_id="GAT-P001",
        name="正常步态",
        style=GaitStyle.NORMAL,
        description="日常自然行走，各项参数居中",
        step_frequency=1.8, step_length=0.6, step_width=0.10,
        step_height=0.05, trunk_sway_amplitude=0.03,
        trunk_forward_lean=0.0, arm_swing_amplitude=10.0,
        arm_swing_symmetry=1.0, foot_strike=FootStrikeType.HEEL_STRIKE,
        double_support_ratio=0.2, cadence_variability=0.05,
        is_factory_preset=True,
        tags=["基础", "日常"]
    )
    presets[normal.profile_id] = normal

    # 自信步态
    confident = GaitProfile(
        profile_id="GAT-P002",
        name="自信步态",
        style=GaitStyle.CONFIDENT,
        description="大步流星，躯干挺直，手臂摆动有力",
        step_frequency=1.6, step_length=0.75, step_width=0.08,
        step_height=0.06, trunk_sway_amplitude=0.02,
        trunk_forward_lean=0.0, arm_swing_amplitude=15.0,
        arm_swing_symmetry=1.0, foot_strike=FootStrikeType.HEEL_STRIKE,
        double_support_ratio=0.15, cadence_variability=0.03,
        personality_traits={"assertiveness": 0.8, "energy": 0.7},
        is_factory_preset=True,
        tags=["自信", "有力", "职场"]
    )
    presets[confident.profile_id] = confident

    # 缓步
    slow = GaitProfile(
        profile_id="GAT-P003",
        name="缓步",
        style=GaitStyle.SLOW,
        description="悠闲漫步，步伐小，节奏慢",
        step_frequency=1.2, step_length=0.45, step_width=0.12,
        step_height=0.03, trunk_sway_amplitude=0.04,
        trunk_forward_lean=2.0, arm_swing_amplitude=6.0,
        arm_swing_symmetry=0.9, foot_strike=FootStrikeType.MIDFOOT,
        double_support_ratio=0.25, cadence_variability=0.08,
        personality_traits={"energy": 0.3, "urgency": 0.1},
        is_factory_preset=True,
        tags=["悠闲", "慢走", "放松"]
    )
    presets[slow.profile_id] = slow

    # 疲惫步态
    tired = GaitProfile(
        profile_id="GAT-P004",
        name="疲惫步态",
        style=GaitStyle.TIRED,
        description="脚步拖沓，步幅小，躯干前倾",
        step_frequency=1.4, step_length=0.4, step_width=0.15,
        step_height=0.02, trunk_sway_amplitude=0.06,
        trunk_forward_lean=5.0, arm_swing_amplitude=4.0,
        arm_swing_symmetry=0.7, foot_strike=FootStrikeType.MIDFOOT,
        double_support_ratio=0.3, cadence_variability=0.12,
        personality_traits={"energy": 0.1, "vitality": 0.2},
        is_factory_preset=True,
        tags=["疲惫", "拖沓", "低能量"]
    )
    presets[tired.profile_id] = tired

    # 优雅步态
    elegant = GaitProfile(
        profile_id="GAT-P005",
        name="优雅步态",
        style=GaitStyle.ELEGANT,
        description="步伐轻盈，躯干稳定，手臂柔和摆动",
        step_frequency=1.7, step_length=0.55, step_width=0.06,
        step_height=0.04, trunk_sway_amplitude=0.02,
        trunk_forward_lean=0.0, arm_swing_amplitude=8.0,
        arm_swing_symmetry=1.0, foot_strike=FootStrikeType.FOREFOOT,
        double_support_ratio=0.18, cadence_variability=0.03,
        personality_traits={"grace": 0.9, "poise": 0.8},
        is_factory_preset=True,
        tags=["优雅", "轻盈", "仪式"]
    )
    presets[elegant.profile_id] = elegant

    return presets


# ==================== 主类定义 ====================

class MCC52_GaitLibrary:
    """
    MCC-52 个性化步态特征库

    负责:
    1. 存储管理多种步态风格配置
    2. 提供按风格/关键词查询接口
    3. 支持自定义步态注册
    4. 出厂预置步态只读保护
    5. 输出标准化步态执行指令供小脑执行
    """

    def __init__(self):
        self.module_id = "MCC-52"

        # 步态配置存储
        self._profiles: Dict[str, GaitProfile] = _build_preset_gaits()

        # 统计
        self._total_queries = 0
        self._total_calls = 0

        print(f"[{self.module_id}] 个性化步态特征库初始化完成 "
              f"(预置{len(self._profiles)}项步态)")

    # ==================== 查询接口 ====================

    def get_profile_by_style(self, style: GaitStyle) -> Optional[GaitProfile]:
        """根据步态风格获取配置"""
        self._total_queries += 1
        for profile in self._profiles.values():
            if profile.style == style:
                self._total_calls += 1
                return profile
        return None

    def get_profile_by_id(self, profile_id: str) -> Optional[GaitProfile]:
        """根据ID获取配置"""
        return self._profiles.get(profile_id)

    def query_profiles(self, query: GaitQuery) -> List[GaitProfile]:
        """按条件查询步态配置"""
        results = []
        for profile in self._profiles.values():
            if query.style and profile.style != query.style:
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

    def list_all_styles(self) -> List[GaitStyle]:
        """列出所有已配置的步态风格"""
        return list(set(p.style for p in self._profiles.values()))

    # ==================== 指令生成 ====================

    def generate_command(self, profile_id: str) -> Optional[GaitCommand]:
        """
        生成步态执行指令

        Args:
            profile_id: 步态配置ID

        Returns:
            标准化步态指令
        """
        profile = self._profiles.get(profile_id)
        if not profile:
            return None

        self._total_calls += 1
        return GaitCommand(
            profile_id=profile.profile_id,
            profile_name=profile.name,
            step_frequency=profile.step_frequency,
            step_length=profile.step_length,
            step_width=profile.step_width,
            step_height=profile.step_height,
            trunk_sway_amplitude=profile.trunk_sway_amplitude,
            trunk_forward_lean=profile.trunk_forward_lean,
            arm_swing_amplitude=profile.arm_swing_amplitude,
            arm_swing_symmetry=profile.arm_swing_symmetry,
            foot_strike=profile.foot_strike,
            double_support_ratio=profile.double_support_ratio,
            cadence_variability=profile.cadence_variability
        )

    # ==================== 混合步态 ====================

    def blend_profiles(
        self,
        primary_id: str,
        secondary_id: str,
        blend_ratio: float = 0.3
    ) -> Optional[GaitProfile]:
        """
        混合两种步态生成过渡配置

        Args:
            primary_id: 主导步态ID
            secondary_id: 次要步态ID
            blend_ratio: 次要步态权重 [0,1]

        Returns:
            混合后的步态配置
        """
        p1 = self._profiles.get(primary_id)
        p2 = self._profiles.get(secondary_id)

        if not p1:
            return p2
        if not p2:
            return p1

        r = max(0.0, min(1.0, blend_ratio))
        return GaitProfile(
            profile_id=f"GAT-BLD-{uuid.uuid4().hex[:6]}",
            name=f"{p1.name}+{p2.name}",
            style=p1.style,
            description=f"混合{p1.name}({1-r:.0%})与{p2.name}({r:.0%})",
            step_frequency=p1.step_frequency * (1 - r) + p2.step_frequency * r,
            step_length=p1.step_length * (1 - r) + p2.step_length * r,
            step_width=p1.step_width * (1 - r) + p2.step_width * r,
            step_height=p1.step_height * (1 - r) + p2.step_height * r,
            trunk_sway_amplitude=p1.trunk_sway_amplitude * (1 - r) + p2.trunk_sway_amplitude * r,
            trunk_forward_lean=p1.trunk_forward_lean * (1 - r) + p2.trunk_forward_lean * r,
            arm_swing_amplitude=p1.arm_swing_amplitude * (1 - r) + p2.arm_swing_amplitude * r,
            arm_swing_symmetry=p1.arm_swing_symmetry * (1 - r) + p2.arm_swing_symmetry * r,
            foot_strike=p1.foot_strike if r < 0.5 else p2.foot_strike,
            double_support_ratio=p1.double_support_ratio * (1 - r) + p2.double_support_ratio * r,
            cadence_variability=p1.cadence_variability * (1 - r) + p2.cadence_variability * r,
            is_factory_preset=False
        )

    # ==================== 注册接口 ====================

    def register_profile(self, profile: GaitProfile) -> Tuple[bool, str]:
        """注册自定义步态配置"""
        if profile.profile_id in self._profiles:
            return False, f"配置ID '{profile.profile_id}' 已存在"

        profile.is_factory_preset = False
        profile.created_at = time.time()
        self._profiles[profile.profile_id] = profile

        print(f"[{self.module_id}] 新步态注册: {profile.profile_id} ({profile.name})")
        return True, f"步态 '{profile.name}' 注册成功"

    # ==================== 删除接口 ====================

    def delete_profile(self, profile_id: str) -> Tuple[bool, str]:
        """删除步态配置（仅非出厂预置）"""
        profile = self._profiles.get(profile_id)
        if not profile:
            return False, f"配置ID '{profile_id}' 不存在"

        if profile.is_factory_preset:
            return False, f"出厂预置步态 '{profile.name}' 不可删除"

        del self._profiles[profile_id]
        print(f"[{self.module_id}] 步态已删除: {profile_id}")
        return True, f"步态 '{profile.name}' 已删除"

    # ==================== 状态查询 ====================

    def get_all_profiles(self) -> Dict[str, GaitProfile]:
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
    print("MCC-52 个性化步态特征库 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC52-01] 查询正常步态→返回标准参数")
    try:
        lib = MCC52_GaitLibrary()
        profile = lib.get_profile_by_style(GaitStyle.NORMAL)
        assert profile is not None
        assert 0.5 < profile.step_length < 0.8
        print(f"   正常: 步频={profile.step_frequency}, 步幅={profile.step_length}m")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC52-02] 查询自信步态→大步幅高摆臂")
    try:
        lib = MCC52_GaitLibrary()
        profile = lib.get_profile_by_style(GaitStyle.CONFIDENT)
        assert profile is not None
        assert profile.step_length > 0.7, "自信步态应大步幅"
        assert profile.arm_swing_amplitude > 12, "自信步态应大摆臂"
        print(f"   自信: 步幅={profile.step_length}m, 摆臂={profile.arm_swing_amplitude}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC52-03] 生成步态指令→输出完整参数")
    try:
        lib = MCC52_GaitLibrary()
        cmd = lib.generate_command("GAT-P001")
        assert cmd is not None
        assert cmd.step_frequency == 1.8
        assert cmd.foot_strike == FootStrikeType.HEEL_STRIKE
        print(f"   指令: 步频={cmd.step_frequency}, 落脚={cmd.foot_strike.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC52-04] 混合步态→生成过渡配置")
    try:
        lib = MCC52_GaitLibrary()
        blended = lib.blend_profiles("GAT-P001", "GAT-P002", 0.5)
        assert blended is not None
        assert 0.6 < blended.step_length < 0.75, "混合步幅应在两值之间"
        print(f"   混合(正常50%+自信50%): 步幅={blended.step_length:.2f}m")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC52-05] 注册自定义步态→成功")
    try:
        lib = MCC52_GaitLibrary()
        custom = GaitProfile(
            profile_id="GAT-C001",
            name="猫步",
            style=GaitStyle.ELEGANT,
            description="模特猫步，一字步",
            step_frequency=1.5, step_length=0.5, step_width=0.0,
            step_height=0.04, trunk_sway_amplitude=0.05,
            trunk_forward_lean=0.0, arm_swing_amplitude=6.0,
            arm_swing_symmetry=1.0, foot_strike=FootStrikeType.FOREFOOT,
            double_support_ratio=0.1, cadence_variability=0.02
        )
        ok, msg = lib.register_profile(custom)
        assert ok
        result = lib.get_profile_by_id("GAT-C001")
        assert result is not None
        assert result.name == "猫步"
        print(f"   注册: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC52-06] 删除预置步态→拒绝")
    try:
        lib = MCC52_GaitLibrary()
        ok, msg = lib.delete_profile("GAT-P001")
        assert not ok
        assert "不可删除" in msg
        print(f"   拒绝: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")