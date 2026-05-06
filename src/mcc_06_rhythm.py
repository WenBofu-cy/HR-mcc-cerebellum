#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-06
模块名称: 运动节奏与韵律统筹单元
所属分区: 二、ECC意图接收 · 运动意图转化层
核心职责: 统一管控动作快慢、起势、收势、停顿、生物节律感，规避机械生硬运动表现
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class ActionType(Enum):
    """动作类型"""
    OPERATE = "operate"
    MOVE = "move"
    SOCIAL = "social"
    EMERGENCY = "emergency"


class EmotionModulation(Enum):
    """情绪调制"""
    NEUTRAL = "neutral"       # 中性，BPM不变
    CHEERFUL = "cheerful"     # 轻快，BPM+15%
    SLOW = "slow"             # 缓慢，BPM-20%
    URGENT = "urgent"         # 急促，BPM+30%


class UrgencyLevel(Enum):
    """任务紧急程度"""
    NORMAL = "normal"
    URGENT = "urgent"
    CRITICAL = "critical"


# ==================== 数据结构 ====================

@dataclass
class PoseSegment:
    """分段姿态序列（来自MCC-05）"""
    segment_id: str
    duration: float = 0.5
    speed_curve: str = "trapezoid"
    action_type: str = "operate"


@dataclass
class MotionBeat:
    """全局运动节拍信号"""
    beat_id: str
    bpm: float = 60.0                               # 节拍频率(拍/分钟)
    total_duration: float = 1.0                     # 总时长(秒)
    phase_offset: float = 0.0                       # 相位偏移
    accent_positions: List[float] = field(default_factory=list)  # 重拍位置(归一化0-1)
    pause_intervals: List[Tuple[float, float]] = field(default_factory=list)  # 停顿区间


@dataclass
class SpeedProfile:
    """分段速率曲线"""
    segment_id: str
    curve_type: str = "trapezoid"                   # S_curve / trapezoid / sinusoidal
    acceleration_ratio: float = 0.3                 # 加速段占比
    constant_ratio: float = 0.4                     # 匀速段占比
    deceleration_ratio: float = 0.3                 # 减速段占比
    peak_speed_scale: float = 1.0                   # 峰值速度比例


@dataclass
class SegmentInterval:
    """姿态间隔控制参数"""
    from_segment_id: str
    to_segment_id: str
    interval_duration: float = 0.1                  # 间隔时长(秒)
    interval_type: str = "pause"                    # pause/hold/relax
    hold_pose: bool = False                         # 间隔期是否保持姿态


@dataclass
class RhythmMetadata:
    """生物节律元数据"""
    bpm: float = 60.0
    style: str = "natural"                          # natural / crisp / gentle
    startup_weight: float = 0.3                     # 起势权重
    winddown_weight: float = 0.3                    # 收势权重
    pause_perception: str = "natural"               # 停顿感知


# ==================== 主类定义 ====================

