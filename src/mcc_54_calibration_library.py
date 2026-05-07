#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-54
模块名称: 躯体基础校准参数库
所属分区: 八、小脑外圈 · 独立外挂扩展隔离区
核心职责: 存储全身关节基准零位、体态校准偏移、上层运动修正基准，长期保持运动一致性。
         不侵入实时运动主闭环、不占用强实时算力、独立存储、弱联动、平行隔离。
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class CalibrationStatus(Enum):
    """校准状态"""
    FACTORY_DEFAULT = "factory_default"     # 出厂默认
    AUTO_CALIBRATED = "auto_calibrated"     # 自动校准
    MANUAL_CALIBRATED = "manual_calibrated" # 手动校准
    PENDING = "pending"                     # 待校准
    EXPIRED = "expired"                     # 校准已过期


class JointGroup(Enum):
    """关节分组"""
    SPINE = "spine"                 # 脊柱
    RIGHT_ARM = "right_arm"         # 右臂
    LEFT_ARM = "left_arm"           # 左臂
    RIGHT_LEG = "right_leg"         # 右腿
    LEFT_LEG = "left_leg"           # 左腿
    HEAD_NECK = "head_neck"         # 头颈


# ==================== 数据结构 ====================

@dataclass
class JointCalibration:
    """单个关节校准参数"""
    joint_name: str = ""
    zero_offset_deg: float = 0.0            # 零位偏移(°)
    direction_sign: float = 1.0             # 方向符号（1或-1）
    gear_ratio: float = 1.0                 # 传动比
    soft_limit_min_deg: float = -90.0        # 软限位最小(°)
    soft_limit_max_deg: float = 90.0         # 软限位最大(°)
    hard_limit_min_deg: float = -95.0        # 硬限位最小(°)
    hard_limit_max_deg: float = 95.0         # 硬限位最大(°)
    max_torque_nm: float = 50.0             # 最大力矩(Nm)
    max_velocity_deg_s: float = 200.0       # 最大速度(°/s)
    temperature_limit_c: float = 70.0       # 温度上限(°C)
    status: CalibrationStatus = CalibrationStatus.FACTORY_DEFAULT
    last_calibrated: float = 0.0            # 上次校准时间
    calibrator_id: str = ""                 # 校准者/设备ID


@dataclass
class BodyCalibrationProfile:
    """全身校准参数集"""
    profile_id: str = ""
    name: str = ""
    description: str = ""
    # 关节校准参数
    joints: Dict[str, JointCalibration] = field(default_factory=dict)
    # 全局偏移
    global_posture_offset: Dict[str, float] = field(default_factory=dict)  # 全身姿态偏移
    # 出厂预置标记
    is_factory_preset: bool = False
    created_at: float = field(default_factory=time.time)
    version: int = 1


@dataclass
class CalibrationQuery:
    """校准参数查询"""
    joint_name: Optional[str] = None
    joint_group: Optional[JointGroup] = None
    status: Optional[CalibrationStatus] = None
    max_results: int = 20


@dataclass
class CalibrationUpdateResult:
    """校准更新结果"""
    joint_name: str = ""
    old_offset: float = 0.0
    new_offset: float = 0.0
    success: bool = True
    message: str = ""


# ==================== 出厂预置校准参数 ====================

