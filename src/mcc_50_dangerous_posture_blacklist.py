#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-50
模块名称: 高危姿态永久规避库
所属分区: 八、小脑外圈 · 独立外挂扩展隔离区
核心职责: 记录易受伤、易失衡、超限挤压、畸形扭曲姿态，永久禁止调用。
         不侵入实时运动主闭环、不占用强实时算力、独立存储、弱联动、平行隔离。
         不影响基础平衡与生存运动，但任何内核模块调用均需先过此库查询。
"""

from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class DangerLevel(Enum):
    """危险等级"""
    HIGH = "high"               # 高危险（可能导致失衡或轻度损伤）
    SEVERE = "severe"           # 严重危险（可能导致关节超限或中度损伤）
    FATAL = "fatal"             # 致命危险（可能导致结构损毁或不可逆损伤）


class AvoidReason(Enum):
    """规避原因"""
    IMBALANCE = "imbalance"                     # 失衡风险
    JOINT_LIMIT_EXCEED = "joint_limit_exceed"   # 关节超限
    CRUSH_RISK = "crush_risk"                   # 挤压风险
    TWIST_DEFORMITY = "twist_deformity"         # 扭曲形变
    SELF_COLLISION = "self_collision"           # 自碰撞
    STRUCTURAL_DAMAGE = "structural_damage"     # 结构损伤
    FALL_HAZARD = "fall_hazard"                 # 跌倒危险
    OVERLOAD = "overload"                       # 过载


# ==================== 数据结构 ====================

@dataclass
class DangerousPostureEntry:
    """高危姿态条目"""
    entry_id: str = ""
    name: str = ""                              # 姿态名称
    danger_level: DangerLevel = DangerLevel.HIGH
    avoid_reasons: List[AvoidReason] = field(default_factory=list)
    description: str = ""                       # 详细描述（为何危险）
    # 姿态特征（符合条件即判定为高危）
    joint_conditions: Dict[str, Tuple[float, float]] = field(default_factory=dict)  # 关节:(下限,上限)
    torque_conditions: Dict[str, float] = field(default_factory=dict)               # 关节力矩上限(Nm)
    temperature_conditions: Dict[str, float] = field(default_factory=dict)           # 关节温度上限(°C)
    # 标记
    is_factory_preset: bool = True
    created_at: float = field(default_factory=time.time)
    tags: List[str] = field(default_factory=list)


@dataclass
class DangerQuery:
    """高危姿态查询"""
    danger_level: Optional[DangerLevel] = None
    avoid_reason: Optional[AvoidReason] = None
    affected_joint: Optional[str] = None
    keyword: Optional[str] = None
    max_results: int = 20


@dataclass
class DangerCheckResult:
    """危险检查结果"""
    is_dangerous: bool = False
    matched_entries: List[DangerousPostureEntry] = field(default_factory=list)
    highest_level: Optional[DangerLevel] = None
    forbidden_joints: Set[str] = field(default_factory=set)


# ==================== 出厂预置高危姿态 ====================

def _build_preset_dangerous_postures() -> Dict[str, DangerousPostureEntry]:
    """构建出厂预置高危姿态黑名单"""
    presets = {}

    # 1. 极限脊柱后伸
    spine_hyperextension = DangerousPostureEntry(
        entry_id="DNG-P001",
        name="极限脊柱后伸",
        danger_level=DangerLevel.SEVERE,
        avoid_reasons=[AvoidReason.JOINT_LIMIT_EXCEED, AvoidReason.STRUCTURAL_DAMAGE],
        description="脊柱后伸超过25°可能导致腰椎间盘挤压和平衡失控",
        joint_conditions={"spine_flexion": (-90.0, -25.0)},
        is_factory_preset=True,
        tags=["脊柱", "超伸", "后仰"]
    )
    presets[spine_hyperextension.entry_id] = spine_hyperextension

    # 2. 膝关节反向屈曲
    knee_hyperextension = DangerousPostureEntry(
        entry_id="DNG-P002",
        name="膝关节反向屈曲",
        danger_level=DangerLevel.FATAL,
        avoid_reasons=[AvoidReason.JOINT_LIMIT_EXCEED, AvoidReason.STRUCTURAL_DAMAGE, AvoidReason.FALL_HAZARD],
        description="膝关节伸展超过-10°（反向屈曲）将导致韧带撕裂和结构损坏",
        joint_conditions={"knee_flexion": (-30.0, -10.0)},
        is_factory_preset=True,
        tags=["膝关节", "反向屈曲", "致命"]
    )
    presets[knee_hyperextension.entry_id] = knee_hyperextension

    # 3. 双臂极限交叉
    arm_cross_extreme = DangerousPostureEntry(
        entry_id="DNG-P003",
        name="双臂极限交叉内收",
        danger_level=DangerLevel.HIGH,
        avoid_reasons=[AvoidReason.SELF_COLLISION, AvoidReason.CRUSH_RISK],
        description="双臂同时内收超过60°可能导致胸腔压迫和肩关节碰撞",
        joint_conditions={
            "left_shoulder_adduction": (-90.0, -60.0),
            "right_shoulder_adduction": (-90.0, -60.0)
        },
        is_factory_preset=True,
        tags=["双臂", "交叉", "内收", "挤压"]
    )
    presets[arm_cross_extreme.entry_id] = arm_cross_extreme

    # 4. 单腿深蹲极限
    single_leg_deep_squat = DangerousPostureEntry(
        entry_id="DNG-P004",
        name="单腿极限深蹲",
        danger_level=DangerLevel.SEVERE,
        avoid_reasons=[AvoidReason.IMBALANCE, AvoidReason.OVERLOAD, AvoidReason.FALL_HAZARD],
        description="单腿支撑时膝关节屈曲超过120°且髋关节屈曲超过100°，极易失衡跌倒",
        joint_conditions={
            "knee_flexion": (120.0, 150.0),
            "hip_flexion": (100.0, 130.0)
        },
        torque_conditions={"knee_flexion": 30.0, "hip_flexion": 40.0},
        is_factory_preset=True,
        tags=["单腿", "深蹲", "失衡", "跌倒"]
    )
    presets[single_leg_deep_squat.entry_id] = single_leg_deep_squat

    # 5. 颈部极限扭转
    neck_extreme_twist = DangerousPostureEntry(
        entry_id="DNG-P005",
        name="颈部极限扭转",
        danger_level=DangerLevel.FATAL,
        avoid_reasons=[AvoidReason.TWIST_DEFORMITY, AvoidReason.JOINT_LIMIT_EXCEED, AvoidReason.STRUCTURAL_DAMAGE],
        description="颈椎旋转超过80°或屈曲超过50°将导致颈椎损伤和传感器失灵",
        joint_conditions={
            "neck_rotation": (-90.0, -80.0),
            "neck_flexion": (-60.0, -50.0)
        },
        is_factory_preset=True,
        tags=["颈部", "扭转", "致命"]
    )
    presets[neck_extreme_twist.entry_id] = neck_extreme_twist

    return presets


# ==================== 主类定义 ====================

class MCC50_DangerousPostureBlacklist:
    """
    MCC-50 高危姿态永久规避库

    负责:
    1. 存储高危姿态清单及其危险条件
    2. 快速检查给定姿态是否落入黑名单
    3. 支持高危姿态的增删改查（预置不可删）
    4. 出厂预置一批常见致命/高危姿态
    5. 对外输出拦截清单和禁止关节集合
    """

    def __init__(self):
        self.module_id = "MCC-50"

        # 高危姿态存储
        self._entries: Dict[str, DangerousPostureEntry] = _build_preset_dangerous_postures()

        # 统计
        self._total_queries = 0
        self._total_blocks = 0

        print(f"[{self.module_id}] 高危姿态永久规避库初始化完成 "
              f"(预置{len(self._entries)}条高危规则)")

    # ==================== 危险检查 ====================

    def check_danger(
        self,
        joint_angles: Dict[str, float],
        joint_torques: Optional[Dict[str, float]] = None,
        joint_temperatures: Optional[Dict[str, float]] = None
    ) -> DangerCheckResult:
        """
        检查当前/目标姿态是否命中高危黑名单

        Args:
            joint_angles: 待检查的关节角度
            joint_torques: 关节力矩（可选）
            joint_temperatures: 关节温度（可选）

        Returns:
            危险检查结果（是否危险、匹配条目、最高等级、禁止关节）
        """
        self._total_queries += 1
        matched = []
        forbidden_joints: Set[str] = set()

        for entry in self._entries.values():
            is_match = True

            # 检查关节角度条件（所有条件必须同时满足）
            for joint, (lower, upper) in entry.joint_conditions.items():
                angle = joint_angles.get(joint)
                if angle is None:
                    is_match = False
                    break
                if not (lower <= angle <= upper):
                    is_match = False
                    break

            # 力矩条件（可选，若提供则检查）
            if is_match and joint_torques and entry.torque_conditions:
                for joint, max_torque in entry.torque_conditions.items():
                    actual_torque = joint_torques.get(joint, 0.0)
                    if abs(actual_torque) > max_torque:
                        # 力矩超限视为匹配
                        continue
                    else:
                        is_match = False
                        break

            # 温度条件（可选）
            if is_match and joint_temperatures and entry.temperature_conditions:
                for joint, max_temp in entry.temperature_conditions.items():
                    actual_temp = joint_temperatures.get(joint, 0.0)
                    if actual_temp > max_temp:
                        continue
                    else:
                        is_match = False
                        break

            if is_match:
                matched.append(entry)
                # 收集被禁止的关节
                for joint in entry.joint_conditions:
                    forbidden_joints.add(joint)

        if matched:
            self._total_blocks += 1
            highest = max(matched, key=lambda e: {
                DangerLevel.HIGH: 1, DangerLevel.SEVERE: 2, DangerLevel.FATAL: 3
            }[e.danger_level])
            return DangerCheckResult(
                is_dangerous=True,
                matched_entries=matched,
                highest_level=highest.danger_level,
                forbidden_joints=forbidden_joints
            )

        return DangerCheckResult()

    # ==================== 查询接口 ====================

    def query_entries(self, query: DangerQuery) -> List[DangerousPostureEntry]:
        """
        按条件查询高危姿态条目

        Args:
            query: 查询条件

        Returns:
            匹配的高危条目列表
        """
        results = []
        for entry in self._entries.values():
            if query.danger_level and entry.danger_level != query.danger_level:
                continue
            if query.avoid_reason and query.avoid_reason not in entry.avoid_reasons:
                continue
            if query.affected_joint:
                if query.affected_joint not in entry.joint_conditions:
                    continue
            if query.keyword:
                kw = query.keyword.lower()
                if kw not in entry.name.lower() and kw not in entry.description.lower():
                    if not any(kw in tag.lower() for tag in entry.tags):
                        continue

            results.append(entry)
            if len(results) >= query.max_results:
                break

        return results

    def get_entry_by_id(self, entry_id: str) -> Optional[DangerousPostureEntry]:
        return self._entries.get(entry_id)

    # ==================== 注册接口 ====================

    def register_entry(self, entry: DangerousPostureEntry) -> Tuple[bool, str]:
        """
        注册高危姿态条目

        Args:
            entry: 高危姿态条目

        Returns:
            (成功标志, 消息)
        """
        if entry.entry_id in self._entries:
            return False, f"条目ID '{entry.entry_id}' 已存在"

        if not entry.joint_conditions:
            return False, "必须至少定义一个关节条件范围"

        entry.is_factory_preset = False
        entry.created_at = time.time()
        self._entries[entry.entry_id] = entry

        print(f"[{self.module_id}] 新高危条目注册: {entry.entry_id} ({entry.name})")
        return True, f"高危条目 '{entry.name}' 注册成功"

    # ==================== 删除接口 ====================

    def delete_entry(self, entry_id: str) -> Tuple[bool, str]:
        """
        删除高危条目（仅非出厂预置）

        Args:
            entry_id: 条目ID

        Returns:
            (成功标志, 消息)
        """
        entry = self._entries.get(entry_id)
        if not entry:
            return False, f"条目ID '{entry_id}' 不存在"

        if entry.is_factory_preset:
            return False, f"出厂预置高危条目 '{entry.name}' 不可删除"

        del self._entries[entry_id]
        print(f"[{self.module_id}] 高危条目已删除: {entry_id}")
        return True, f"高危条目 '{entry.name}' 已删除"

    # ==================== 批量查询 ====================

    def get_forbidden_joints(self, joint_angles: Dict[str, float]) -> Set[str]:
        """快速获取给定姿态下所有被禁止的关节"""
        result = self.check_danger(joint_angles)
        return result.forbidden_joints

    # ==================== 状态查询 ====================

    def get_all_entries(self) -> Dict[str, DangerousPostureEntry]:
        return dict(self._entries)

    def get_entry_count(self) -> int:
        return len(self._entries)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_entries": len(self._entries),
            "preset_count": sum(1 for e in self._entries.values() if e.is_factory_preset),
            "custom_count": sum(1 for e in self._entries.values() if not e.is_factory_preset),
            "total_queries": self._total_queries,
            "total_blocks": self._total_blocks,
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-50 高危姿态永久规避库 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC50-01] 正常姿态→不命中")
    try:
        lib = MCC50_DangerousPostureBlacklist()
        result = lib.check_danger({
            "spine_flexion": 0.0, "knee_flexion": 10.0,
            "left_shoulder_adduction": 0.0, "right_shoulder_adduction": 0.0
        })
        assert not result.is_dangerous
        print("   正常姿态: 无命中")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC50-02] 脊柱后伸超限→命中高危")
    try:
        lib = MCC50_DangerousPostureBlacklist()
        result = lib.check_danger({"spine_flexion": -30.0})
        assert result.is_dangerous
        assert result.highest_level == DangerLevel.SEVERE
        assert "spine_flexion" in result.forbidden_joints
        print(f"   命中: {len(result.matched_entries)}条, 等级={result.highest_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC50-03] 膝盖反向屈曲→命中致命")
    try:
        lib = MCC50_DangerousPostureBlacklist()
        result = lib.check_danger({"knee_flexion": -15.0})
        assert result.is_dangerous
        assert result.highest_level == DangerLevel.FATAL
        print(f"   命中: 等级={result.highest_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC50-04] 双臂交叉内收→命中")
    try:
        lib = MCC50_DangerousPostureBlacklist()
        result = lib.check_danger({
            "left_shoulder_adduction": -70.0,
            "right_shoulder_adduction": -65.0
        })
        assert result.is_dangerous
        assert result.highest_level == DangerLevel.HIGH
        print(f"   命中: 条目数={len(result.matched_entries)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC50-05] 注册自定义高危条目→成功")
    try:
        lib = MCC50_DangerousPostureBlacklist()
        entry = DangerousPostureEntry(
            entry_id="DNG-C001",
            name="腕关节极限背伸",
            danger_level=DangerLevel.HIGH,
            avoid_reasons=[AvoidReason.JOINT_LIMIT_EXCEED],
            description="腕关节背伸超过70°",
            joint_conditions={"wrist_extension": (70.0, 90.0)}
        )
        ok, msg = lib.register_entry(entry)
        assert ok
        result = lib.check_danger({"wrist_extension": 80.0})
        assert result.is_dangerous
        print(f"   注册并验证: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC50-06] 删除预置条目→拒绝")
    try:
        lib = MCC50_DangerousPostureBlacklist()
        ok, msg = lib.delete_entry("DNG-P001")
        assert not ok
        assert "不可删除" in msg
        print(f"   拒绝: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")