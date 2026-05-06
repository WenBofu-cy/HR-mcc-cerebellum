#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-20
模块名称: 地形环境姿态自适应单元
所属分区: 四、全身重心 · 平衡 · 稳态控制集群
核心职责: 依据地面起伏、倾斜、接触面状态，自适应调整站姿重心分配与肢体姿态
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class TerrainType(Enum):
    """地形类型"""
    FLAT = "flat"               # 平地（倾角<3°）
    SLOPE = "slope"             # 斜坡（3°-15°）
    STEEP = "steep"             # 陡坡（15°-30°）
    EXTREME = "extreme"         # 极端陡坡（>30°，不可通行）
    STEP = "step"               # 台阶/高低差
    SOFT = "soft"               # 松软地面
    SLIPPERY = "slippery"       # 湿滑地面


class FootfallType(Enum):
    """着地方式"""
    HEEL_STRIKE = "heel_strike"     # 脚跟先着地
    FLAT_FOOT = "flat_foot"         # 全掌着地
    FOREFOOT = "forefoot"           # 前掌着地


# ==================== 数据结构 ====================

@dataclass
class FootPressureData:
    """足底压力分布"""
    left_pressure_map: Dict[str, float] = field(default_factory=dict)   # 区域→压力
    right_pressure_map: Dict[str, float] = field(default_factory=dict)
    left_contact_area: float = 0.0       # 接触面积(cm²)
    right_contact_area: float = 0.0
    left_contact_points: List[Tuple[float, float, float]] = field(default_factory=list)
    right_contact_points: List[Tuple[float, float, float]] = field(default_factory=list)
    surface_hardness_estimate: float = 0.5  # 表面硬度估计[0,1]
    friction_estimate: float = 0.7           # 摩擦系数估计


@dataclass
class TerrainSlope:
    """地形倾斜数据"""
    inclination_angle: float = 0.0          # 倾角(度)
    inclination_direction: float = 0.0       # 倾斜方向(度，0=前方)
    change_rate: float = 0.0                 # 变化率(°/s)
    slope_type: str = "static"              # static/dynamic


@dataclass
class SpatialConstraints:
    """空间环境约束"""
    traversable_area: List[Tuple[float, float]] = field(default_factory=list)
    obstacle_positions: List[Tuple[float, float, float]] = field(default_factory=list)
    ceiling_height: float = 0.0
    step_height: float = 0.0                # 台阶高度(m)
    gap_width: float = 0.0                  # 缝隙宽度(m)
    max_allowed_inclination: float = 30.0   # 最大容许倾角(度)


@dataclass
class TerrainAdaptedPose:
    """地形适配姿态参数"""
    joint_angles: Dict[str, float] = field(default_factory=dict)       # 适配后关节角度
    cog_offset: Tuple[float, float, float] = (0.0, 0.0, 0.0)          # 重心偏移适配量
    pelvis_height_adjustment: float = 0.0                               # 骨盆高度调整(m)
    ankle_compensation: Dict[str, float] = field(default_factory=dict)  # 踝关节补偿角度


@dataclass
class CogShiftAdaptation:
    """重心偏移适配"""
    horizontal_shift: Tuple[float, float] = (0.0, 0.0)   # 水平偏移(m)
    safe_shift_range: Tuple[float, float] = (-0.05, 0.05)  # 安全偏移范围
    warning_threshold: float = 0.03                         # 警告阈值(m)


@dataclass
class LegAdjustment:
    """下肢姿态修正指令"""
    left_leg_corrections: Dict[str, float] = field(default_factory=dict)
    right_leg_corrections: Dict[str, float] = field(default_factory=dict)
    knee_compensation: Dict[str, float] = field(default_factory=dict)
    ankle_compensation: Dict[str, float] = field(default_factory=dict)
    hip_height_adjustment: float = 0.0
    asymmetry_compensation: float = 0.0


@dataclass
class FootholdRecommendation:
    """着地点推荐"""
    recommended_position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    contact_normal: Tuple[float, float, float] = (0.0, 0.0, 1.0)
    footfall_type: FootfallType = FootfallType.FLAT_FOOT
    safety_score: float = 1.0


@dataclass
class TerrainRiskAssessment:
    """地形风险评估"""
    safety_score: float = 1.0               # 综合安全评分[0,1]
    unstable_factors: List[str] = field(default_factory=list)
    recommended_speed_reduction: float = 0.0  # 建议降速比例[0,1]
    max_allowed_velocity: float = 1.5         # 最大允许速度(m/s)
    can_traverse: bool = True                 # 是否可通过


