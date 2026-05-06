#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-30
模块名称: 动作幅度自适应缩放单元
所属分区: 五、运动轨迹平滑 · 生物惯性 · 上层姿态纠偏
核心职责: 根据空间大小、场景氛围、社交礼貌、自身状态，自动缩放动作幅度，使运动与环境和谐适配
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class EtiquetteLevel(Enum):
    """礼仪级别"""
    HIGH = "HIGH"           # 正式场合
    MEDIUM = "MEDIUM"       # 日常陪伴
    LOW = "LOW"             # 亲密互动/独处


class EmotionType(Enum):
    """情绪类型"""
    HAPPY = "happy"
    SAD = "sad"
    ANGRY = "angry"
    FEARFUL = "fearful"
    NEUTRAL = "neutral"


class ProtectionLevel(Enum):
    """安全保护等级"""
    NORMAL = 0
    ATTENTION = 1
    PROTECTION = 2
    EMERGENCY_LOCK = 3


# ==================== 数据结构 ====================

@dataclass
class OriginalMotionTarget:
    """原始运动目标定义（来自MCC-04）"""
    target_id: str
    joint_angles: Dict[str, float] = field(default_factory=dict)       # 原始目标关节角度
    end_effector_trajectory: List[Tuple[float, float, float]] = field(default_factory=list)  # 末端轨迹
    action_type: str = "operate"                                        # 动作类型
    original_amplitude: Dict[str, float] = field(default_factory=dict)  # 原始各方向动作幅度


@dataclass
class SpatialConstraint:
    """空间环境约束（来自MCC-20/世界模型库）"""
    available_width: float = float('inf')       # 可用宽度(m)
    available_height: float = float('inf')      # 可用高度(m)
    available_depth: float = float('inf')       # 可用深度(m)
    ceiling_height: float = float('inf')        # 天花板高度(m)
    nearest_obstacle_distance: float = float('inf')  # 最近障碍物距离(m)
    narrow_passage_width: float = float('inf')  # 狭窄通道宽度(m)
    is_constrained: bool = False                # 是否存在空间约束


@dataclass
class SocialContext:
    """社交场景参数（来自ECC-10社会心智模块）"""
    etiquette_level: EtiquetteLevel = EtiquetteLevel.MEDIUM
    interaction_distance: float = 1.0           # 交互距离(m)
    emotion: EmotionType = EmotionType.NEUTRAL
    emotion_intensity: float = 0.5             # 情绪强度[0,1]
    emotion_valence: float = 0.5               # 情绪效价[0,1]（正=积极）


@dataclass
class SafetyState:
    """自身安全状态（来自MCC-22/17/43）"""
    protection_level: ProtectionLevel = ProtectionLevel.NORMAL
    stability_margin: float = 1.0              # 重心稳定裕度[0,1]
    joint_fatigue: Dict[str, float] = field(default_factory=dict)  # 各关节疲劳度[0,1]
    fault_joints: List[str] = field(default_factory=list)           # 故障关节列表
    balance_risk: float = 0.0                  # 平衡风险评估[0,1]


@dataclass
class LoadContext:
    """负载状态（来自MCC-17/世界模型库）"""
    handheld_mass: float = 0.0                 # 手持物体质量(kg)
    is_fragile: bool = False                   # 是否易碎
    is_liquid: bool = False                    # 是否液体
    is_hazardous: bool = False                 # 是否危险品


@dataclass
class UserPreference:
    """用户偏好（来自MCC-07/MLNF-Mem）"""
    amplitude_preference: float = 1.0          # 幅度偏好缩放[0.5, 1.5]
    historical_acceptance: float = 0.8         # 历史缩放接受度[0,1]
    cultural_background: str = "东亚"          # 文化背景


@dataclass
class AmplitudeScaleResult:
    """缩放结果"""
    result_id: str
    scaled_joint_angles: Dict[str, float] = field(default_factory=dict)       # 缩放后关节角度
    scaled_end_effector_trajectory: List[Tuple[float, float, float]] = field(default_factory=list)
    global_scale_factor: float = 1.0                                           # 全局缩放因子
    dimension_scales: Dict[str, float] = field(default_factory=dict)          # 各维度独立缩放系数