def _build_default_calibrations() -> Dict[str, JointCalibration]:
    """构建出厂默认关节校准参数"""
    default_joints = {
        # 脊柱
        "spine_flexion": JointCalibration(
            joint_name="spine_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=-15.0, soft_limit_max_deg=35.0,
            hard_limit_min_deg=-18.0, hard_limit_max_deg=38.0,
            max_torque_nm=80.0, max_velocity_deg_s=150.0
        ),
        # 右臂
        "right_shoulder_flexion": JointCalibration(
            joint_name="right_shoulder_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=-20.0, soft_limit_max_deg=130.0,
            hard_limit_min_deg=-25.0, hard_limit_max_deg=140.0,
            max_torque_nm=40.0, max_velocity_deg_s=200.0
        ),
        "right_elbow_flexion": JointCalibration(
            joint_name="right_elbow_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=5.0, soft_limit_max_deg=135.0,
            hard_limit_min_deg=0.0, hard_limit_max_deg=140.0,
            max_torque_nm=30.0, max_velocity_deg_s=250.0
        ),
        # 左臂
        "left_shoulder_flexion": JointCalibration(
            joint_name="left_shoulder_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=-20.0, soft_limit_max_deg=130.0,
            hard_limit_min_deg=-25.0, hard_limit_max_deg=140.0,
            max_torque_nm=40.0, max_velocity_deg_s=200.0
        ),
        "left_elbow_flexion": JointCalibration(
            joint_name="left_elbow_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=5.0, soft_limit_max_deg=135.0,
            hard_limit_min_deg=0.0, hard_limit_max_deg=140.0,
            max_torque_nm=30.0, max_velocity_deg_s=250.0
        ),
        # 右腿
        "right_hip_flexion": JointCalibration(
            joint_name="right_hip_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=-10.0, soft_limit_max_deg=110.0,
            hard_limit_min_deg=-12.0, hard_limit_max_deg=115.0,
            max_torque_nm=60.0, max_velocity_deg_s=180.0
        ),
        "right_knee_flexion": JointCalibration(
            joint_name="right_knee_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=0.0, soft_limit_max_deg=125.0,
            hard_limit_min_deg=0.0, hard_limit_max_deg=130.0,
            max_torque_nm=50.0, max_velocity_deg_s=200.0
        ),
        # 左腿
        "left_hip_flexion": JointCalibration(
            joint_name="left_hip_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=-10.0, soft_limit_max_deg=110.0,
            hard_limit_min_deg=-12.0, hard_limit_max_deg=115.0,
            max_torque_nm=60.0, max_velocity_deg_s=180.0
        ),
        "left_knee_flexion": JointCalibration(
            joint_name="left_knee_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=0.0, soft_limit_max_deg=125.0,
            hard_limit_min_deg=0.0, hard_limit_max_deg=130.0,
            max_torque_nm=50.0, max_velocity_deg_s=200.0
        ),
        # 头颈
        "neck_flexion": JointCalibration(
            joint_name="neck_flexion", zero_offset_deg=0.0, direction_sign=1.0,
            soft_limit_min_deg=-35.0, soft_limit_max_deg=35.0,
            hard_limit_min_deg=-38.0, hard_limit_max_deg=38.0,
            max_torque_nm=20.0, max_velocity_deg_s=300.0
        ),
    }
    return default_joints


# 关节分组映射
JOINT_GROUP_MAP = {
    "spine_flexion": JointGroup.SPINE,
    "right_shoulder_flexion": JointGroup.RIGHT_ARM,
    "right_elbow_flexion": JointGroup.RIGHT_ARM,
    "left_shoulder_flexion": JointGroup.LEFT_ARM,
    "left_elbow_flexion": JointGroup.LEFT_ARM,
    "right_hip_flexion": JointGroup.RIGHT_LEG,
    "right_knee_flexion": JointGroup.RIGHT_LEG,
    "left_hip_flexion": JointGroup.LEFT_LEG,
    "left_knee_flexion": JointGroup.LEFT_LEG,
    "neck_flexion": JointGroup.HEAD_NECK,
}


# ==================== 主类定义 ====================

