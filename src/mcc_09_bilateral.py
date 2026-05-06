#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-09
模块名称: 双侧肢体对称协同单元
所属分区: 三、多肢体全局协同联动核心
核心职责: 管控左右肢体对称/非对称配合、同步发力、联动约束，防止单侧失衡与动作割裂
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class SymmetryMode(Enum):
    """协同模式"""
    FORCED_SYMMETRIC = "forced_symmetric"       # 强制对称：左右互为镜像
    ALLOWED_ASYMMETRIC = "allowed_asymmetric"   # 允许非对称：存在配合约束
    INDEPENDENT = "independent"                 # 独立运动：无配合约束


class DominantSide(Enum):
    """主导侧"""
    RIGHT = "right"
    LEFT = "left"
    BILATERAL = "bilateral"


# ==================== 数据结构 ====================

@dataclass
class BilateralTarget:
    """双侧运动目标定义"""
    target_id: str
    symmetry_mode: SymmetryMode = SymmetryMode.ALLOWED_ASYMMETRIC
    dominant_side: DominantSide = DominantSide.RIGHT
    left_target: Dict[str, float] = field(default_factory=dict)    # 左侧目标姿态
    right_target: Dict[str, float] = field(default_factory=dict)   # 右侧目标姿态
    left_force_ratio: float = 0.5                                   # 左侧发力比例
    right_force_ratio: float = 0.5                                  # 右侧发力比例
    sync_tolerance: float = 2.0                                     # 同步容差(度)
    max_async_duration: float = 0.1                                 # 最大异步时长(秒)
    timestamp: float = field(default_factory=time.time)


@dataclass
class BilateralInstruction:
    """双侧同步协调指令"""
    instruction_id: str
    left_joint_targets: Dict[str, float] = field(default_factory=dict)
    right_joint_targets: Dict[str, float] = field(default_factory=dict)
    sync_phase_offset: float = 0.0              # 同步相位差
    sync_tolerance: float = 2.0                 # 同步容差(度)
    forced_symmetric: bool = False              # 是否强制对称


@dataclass
class ForceDistribution:
    """发力配比参数"""
    left_force_ratio: float = 0.5               # 左侧发力比例
    right_force_ratio: float = 0.5              # 右侧发力比例
    primary_side: DominantSide = DominantSide.BILATERAL
    secondary_follow_coefficient: float = 0.8   # 辅助侧跟随系数
    transition_duration: float = 0.3            # 发力切换过渡时长(秒)


@dataclass
class BilateralTiming:
    """左右联动时序"""
    left_sequence: List[str] = field(default_factory=list)
    right_sequence: List[str] = field(default_factory=list)
    sync_points: List[int] = field(default_factory=list)     # 同步点(步数)
    max_async_duration: float = 0.1


