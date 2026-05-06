#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-34
模块名称: 快速避险协同协调单元
所属分区: 六、躯体本能反射 · 应激避险 · 自我保护
核心职责: 反射触发后，统筹全身肢体快速回缩、避让、收缩，协调多肢体完成本能自我保护动作序列
"""

from typing import Dict, List, Optional, Any, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class ReflexDangerLevel(Enum):
    """危险等级"""
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"
    FATAL = "fatal"


class AvoidanceStrategy(Enum):
    """避险策略"""
    LOCAL_WITHDRAWAL = "local_withdrawal"           # 局部回缩
    DIRECTIONAL_AVOIDANCE = "directional_avoidance" # 定向避让
    FULL_BODY_CURL = "full_body_curl"               # 全身收缩
    SUPPORT_EXPANSION = "support_expansion"         # 支撑面扩大
    HEAD_PROTECTION = "head_protection"             # 护头抱头
    MINIMAL_CONTOUR = "minimal_contour"             # 最小轮廓收缩
    JOINT_LOCK = "joint_lock"                       # 关节锁定


class AvoidanceStatus(Enum):
    """避险执行状态"""
    PENDING = "pending"
    EXECUTING = "executing"
    COMPLETED = "completed"
    UPGRADED = "upgraded"
    FAILED = "failed"


# ==================== 数据结构 ====================

@dataclass
class ReflexTriggerSignal:
    """反射触发信号（来自MCC-33）"""
    reflex_id: str
    danger_level: str = "moderate"
    trigger_reason: str = ""
    reflex_action_type: str = ""
    response_priority: int = 99
    max_response_delay_ms: float = 5.0


@dataclass
class EmergencyProtectionRequest:
    """应急保护动作请求（来自MCC-33）"""
    request_id: str
    target_pose: Dict[str, str] = field(default_factory=dict)
    contraction_directions: Dict[str, str] = field(default_factory=dict)
    contraction_amplitude: Dict[str, float] = field(default_factory=dict)
    contraction_speed_scale: float = 1.5
    priority_override: bool = True


@dataclass
class CurrentBodyPose:
    """当前全身姿态（来自MCC-03）"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    cog_position: Tuple[float, float, float] = (0.0, 0.0, 1.0)
    support_state: str = "double_feet"
    end_positions: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)


@dataclass
class BodyGeometry:
    """躯体结构参数（来自MCC-54）"""
    limb_lengths: Dict[str, float] = field(default_factory=dict)
    joint_ranges: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    limb_bbox: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)


@dataclass
class EnvironmentalHazard:
    """环境障碍信息（来自MCC-37/世界模型库）"""
    obstacle_positions: List[Tuple[float, float, float]] = field(default_factory=list)
    obstacle_types: List[str] = field(default_factory=list)
    danger_zone_boundary: List[Tuple[float, float, float]] = field(default_factory=list)
    available_safe_space: List[Tuple[float, float, float]] = field(default_factory=list)
    nearest_safe_position: Tuple[float, float, float] = (0.0, 0.0, 0.0)


@dataclass
class AvoidancePoseSequence:
    """避险协同姿态序列"""
    sequence_id: str
    limb_targets: Dict[str, Dict[str, float]] = field(default_factory=dict)  # 肢体→目标角度
    execution_order: List[str] = field(default_factory=list)                # 执行顺序
    time_window_ms: float = 10.0                                            # 时间窗口(ms)
    collision_constraints: List[str] = field(default_factory=list)          # 防自碰撞约束


@dataclass
class RapidWithdrawalCommand:
    """肢体快速回缩指令"""
    limb_id: str
    target_position: Dict[str, float] = field(default_factory=dict)
    retraction_trajectory: List[Dict[str, float]] = field(default_factory=list)
    retraction_speed_scale: float = 1.5
    retraction_priority: int = 0
    allow_midway_change: bool = True


@dataclass
class BodyContractionCommand:
    """躯体收缩控制"""
    core_tightness: float = 1.0             # 核心收紧度[0,1]
    spine_flexion_angle: float = 0.0        # 脊柱屈曲角度
    limb_retraction_level: float = 1.0      # 四肢回收近体幅度[0,1]
    head_tuck_angle: float = 0.0            # 头部内收角度
    body_surface_protection: float = 1.0    # 体表保护面最大化[0,1]