class MCC06_RhythmCoordinator:
    """
    MCC-06 运动节奏与韵律统筹单元
    
    负责:
    1. 为整个动作序列设计统一的运动节拍
    2. 根据动作类型确定速率曲线模板
    3. 融合情绪参数调整节奏
    4. 读取用户运动习惯进行个性化微调
    5. 在分段之间插入姿态间隔
    6. 紧急任务忽略非关键参数
    """
    
    # 默认BPM
    DEFAULT_BPM = 60.0
    
    # BPM合理范围
    MIN_BPM = 20.0
    MAX_BPM = 300.0
    
    # 情绪BPM调制系数
    EMOTION_BPM_MODIFIERS = {
        EmotionModulation.CHEERFUL: 1.15,
        EmotionModulation.SLOW: 0.80,
        EmotionModulation.URGENT: 1.30,
        EmotionModulation.NEUTRAL: 1.00,
    }
    
    def __init__(self):
        self.module_id = "MCC-06"
        self._active_beat: Optional[MotionBeat] = None
        self._total_rhythms = 0
        print(f"[{self.module_id}] 运动节奏与韵律统筹单元初始化完成, 默认BPM={self.DEFAULT_BPM}")
    
    # ==================== 节拍设计 ====================
    
    def design_rhythm(
        self,
        segments: List[PoseSegment],
        action_type: ActionType = ActionType.OPERATE,
        emotion: EmotionModulation = EmotionModulation.NEUTRAL,
        urgency: UrgencyLevel = UrgencyLevel.NORMAL,
        user_habit_bpm: Optional[float] = None
    ) -> Tuple[MotionBeat, List[SpeedProfile], List[SegmentInterval], RhythmMetadata]:
        """
        为动作序列设计统一的运动节拍
        
        处理流程:
        1. 确定基础BPM
        2. 情绪调制
        3. 用户习惯微调
        4. 为每段生成速率曲线
        5. 在分段间插入间隔
        6. 紧急任务忽略情绪和习惯
        
        Args:
            segments: 分段姿态序列
            action_type: 动作类型
            emotion: 情绪调制
            urgency: 紧急程度
            user_habit_bpm: 用户习惯BPM
            
        Returns:
            (节拍信号, 速率曲线列表, 间隔参数列表, 节律元数据)
        """
        self._total_rhythms += 1
        beat_id = f"BEAT-{uuid.uuid4().hex[:6]}"
        
        # 基础BPM
        base_bpm = self.DEFAULT_BPM
        if user_habit_bpm:
            base_bpm = user_habit_bpm
        
        # 情绪调制
        emotion_mod = self.EMOTION_BPM_MODIFIERS.get(emotion, 1.0)
        modulated_bpm = base_bpm * emotion_mod
        
        # 紧急任务忽略情绪和习惯调制
        if urgency == UrgencyLevel.CRITICAL:
            modulated_bpm = base_bpm * 1.2
            emotion = EmotionModulation.NEUTRAL
        
        # 钳位BPM至合理范围
        modulated_bpm = max(self.MIN_BPM, min(self.MAX_BPM, modulated_bpm))
        
        # 计算总时长
        total_duration = sum(s.duration for s in segments)
        
        # 生成节拍信号
        beat = MotionBeat(
            beat_id=beat_id,
            bpm=modulated_bpm,
            total_duration=total_duration,
            accent_positions=[0.0, 0.5, 1.0],  # 起点、中点、终点为重拍
            pause_intervals=[]
        )
        
        # 为每段生成速率曲线
        speed_profiles = self._generate_speed_profiles(segments, action_type, emotion)
        
        # 在分段间插入间隔
        segment_intervals = self._generate_intervals(segments, action_type)
        
        # 生成节律元数据
        metadata = RhythmMetadata(
            bpm=modulated_bpm,
            style="crisp" if action_type == ActionType.OPERATE else "natural",
            startup_weight=0.3,
            winddown_weight=0.3
        )
        
        self._active_beat = beat
        
        print(f"[{self.module_id}] 节拍设计: BPM={modulated_bpm:.0f}, "
              f"总时长={total_duration:.2f}s, 分段={len(segments)}")
        
        return beat, speed_profiles, segment_intervals, metadata
    
    # ==================== 速率曲线生成 ====================
    
    def _generate_speed_profiles(
        self, segments: List[PoseSegment], action_type: ActionType, emotion: EmotionModulation
    ) -> List[SpeedProfile]:
        """为每段生成速率曲线模板"""
        profiles = []
        
        for i, seg in enumerate(segments):
            is_first = (i == 0)
            is_last = (i == len(segments) - 1)
            
            curve_type = self._select_curve_type(action_type, seg.action_type)
            
            # 起势和收势的加减速比例调整
            if is_first:
                accel_ratio = 0.4     # 首段加速更长(缓起)
                decel_ratio = 0.2
            elif is_last:
                accel_ratio = 0.2
                decel_ratio = 0.4     # 末段减速更长(缓停)
            else:
                accel_ratio = 0.3
                decel_ratio = 0.3
            
            const_ratio = 1.0 - accel_ratio - decel_ratio
            
            profiles.append(SpeedProfile(
                segment_id=seg.segment_id,
                curve_type=curve_type,
                acceleration_ratio=accel_ratio,
                constant_ratio=const_ratio,
                deceleration_ratio=decel_ratio,
                peak_speed_scale=1.0
            ))
        
        return profiles
    
    def _select_curve_type(self, action_type: ActionType, seg_action_type: str) -> str:
        """根据动作类型选择速率曲线模板"""
        if action_type == ActionType.OPERATE:
            return "S_curve"          # 操作动作优先精度，S曲线先慢后快再慢
        elif action_type == ActionType.SOCIAL:
            return "sinusoidal"       # 社交动作用正弦曲线，柔和自然
        elif action_type == ActionType.MOVE:
            return "trapezoid"        # 移动动作用梯形曲线，效率优先
        else:
            return "trapezoid"
    
    # ==================== 间隔生成 ====================
    
    def _generate_intervals(
        self, segments: List[PoseSegment], action_type: ActionType
    ) -> List[SegmentInterval]:
        """在分段间插入姿态间隔"""
        intervals = []
        
        if len(segments) <= 1:
            return intervals
        
        for i in range(len(segments) - 1):
            from_seg = segments[i]
            to_seg = segments[i + 1]
            
            # 操作动作需要稳定窗口，间隔稍长
            if action_type == ActionType.OPERATE:
                interval_dur = 0.1
                interval_type = "hold"
                hold_pose = True
            elif action_type == ActionType.SOCIAL:
                interval_dur = 0.05
                interval_type = "relax"
                hold_pose = False
            else:
                interval_dur = 0.05
                interval_type = "pause"
                hold_pose = False
            
            intervals.append(SegmentInterval(
                from_segment_id=from_seg.segment_id,
                to_segment_id=to_seg.segment_id,
                interval_duration=interval_dur,
                interval_type=interval_type,
                hold_pose=hold_pose
            ))
        
        return intervals
    
    # ==================== 状态查询 ====================
    
    def get_active_beat(self) -> Optional[MotionBeat]:
        return self._active_beat
    
    def compress_duration(self, target_ratio: float) -> Optional[float]:
        """
        压缩总时长的比例
        
        Args:
            target_ratio: 目标时长/原时长，如0.8表示压缩至80%
            
        Returns:
            实际压缩比例
        """
        # 最大压缩30%
        actual_ratio = max(0.7, target_ratio)
        return actual_ratio
    
    def get_statistics(self) -> Dict[str, Any]:
        return {"total_rhythms": self._total_rhythms}


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-06 运动节奏与韵律统筹单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC06-01] 操作动作节拍设计（中性情绪）")
    try:
        coord = MCC06_RhythmCoordinator()
        segments = [
            PoseSegment(segment_id="S01", duration=0.5, action_type="grasp"),
            PoseSegment(segment_id="S02", duration=0.3, action_type="grasp"),
            PoseSegment(segment_id="S03", duration=0.4, action_type="grasp"),
        ]
        beat, profiles, intervals, meta = coord.design_rhythm(
            segments, action_type=ActionType.OPERATE, emotion=EmotionModulation.NEUTRAL
        )
        assert beat.bpm == 60.0, f"中性BPM应为60, 实际={beat.bpm}"
        assert len(profiles) == 3, f"应有3个速率曲线, 实际={len(profiles)}"
        assert len(intervals) == 2, f"应有2个间隔（3段间）, 实际={len(intervals)}"
        assert profiles[0].curve_type == "S_curve", "操作动作应为S曲线"
        print(f"   BPM: {beat.bpm:.0f}, 速率曲线: {len(profiles)}个, 间隔: {len(intervals)}个")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC06-02] 社交动作节拍设计（高兴情绪）")
    try:
        coord = MCC06_RhythmCoordinator()
        segments = [
            PoseSegment(segment_id="S01", duration=0.5, action_type="social"),
            PoseSegment(segment_id="S02", duration=0.8, action_type="social"),
        ]
        beat, profiles, intervals, meta = coord.design_rhythm(
            segments, action_type=ActionType.SOCIAL, emotion=EmotionModulation.CHEERFUL
        )
        assert beat.bpm > 60.0, f"高兴BPM应>60, 实际={beat.bpm:.0f}"
        assert profiles[0].curve_type == "sinusoidal", "社交动作应为正弦曲线"
        print(f"   BPM: {beat.bpm:.0f}, 曲线: {profiles[0].curve_type}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC06-03] 紧急任务忽略情绪调制")
    try:
        coord = MCC06_RhythmCoordinator()
        segments = [PoseSegment(segment_id="S01", duration=0.5, action_type="operate")]
        beat, profiles, intervals, meta = coord.design_rhythm(
            segments, action_type=ActionType.OPERATE,
            emotion=EmotionModulation.SLOW, urgency=UrgencyLevel.CRITICAL
        )
        # 紧急任务BPM应忽略SLOW调制，使用紧急加速
        assert beat.bpm >= 60.0, f"紧急任务BPM不应因SLOW而低于60, 实际={beat.bpm:.0f}"
        print(f"   BPM: {beat.bpm:.0f} (紧急任务, SLOW情绪被忽略)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC06-04] 悲伤情绪节奏放缓")
    try:
        coord = MCC06_RhythmCoordinator()
        segments = [PoseSegment(segment_id="S01", duration=0.5, action_type="social")]
        beat, profiles, intervals, meta = coord.design_rhythm(
            segments, action_type=ActionType.SOCIAL, emotion=EmotionModulation.SLOW
        )
        assert beat.bpm < 60.0, f"悲伤BPM应<60, 实际={beat.bpm:.0f}"
        abs(beat.bpm - 48.0) < 1.0, f"BPM应约为48（60×0.8）, 实际={beat.bpm:.0f}"
        print(f"   BPM: {beat.bpm:.0f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC06-05] BPM钳位至合理范围")
    try:
        coord = MCC06_RhythmCoordinator()
        segments = [PoseSegment(segment_id="S01", duration=0.5)]
        # 用户习惯BPM=350（异常高）
        beat, _, _, _ = coord.design_rhythm(segments, user_habit_bpm=350.0)
        assert beat.bpm <= 300.0, f"BPM应被钳位至≤300, 实际={beat.bpm:.0f}"
        
        beat2, _, _, _ = coord.design_rhythm(segments, user_habit_bpm=10.0)
        assert beat2.bpm >= 20.0, f"BPM应被钳位至≥20, 实际={beat2.bpm:.0f}"
        print(f"   高BPM钳位: {beat.bpm:.0f}, 低BPM钳位: {beat2.bpm:.0f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC06-06] 时长压缩计算")
    try:
        coord = MCC06_RhythmCoordinator()
        ratio = coord.compress_duration(0.6)
        assert ratio == 0.7, f"压缩比例不应低于0.7, 实际={ratio}"
        
        ratio2 = coord.compress_duration(0.85)
        assert ratio2 == 0.85, "在允许范围内应保持原值"
        print(f"   压缩0.6→{ratio}, 压缩0.85→{ratio2}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC06-07] 单段动作无间隔")
    try:
        coord = MCC06_RhythmCoordinator()
        segments = [PoseSegment(segment_id="S01", duration=1.0)]
        _, _, intervals, _ = coord.design_rhythm(segments)
        assert len(intervals) == 0, "单段动作应无间隔"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")