@dataclass
class SymmetryReport:
    """对称性评估报告"""
    overall_score: float = 1.0                  # 对称性得分[0,1]
    asymmetric_joints: List[str] = field(default_factory=list)
    asymmetry_magnitudes: Dict[str, float] = field(default_factory=dict)
    trend: str = "stable"                       # improving/stable/declining
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC09_BilateralCoordinator:
    """
    MCC-09 双侧肢体对称协同单元
    
    负责:
    1. 根据运动类型确定对称/非对称/独立模式
    2. 强制对称模式时生成镜像目标
    3. 非对称模式时分配主辅发力比例
    4. 检测体态平衡基准限制单侧动作
    5. 同步容差监测与纠偏
    6. 周期性生成对称性评估报告
    """
    
    # 对称容差
    SYNC_TOLERANCE = 2.0            # 同步角度容差(度)
    
    # 非对称发力默认配比
    DEFAULT_PRIMARY_RATIO = 0.65    # 主发力侧占比
    DEFAULT_SECONDARY_RATIO = 0.35  # 辅助侧占比
    
    # 压力分布不均阈值
    PRESSURE_IMBALANCE_THRESHOLD = 0.70  # 单侧>70%触发限制
    
    # 对称性异常告警阈值
    SYMMETRY_ALERT_THRESHOLD = 0.5
    SYMMETRY_ALERT_CONSECUTIVE = 3
    
    # 发力切换最小间隔
    MIN_FORCE_SWITCH_INTERVAL = 2.0  # 秒
    
    def __init__(self):
        self.module_id = "MCC-09"
        self._active_mode: SymmetryMode = SymmetryMode.ALLOWED_ASYMMETRIC
        self._active_distribution: Optional[ForceDistribution] = None
        self._last_force_switch_time: float = 0.0
        self._symmetry_history: List[float] = []
        self._total_instructions = 0
        
        # 关节名称映射（左↔右）
        self._joint_mirror_map = self._build_mirror_map()
        
        print(f"[{self.module_id}] 双侧肢体对称协同单元初始化完成")
    
    def _build_mirror_map(self) -> Dict[str, str]:
        """构建左右关节镜像映射表"""
        mirror_pairs = [
            ("left_shoulder_pitch", "right_shoulder_pitch"),
            ("left_shoulder_roll", "right_shoulder_roll"),
            ("left_elbow", "right_elbow"),
            ("left_wrist_pitch", "right_wrist_pitch"),
            ("left_wrist_roll", "right_wrist_roll"),
            ("left_hip_pitch", "right_hip_pitch"),
            ("left_hip_roll", "right_hip_roll"),
            ("left_knee", "right_knee"),
            ("left_ankle", "right_ankle"),
        ]
        mirror_map = {}
        for left, right in mirror_pairs:
            mirror_map[left] = right
            mirror_map[right] = left
        return mirror_map
    
    # ==================== 协同指令生成 ====================
    
    def coordinate(
        self,
        target: BilateralTarget,
        current_left_angles: Optional[Dict[str, float]] = None,
        current_right_angles: Optional[Dict[str, float]] = None,
        pressure_distribution: Optional[Dict[str, float]] = None,
        dominant_hand: str = "right"
    ) -> Tuple[BilateralInstruction, ForceDistribution, BilateralTiming]:
        """
        生成双侧协同指令
        
        处理流程:
        1. 根据对称模式确定策略
        2. 强制对称：生成镜像目标
        3. 非对称：分配发力比例
        4. 独立：各自独立执行
        5. 检查体态平衡限制
        
        Args:
            target: 双侧运动目标
            current_left_angles: 左侧当前角度
            current_right_angles: 右侧当前角度
            pressure_distribution: 双足压力分布
            dominant_hand: 惯用手
            
        Returns:
            (协同指令, 发力配比, 联动时序)
        """
        self._total_instructions += 1
        
        mode = target.symmetry_mode
        
        if mode == SymmetryMode.FORCED_SYMMETRIC:
            # 生成镜像目标
            left_targets, right_targets = self._generate_mirror_targets(
                target.left_target, target.right_target
            )
        elif mode == SymmetryMode.INDEPENDENT:
            # 独立运动，不做协调
            left_targets = target.left_target
            right_targets = target.right_target
        else:
            # 非对称模式，按主辅分配
            left_targets, right_targets = self._distribute_asymmetric(
                target, dominant_hand
            )
        
        # 体态平衡限制检查
        if pressure_distribution:
            left_targets, right_targets = self._apply_balance_constraint(
                left_targets, right_targets, pressure_distribution
            )
        
        # 生成指令
        instruction = BilateralInstruction(
            instruction_id=f"BIL-{uuid.uuid4().hex[:6]}",
            left_joint_targets=left_targets,
            right_joint_targets=right_targets,
            sync_tolerance=target.sync_tolerance,
            forced_symmetric=(mode == SymmetryMode.FORCED_SYMMETRIC)
        )
        
        # 计算发力配比
        distribution = self._calculate_force_distribution(mode, target.dominant_side, dominant_hand)
        
        # 生成联动时序
        timing = self._generate_timing(target, mode)
        
        self._active_mode = mode
        self._active_distribution = distribution
        
        print(f"[{self.module_id}] 协同指令: {instruction.instruction_id} | "
              f"模式={mode.value}, 主导={distribution.primary_side.value}")
        
        return instruction, distribution, timing
    
    # ==================== 镜像目标生成 ====================
    
    def _generate_mirror_targets(
        self, left_input: Dict[str, float], right_input: Dict[str, float]
    ) -> Tuple[Dict[str, float], Dict[str, float]]:
        """
        生成强制对称的镜像目标
        
        策略：以活动范围较小的一侧为基准，对侧按镜像匹配
        """
        left_targets = {}
        right_targets = {}
        
        # 合并所有涉及的关节
        all_joints = set(left_input.keys()) | set(right_input.keys())
        
        for joint in all_joints:
            left_val = left_input.get(joint)
            right_val = right_input.get(joint)
            
            if left_val is not None and right_val is not None:
                # 双侧都有，取中间值（保持对称）
                mirrored_left = -right_val if joint in self._joint_mirror_map else right_val
                avg = (left_val + mirrored_left) / 2.0
                left_targets[joint] = avg
                right_targets[joint] = -avg if joint in self._joint_mirror_map else avg
            elif left_val is not None:
                left_targets[joint] = left_val
                right_targets[joint] = -left_val if joint in self._joint_mirror_map else left_val
            elif right_val is not None:
                right_targets[joint] = right_val
                left_targets[joint] = -right_val if joint in self._joint_mirror_map else right_val
        
        return left_targets, right_targets
    
    # ==================== 非对称发力分配 ====================
    
    def _distribute_asymmetric(
        self, target: BilateralTarget, dominant_hand: str
    ) -> Tuple[Dict[str, float], Dict[str, float]]:
        """非对称模式下分配主辅目标"""
        left_targets = dict(target.left_target)
        right_targets = dict(target.right_target)
        
        # 根据主导侧确定发力比例
        if target.dominant_side == DominantSide.RIGHT:
            target.right_force_ratio = self.DEFAULT_PRIMARY_RATIO
            target.left_force_ratio = self.DEFAULT_SECONDARY_RATIO
        elif target.dominant_side == DominantSide.LEFT:
            target.left_force_ratio = self.DEFAULT_PRIMARY_RATIO
            target.right_force_ratio = self.DEFAULT_SECONDARY_RATIO
        else:
            # 双侧均衡
            if dominant_hand == "right":
                target.right_force_ratio = 0.55
                target.left_force_ratio = 0.45
            else:
                target.left_force_ratio = 0.55
                target.right_force_ratio = 0.45
        
        return left_targets, right_targets
    
    # ==================== 体态平衡限制 ====================
    
    def _apply_balance_constraint(
        self, left_targets: Dict[str, float], right_targets: Dict[str, float],
        pressure_distribution: Dict[str, float]
    ) -> Tuple[Dict[str, float], Dict[str, float]]:
        """
        根据双足压力分布限制重载侧的动作幅度
        
        Args:
            left_targets: 左侧目标
            right_targets: 右侧目标
            pressure_distribution: {"left": 0.3, "right": 0.7} 示例
            
        Returns:
            调整后的左右目标
        """
        left_pressure = pressure_distribution.get("left", 0.5)
        right_pressure = pressure_distribution.get("right", 0.5)
        
        # 如果右侧压力过大(>70%)，限制右侧动作幅度
        if right_pressure > self.PRESSURE_IMBALANCE_THRESHOLD:
            scale = 1.0 - (right_pressure - self.PRESSURE_IMBALANCE_THRESHOLD) * 2.0
            right_targets = {k: v * scale for k, v in right_targets.items()}
        
        # 如果左侧压力过大(>70%)，限制左侧动作幅度
        if left_pressure > self.PRESSURE_IMBALANCE_THRESHOLD:
            scale = 1.0 - (left_pressure - self.PRESSURE_IMBALANCE_THRESHOLD) * 2.0
            left_targets = {k: v * scale for k, v in left_targets.items()}
        
        return left_targets, right_targets
    
    # ==================== 发力配比计算 ====================
    
    def _calculate_force_distribution(
        self, mode: SymmetryMode, target_dominant: DominantSide, user_dominant_hand: str
    ) -> ForceDistribution:
        """计算发力配比参数"""
        if mode == SymmetryMode.FORCED_SYMMETRIC:
            return ForceDistribution(
                left_force_ratio=0.5,
                right_force_ratio=0.5,
                primary_side=DominantSide.BILATERAL,
                secondary_follow_coefficient=1.0
            )
        
        if target_dominant == DominantSide.RIGHT:
            primary = DominantSide.RIGHT
            left_ratio = 0.35
            right_ratio = 0.65
        elif target_dominant == DominantSide.LEFT:
            primary = DominantSide.LEFT
            left_ratio = 0.65
            right_ratio = 0.35
        else:
            if user_dominant_hand == "right":
                primary = DominantSide.RIGHT
                left_ratio = 0.45
                right_ratio = 0.55
            else:
                primary = DominantSide.LEFT
                left_ratio = 0.55
                right_ratio = 0.45
        
        return ForceDistribution(
            left_force_ratio=left_ratio,
            right_force_ratio=right_ratio,
            primary_side=primary,
            secondary_follow_coefficient=0.75
        )
    
    # ==================== 联动时序生成 ====================
    
    def _generate_timing(self, target: BilateralTarget, mode: SymmetryMode) -> BilateralTiming:
        """生成联动时序"""
        timing = BilateralTiming()
        
        if mode == SymmetryMode.FORCED_SYMMETRIC:
            timing.max_async_duration = target.sync_tolerance / 50.0  # 简化计算
            timing.sync_points = list(range(0, 100, 10))  # 每10%进度同步一次
        
        return timing
    
    # ==================== 对称性评估 ====================
    
    def evaluate_symmetry(
        self, left_angles: Dict[str, float], right_angles: Dict[str, float]
    ) -> SymmetryReport:
        """
        评估当前双侧对称性
        
        Args:
            left_angles: 左侧实际角度
            right_angles: 右侧实际角度
            
        Returns:
            对称性评估报告
        """
        asymmetric_joints = []
        asymmetry_magnitudes = {}
        total_asymmetry = 0.0
        joint_count = 0
        
        for left_joint, right_joint in self._joint_mirror_map.items():
            if left_joint in left_angles and right_joint in right_angles:
                left_val = left_angles[left_joint]
                right_val = right_angles[right_joint]
                
                # 对称偏差 = |左值 - (-右值)|（对于镜像关节）
                mirrored_right = -right_val
                deviation = abs(left_val - mirrored_right)
                
                if deviation > self.SYNC_TOLERANCE:
                    asymmetric_joints.append(left_joint)
                    asymmetry_magnitudes[left_joint] = deviation
                
                total_asymmetry += deviation
                joint_count += 1
        
        avg_asymmetry = total_asymmetry / max(1, joint_count)
        score = max(0.0, 1.0 - avg_asymmetry / 10.0)  # 10°偏差得0分
        
        # 追踪对称性历史
        self._symmetry_history.append(score)
        if len(self._symmetry_history) > 20:
            self._symmetry_history = self._symmetry_history[-20:]
        
        # 趋势分析
        trend = "stable"
        if len(self._symmetry_history) >= 3:
            recent = self._symmetry_history[-3:]
            if recent[-1] > recent[0] + 0.1:
                trend = "improving"
            elif recent[-1] < recent[0] - 0.1:
                trend = "declining"
        
        report = SymmetryReport(
            overall_score=round(score, 3),
            asymmetric_joints=asymmetric_joints,
            asymmetry_magnitudes=asymmetry_magnitudes,
            trend=trend
        )
        
        if score < self.SYMMETRY_ALERT_THRESHOLD:
            consecutive_low = sum(1 for s in self._symmetry_history[-self.SYMMETRY_ALERT_CONSECUTIVE:]
                                if s < self.SYMMETRY_ALERT_THRESHOLD)
            if consecutive_low >= self.SYMMETRY_ALERT_CONSECUTIVE:
                print(f"[{self.module_id}] 对称性异常告警: 连续{consecutive_low}次得分<{self.SYMMETRY_ALERT_THRESHOLD}")
        
        return report
    
    # ==================== 状态查询 ====================
    
    def get_active_mode(self) -> SymmetryMode:
        return self._active_mode
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_instructions": self._total_instructions,
            "active_mode": self._active_mode.value,
            "symmetry_history_size": len(self._symmetry_history),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-09 双侧肢体对称协同单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC09-01] 强制对称模式生成镜像目标")
    try:
        coord = MCC09_BilateralCoordinator()
        target = BilateralTarget(
            target_id="T001",
            symmetry_mode=SymmetryMode.FORCED_SYMMETRIC,
            left_target={"left_shoulder_pitch": 45.0, "left_elbow": 60.0},
            right_target={"right_shoulder_pitch": -45.0, "right_elbow": 60.0}
        )
        instruction, distribution, timing = coord.coordinate(target)
        assert instruction.forced_symmetric, "应标记强制对称"
        assert distribution.primary_side == DominantSide.BILATERAL, "对称模式应为双侧均衡"
        # 强制对称模式下左右肘角度应相同
        assert abs(instruction.left_joint_targets.get("left_elbow", 0) - 
                  instruction.right_joint_targets.get("right_elbow", 0)) < 0.1
        print(f"   模式: 强制对称, 主导: {distribution.primary_side.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC09-02] 非对称模式发力分配（右手主导）")
    try:
        coord = MCC09_BilateralCoordinator()
        target = BilateralTarget(
            target_id="T002",
            symmetry_mode=SymmetryMode.ALLOWED_ASYMMETRIC,
            dominant_side=DominantSide.RIGHT
        )
        instruction, distribution, timing = coord.coordinate(target, dominant_hand="right")
        assert not instruction.forced_symmetric
        assert distribution.primary_side == DominantSide.RIGHT
        assert distribution.right_force_ratio > 0.6, f"主发力侧应>60%, 实际={distribution.right_force_ratio:.0%}"
        assert distribution.left_force_ratio < 0.4, f"辅助侧应<40%, 实际={distribution.left_force_ratio:.0%}"
        print(f"   右侧发力: {distribution.right_force_ratio:.0%}, 左侧发力: {distribution.left_force_ratio:.0%}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC09-03] 独立运动无配合约束")
    try:
        coord = MCC09_BilateralCoordinator()
        target = BilateralTarget(
            target_id="T003",
            symmetry_mode=SymmetryMode.INDEPENDENT,
            left_target={"left_elbow": 30.0},
            right_target={"right_elbow": 90.0}
        )
        instruction, distribution, timing = coord.coordinate(target)
        assert not instruction.forced_symmetric
        assert abs(instruction.left_joint_targets.get("left_elbow", 0) - 30.0) < 0.1
        assert abs(instruction.right_joint_targets.get("right_elbow", 0) - 90.0) < 0.1
        print(f"   左侧: {instruction.left_joint_targets.get('left_elbow'):.1f}°, "
              f"右侧: {instruction.right_joint_targets.get('right_elbow'):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC09-04] 压力不均限制重载侧动作")
    try:
        coord = MCC09_BilateralCoordinator()
        target = BilateralTarget(
            target_id="T004",
            symmetry_mode=SymmetryMode.ALLOWED_ASYMMETRIC,
            left_target={"left_shoulder_pitch": 30.0, "left_elbow": 60.0},
            right_target={"right_shoulder_pitch": -30.0, "right_elbow": 60.0}
        )
        # 右侧压力=80%（>70%阈值）
        pressure = {"left": 0.2, "right": 0.8}
        instruction, distribution, timing = coord.coordinate(target, pressure_distribution=pressure)
        # 右侧目标应被缩小
        right_elbow = instruction.right_joint_targets.get("right_elbow", 0)
        assert right_elbow < 60.0, f"重载侧幅度应被缩小, 实际={right_elbow:.1f}°"
        print(f"   右肘限制后: {right_elbow:.1f}° (原始60°, 压力80%)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC09-05] 对称性评估报告")
    try:
        coord = MCC09_BilateralCoordinator()
        left = {"left_shoulder_pitch": 45.0, "left_elbow": 60.0, "left_knee": 30.0}
        right = {"right_shoulder_pitch": -45.0, "right_elbow": 60.0, "right_knee": -30.0}
        report = coord.evaluate_symmetry(left, right)
        assert report.overall_score >= 0.9, f"高度对称应得分≥0.9, 实际={report.overall_score:.2f}"
        assert len(report.asymmetric_joints) == 0
        print(f"   对称性得分: {report.overall_score:.2f}, 趋势: {report.trend}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC09-06] 不对称检测")
    try:
        coord = MCC09_BilateralCoordinator()
        left = {"left_elbow": 60.0}
        right = {"right_elbow": 45.0}  # 偏差15°（非对称）
        report = coord.evaluate_symmetry(left, right)
        assert report.overall_score < 0.9, f"不对称应得分<0.9, 实际={report.overall_score:.2f}"
        print(f"   对称性得分: {report.overall_score:.2f}, 不对称关节: {report.asymmetric_joints}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")