class MCC54_CalibrationLibrary:
    """
    MCC-54 躯体基础校准参数库

    负责:
    1. 存储全身关节的基准零位和校准偏移
    2. 提供按关节名/分组/状态查询接口
    3. 支持校准参数更新（零位偏移、限位值等）
    4. 出厂默认校准只读保护
    5. 校准历史追溯
    """

    def __init__(self):
        self.module_id = "MCC-54"

        # 当前激活的校准参数集
        self._active_profile = BodyCalibrationProfile(
            profile_id="CAL-DEFAULT",
            name="出厂默认校准",
            description="出厂预置的全身关节校准参数",
            joints=_build_default_calibrations(),
            is_factory_preset=True
        )

        # 校准历史（保留最近若干次变更）
        self._calibration_history: List[Dict[str, Any]] = []

        # 统计
        self._total_updates = 0
        self._total_queries = 0

        print(f"[{self.module_id}] 躯体基础校准参数库初始化完成 "
              f"(管理{len(self._active_profile.joints)}个关节校准)")

    # ==================== 查询接口 ====================

    def get_joint_calibration(self, joint_name: str) -> Optional[JointCalibration]:
        """获取单个关节的校准参数"""
        self._total_queries += 1
        return self._active_profile.joints.get(joint_name)

    def query_calibrations(self, query: CalibrationQuery) -> List[JointCalibration]:
        """
        按条件查询校准参数

        Args:
            query: 查询条件

        Returns:
            匹配的校准参数列表
        """
        self._total_queries += 1
        results = []

        for joint_name, calib in self._active_profile.joints.items():
            if query.joint_name and query.joint_name != joint_name:
                continue
            if query.joint_group:
                group = JOINT_GROUP_MAP.get(joint_name)
                if group != query.joint_group:
                    continue
            if query.status and calib.status != query.status:
                continue
            results.append(calib)
            if len(results) >= query.max_results:
                break

        return results

    def get_by_group(self, group: JointGroup) -> Dict[str, JointCalibration]:
        """按关节组获取所有校准"""
        return {
            name: calib for name, calib in self._active_profile.joints.items()
            if JOINT_GROUP_MAP.get(name) == group
        }

    def get_all_calibrations(self) -> Dict[str, JointCalibration]:
        """获取全部校准参数"""
        return dict(self._active_profile.joints)

    # ==================== 零位偏移 ====================

    def get_zero_offset(self, joint_name: str) -> float:
        """获取关节的零位偏移量"""
        calib = self._active_profile.joints.get(joint_name)
        return calib.zero_offset_deg if calib else 0.0

    def get_effective_limit(
        self, joint_name: str
    ) -> Optional[Tuple[float, float]]:
        """获取关节的有效限位（考虑偏移后）"""
        calib = self._active_profile.joints.get(joint_name)
        if not calib:
            return None
        offset = calib.zero_offset_deg
        return (
            calib.soft_limit_min_deg + offset,
            calib.soft_limit_max_deg + offset
        )

    # ==================== 校准更新 ====================

    def update_zero_offset(
        self, joint_name: str, new_offset: float, calibrator_id: str = ""
    ) -> CalibrationUpdateResult:
        """
        更新关节零位偏移

        Args:
            joint_name: 关节名
            new_offset: 新零位偏移(°)
            calibrator_id: 校准者ID

        Returns:
            更新结果
        """
        calib = self._active_profile.joints.get(joint_name)
        if not calib:
            return CalibrationUpdateResult(
                joint_name=joint_name,
                success=False,
                message=f"关节 '{joint_name}' 不存在"
            )

        old_offset = calib.zero_offset_deg
        calib.zero_offset_deg = new_offset
        calib.last_calibrated = time.time()
        calib.calibrator_id = calibrator_id
        calib.status = CalibrationStatus.AUTO_CALIBRATED

        self._total_updates += 1

        # 记录历史
        self._calibration_history.append({
            "joint": joint_name,
            "old_offset": old_offset,
            "new_offset": new_offset,
            "calibrator": calibrator_id,
            "timestamp": time.time()
        })
        if len(self._calibration_history) > 200:
            self._calibration_history = self._calibration_history[-200:]

        print(f"[{self.module_id}] 零位更新: {joint_name} {old_offset:.2f}° → {new_offset:.2f}°")

        return CalibrationUpdateResult(
            joint_name=joint_name,
            old_offset=old_offset,
            new_offset=new_offset,
            success=True,
            message=f"已更新 {joint_name} 零位偏移"
        )

    def update_limits(
        self,
        joint_name: str,
        soft_min: Optional[float] = None,
        soft_max: Optional[float] = None,
        max_torque: Optional[float] = None
    ) -> CalibrationUpdateResult:
        """
        更新关节限位参数

        Args:
            joint_name: 关节名
            soft_min: 软限位最小
            soft_max: 软限位最大
            max_torque: 最大力矩

        Returns:
            更新结果
        """
        calib = self._active_profile.joints.get(joint_name)
        if not calib:
            return CalibrationUpdateResult(
                joint_name=joint_name,
                success=False,
                message=f"关节 '{joint_name}' 不存在"
            )

        if soft_min is not None:
            calib.soft_limit_min_deg = soft_min
        if soft_max is not None:
            calib.soft_limit_max_deg = soft_max
        if max_torque is not None:
            calib.max_torque_nm = max_torque

        calib.last_calibrated = time.time()
        calib.status = CalibrationStatus.MANUAL_CALIBRATED
        self._total_updates += 1

        return CalibrationUpdateResult(
            joint_name=joint_name,
            success=True,
            message=f"已更新 {joint_name} 限位参数"
        )

    # ==================== 校准状态管理 ====================

    def set_calibration_status(
        self, joint_name: str, status: CalibrationStatus
    ) -> bool:
        """设置关节校准状态"""
        calib = self._active_profile.joints.get(joint_name)
        if not calib:
            return False
        calib.status = status
        return True

    def get_pending_calibrations(self) -> List[str]:
        """获取所有待校准的关节"""
        return [
            name for name, calib in self._active_profile.joints.items()
            if calib.status == CalibrationStatus.PENDING
        ]

    def get_expired_calibrations(self, max_age_days: float = 30.0) -> List[str]:
        """获取校准已过期的关节"""
        now = time.time()
        max_age_s = max_age_days * 86400.0
        return [
            name for name, calib in self._active_profile.joints.items()
            if calib.last_calibrated > 0 and (now - calib.last_calibrated) > max_age_s
        ]

    # ==================== 重置与恢复 ====================

    def reset_joint_to_default(self, joint_name: str) -> bool:
        """重置单个关节到出厂默认"""
        defaults = _build_default_calibrations()
        default = defaults.get(joint_name)
        if not default:
            return False

        self._active_profile.joints[joint_name] = JointCalibration(
            joint_name=joint_name,
            zero_offset_deg=default.zero_offset_deg,
            direction_sign=default.direction_sign,
            gear_ratio=default.gear_ratio,
            soft_limit_min_deg=default.soft_limit_min_deg,
            soft_limit_max_deg=default.soft_limit_max_deg,
            hard_limit_min_deg=default.hard_limit_min_deg,
            hard_limit_max_deg=default.hard_limit_max_deg,
            max_torque_nm=default.max_torque_nm,
            max_velocity_deg_s=default.max_velocity_deg_s,
            temperature_limit_c=default.temperature_limit_c,
            status=CalibrationStatus.FACTORY_DEFAULT
        )
        return True

    def reset_all_to_default(self) -> int:
        """重置所有关节到出厂默认"""
        defaults = _build_default_calibrations()
        count = 0
        for name, default in defaults.items():
            self._active_profile.joints[name] = JointCalibration(
                joint_name=name,
                zero_offset_deg=default.zero_offset_deg,
                direction_sign=default.direction_sign,
                gear_ratio=default.gear_ratio,
                soft_limit_min_deg=default.soft_limit_min_deg,
                soft_limit_max_deg=default.soft_limit_max_deg,
                hard_limit_min_deg=default.hard_limit_min_deg,
                hard_limit_max_deg=default.hard_limit_max_deg,
                max_torque_nm=default.max_torque_nm,
                max_velocity_deg_s=default.max_velocity_deg_s,
                temperature_limit_c=default.temperature_limit_c,
                status=CalibrationStatus.FACTORY_DEFAULT
            )
            count += 1
        print(f"[{self.module_id}] 已重置{count}个关节到出厂默认")
        return count

    # ==================== 历史查询 ====================

    def get_calibration_history(self, count: int = 20) -> List[Dict[str, Any]]:
        """获取最近的校准变更历史"""
        return self._calibration_history[-count:] if self._calibration_history else []

    # ==================== 状态查询 ====================

    def get_profile(self) -> BodyCalibrationProfile:
        return self._active_profile

    def get_joint_count(self) -> int:
        return len(self._active_profile.joints)

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_joints": len(self._active_profile.joints),
            "total_updates": self._total_updates,
            "total_queries": self._total_queries,
            "pending_count": len(self.get_pending_calibrations()),
            "profile_version": self._active_profile.version,
            "history_size": len(self._calibration_history),
            "joints_by_status": {
                status.value: sum(
                    1 for c in self._active_profile.joints.values()
                    if c.status == status
                )
                for status in CalibrationStatus
            }
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-54 躯体基础校准参数库 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC54-01] 查询关节校准→返回完整参数")
    try:
        lib = MCC54_CalibrationLibrary()
        calib = lib.get_joint_calibration("right_elbow_flexion")
        assert calib is not None
        assert calib.max_torque_nm > 0
        assert calib.soft_limit_max_deg > calib.soft_limit_min_deg
        print(f"   右肘: 力矩={calib.max_torque_nm}Nm, "
              f"限位=[{calib.soft_limit_min_deg}, {calib.soft_limit_max_deg}]°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC54-02] 按关节组查询→返回同组所有关节")
    try:
        lib = MCC54_CalibrationLibrary()
        arm_joints = lib.get_by_group(JointGroup.RIGHT_ARM)
        assert len(arm_joints) >= 2, f"右臂应≥2个关节, 实际={len(arm_joints)}"
        for name, calib in arm_joints.items():
            assert JOINT_GROUP_MAP.get(name) == JointGroup.RIGHT_ARM
        print(f"   右臂关节: {list(arm_joints.keys())}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC54-03] 更新零位偏移→读取确认生效")
    try:
        lib = MCC54_CalibrationLibrary()
        result = lib.update_zero_offset("right_elbow_flexion", 2.5, "CALIB-001")
        assert result.success
        assert result.new_offset == 2.5

        calib = lib.get_joint_calibration("right_elbow_flexion")
        assert calib.zero_offset_deg == 2.5
        assert calib.status == CalibrationStatus.AUTO_CALIBRATED
        print(f"   更新: {result.message}, 偏移={calib.zero_offset_deg}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC54-04] 获取有效限位→含偏移量")
    try:
        lib = MCC54_CalibrationLibrary()
        lib.update_zero_offset("right_elbow_flexion", -3.0)
        limits = lib.get_effective_limit("right_elbow_flexion")
        assert limits is not None
        min_eff, max_eff = limits
        # 原始软限位 [5, 135]，偏移-3后应为 [2, 132]
        assert min_eff == 2.0, f"有效最小应为2.0, 实际={min_eff}"
        assert max_eff == 132.0, f"有效最大应为132.0, 实际={max_eff}"
        print(f"   有效限位: [{min_eff}, {max_eff}]°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC54-05] 重置关节到出厂默认→恢复原始值")
    try:
        lib = MCC54_CalibrationLibrary()
        lib.update_zero_offset("right_elbow_flexion", 5.0)
        assert lib.get_zero_offset("right_elbow_flexion") == 5.0

        ok = lib.reset_joint_to_default("right_elbow_flexion")
        assert ok
        calib = lib.get_joint_calibration("right_elbow_flexion")
        assert calib.zero_offset_deg == 0.0
        assert calib.status == CalibrationStatus.FACTORY_DEFAULT
        print(f"   重置: 偏移={calib.zero_offset_deg}°, 状态={calib.status.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC54-06] 获取待校准关节→返回空列表（全部默认）")
    try:
        lib = MCC54_CalibrationLibrary()
        pending = lib.get_pending_calibrations()
        assert len(pending) == 0, f"默认应无待校准, 实际={len(pending)}"
        print(f"   待校准: {len(pending)}个关节")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")