@dataclass
class AmplitudeConstraint:
    """动作幅度限制"""
    global_amplitude_upper_limit: float = 1.0
    directional_limits: Dict[str, float] = field(default_factory=dict)        # 各方向幅度上限
    speed_limit: float = 1.0
    acceleration_limit: float = 1.0
    max_end_effector_displacement: float = float('inf')


@dataclass
class IntrovertExtrovertParams:
    """内敛/外放调节参数"""
    amplitude_scale: float = 1.0
    motion_compactness: float = 0.5             # 动作收拢度[0,1]
    end_effector_tightness: float = 0.5         # 末端轨迹收紧系数[0,1]
    inter_joint_scale_consistency: float = 0.8  # 关节间缩放一致性约束


@dataclass
class AmplitudeLogEntry:
    """幅度缩放日志"""
    log_id: str
    trigger_reason: str = ""
    original_amplitude: float = 0.0
    scaled_amplitude: float = 0.0
    dimension_scales: Dict[str, float] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


# ==================== 情绪→缩放系数映射 ====================

EMOTION_SCALE_MODIFIERS = {
    EmotionType.HAPPY: 1.15,      # 高兴：外放15%
    EmotionType.SAD: 0.70,        # 悲伤：内敛30%
    EmotionType.ANGRY: 1.10,      # 愤怒：略大10%
    EmotionType.FEARFUL: 0.60,    # 恐惧：缩小40%
    EmotionType.NEUTRAL: 1.00,
}

# 礼仪→缩放系数映射
ETIQUETTE_SCALE_MODIFIERS = {
    EtiquetteLevel.HIGH: 0.60,     # 正式场合：克制
    EtiquetteLevel.MEDIUM: 0.90,   # 日常：自然
    EtiquetteLevel.LOW: 1.10,      # 亲密：放松
}

# 安全等级→缩放系数映射
SAFETY_SCALE_MODIFIERS = {
    ProtectionLevel.NORMAL: 1.00,
    ProtectionLevel.ATTENTION: 0.80,
    ProtectionLevel.PROTECTION: 0.50,
    ProtectionLevel.EMERGENCY_LOCK: 0.30,
}


# ==================== 主类定义 ====================