# ==================== 主类定义 ====================

class MCC20_TerrainAdapter:
    """
    MCC-20 地形环境姿态自适应单元
    
    负责:
    1. 识别地形类型（平地/斜坡/台阶/松软/湿滑）
    2. 斜坡站立适配（上坡/下坡/侧坡）
    3. 台阶地形适配（双腿不等长姿态）
    4. 着地点推荐
    5. 地形风险评估
    6. 适配角度在生理边界约束内
    """
    
    # 地形类型判定阈值(度)
    FLAT_THRESHOLD = 3.0
    SLOPE_THRESHOLD = 15.0
    STEEP_THRESHOLD = 30.0
    
    # 双脚高度差台阶判定(m)
    STEP_HEIGHT_THRESHOLD = 0.05
    
    # 松软地面判定（硬度）
    SOFT_GROUND_HARDNESS = 0.4
    
    # 湿滑地面判定（摩擦系数）
    SLIPPERY_FRICTION = 0.35
    
    # 着地点评分权重
    FOOTHOLD_WEIGHTS = {
        "flatness": 0.4,
        "friction": 0.3,
        "support_area": 0.2,
        "distance_to_expected": 0.1
    }
    
    def __init__(self):
        self.module_id = "MCC-20"
        
        # 当前地形状态
        self._current_terrain_type: TerrainType = TerrainType.FLAT
        
        # 历史地形变化追踪（用于防抖动）
        self._terrain_history: List[Tuple[float, TerrainType]] = []
        
        # 统计
        self._total_adaptations = 0
        
        print(f"[{self.module_id}] 地形环境姿态自适应单元初始化完成")
    
    # ==================== 地形类型识别 ====================
    
    def classify_terrain(
        self,
        slope: TerrainSlope,
        pressure: FootPressureData,
        spatial: SpatialConstraints
    ) -> TerrainType:
        """
        识别当前地形类型
        
        Args:
            slope: 地形倾斜数据
            pressure: 足底压力数据
            spatial: 空间约束
            
        Returns:
            地形类型
        """
        inclination = abs(slope.inclination_angle)
        
        # 台阶判定（双脚高度差）
        if spatial.step_height > self.STEP_HEIGHT_THRESHOLD:
            terrain_type = TerrainType.STEP
        # 极端陡坡
        elif inclination > self.STEEP_THRESHOLD:
            terrain_type = TerrainType.EXTREME
        # 陡坡
        elif inclination > self.SLOPE_THRESHOLD:
            terrain_type = TerrainType.STEEP
        # 斜坡
        elif inclination > self.FLAT_THRESHOLD:
            terrain_type = TerrainType.SLOPE
        # 湿滑地面
        elif pressure.friction_estimate < self.SLIPPERY_FRICTION:
            terrain_type = TerrainType.SLIPPERY
        # 松软地面
        elif pressure.surface_hardness_estimate < self.SOFT_GROUND_HARDNESS:
            terrain_type = TerrainType.SOFT
        # 平地
        else:
            terrain_type = TerrainType.FLAT
        
        # 记录历史（用于防抖动）
        self._terrain_history.append((time.time(), terrain_type))
        if len(self._terrain_history) > 10:
            self._terrain_history = self._terrain_history[-10:]
        
        # 只有连续3次相同判定才更新当前类型
        recent = [t for _, t in self._terrain_history[-3:]]
        if len(recent) >= 3 and all(t == terrain_type for t in recent):
            if terrain_type != self._current_terrain_type:
                print(f"[{self.module_id}] 地形变更: {self._current_terrain_type.value} → {terrain_type.value}")
                self._current_terrain_type = terrain_type
        
        return self._current_terrain_type
    
    # ==================== 姿态适配主流程 ====================
    
    def adapt_pose(
        self,
        terrain_type: TerrainType,
        slope: TerrainSlope,
        pressure: FootPressureData,
        spatial: SpatialConstraints,
        baseline_pose: Dict[str, float],
        physiological_limits: Optional[Dict[str, Tuple[float, float]]] = None
    ) -> Tuple[TerrainAdaptedPose, CogShiftAdaptation, LegAdjustment]:
        """
        根据地形生成适配姿态
        
        Args:
            terrain_type: 地形类型
            slope: 倾斜数据
            pressure: 足底压力
            spatial: 空间约束
            baseline_pose: 基准姿态
            physiological_limits: 关节生理限制
            
        Returns:
            (适配姿态, 重心偏移适配, 下肢修正指令)
        """
        self._total_adaptations += 1
        
        adapted_pose = TerrainAdaptedPose()
        cog_shift = CogShiftAdaptation()
        leg_adjustment = LegAdjustment()
        
        if terrain_type == TerrainType.FLAT:
            # 平地：无适配
            adapted_pose.joint_angles = dict(baseline_pose)
            
        elif terrain_type in (TerrainType.SLOPE, TerrainType.STEEP):
            # 斜坡适配
            adapted_pose, cog_shift, leg_adjustment = self._adapt_slope(
                slope, baseline_pose, physiological_limits
            )
            
        elif terrain_type == TerrainType.EXTREME:
            # 极端陡坡：不可通行
            adapted_pose.joint_angles = dict(baseline_pose)
            cog_shift.safe_shift_range = (0.0, 0.0)
            print(f"[{self.module_id}] 极端陡坡({slope.inclination_angle:.0f}°): 标记不可通行")
            
        elif terrain_type == TerrainType.STEP:
            # 台阶适配
            leg_adjustment = self._adapt_step(spatial, baseline_pose, physiological_limits)
            
        elif terrain_type == TerrainType.SLIPPERY:
            # 湿滑地面：降低重心、增大支撑面
            adapted_pose, cog_shift = self._adapt_slippery(baseline_pose)
            
        elif terrain_type == TerrainType.SOFT:
            # 松软地面：降低足底压力峰值
            adapted_pose = self._adapt_soft(baseline_pose)
        
        print(f"[{self.module_id}] 地形适配: {terrain_type.value}")
        
        return adapted_pose, cog_shift, leg_adjustment
    
    # ==================== 斜坡适配 ====================
    
    def _adapt_slope(
        self,
        slope: TerrainSlope,
        baseline: Dict[str, float],
        limits: Optional[Dict[str, Tuple[float, float]]] = None
    ) -> Tuple[TerrainAdaptedPose, CogShiftAdaptation, LegAdjustment]:
        """斜坡站立适配"""
        inclination = slope.inclination_angle
        direction_rad = math.radians(slope.inclination_direction)
        
        adapted = TerrainAdaptedPose(joint_angles=dict(baseline))
        cog_shift = CogShiftAdaptation()
        leg_adj = LegAdjustment()
        
        # 判断上坡/下坡/侧坡
        is_uphill = abs(math.cos(direction_rad)) > 0.7  # 方向偏前后
        is_downhill = is_uphill and math.cos(direction_rad) < 0
        
        if is_uphill and not is_downhill:
            # 上坡方向：踝背屈+膝微屈+躯干前倾减小
            ankle_dorsi = min(10.0, inclination * 0.6)
            knee_flex = min(15.0, inclination * 0.4)
            
            adapted.joint_angles["ankle_pitch"] = baseline.get("ankle_pitch", 0) + ankle_dorsi
            adapted.joint_angles["knee"] = baseline.get("knee", 0) + knee_flex
            adapted.ankle_compensation["dorsiflexion"] = ankle_dorsi
            
            # 重心前移
            cog_shift.horizontal_shift = (0.02 * inclination / 10.0, 0.0)
            
        elif is_downhill:
            # 下坡方向：踝跖屈+膝微屈增加+躯干后倾
            ankle_plantar = min(8.0, inclination * 0.5)
            knee_flex = min(20.0, inclination * 0.6)
            
            adapted.joint_angles["ankle_pitch"] = baseline.get("ankle_pitch", 0) - ankle_plantar
            adapted.joint_angles["knee"] = baseline.get("knee", 0) + knee_flex
            adapted.ankle_compensation["plantarflexion"] = ankle_plantar
            
            # 重心后移
            cog_shift.horizontal_shift = (-0.03 * inclination / 10.0, 0.0)
            
        else:
            # 侧坡方向：高处腿膝屈增加，低处腿伸展
            uphill_leg = "left" if math.sin(direction_rad) > 0 else "right"
            downhill_leg = "right" if uphill_leg == "left" else "left"
            
            knee_diff = min(10.0, inclination * 0.5)
            leg_adj.knee_compensation[f"{uphill_leg}_knee"] = knee_diff
            leg_adj.knee_compensation[f"{downhill_leg}_knee"] = 0.0
            leg_adj.asymmetry_compensation = knee_diff
            
            # 骨盆向低处侧移
            hip_shift = min(0.05, inclination * 0.003)
            leg_adj.hip_height_adjustment = hip_shift
        
        # 安全约束
        cog_shift.safe_shift_range = (-0.05, 0.05)
        cog_shift.warning_threshold = 0.03
        
        # 钳位至生理边界
        if limits:
            adapted.joint_angles = self._clamp_to_limits(adapted.joint_angles, limits)
        
        return adapted, cog_shift, leg_adj
    
    # ==================== 台阶适配 ====================
    
    def _adapt_step(
        self,
        spatial: SpatialConstraints,
        baseline: Dict[str, float],
        limits: Optional[Dict[str, Tuple[float, float]]] = None
    ) -> LegAdjustment:
        """台阶地形适配：双腿不等长姿态"""
        leg_adj = LegAdjustment()
        
        step_height = spatial.step_height
        
        # 高位腿：髋屈+膝屈+踝中立
        leg_adj.knee_compensation["high_leg_knee"] = min(30.0, step_height * 150)
        leg_adj.knee_compensation["low_leg_knee"] = 0.0
        
        # 骨盆高度取平均值
        leg_adj.hip_height_adjustment = step_height / 2.0
        
        # 不对称补偿
        leg_adj.asymmetry_compensation = step_height * 100
        
        return leg_adj
    
    # ==================== 湿滑地面适配 ====================
    
    def _adapt_slippery(
        self, baseline: Dict[str, float]
    ) -> Tuple[TerrainAdaptedPose, CogShiftAdaptation]:
        """湿滑地面：降低重心、增大支撑面"""
        adapted = TerrainAdaptedPose(joint_angles=dict(baseline))
        cog_shift = CogShiftAdaptation()
        
        # 降低重心
        adapted.pelvis_height_adjustment = -0.05  # 降低5cm
        adapted.joint_angles["knee"] = baseline.get("knee", 0) + 15.0  # 屈膝
        
        # 增大支撑面
        cog_shift.safe_shift_range = (-0.08, 0.08)
        
        return adapted, cog_shift
    
    # ==================== 松软地面适配 ====================
    
    def _adapt_soft(
        self, baseline: Dict[str, float]
    ) -> TerrainAdaptedPose:
        """松软地面：降低足底压力峰值"""
        adapted = TerrainAdaptedPose(joint_angles=dict(baseline))
        
        # 增大接触面积（全掌着地）
        adapted.joint_angles["ankle_pitch"] = baseline.get("ankle_pitch", 0) - 5.0
        
        return adapted
    
    # ==================== 着地点推荐 ====================
    
    def recommend_foothold(
        self,
        candidate_positions: List[Tuple[float, float, float]],
        expected_position: Tuple[float, float, float],
        terrain_type: TerrainType,
        friction: float = 0.7
    ) -> Optional[FootholdRecommendation]:
        """
        推荐最佳着地点
        
        Args:
            candidate_positions: 候选位置列表
            expected_position: 预期落脚点
            terrain_type: 地形类型
            friction: 摩擦系数
            
        Returns:
            推荐着地点，无可选时返回None
        """
        if not candidate_positions:
            return None
        
        best_score = -1.0
        best_position = candidate_positions[0]
        
        for pos in candidate_positions:
            # 平坦度评分
            flatness = 0.8  # 默认（实际需基于法向量计算）
            
            # 摩擦系数评分
            friction_score = min(1.0, friction / 0.7)
            
            # 支撑面积评分
            support_score = 0.7  # 默认
            
            # 距离评分
            dist = math.sqrt((pos[0] - expected_position[0])**2 + 
                           (pos[1] - expected_position[1])**2)
            distance_score = max(0.0, 1.0 - dist)
            
            # 综合评分
            score = (flatness * self.FOOTHOLD_WEIGHTS["flatness"] +
                    friction_score * self.FOOTHOLD_WEIGHTS["friction"] +
                    support_score * self.FOOTHOLD_WEIGHTS["support_area"] +
                    distance_score * self.FOOTHOLD_WEIGHTS["distance_to_expected"])
            
            if score > best_score:
                best_score = score
                best_position = pos
        
        # 确定着地方式
        if terrain_type == TerrainType.SLIPPERY:
            footfall = FootfallType.FLAT_FOOT
        elif terrain_type == TerrainType.SOFT:
            footfall = FootfallType.FLAT_FOOT
        else:
            footfall = FootfallType.HEEL_STRIKE
        
        return FootholdRecommendation(
            recommended_position=best_position,
            contact_normal=(0.0, 0.0, 1.0),
            footfall_type=footfall,
            safety_score=best_score
        )
    
    # ==================== 地形风险评估 ====================
    
    def assess_terrain_risk(
        self,
        terrain_type: TerrainType,
        slope: TerrainSlope,
        pressure: FootPressureData,
        spatial: SpatialConstraints
    ) -> TerrainRiskAssessment:
        """
        评估当前地形风险
        
        Args:
            terrain_type: 地形类型
            slope: 倾斜数据
            pressure: 足底压力
            spatial: 空间约束
            
        Returns:
            地形风险评估
        """
        assessment = TerrainRiskAssessment()
        unstable_factors = []
        
        # 极端陡坡：不可通行
        if terrain_type == TerrainType.EXTREME:
            assessment.safety_score = 0.0
            assessment.can_traverse = False
            unstable_factors.append(f"极端陡坡({slope.inclination_angle:.0f}°)")
        
        # 摩擦系数过低
        if pressure.friction_estimate < self.SLIPPERY_FRICTION:
            assessment.safety_score = max(0.1, assessment.safety_score - 0.5)
            unstable_factors.append(f"低摩擦({pressure.friction_estimate:.2f})")
        
        # 陡坡
        if terrain_type == TerrainType.STEEP:
            assessment.safety_score = max(0.2, assessment.safety_score - 0.5)
            unstable_factors.append(f"陡坡({slope.inclination_angle:.0f}°)")
        
        # 计算降速建议
        assessment.recommended_speed_reduction = 1.0 - assessment.safety_score
        assessment.max_allowed_velocity = 1.5 * assessment.safety_score
        assessment.unstable_factors = unstable_factors
        
        if assessment.safety_score < 0.2:
            assessment.can_traverse = False
        
        if unstable_factors:
            print(f"[{self.module_id}] 地形风险: 评分={assessment.safety_score:.2f}, "
                  f"因素={unstable_factors}")
        
        return assessment
    
    # ==================== 辅助方法 ====================
    
    def _clamp_to_limits(
        self, angles: Dict[str, float], limits: Dict[str, Tuple[float, float]]
    ) -> Dict[str, float]:
        """钳位关节角度至生理边界"""
        clamped = dict(angles)
        for joint, (min_val, max_val) in limits.items():
            if joint in clamped:
                clamped[joint] = max(min_val, min(max_val, clamped[joint]))
        return clamped
    
    # ==================== 状态查询 ====================
    
    def get_current_terrain_type(self) -> TerrainType:
        return self._current_terrain_type
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "current_terrain": self._current_terrain_type.value,
            "total_adaptations": self._total_adaptations,
            "terrain_history_size": len(self._terrain_history),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-20 地形环境姿态自适应单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC20-01] 平地无适配")
    try:
        adapter = MCC20_TerrainAdapter()
        slope = TerrainSlope(inclination_angle=1.0)
        pressure = FootPressureData(friction_estimate=0.7, surface_hardness_estimate=0.8)
        spatial = SpatialConstraints()
        
        terrain = adapter.classify_terrain(slope, pressure, spatial)
        assert terrain == TerrainType.FLAT, f"应为平地, 实际={terrain.value}"
        
        adapted, cog, leg = adapter.adapt_pose(terrain, slope, pressure, spatial, {"knee": 5.0})
        assert adapted.joint_angles["knee"] == 5.0, "平地不应修改基准姿态"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC20-02] 斜坡上坡适配")
    try:
        adapter = MCC20_TerrainAdapter()
        slope = TerrainSlope(inclination_angle=10.0, inclination_direction=0)  # 前方上坡
        pressure = FootPressureData(friction_estimate=0.7)
        spatial = SpatialConstraints()
        
        terrain = adapter.classify_terrain(slope, pressure, spatial)
        assert terrain == TerrainType.SLOPE, f"应为斜坡, 实际={terrain.value}"
        
        adapted, cog, leg = adapter.adapt_pose(terrain, slope, pressure, spatial, {"ankle_pitch": 0.0, "knee": 5.0})
        # 上坡应有踝背屈
        assert adapted.joint_angles.get("ankle_pitch", 0) > 0, "上坡应有踝背屈"
        print(f"   踝背屈: {adapted.joint_angles.get('ankle_pitch', 0):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC20-03] 斜坡下坡适配")
    try:
        adapter = MCC20_TerrainAdapter()
        slope = TerrainSlope(inclination_angle=8.0, inclination_direction=180)  # 前方下坡
        pressure = FootPressureData(friction_estimate=0.7)
        spatial = SpatialConstraints()
        
        terrain = adapter.classify_terrain(slope, pressure, spatial)
        assert terrain == TerrainType.SLOPE
        
        adapted, cog, leg = adapter.adapt_pose(terrain, slope, pressure, spatial, {"ankle_pitch": 0.0, "knee": 5.0})
        # 下坡应有踝跖屈（角度减小）
        assert adapted.joint_angles.get("ankle_pitch", 0) < 0, "下坡应有踝跖屈"
        print(f"   踝跖屈: {adapted.joint_angles.get('ankle_pitch', 0):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC20-04] 台阶高低差适配")
    try:
        adapter = MCC20_TerrainAdapter()
        slope = TerrainSlope()
        pressure = FootPressureData()
        spatial = SpatialConstraints(step_height=0.15)  # 15cm台阶
        
        terrain = adapter.classify_terrain(slope, pressure, spatial)
        assert terrain == TerrainType.STEP, f"应为台阶, 实际={terrain.value}"
        
        _, _, leg = adapter.adapt_pose(terrain, slope, pressure, spatial, {"knee": 5.0})
        assert "high_leg_knee" in leg.knee_compensation, "应有高位腿膝屈补偿"
        assert leg.knee_compensation["high_leg_knee"] > 0, "高位腿应屈膝"
        print(f"   高位膝屈: {leg.knee_compensation.get('high_leg_knee', 0):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC20-05] 湿滑地面适配")
    try:
        adapter = MCC20_TerrainAdapter()
        slope = TerrainSlope(inclination_angle=1.0)
        pressure = FootPressureData(friction_estimate=0.2)  # <0.35
        spatial = SpatialConstraints()
        
        terrain = adapter.classify_terrain(slope, pressure, spatial)
        assert terrain == TerrainType.SLIPPERY, f"应为湿滑, 实际={terrain.value}"
        
        adapted, cog, _ = adapter.adapt_pose(terrain, slope, pressure, spatial, {"knee": 5.0})
        assert adapted.pelvis_height_adjustment < 0, "应降低重心"
        assert adapted.joint_angles.get("knee", 0) > 5.0, "应增加屈膝"
        print(f"   重心降低: {adapted.pelvis_height_adjustment:.3f}m, 膝屈: {adapted.joint_angles.get('knee', 0):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC20-06] 极端陡坡不可通行")
    try:
        adapter = MCC20_TerrainAdapter()
        slope = TerrainSlope(inclination_angle=35.0)  # >30°
        pressure = FootPressureData(friction_estimate=0.6)
        spatial = SpatialConstraints()
        
        terrain = adapter.classify_terrain(slope, pressure, spatial)
        assert terrain == TerrainType.EXTREME, f"应为极端陡坡, 实际={terrain.value}"
        
        risk = adapter.assess_terrain_risk(terrain, slope, pressure, spatial)
        assert not risk.can_traverse, "极端陡坡应不可通行"
        assert risk.safety_score == 0.0
        print(f"   可通行: {risk.can_traverse}, 评分: {risk.safety_score}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC20-07] 着地点推荐")
    try:
        adapter = MCC20_TerrainAdapter()
        candidates = [(1.0, 0.3, 0.0), (1.2, 0.2, -0.02), (0.9, 0.4, 0.01)]
        expected = (1.0, 0.3, 0.0)
        
        recommendation = adapter.recommend_foothold(candidates, expected, TerrainType.FLAT)
        assert recommendation is not None, "应返回推荐"
        assert recommendation.safety_score > 0, "安全评分应>0"
        print(f"   推荐位置: {recommendation.recommended_position}, 安全评分: {recommendation.safety_score:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC20-08] 防抖动确认地形变更")
    try:
        adapter = MCC20_TerrainAdapter()
        # 单次斜坡检测不应立即变更
        slope = TerrainSlope(inclination_angle=5.0)
        pressure = FootPressureData(friction_estimate=0.7)
        spatial = SpatialConstraints()
        
        adapter.classify_terrain(slope, pressure, spatial)  # 第1次
        adapter.classify_terrain(slope, pressure, spatial)  # 第2次
        terrain = adapter.classify_terrain(slope, pressure, spatial)  # 第3次
        
        assert terrain == TerrainType.SLOPE, f"3次确认应变更为SLOPE, 实际={terrain.value}"
        print(f"   3次确认后: {terrain.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")