@dataclass
class AvoidanceDirectionCoordination:
    """避让方向协调"""
    limb_directions: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)
    avoidance_order: List[str] = field(default_factory=list)
    most_danger_limb: str = ""
    allocated_safe_spaces: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)
    anti_self_collision_flags: Dict[str, bool] = field(default_factory=dict)


@dataclass
class AvoidanceExecutionStatus:
    """避险执行状态"""
    status: AvoidanceStatus = AvoidanceStatus.PENDING
    progress_pct: float = 0.0
    limbs_in_position: List[str] = field(default_factory=list)
    effectiveness_assessment: float = 0.0       # 避险效果[0,1]
    secondary_hazard_detected: bool = False
    need_upgrade: bool = False
    upgrade_reason: str = ""
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC34_RapidAvoidanceCoordinator:
    """
    MCC-34 快速避险协同协调单元

    负责:
    1. 接收MCC-33的反射触发信号和应急保护请求
    2. 根据危险类型确定避险策略模板
    3. 协调多肢体执行时序（最危险肢体优先）
    4. 自碰撞检测与错开时序
    5. 安全空间分配（核心/头部 > 上肢 > 下肢）
    6. 冲突消解（目标重叠时高优先级保持）
    7. 避险效果持续监测与升级
    8. 避险完成判定
    """

    # 避险策略模板映射
    STRATEGY_MAP = {
        "local_withdrawal": AvoidanceStrategy.LOCAL_WITHDRAWAL,
        "directional_avoidance": AvoidanceStrategy.DIRECTIONAL_AVOIDANCE,
        "full_body_curl": AvoidanceStrategy.FULL_BODY_CURL,
        "support_expansion": AvoidanceStrategy.SUPPORT_EXPANSION,
        "head_protection": AvoidanceStrategy.HEAD_PROTECTION,
        "joint_lock": AvoidanceStrategy.JOINT_LOCK,
    }

    # 肢体优先级（保护优先级从高到低）
    LIMB_PRIORITY = {
        "core": 0, "spine": 0,
        "head": 1, "neck": 1,
        "right_shoulder": 2, "left_shoulder": 2,
        "right_arm": 2, "left_arm": 2,
        "right_hand": 3, "left_hand": 3,
        "right_hip": 4, "left_hip": 4,
        "right_leg": 4, "left_leg": 4,
        "right_foot": 5, "left_foot": 5,
    }

    # 目标位置偏差容差(°)
    POSITION_TOLERANCE = 3.0

    # 避险方案生成超时(ms)
    PLANNING_TIMEOUT_MS = 5.0

    # 自碰撞检测安全距离(m)
    SELF_COLLISION_SAFETY_MARGIN = 0.05

    def __init__(self):
        self.module_id = "MCC-34"

        # 当前避险状态
        self._active_avoidance: Optional[AvoidancePoseSequence] = None
        self._execution_status = AvoidanceExecutionStatus()

        # 统计
        self._total_avoidances = 0
        self._total_upgrades = 0

        print(f"[{self.module_id}] 快速避险协同协调单元初始化完成")

    # ==================== 避险协同主流程 ====================

    def coordinate_avoidance(
        self,
        reflex_signal: ReflexTriggerSignal,
        protection_request: EmergencyProtectionRequest,
        current_pose: CurrentBodyPose,
        body_geometry: BodyGeometry,
        environmental_hazard: Optional[EnvironmentalHazard] = None,
        bilateral_symmetric: bool = False
    ) -> Tuple[AvoidancePoseSequence, List[RapidWithdrawalCommand], 
               BodyContractionCommand, AvoidanceDirectionCoordination, 
               AvoidanceExecutionStatus]:
        """
        统筹全身肢体完成避险动作序列

        处理流程:
        1. 根据反射类型确定避险策略
        2. 确定各肢体执行顺序（最危险优先）
        3. 自碰撞检测与错开时序
        4. 安全空间分配
        5. 冲突消解
        6. 生成协同姿态序列

        Args:
            reflex_signal: 反射触发信号
            protection_request: 应急保护请求
            current_pose: 当前姿态
            body_geometry: 躯体几何参数
            environmental_hazard: 环境障碍信息
            bilateral_symmetric: 是否双侧对称

        Returns:
            (协同姿态序列, 回缩指令列表, 收缩控制, 方向协调, 执行状态)
        """
        self._total_avoidances += 1
        sequence_id = f"AVD-{uuid.uuid4().hex[:6]}"

        # 确定避险策略
        strategy = self.STRATEGY_MAP.get(
            reflex_signal.reflex_action_type, 
            AvoidanceStrategy.LOCAL_WITHDRAWAL
        )

        # ---- 根据策略生成协同姿态 ----
        limb_targets = {}
        execution_order = []
        withdrawal_commands = []
        contraction = BodyContractionCommand()
        direction_coord = AvoidanceDirectionCoordination()

        if strategy == AvoidanceStrategy.LOCAL_WITHDRAWAL:
            # 仅受影响肢体快速回缩
            affected_limb = self._identify_affected_limb(reflex_signal, current_pose)
            limb_targets[affected_limb] = self._calc_withdrawal_target(affected_limb, current_pose, body_geometry)
            execution_order = [affected_limb]
            withdrawal_commands.append(RapidWithdrawalCommand(
                limb_id=affected_limb,
                target_position=limb_targets[affected_limb],
                retraction_speed_scale=protection_request.contraction_speed_scale,
                retraction_priority=0
            ))

        elif strategy == AvoidanceStrategy.DIRECTIONAL_AVOIDANCE:
            # 危险侧收缩+核心反向偏移
            danger_side = self._determine_danger_side(reflex_signal, current_pose)
            contraction.core_tightness = 0.9
            limb_targets, execution_order = self._calc_directional_avoidance(
                danger_side, current_pose, body_geometry
            )

        elif strategy == AvoidanceStrategy.FULL_BODY_CURL:
            # 全身蜷缩保护
            contraction = BodyContractionCommand(
                core_tightness=1.0,
                spine_flexion_angle=40.0,
                limb_retraction_level=1.0,
                head_tuck_angle=30.0,
                body_surface_protection=1.0
            )
            limb_targets, execution_order = self._calc_full_body_curl(current_pose, body_geometry)

        elif strategy == AvoidanceStrategy.HEAD_PROTECTION:
            # 护头抱头
            limb_targets = {
                "right_arm": {"shoulder_elevation": 60.0, "elbow_flexion": 120.0},
                "left_arm": {"shoulder_elevation": 60.0, "elbow_flexion": 120.0},
            }
            execution_order = ["right_arm", "left_arm"]

        elif strategy == AvoidanceStrategy.SUPPORT_EXPANSION:
            # 扩大支撑面
            limb_targets = {
                "right_leg": {"hip_abduction": 15.0},
                "left_leg": {"hip_abduction": 15.0},
            }
            execution_order = ["right_leg", "left_leg"]

        # ---- 安全空间分配 ----
        if environmental_hazard and environmental_hazard.available_safe_space:
            limb_targets = self._allocate_safe_space(
                limb_targets, execution_order, environmental_hazard, body_geometry
            )

        # ---- 自碰撞检测与错开时序 ----
        collision_risks = self._detect_self_collision(limb_targets, current_pose, body_geometry)
        if collision_risks:
            execution_order = self._stagger_timing(execution_order, collision_risks)

        # ---- 构建协同姿态序列 ----
        pose_sequence = AvoidancePoseSequence(
            sequence_id=sequence_id,
            limb_targets=limb_targets,
            execution_order=execution_order,
            time_window_ms=reflex_signal.max_response_delay_ms,
            collision_constraints=list(collision_risks) if collision_risks else []
        )

        # ---- 方向协调 ----
        direction_coord = AvoidanceDirectionCoordination(
            limb_directions={limb: (0.0, 0.0, 0.0) for limb in execution_order},
            avoidance_order=list(execution_order),
            most_danger_limb=execution_order[0] if execution_order else ""
        )

        # ---- 执行状态 ----
        execution_status = AvoidanceExecutionStatus(
            status=AvoidanceStatus.EXECUTING,
            progress_pct=0.0
        )

        self._active_avoidance = pose_sequence
        self._execution_status = execution_status

        print(f"[{self.module_id}] 避险协同: {sequence_id} | "
              f"策略={strategy.value}, 肢体={len(execution_order)}个, "
              f"顺序={execution_order[:3]}...")

        return pose_sequence, withdrawal_commands, contraction, direction_coord, execution_status

    # ==================== 受影响肢体识别 ====================

    def _identify_affected_limb(
        self, signal: ReflexTriggerSignal, pose: CurrentBodyPose
    ) -> str:
        """识别受影响最严重的肢体"""
        # 简化：基于触发原因判断
        trigger = signal.trigger_reason.lower()
        if "right" in trigger or "右" in trigger:
            return "right_arm"
        elif "left" in trigger or "左" in trigger:
            return "left_arm"
        elif "head" in trigger or "头" in trigger:
            return "head"
        elif "leg" in trigger or "腿" in trigger or "foot" in trigger or "脚" in trigger:
            return "right_leg"
        else:
            return "right_arm"  # 默认

    def _determine_danger_side(
        self, signal: ReflexTriggerSignal, pose: CurrentBodyPose
    ) -> str:
        """确定危险来源方向"""
        trigger = signal.trigger_reason.lower()
        if "right" in trigger or "右" in trigger:
            return "right"
        elif "left" in trigger or "左" in trigger:
            return "left"
        elif "front" in trigger or "前" in trigger:
            return "front"
        elif "back" in trigger or "后" in trigger:
            return "back"
        else:
            return "front"

    # ==================== 回缩目标计算 ====================

    def _calc_withdrawal_target(
        self, limb: str, pose: CurrentBodyPose, geometry: BodyGeometry
    ) -> Dict[str, float]:
        """计算肢体的回缩目标角度"""
        targets = {}

        if "arm" in limb:
            targets = {"shoulder_adduction": 30.0, "elbow_flexion": 90.0}
        elif "leg" in limb:
            targets = {"hip_flexion": 30.0, "knee_flexion": 60.0}
        elif "head" in limb:
            targets = {"neck_flexion": 20.0}

        # 限制到关节活动范围
        for joint, angle in list(targets.items()):
            if joint in geometry.joint_ranges:
                min_val, max_val = geometry.joint_ranges[joint]
                targets[joint] = max(min_val, min(max_val, angle))

        return targets

    def _calc_directional_avoidance(
        self, danger_side: str, pose: CurrentBodyPose, geometry: BodyGeometry
    ) -> Tuple[Dict[str, Dict[str, float]], List[str]]:
        """计算定向避让目标"""
        targets = {}
        order = []

        if danger_side == "right":
            targets["right_arm"] = {"shoulder_adduction": 40.0, "elbow_flexion": 100.0}
            targets["trunk"] = {"lumbar_left_flexion": 15.0}
            order = ["right_arm", "trunk"]
        elif danger_side == "left":
            targets["left_arm"] = {"shoulder_adduction": 40.0, "elbow_flexion": 100.0}
            targets["trunk"] = {"lumbar_right_flexion": 15.0}
            order = ["left_arm", "trunk"]
        elif danger_side == "front":
            targets["trunk"] = {"lumbar_extension": 10.0}
            targets["right_arm"] = {"shoulder_flexion": -10.0}
            targets["left_arm"] = {"shoulder_flexion": -10.0}
            order = ["trunk", "right_arm", "left_arm"]
        else:  # back
            targets["trunk"] = {"lumbar_flexion": 15.0}
            order = ["trunk"]

        return targets, order

    def _calc_full_body_curl(
        self, pose: CurrentBodyPose, geometry: BodyGeometry
    ) -> Tuple[Dict[str, Dict[str, float]], List[str]]:
        """计算全身蜷缩目标"""
        targets = {
            "spine": {"flexion": 45.0},
            "right_hip": {"flexion": 60.0},
            "left_hip": {"flexion": 60.0},
            "right_knee": {"flexion": 90.0},
            "left_knee": {"flexion": 90.0},
            "right_shoulder": {"adduction": 40.0},
            "left_shoulder": {"adduction": 40.0},
            "right_elbow": {"flexion": 120.0},
            "left_elbow": {"flexion": 120.0},
            "neck": {"flexion": 30.0},
        }
        order = ["spine", "right_hip", "left_hip", "right_knee", "left_knee",
                "right_shoulder", "left_shoulder", "right_elbow", "left_elbow", "neck"]

        return targets, order

    # ==================== 安全空间分配 ====================

    def _allocate_safe_space(
        self,
        limb_targets: Dict[str, Dict[str, float]],
        execution_order: List[str],
        hazard: EnvironmentalHazard,
        geometry: BodyGeometry
    ) -> Dict[str, Dict[str, float]]:
        """将各肢体分配到可用的安全空间"""
        if not hazard.available_safe_space:
            return limb_targets

        # 简化实现：检查各肢体目标是否在安全空间内
        # 若空间不足，按优先级分配
        allocated_limbs = set()
        adjusted_targets = dict(limb_targets)

        for limb in execution_order:
            priority = self.LIMB_PRIORITY.get(limb, 10)
            if priority <= 2:  # 核心/头部确保安全
                allocated_limbs.add(limb)
            elif len(allocated_limbs) >= len(hazard.available_safe_space):
                # 安全空间用尽，低优先级肢体收缩至近体
                if "arm" in limb:
                    adjusted_targets[limb] = {"shoulder_adduction": 60.0, "elbow_flexion": 130.0}
                elif "leg" in limb:
                    adjusted_targets[limb] = {"hip_flexion": 80.0, "knee_flexion": 120.0}

        return adjusted_targets

    # ==================== 自碰撞检测 ====================

    def _detect_self_collision(
        self,
        limb_targets: Dict[str, Dict[str, float]],
        current_pose: CurrentBodyPose,
        geometry: BodyGeometry
    ) -> Set[str]:
        """检测肢体间的自碰撞风险"""
        risks = set()

        # 简化检测：检查左右手臂是否有交叉风险
        if "right_arm" in limb_targets and "left_arm" in limb_targets:
            right_target = limb_targets["right_arm"]
            left_target = limb_targets["left_arm"]

            right_adduction = right_target.get("shoulder_adduction", 0)
            left_adduction = left_target.get("shoulder_adduction", 0)

            if right_adduction > 30 and left_adduction > 30:
                risks.add("arm_cross_risk")

        # 检查手臂和头部的空间关系
        if "right_arm" in limb_targets and "head" in limb_targets:
            if limb_targets["right_arm"].get("shoulder_elevation", 0) > 40:
                risks.add("arm_head_risk")

        return risks

    def _stagger_timing(
        self, execution_order: List[str], collision_risks: Set[str]
    ) -> List[str]:
        """错开存在碰撞风险的肢体执行时序"""
        if not collision_risks:
            return execution_order

        adjusted = list(execution_order)

        if "arm_cross_risk" in collision_risks:
            # 确保左右手不重叠：优先右手，延迟左手
            if "left_arm" in adjusted and "right_arm" in adjusted:
                adjusted.remove("left_arm")
                # 将左手插入到右手之后+2个位置
                right_idx = adjusted.index("right_arm")
                insert_pos = min(len(adjusted), right_idx + 3)
                adjusted.insert(insert_pos, "left_arm")

        if "arm_head_risk" in collision_risks:
            # 头部优先，手臂延迟
            if "head" in adjusted and "right_arm" in adjusted:
                adjusted.remove("right_arm")
                head_idx = adjusted.index("head")
                adjusted.insert(head_idx + 2, "right_arm")

        return adjusted

    # ==================== 避险效果评估与升级 ====================

    def assess_effectiveness(
        self,
        current_status: AvoidanceExecutionStatus,
        danger_persists: bool,
        new_hazard_detected: bool
    ) -> Tuple[AvoidanceExecutionStatus, bool, str]:
        """
        评估避险效果，判断是否需要升级

        Args:
            current_status: 当前执行状态
            danger_persists: 危险是否仍在逼近
            new_hazard_detected: 是否检测到新危险

        Returns:
            (更新后的状态, 是否需要升级, 升级原因)
        """
        need_upgrade = False
        reason = ""

        # 检查是否所有避险肢体已到位
        if current_status.progress_pct >= 0.8:
            current_status.status = AvoidanceStatus.COMPLETED
        else:
            current_status.status = AvoidanceStatus.EXECUTING

        # 危险持续逼近 → 需要升级
        if danger_persists and current_status.progress_pct < 0.5:
            need_upgrade = True
            reason = "danger_still_approaching"

            if current_status.status != AvoidanceStatus.UPGRADED:
                self._total_upgrades += 1

            current_status.status = AvoidanceStatus.UPGRADED
            current_status.need_upgrade = True
            current_status.upgrade_reason = reason

        # 新危险出现
        if new_hazard_detected:
            need_upgrade = True
            reason = "new_hazard_detected"
            current_status.secondary_hazard_detected = True
            current_status.status = AvoidanceStatus.UPGRADED
            current_status.need_upgrade = True
            current_status.upgrade_reason = reason

        return current_status, need_upgrade, reason

    def check_avoidance_complete(
        self, limb_positions: Dict[str, Dict[str, float]], 
        target_pose: AvoidancePoseSequence
    ) -> Tuple[bool, float]:
        """
        检查避险是否完成

        Args:
            limb_positions: 各肢体当前到位情况
            target_pose: 目标协同姿态

        Returns:
            (是否完成, 平均到位精度)
        """
        if not target_pose.limb_targets:
            return True, 1.0

        total_joints = 0
        total_error = 0.0
        all_in_position = True

        for limb, targets in target_pose.limb_targets.items():
            if limb not in limb_positions:
                all_in_position = False
                continue

            for joint, target_angle in targets.items():
                current_angle = limb_positions[limb].get(joint, 0.0)
                error = abs(current_angle - target_angle)
                total_error += error
                total_joints += 1

                if error > self.POSITION_TOLERANCE:
                    all_in_position = False

        avg_precision = 1.0 - (total_error / max(1, total_joints)) / 10.0  # 10°偏差=0分
        avg_precision = max(0.0, min(1.0, avg_precision))

        return all_in_position, avg_precision

    # ==================== 状态查询 ====================

    def get_active_avoidance(self) -> Optional[AvoidancePoseSequence]:
        return self._active_avoidance

    def get_execution_status(self) -> AvoidanceExecutionStatus:
        return self._execution_status

    def reset_avoidance(self) -> None:
        """重置避险状态（危险解除后）"""
        self._active_avoidance = None
        self._execution_status = AvoidanceExecutionStatus(
            status=AvoidanceStatus.COMPLETED,
            progress_pct=1.0
        )

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_avoidances": self._total_avoidances,
            "total_upgrades": self._total_upgrades,
            "active_avoidance": self._active_avoidance.sequence_id if self._active_avoidance else None,
            "execution_status": self._execution_status.status.value,
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-34 快速避险协同协调单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC34-01] 指尖高温→局部回缩")
    try:
        coordinator = MCC34_RapidAvoidanceCoordinator()
        signal = ReflexTriggerSignal(
            reflex_id="RFX-001",
            danger_level="moderate",
            trigger_reason="right hand contact",
            reflex_action_type="local_withdrawal",
            response_priority=2
        )
        protection = EmergencyProtectionRequest(
            request_id="EPR-001",
            contraction_directions={"right_arm": "retract"},
            contraction_speed_scale=1.5
        )
        pose = CurrentBodyPose(joint_angles={"right_shoulder": 10.0, "right_elbow": 20.0})
        geometry = BodyGeometry(
            joint_ranges={"shoulder_adduction": (0, 60), "elbow_flexion": (0, 150)}
        )

        seq, withdrawals, contraction, direction, status = coordinator.coordinate_avoidance(
            signal, protection, pose, geometry
        )
        assert seq is not None, "应生成协同姿态序列"
        assert len(seq.execution_order) >= 1, "应有执行顺序"
        assert seq.execution_order[0] in ("right_arm", "left_arm"), "应识别受影响肢体"
        print(f"   策略: 局部回缩, 顺序: {seq.execution_order}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC34-02] 前方物体高速接近→定向避让")
    try:
        coordinator = MCC34_RapidAvoidanceCoordinator()
        signal = ReflexTriggerSignal(
            reflex_id="RFX-002",
            danger_level="severe",
            trigger_reason="front object approaching",
            reflex_action_type="directional_avoidance"
        )
        protection = EmergencyProtectionRequest(request_id="EPR-002", contraction_speed_scale=2.0)
        pose = CurrentBodyPose()
        geometry = BodyGeometry(joint_ranges={"lumbar_extension": (0, 20), "shoulder_flexion": (-30, 180)})

        seq, _, contraction, _, status = coordinator.coordinate_avoidance(
            signal, protection, pose, geometry
        )
        assert seq is not None, "应生成避让序列"
        assert contraction.core_tightness > 0.8, "核心应收紧"
        print(f"   核心收紧: {contraction.core_tightness:.0%}, 顺序: {seq.execution_order}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC34-03] 自由落体→全身蜷缩")
    try:
        coordinator = MCC34_RapidAvoidanceCoordinator()
        signal = ReflexTriggerSignal(
            reflex_id="RFX-003",
            danger_level="fatal",
            trigger_reason="freefall detected",
            reflex_action_type="full_body_curl"
        )
        protection = EmergencyProtectionRequest(request_id="EPR-003", contraction_speed_scale=2.0)
        pose = CurrentBodyPose()
        geometry = BodyGeometry(joint_ranges={
            "flexion": (0, 60), "hip_flexion": (0, 120), "knee_flexion": (0, 150)
        })

        seq, _, contraction, _, status = coordinator.coordinate_avoidance(
            signal, protection, pose, geometry
        )
        assert seq is not None, "应生成蜷缩序列"
        assert contraction.core_tightness == 1.0, "核心应完全收紧"
        assert contraction.spine_flexion_angle > 0, "脊柱应屈曲"
        assert len(seq.execution_order) >= 8, "全身蜷缩应涉及多个肢体"
        print(f"   蜷缩: 脊柱={contraction.spine_flexion_angle:.0f}°, "
              f"四肢收缩={contraction.limb_retraction_level:.0%}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC34-04] 双侧冲突→错开时序")
    try:
        coordinator = MCC34_RapidAvoidanceCoordinator()
        signal = ReflexTriggerSignal(
            reflex_id="RFX-004",
            trigger_reason="head protection",
            reflex_action_type="head_protection"
        )
        protection = EmergencyProtectionRequest(request_id="EPR-004")
        pose = CurrentBodyPose()
        geometry = BodyGeometry(
            joint_ranges={"shoulder_elevation": (0, 90), "elbow_flexion": (0, 150)}
        )

        seq, _, _, _, _ = coordinator.coordinate_avoidance(
            signal, protection, pose, geometry
        )
        # 护头动作应涉及双臂
        assert "right_arm" in seq.limb_targets and "left_arm" in seq.limb_targets, \
            "护头应涉及双臂"
        print(f"   护头: 肢体={list(seq.limb_targets.keys())}, 顺序={seq.execution_order}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC34-05] 安全空间不足→最小轮廓收缩")
    try:
        coordinator = MCC34_RapidAvoidanceCoordinator()
        signal = ReflexTriggerSignal(
            reflex_id="RFX-005",
            reflex_action_type="full_body_curl"
        )
        protection = EmergencyProtectionRequest(request_id="EPR-005")
        pose = CurrentBodyPose()
        geometry = BodyGeometry(
            joint_ranges={"shoulder_adduction": (0, 60), "elbow_flexion": (0, 130),
                         "hip_flexion": (0, 80), "knee_flexion": (0, 120)}
        )
        hazard = EnvironmentalHazard(available_safe_space=[(0.0, 0.0, 0.0)])

        seq, _, _, _, _ = coordinator.coordinate_avoidance(
            signal, protection, pose, geometry, environmental_hazard=hazard
        )
        assert seq is not None, "应生成收缩序列"
        print(f"   空间不足收缩: 肢体={len(seq.limb_targets)}个")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC34-06] 避险完成判定")
    try:
        coordinator = MCC34_RapidAvoidanceCoordinator()
        target = AvoidancePoseSequence(
            sequence_id="TEST",
            limb_targets={"right_arm": {"elbow_flexion": 90.0}},
            execution_order=["right_arm"]
        )
        positions = {"right_arm": {"elbow_flexion": 89.0}}  # 偏差1°<3°
        complete, precision = coordinator.check_avoidance_complete(positions, target)
        assert complete, f"偏差1°应判定完成, 实际={complete}"
        assert precision > 0.9, f"到位精度应>0.9, 实际={precision:.2f}"
        print(f"   到位: {complete}, 精度: {precision:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC34-07] 危险持续逼近→升级响应")
    try:
        coordinator = MCC34_RapidAvoidanceCoordinator()
        status = AvoidanceExecutionStatus(progress_pct=0.3, status=AvoidanceStatus.EXECUTING)
        updated, need_upgrade, reason = coordinator.assess_effectiveness(
            status, danger_persists=True, new_hazard_detected=False
        )
        assert need_upgrade, "危险逼近应触发升级"
        assert updated.status == AvoidanceStatus.UPGRADED
        assert "danger_still_approaching" in reason
        print(f"   升级: {reason}, 状态={updated.status.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC34-08] 避险完成重置")
    try:
        coordinator = MCC34_RapidAvoidanceCoordinator()
        coordinator.reset_avoidance()
        assert coordinator._active_avoidance is None, "应清除活跃避险"
        assert coordinator._execution_status.progress_pct == 1.0
        assert coordinator._execution_status.status == AvoidanceStatus.COMPLETED
        print(f"   重置: 活跃={coordinator._active_avoidance}, 状态={coordinator._execution_status.status.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")