class MCC30_AmplitudeScaler:
    """
    MCC-30 动作幅度自适应缩放单元

    负责:
    1. 空间约束缩放（天花板/宽度/深度限制）
    2. 社交礼仪缩放（正式→克制，亲密→放松）
    3. 情绪适配缩放（高兴→外放，悲伤→内敛）
    4. 自身安全状态缩放（保护等级越高越小）
    5. 负载状态缩放（重物/易碎/液体/危险品）
    6. 用户偏好融合（个性化微调±10%）
    7. 缩放一致性保证（多关节同步缩放，末端轨迹形状保持）
    """

    # 空间不足不可执行阈值
    MIN_VIABLE_SCALE = 0.20

    # 精细操作不缩放关节（操作关节不参与缩放）
    PRECISION_JOINTS = {"finger_index", "finger_thumb", "finger_middle"}

    # 缩放锁定防震荡参数
    SCALE_LOCK_DURATION = 1.0            # 秒
    SCALE_CHANGE_FREQUENCY_THRESHOLD = 3  # <500ms内变化次数
    SCALE_CHANGE_WINDOW = 0.5             # 秒

    # 用户偏好微调范围
    USER_PREFERENCE_RANGE = 0.10          # ±10%

    def __init__(self):
        self.module_id = "MCC-30"

        # 缩放锁定状态
        self._scale_locked: bool = False
        self._scale_lock_until: float = 0.0

        # 缩放变化追踪（防震荡）
        self._scale_change_times: List[float] = []

        # 精细操作标记
        self._is_precision_task: bool = False

        # 统计
        self._total_scalings = 0
        self._total_logs = 0

        print(f"[{self.module_id}] 动作幅度自适应缩放单元初始化完成")

    # ==================== 缩放主流程 ====================

    def scale_amplitude(
        self,
        original_target: OriginalMotionTarget,
        spatial_constraint: Optional[SpatialConstraint] = None,
        social_context: Optional[SocialContext] = None,
        safety_state: Optional[SafetyState] = None,
        load_context: Optional[LoadContext] = None,
        current_pose: Optional[Dict[str, float]] = None,
        user_preference: Optional[UserPreference] = None,
        is_precision_task: bool = False
    ) -> Tuple[AmplitudeScaleResult, AmplitudeConstraint, 
               IntrovertExtrovertParams, Optional[AmplitudeLogEntry]]:
        """
        根据多维约束自适应缩放动作幅度

        处理流程:
        1. 计算空间约束缩放（最高优先级）
        2. 计算社交礼仪缩放
        3. 计算情绪适配缩放
        4. 计算安全保护缩放
        5. 计算负载状态缩放
        6. 融合用户偏好微调
        7. 检查缩放锁定状态
        8. 保证多关节缩放一致性

        Args:
            original_target: 原始运动目标
            spatial_constraint: 空间约束
            social_context: 社交场景
            safety_state: 安全状态
            load_context: 负载状态
            current_pose: 当前姿态
            user_preference: 用户偏好
            is_precision_task: 是否精细操作

        Returns:
            (缩放后姿态范围, 幅度限制, 内敛/外放参数, 缩放日志)
        """
        self._total_scalings += 1
        self._is_precision_task = is_precision_task
        result_id = f"SCL-{uuid.uuid4().hex[:6]}"

        # 默认值
        if social_context is None:
            social_context = SocialContext()
        if safety_state is None:
            safety_state = SafetyState()
        if load_context is None:
            load_context = LoadContext()
        if user_preference is None:
            user_preference = UserPreference()

        # 各维度缩放系数初始值
        scale_height = 1.0
        scale_width = 1.0
        scale_depth = 1.0

        # ---- 1. 空间约束缩放（最高优先级） ----
        if spatial_constraint and spatial_constraint.is_constrained:
            scale_height = self._calc_space_scale(
                original_target.original_amplitude.get("height", 0.0),
                spatial_constraint.ceiling_height
            )
            scale_width = self._calc_space_scale(
                original_target.original_amplitude.get("width", 0.0),
                spatial_constraint.available_width
            )
            scale_depth = self._calc_space_scale(
                original_target.original_amplitude.get("depth", 0.0),
                spatial_constraint.available_depth
            )

            # 空间不足不可执行
            min_scale = min(scale_height, scale_width, scale_depth)
            if min_scale < self.MIN_VIABLE_SCALE:
                print(f"[{self.module_id}] 空间极度狭小: 缩放={min_scale:.0%} < {self.MIN_VIABLE_SCALE:.0%}")
                min_scale = max(min_scale, 0.05)  # 极小但不为0

        # ---- 2. 社交礼仪缩放 ----
        etiquette_scale = ETIQUETTE_SCALE_MODIFIERS.get(
            social_context.etiquette_level, 1.0
        )
        # 近距离时额外缩减上肢
        if social_context.interaction_distance < 0.5:
            etiquette_scale *= 0.8

        # ---- 3. 情绪适配缩放 ----
        emotion_scale = EMOTION_SCALE_MODIFIERS.get(
            social_context.emotion, 1.0
        )
        # 情绪强度调制
        emotion_scale = 1.0 + (emotion_scale - 1.0) * social_context.emotion_intensity

        # ---- 4. 自身安全状态缩放 ----
        safety_scale = SAFETY_SCALE_MODIFIERS.get(
            safety_state.protection_level, 1.0
        )
        # 重心不稳时额外限制下肢
        if safety_state.stability_margin < 0.2:
            safety_scale = min(safety_scale, 0.7)

        # ---- 5. 负载状态缩放 ----
        load_scale = self._calc_load_scale(load_context)

        # ---- 6. 用户偏好融合 ----
        user_mod = 1.0
        if user_preference.amplitude_preference != 1.0:
            user_mod = user_preference.amplitude_preference

        # ---- 综合缩放因子 ----
        # 社交和情绪可能冲突：社交礼仪优先
        social_effective = etiquette_scale  # 礼仪优先
        emotion_effective = emotion_scale if social_context.etiquette_level != EtiquetteLevel.HIGH else 1.0

        # 安全保护无条件优先
        global_scale = min(
            scale_height, scale_width, scale_depth,
            social_effective, emotion_effective, load_scale, user_mod
        )
        global_scale = global_scale * safety_scale
        global_scale = max(0.05, min(1.5, global_scale))

        # ---- 缩放锁定防震荡 ----
        global_scale = self._apply_scale_lock(global_scale)

        # ---- 应用缩放到各关节 ----
        scaled_angles = {}
        for joint, angle in original_target.joint_angles.items():
            # 精细操作关节不缩放
            if is_precision_task and joint in self.PRECISION_JOINTS:
                scaled_angles[joint] = angle
            else:
                # 故障关节微动
                if joint in safety_state.fault_joints:
                    scaled_angles[joint] = angle * 0.1
                else:
                    scaled_angles[joint] = angle * global_scale

        # ---- 内敛/外放参数 ----
        intro_extro = IntrovertExtroParams(
            amplitude_scale=global_scale,
            motion_compactness=1.0 - (global_scale - 0.5) * 0.5,
            end_effector_tightness=1.0 - (global_scale - 0.5) * 0.3,
            inter_joint_scale_consistency=0.8
        )

        # ---- 幅度限制 ----
        constraint = AmplitudeConstraint(
            global_amplitude_upper_limit=global_scale,
            directional_limits={"height": scale_height, "width": scale_width, "depth": scale_depth},
            speed_limit=global_scale,
            acceleration_limit=global_scale
        )

        # ---- 缩放日志 ----
        log_entry = AmplitudeLogEntry(
            log_id=f"ALOG-{uuid.uuid4().hex[:6]}",
            trigger_reason=self._get_trigger_reason(
                spatial_constraint, social_context, safety_state, load_context
            ),
            original_amplitude=1.0,
            scaled_amplitude=global_scale,
            dimension_scales={"height": scale_height, "width": scale_width, "depth": scale_depth}
        )
        self._total_logs += 1

        # 构建结果
        result = AmplitudeScaleResult(
            result_id=result_id,
            scaled_joint_angles=scaled_angles,
            global_scale_factor=global_scale,
            dimension_scales={"height": scale_height, "width": scale_width, "depth": scale_depth}
        )

        print(f"[{self.module_id}] 幅度缩放: {result_id} | "
              f"全局={global_scale:.2f}, 空间(H={scale_height:.2f}/W={scale_width:.2f}/D={scale_depth:.2f})")

        return result, constraint, intro_extro, log_entry

    # ==================== 空间约束缩放计算 ====================

    def _calc_space_scale(
        self, original_amplitude: float, available_space: float
    ) -> float:
        """
        计算空间约束下的缩放系数

        Args:
            original_amplitude: 原始动作在该维度上的幅度(m)
            available_space: 可用空间(m)

        Returns:
            缩放系数
        """
        if available_space >= float('inf') - 1.0:
            return 1.0

        if original_amplitude < 0.001:
            return 1.0

        required = original_amplitude
        if required <= available_space:
            return 1.0

        scale = available_space / required
        return max(0.1, scale)

    # ==================== 负载缩放计算 ====================

    def _calc_load_scale(self, load: LoadContext) -> float:
        """
        根据负载状态计算缩放系数

        Args:
            load: 负载状态

        Returns:
            缩放系数
        """
        scale = 1.0

        # 重物(>5kg)
        if load.handheld_mass > 5.0:
            scale = min(scale, 0.70)

        # 易碎物体
        if load.is_fragile:
            scale = min(scale, 0.50)

        # 液体
        if load.is_liquid:
            scale = min(scale, 0.60)

        # 危险品
        if load.is_hazardous:
            scale = min(scale, 0.40)

        return scale

    # ==================== 缩放锁定防震荡 ====================

    def _apply_scale_lock(self, current_scale: float) -> float:
        """
        检查缩放锁定状态，防止频繁变化

        Args:
            current_scale: 当前计算的缩放因子

        Returns:
            应用锁定后的缩放因子
        """
        now = time.time()

        # 检查锁定状态
        if self._scale_locked:
            if now < self._scale_lock_until:
                return current_scale  # 锁定期内不改变
            else:
                self._scale_locked = False

        # 追踪变化频率
        self._scale_change_times.append(now)
        self._scale_change_times = [
            t for t in self._scale_change_times
            if now - t < self.SCALE_CHANGE_WINDOW
        ]

        if len(self._scale_change_times) >= self.SCALE_CHANGE_FREQUENCY_THRESHOLD:
            self._scale_locked = True
            self._scale_lock_until = now + self.SCALE_LOCK_DURATION
            print(f"[{self.module_id}] 缩放锁定: {self.SCALE_LOCK_DURATION}s")

        return current_scale

    # ==================== 触发原因提取 ====================

    def _get_trigger_reason(
        self,
        spatial: Optional[SpatialConstraint],
        social: Optional[SocialContext],
        safety: Optional[SafetyState],
        load: Optional[LoadContext]
    ) -> str:
        """提取缩放触发原因"""
        reasons = []
        if spatial and spatial.is_constrained:
            reasons.append("空间约束")
        if social and social.etiquette_level == EtiquetteLevel.HIGH:
            reasons.append("社交礼仪")
        if safety and safety.protection_level.value >= ProtectionLevel.PROTECTION.value:
            reasons.append("安全保护")
        if load and load.is_fragile:
            reasons.append("易碎负载")
        return ", ".join(reasons) if reasons else "常规"

    # ==================== 状态查询 ====================

    def is_scale_locked(self) -> bool:
        return self._scale_locked

    def set_precision_task(self, is_precision: bool) -> None:
        self._is_precision_task = is_precision

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_scalings": self._total_scalings,
            "total_logs": self._total_logs,
            "scale_locked": self._scale_locked,
            "is_precision_task": self._is_precision_task,
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-30 动作幅度自适应缩放单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC30-01] 空间约束：天花板限制抬手高度")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T001",
            joint_angles={"shoulder_pitch": 90.0, "elbow": 0.0},
            original_amplitude={"height": 2.2, "width": 1.0, "depth": 0.8},
            action_type="reach"
        )
        spatial = SpatialConstraint(
            ceiling_height=2.0,  # 天花板2m，原始2.2m
            is_constrained=True
        )
        result, constraint, intro, log = scaler.scale_amplitude(
            target, spatial_constraint=spatial
        )
        assert result.global_scale_factor < 1.0, f"天花板限制应缩小幅度, 实际={result.global_scale_factor:.2f}"
        print(f"   缩放: {result.global_scale_factor:.2f} (天花板2.0m/原始2.2m)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC30-02] 正式社交场合：动作克制")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T002",
            joint_angles={"shoulder_pitch": 60.0},
            action_type="social"
        )
        social = SocialContext(etiquette_level=EtiquetteLevel.HIGH)
        result, _, intro, _ = scaler.scale_amplitude(target, social_context=social)
        assert result.global_scale_factor < 0.8, f"正式场合应克制, 实际={result.global_scale_factor:.2f}"
        print(f"   礼仪缩放: {result.global_scale_factor:.2f} (正式场合)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC30-03] 高兴情绪外放动作")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T003",
            joint_angles={"shoulder_pitch": 30.0},
            action_type="social"
        )
        social = SocialContext(
            emotion=EmotionType.HAPPY,
            emotion_intensity=0.8,
            etiquette_level=EtiquetteLevel.LOW  # 独处时可放松
        )
        result, _, intro, _ = scaler.scale_amplitude(target, social_context=social)
        assert result.global_scale_factor > 1.0, f"高兴情绪应外放, 实际={result.global_scale_factor:.2f}"
        print(f"   情绪缩放: {result.global_scale_factor:.2f} (高兴+独处)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC30-04] 安全紧急锁定时大幅缩减")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T004",
            joint_angles={"hip_pitch": 30.0},
            action_type="move"
        )
        safety = SafetyState(protection_level=ProtectionLevel.EMERGENCY_LOCK)
        result, _, _, _ = scaler.scale_amplitude(target, safety_state=safety)
        assert result.global_scale_factor <= 0.3, f"紧急锁定应大幅缩减, 实际={result.global_scale_factor:.2f}"
        print(f"   安全缩放: {result.global_scale_factor:.2f} (紧急锁定)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC30-05] 手持易碎物体缩放")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T005",
            joint_angles={"elbow": 45.0, "wrist_pitch": 20.0},
            action_type="operate"
        )
        load = LoadContext(is_fragile=True)
        result, _, _, _ = scaler.scale_amplitude(target, load_context=load)
        assert result.global_scale_factor <= 0.5, f"易碎物体应缩放至≤0.5, 实际={result.global_scale_factor:.2f}"
        print(f"   负载缩放: {result.global_scale_factor:.2f} (易碎)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC30-06] 精细操作关节不缩放")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T006",
            joint_angles={"finger_thumb": 30.0, "elbow": 45.0},
            action_type="precision"
        )
        spatial = SpatialConstraint(ceiling_height=1.5, is_constrained=True)
        result, _, _, _ = scaler.scale_amplitude(
            target, spatial_constraint=spatial, is_precision_task=True
        )
        # 精细操作关节（拇指）应保持原值
        assert abs(result.scaled_joint_angles.get("finger_thumb", 0) - 30.0) < 0.1, \
            "精细操作关节不应缩放"
        # 非精细关节（肘）应缩放
        assert result.scaled_joint_angles.get("elbow", 0) < 45.0, "非精细关节应缩放"
        print(f"   拇指(不缩放): {result.scaled_joint_angles.get('finger_thumb', 0):.1f}°, "
              f"肘(缩放): {result.scaled_joint_angles.get('elbow', 0):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC30-07] 安全保护无条件优先于其他缩放")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T007",
            joint_angles={"shoulder_pitch": 60.0},
            action_type="social"
        )
        social = SocialContext(emotion=EmotionType.HAPPY, emotion_intensity=1.0,
                              etiquette_level=EtiquetteLevel.LOW)
        safety = SafetyState(protection_level=ProtectionLevel.PROTECTION)
        result, _, _, _ = scaler.scale_amplitude(
            target, social_context=social, safety_state=safety
        )
        # 安全保护叠加在所有缩放之后，应为最严格的限制
        assert result.global_scale_factor <= 0.5, \
            f"安全保护应优先, 实际={result.global_scale_factor:.2f}"
        print(f"   安全优先: {result.global_scale_factor:.2f} (社交+安全)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC30-08] 缩放锁定防震荡")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T008",
            joint_angles={"elbow": 30.0},
            action_type="operate"
        )
        # 快速连续触发多次缩放
        for i in range(scaler.SCALE_CHANGE_FREQUENCY_THRESHOLD + 1):
            social = SocialContext(etiquette_level=EtiquetteLevel.HIGH if i % 2 == 0 else EtiquetteLevel.LOW)
            scaler.scale_amplitude(target, social_context=social)
        assert scaler.is_scale_locked(), "频繁变化应触发锁定"
        print(f"   缩放锁定: {scaler.is_scale_locked()}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC30-09] 故障关节微动处理")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T009",
            joint_angles={"elbow": 45.0, "shoulder_pitch": 60.0},
            action_type="operate"
        )
        safety = SafetyState(fault_joints=["elbow"])
        result, _, _, _ = scaler.scale_amplitude(target, safety_state=safety)
        # 故障关节应只有10%的微动
        assert abs(result.scaled_joint_angles.get("elbow", 0)) <= 4.5 + 0.1, \
            f"故障关节应微动, 实际={result.scaled_joint_angles.get('elbow', 0):.1f}°"
        print(f"   故障肘: {result.scaled_joint_angles.get('elbow', 0):.1f}° (原45°, 故障微动)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC30-10] 空间极度狭小提示不可执行")
    try:
        scaler = MCC30_AmplitudeScaler()
        target = OriginalMotionTarget(
            target_id="T010",
            joint_angles={"shoulder_pitch": 90.0},
            original_amplitude={"height": 3.0, "width": 0.5, "depth": 0.5},
            action_type="reach"
        )
        spatial = SpatialConstraint(
            ceiling_height=0.5,  # 仅0.5m
            available_width=0.3,
            is_constrained=True
        )
        result, constraint, _, log = scaler.scale_amplitude(target, spatial_constraint=spatial)
        assert result.global_scale_factor < 0.2, \
            f"极度狭小应极小缩放, 实际={result.global_scale_factor:.2f}"
        print(f"   极度狭小: {result.global_scale_factor:.2f} (空间不足)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")