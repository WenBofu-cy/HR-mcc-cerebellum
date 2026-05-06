#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-17
模块名称: 实时全身重心测算单元
所属分区: 四、全身重心 · 平衡 · 稳态控制集群
核心职责: 动态实时计算躯体重心坐标、偏移方向、偏移幅度，为所有平衡调控提供依据
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import math


# ==================== 枚举定义 ====================

class BalanceRiskLevel(Enum):
    STABLE = "stable"           # 稳定
    ATTENTION = "attention"     # 注意
    WARNING = "warning"         # 警告
    DANGER = "danger"           # 危险


class DataConfidence(Enum):
    HIGH = "high"               # >0.9
    MEDIUM = "medium"           # 0.6-0.9
    LOW = "low"                 # 0.3-0.6
    CRITICAL = "critical"       # <0.3


# ==================== 数据结构 ====================

@dataclass
class BodySegment:
    """身体节段参数"""
    name: str
    mass: float = 0.0               # 质量(kg)
    com_local: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 局部坐标系质心位置
    inertia_tensor: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 主转动惯量


@dataclass
class FullBodyPose:
    """全身肢体姿态"""
    joint_angles: Dict[str, float] = field(default_factory=dict)     # 所有关节角度
    limb_positions: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)  # 各肢体空间位置
    orientation_quaternions: Dict[str, Tuple[float, float, float, float]] = field(default_factory=dict)


@dataclass
class LoadDistribution:
    """负载分布"""
    limb_end_forces: Dict[str, float] = field(default_factory=dict)  # 各肢体末端受力
    trunk_load: float = 0.0                                           # 躯干负载
    handheld_mass: float = 0.0                                        # 手持物体质量
    estimated_com_offset: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 负载估计质心


@dataclass
class TerrainContact:
    """地形接触面数据"""
    contact_points: List[Tuple[float, float, float]] = field(default_factory=list)  # 接触点坐标
    contact_normals: List[Tuple[float, float, float]] = field(default_factory=list)  # 接触面法向量
    friction_coefficient: float = 0.7
    ground_inclination: float = 0.0  # 地面倾斜角(度)


@dataclass
class CoGResult:
    """重心测算结果"""
    cog_global: Tuple[float, float, float] = (0.0, 0.0, 0.0)        # 全局重心3D坐标
    offset_from_center: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # 偏移向量（相对支撑中心）
    horizontal_offset_mm: float = 0.0                                 # 水平偏移量(mm)
    offset_direction_deg: float = 0.0                                 # 偏移方向角(度)
    offset_velocity_mm_s: float = 0.0                                 # 偏移速率(mm/s)
    offset_acceleration_mm_s2: float = 0.0                            # 偏移加速度(mm/s²)
    risk_level: BalanceRiskLevel = BalanceRiskLevel.STABLE
    stability_margin: float = 0.0                                     # 稳定裕度(mm)
    support_polygon: List[Tuple[float, float]] = field(default_factory=list)
    confidence: float = 1.0                                           # 置信度[0,1]
    missing_data_joints: List[str] = field(default_factory=list)      # 数据缺失关节列表
    timestamp: float = field(default_factory=time.time)


@dataclass
class CoGPrediction:
    """重心轨迹预测"""
    predicted_positions: List[Tuple[float, float, float]] = field(default_factory=list)  # 100/200/500ms预测位置
    confidence_intervals: List[float] = field(default_factory=list)   # 预测置信区间
    prediction_times_ms: List[int] = field(default_factory=list)       # 预测时间点


# ==================== 主类定义 ====================

class MCC17_CoGEstimator:
    """
    MCC-17 实时全身重心测算单元
    
    负责:
    1. 基于多刚体模型合成全身体心
    2. 手持物体时纳入质心求和
    3. 计算重心相对于支撑多边形的关系
    4. 计算偏移量、偏移速率、偏移加速度
    5. 判定失衡风险等级
    6. 传感器故障时降级估算
    7. 基于卡尔曼滤波预测未来重心位置
    """
    
    # 支撑多边形稳定裕度阈值
    MARGIN_STABLE = 0.30       # >30%边长 → 稳定
    MARGIN_ATTENTION = 0.10    # >10%边长 → 注意
    MARGIN_WARNING = 0.0       # >0 → 警告（仍在多边形内但贴近边界）
    
    # 数据缺失每处置信度扣分
    CONFIDENCE_DECAY_PER_MISSING = 0.1
    CONFIDENCE_DECAY_PER_DEGRADED = 0.2
    
    # 卡尔曼滤波参数
    KALMAN_PROCESS_NOISE = 0.01
    KALMAN_MEASUREMENT_NOISE = 0.05
    
    def __init__(self):
        self.module_id = "MCC-17"
        
        # 躯体节段参数（标准人体测量数据）
        self._body_segments: Dict[str, BodySegment] = {}
        self._total_body_mass: float = 70.0  # kg
        
        # 上一次测算结果（用于速率和加速度计算）
        self._last_cog_result: Optional[CoGResult] = None
        self._last_offset: float = 0.0
        self._last_velocity: float = 0.0
        
        # 卡尔曼滤波器状态
        self._kalman_state: Optional[Dict[str, Any]] = None
        
        # 统计
        self._total_estimations = 0
        
        self._load_default_segments()
        print(f"[{self.module_id}] 实时全身重心测算单元初始化完成, "
              f"节段数={len(self._body_segments)}, 总质量={self._total_body_mass}kg")
    
    def _load_default_segments(self):
        """加载出厂默认躯体节段参数（标准人体测量数据）"""
        defaults = {
            "head_neck": BodySegment("头颈", 5.0, (0.0, 0.0, 0.15), (0.02, 0.02, 0.01)),
            "upper_trunk": BodySegment("上躯干", 15.0, (0.0, 0.0, 0.05), (0.25, 0.20, 0.10)),
            "lower_trunk": BodySegment("下躯干", 12.0, (0.0, 0.0, -0.05), (0.20, 0.15, 0.08)),
            "left_upper_arm": BodySegment("左上臂", 2.5, (0.0, 0.0, -0.15), (0.02, 0.02, 0.01)),
            "right_upper_arm": BodySegment("右上臂", 2.5, (0.0, 0.0, -0.15), (0.02, 0.02, 0.01)),
            "left_forearm": BodySegment("左前臂", 1.5, (0.0, 0.0, -0.12), (0.01, 0.01, 0.005)),
            "right_forearm": BodySegment("右前臂", 1.5, (0.0, 0.0, -0.12), (0.01, 0.01, 0.005)),
            "left_hand": BodySegment("左手", 0.5, (0.0, 0.0, -0.05), (0.001, 0.001, 0.0005)),
            "right_hand": BodySegment("右手", 0.5, (0.0, 0.0, -0.05), (0.001, 0.001, 0.0005)),
            "left_thigh": BodySegment("左大腿", 8.0, (0.0, 0.0, -0.2), (0.15, 0.10, 0.05)),
            "right_thigh": BodySegment("右大腿", 8.0, (0.0, 0.0, -0.2), (0.15, 0.10, 0.05)),
            "left_shank": BodySegment("左小腿", 4.0, (0.0, 0.0, -0.2), (0.05, 0.04, 0.02)),
            "right_shank": BodySegment("右小腿", 4.0, (0.0, 0.0, -0.2), (0.05, 0.04, 0.02)),
            "left_foot": BodySegment("左足", 1.5, (0.05, 0.0, -0.03), (0.005, 0.003, 0.002)),
            "right_foot": BodySegment("右足", 1.5, (0.05, 0.0, -0.03), (0.005, 0.003, 0.002)),
        }
        self._body_segments.update(defaults)
        self._total_body_mass = sum(s.mass for s in defaults.values())
    
    # ==================== 重心测算主流程 ====================
    
    def estimate(
        self,
        body_pose: FullBodyPose,
        load_distribution: Optional[LoadDistribution] = None,
        terrain_contact: Optional[TerrainContact] = None,
        sensor_status: Optional[Dict[str, bool]] = None
    ) -> CoGResult:
        """
        实时计算全身重心
        
        处理流程:
        1. 遍历各身体节段，推算全局3D质心位置
        2. 手持物体时将其质量和质心纳入求和
        3. 计算全身体心
        4. 计算支撑多边形
        5. 计算重心偏移和稳定裕度
        6. 判定失衡风险等级
        7. 计算偏移速率和加速度
        8. 评估数据置信度
        
        Args:
            body_pose: 全身姿态数据
            load_distribution: 负载分布
            terrain_contact: 地形接触面数据
            sensor_status: 传感器状态（True=正常）
            
        Returns:
            重心测算结果
        """
        self._total_estimations += 1
        
        # 计算加权质心
        total_mass = self._total_body_mass
        weighted_sum_x, weighted_sum_y, weighted_sum_z = 0.0, 0.0, 0.0
        missing_joints = []
        
        for seg_name, segment in self._body_segments.items():
            # 获取该节段的全局位置（简化：使用关节角度推算）
            global_com = self._estimate_segment_global_com(seg_name, segment, body_pose)
            
            if global_com is None:
                missing_joints.append(seg_name)
                # 使用上一周期位置或默认位置
                global_com = (0.0, 0.0, 0.0)
            
            weighted_sum_x += segment.mass * global_com[0]
            weighted_sum_y += segment.mass * global_com[1]
            weighted_sum_z += segment.mass * global_com[2]
        
        # 手持物体
        if load_distribution and load_distribution.handheld_mass > 0:
            handheld_mass = load_distribution.handheld_mass
            handheld_com = load_distribution.estimated_com_offset
            total_mass += handheld_mass
            weighted_sum_x += handheld_mass * handheld_com[0]
            weighted_sum_y += handheld_mass * handheld_com[1]
            weighted_sum_z += handheld_mass * handheld_com[2]
        
        # 全身体心
        cog_global = (
            weighted_sum_x / total_mass,
            weighted_sum_y / total_mass,
            weighted_sum_z / total_mass
        )
        
        # 支撑多边形
        support_polygon = self._compute_support_polygon(terrain_contact)
        
        # 支撑多边形几何中心（2D水平面投影）
        if support_polygon:
            center_x = sum(p[0] for p in support_polygon) / len(support_polygon)
            center_y = sum(p[1] for p in support_polygon) / len(support_polygon)
            support_center = (center_x, center_y)
        else:
            support_center = (0.0, 0.0)
        
        # 偏移向量（重心投影与支撑中心之差）
        cog_proj_2d = (cog_global[0], cog_global[1])
        offset_x = cog_proj_2d[0] - support_center[0]
        offset_y = cog_proj_2d[1] - support_center[1]
        horizontal_offset = math.sqrt(offset_x**2 + offset_y**2) * 1000  # 转mm
        
        # 偏移方向角
        offset_direction = math.degrees(math.atan2(offset_y, offset_x)) if horizontal_offset > 0 else 0.0
        
        # 稳定裕度：重心投影到支撑多边形各边的最短距离
        stability_margin = self._compute_stability_margin(cog_proj_2d, support_polygon)
        
        # 风险等级判定
        if not support_polygon:
            risk_level = BalanceRiskLevel.DANGER
        else:
            risk_level = self._assess_risk_level(cog_proj_2d, support_polygon, stability_margin)
        
        # 偏移速率和加速度
        offset_velocity = 0.0
        offset_acceleration = 0.0
        if self._last_cog_result:
            dt = time.time() - self._last_cog_result.timestamp
            if dt > 0:
                offset_velocity = (horizontal_offset - self._last_offset) / dt
                if self._last_velocity != 0.0:
                    offset_acceleration = (offset_velocity - self._last_velocity) / dt
        
        # 置信度计算
        confidence = 1.0 - len(missing_joints) * self.CONFIDENCE_DECAY_PER_MISSING
        if sensor_status:
            degraded_count = sum(1 for v in sensor_status.values() if not v)
            confidence -= degraded_count * self.CONFIDENCE_DECAY_PER_DEGRADED
        confidence = max(0.1, min(1.0, confidence))
        
        # 构建结果
        result = CoGResult(
            cog_global=cog_global,
            offset_from_center=(offset_x, offset_y, 0.0),
            horizontal_offset_mm=horizontal_offset,
            offset_direction_deg=offset_direction,
            offset_velocity_mm_s=offset_velocity,
            offset_acceleration_mm_s2=offset_acceleration,
            risk_level=risk_level,
            stability_margin=stability_margin,
            support_polygon=support_polygon,
            confidence=confidence,
            missing_data_joints=missing_joints
        )
        
        # 保存状态供下次计算
        self._last_cog_result = result
        self._last_offset = horizontal_offset
        if offset_velocity != 0.0:
            self._last_velocity = offset_velocity
        
        return result
    
    # ==================== 节段位置估算 ====================
    
    def _estimate_segment_global_com(
        self, seg_name: str, segment: BodySegment, pose: FullBodyPose
    ) -> Optional[Tuple[float, float, float]]:
        """
        估算身体节段在全局坐标系中的质心位置
        简化实现：使用关节角度和末端位置的线性插值
        """
        # 在完整系统中，这里会使用正向运动学根据关节角度推算
        # 此处返回简化估计值
        if seg_name in pose.limb_positions:
            return pose.limb_positions[seg_name]
        return (0.0, 0.0, 0.0)
    
    # ==================== 支撑多边形计算 ====================
    
    def _compute_support_polygon(
        self, terrain_contact: Optional[TerrainContact]
    ) -> List[Tuple[float, float]]:
        """计算支撑多边形（双脚接触点水平投影围成的凸多边形）"""
        if terrain_contact is None or not terrain_contact.contact_points:
            # 默认双脚支撑面
            return [(-0.10, -0.05), (0.10, -0.05), (0.10, 0.15), (-0.10, 0.15)]
        
        # 将3D接触点投影到2D水平面
        polygon = [(p[0], p[1]) for p in terrain_contact.contact_points]
        
        # 若单脚支撑（如跳跃），支撑多边形缩小
        if len(terrain_contact.contact_points) <= 2:
            return polygon
        
        # 简单凸包（Graham Scan）
        return self._convex_hull(polygon)
    
    def _convex_hull(self, points: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
        """计算二维点集的凸包（Graham Scan简化版）"""
        if len(points) <= 3:
            return points
        
        # 按x坐标排序
        sorted_points = sorted(points, key=lambda p: (p[0], p[1]))
        
        # 构建下凸包
        lower = []
        for p in sorted_points:
            while len(lower) >= 2 and self._cross_product(lower[-2], lower[-1], p) <= 0:
                lower.pop()
            lower.append(p)
        
        # 构建上凸包
        upper = []
        for p in reversed(sorted_points):
            while len(upper) >= 2 and self._cross_product(upper[-2], upper[-1], p) <= 0:
                upper.pop()
            upper.append(p)
        
        return lower[:-1] + upper[:-1]
    
    def _cross_product(
        self, o: Tuple[float, float], a: Tuple[float, float], b: Tuple[float, float]
    ) -> float:
        """二维叉积"""
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    
    # ==================== 稳定裕度计算 ====================
    
    def _compute_stability_margin(
        self, cog_2d: Tuple[float, float], polygon: List[Tuple[float, float]]
    ) -> float:
        """计算重心投影到支撑多边形各边的最短距离(mm)"""
        if not polygon or len(polygon) < 3:
            return 0.0
        
        min_dist = float('inf')
        n = len(polygon)
        
        for i in range(n):
            a = polygon[i]
            b = polygon[(i + 1) % n]
            
            # 点到线段的最短距离
            dist = self._point_to_segment_distance(cog_2d, a, b)
            min_dist = min(min_dist, dist)
        
        return min_dist * 1000  # 转mm
    
    def _point_to_segment_distance(
        self, p: Tuple[float, float], a: Tuple[float, float], b: Tuple[float, float]
    ) -> float:
        """计算点到线段的最短距离"""
        ax, ay = a
        bx, by = b
        px, py = p
        
        ab_x, ab_y = bx - ax, by - ay
        ap_x, ap_y = px - ax, py - ay
        
        t = max(0.0, min(1.0, (ap_x * ab_x + ap_y * ab_y) / max(0.0001, ab_x**2 + ab_y**2)))
        
        closest_x = ax + t * ab_x
        closest_y = ay + t * ab_y
        
        return math.sqrt((px - closest_x)**2 + (py - closest_y)**2)
    
    # ==================== 风险等级评估 ====================
    
    def _assess_risk_level(
        self, cog_2d: Tuple[float, float], polygon: List[Tuple[float, float]],
        stability_margin: float
    ) -> BalanceRiskLevel:
        """根据重心位置和稳定裕度判定失衡风险等级"""
        if not polygon:
            return BalanceRiskLevel.DANGER
        
        # 检查重心投影是否在支撑多边形内
        if not self._point_in_polygon(cog_2d, polygon):
            return BalanceRiskLevel.DANGER  # 重心在支撑面外
        
        # 判断距各边的裕度
        if stability_margin > self.MARGIN_STABLE * 100:
            return BalanceRiskLevel.STABLE
        elif stability_margin > self.MARGIN_ATTENTION * 100:
            return BalanceRiskLevel.ATTENTION
        elif stability_margin > 0:
            return BalanceRiskLevel.WARNING
        else:
            return BalanceRiskLevel.DANGER
    
    def _point_in_polygon(
        self, point: Tuple[float, float], polygon: List[Tuple[float, float]]
    ) -> bool:
        """射线法判断点是否在多边形内"""
        x, y = point
        inside = False
        n = len(polygon)
        j = n - 1
        
        for i in range(n):
            xi, yi = polygon[i]
            xj, yj = polygon[j]
            
            if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
                inside = not inside
            j = i
        
        return inside
    
    # ==================== 重心预测 ====================
    
    def predict_trajectory(self) -> Optional[CoGPrediction]:
        """
        基于卡尔曼滤波预测未来重心位置
        
        Returns:
            100ms/200ms/500ms的预测结果
        """
        if self._last_cog_result is None:
            return None
        
        # 简化预测：基于当前偏移速率线性外推
        current_pos = self._last_cog_result.cog_global
        velocity = self._last_cog_result.offset_velocity_mm_s / 1000.0  # 转m/s
        
        predictions = []
        for t_ms in [100, 200, 500]:
            t_s = t_ms / 1000.0
            pred_pos = (
                current_pos[0] + velocity * t_s * math.cos(math.radians(self._last_cog_result.offset_direction_deg)),
                current_pos[1] + velocity * t_s * math.sin(math.radians(self._last_cog_result.offset_direction_deg)),
                current_pos[2]
            )
            predictions.append(pred_pos)
        
        return CoGPrediction(
            predicted_positions=predictions,
            confidence_intervals=[0.02, 0.05, 0.20],  # 越远越不确定
            prediction_times_ms=[100, 200, 500]
        )
    
    # ==================== 状态查询 ====================
    
    def get_last_result(self) -> Optional[CoGResult]:
        return self._last_cog_result
    
    def get_statistics(self) -> Dict[str, Any]:
        return {"total_estimations": self._total_estimations}


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-17 实时全身重心测算单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC17-01] 标准站立姿态重心测算")
    try:
        estimator = MCC17_CoGEstimator()
        pose = FullBodyPose()
        terrain = TerrainContact(
            contact_points=[(-0.1, -0.05, 0.0), (0.1, -0.05, 0.0), (0.1, 0.15, 0.0), (-0.1, 0.15, 0.0)]
        )
        result = estimator.estimate(pose, terrain_contact=terrain)
        assert result is not None, "应返回测算结果"
        assert result.risk_level == BalanceRiskLevel.STABLE, f"标准站姿应稳定, 实际={result.risk_level.value}"
        assert len(result.support_polygon) >= 3, "应有支撑多边形"
        assert 0.0 < result.confidence <= 1.0, f"置信度应在(0,1], 实际={result.confidence:.2f}"
        print(f"   风险: {result.risk_level.value}, 偏移: {result.horizontal_offset_mm:.1f}mm, 置信度: {result.confidence:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC17-02] 单脚支撑重心测算（支撑多边形缩小）")
    try:
        estimator = MCC17_CoGEstimator()
        pose = FullBodyPose()
        terrain = TerrainContact(contact_points=[(0.0, 0.0, 0.0), (0.05, 0.10, 0.0)])
        result = estimator.estimate(pose, terrain_contact=terrain)
        assert result.risk_level in (BalanceRiskLevel.ATTENTION, BalanceRiskLevel.WARNING, BalanceRiskLevel.DANGER), \
            f"单脚支撑应提高风险, 实际={result.risk_level.value}"
        print(f"   风险: {result.risk_level.value}, 偏移: {result.horizontal_offset_mm:.1f}mm")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC17-03] 手持重物纳入质心计算")
    try:
        estimator = MCC17_CoGEstimator()
        pose = FullBodyPose()
        load = LoadDistribution(handheld_mass=10.0, estimated_com_offset=(0.3, 0.0, 0.8))
        terrain = TerrainContact(
            contact_points=[(-0.1, -0.05, 0.0), (0.1, -0.05, 0.0), (0.1, 0.15, 0.0), (-0.1, 0.15, 0.0)]
        )
        result = estimator.estimate(pose, load_distribution=load, terrain_contact=terrain)
        # 重物前伸会导致重心前移、偏移增大
        assert result.horizontal_offset_mm > 0, "持重物应有偏移"
        print(f"   持物偏移: {result.horizontal_offset_mm:.1f}mm, 风险: {result.risk_level.value}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC17-04] 传感器故障降级置信度")
    try:
        estimator = MCC17_CoGEstimator()
        pose = FullBodyPose()
        sensor_status = {"imu": True, "left_knee_encoder": False, "right_ankle_encoder": False}
        result = estimator.estimate(pose, sensor_status=sensor_status)
        assert result.confidence < 0.9, f"传感器故障应降低置信度, 实际={result.confidence:.2f}"
        print(f"   置信度: {result.confidence:.2f} (2个传感器故障)")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC17-05] 重心轨迹预测")
    try:
        estimator = MCC17_CoGEstimator()
        pose = FullBodyPose()
        terrain = TerrainContact(
            contact_points=[(-0.1, -0.05, 0.0), (0.1, -0.05, 0.0), (0.1, 0.15, 0.0), (-0.1, 0.15, 0.0)]
        )
        estimator.estimate(pose, terrain_contact=terrain)
        prediction = estimator.predict_trajectory()
        assert prediction is not None, "应有预测结果"
        assert len(prediction.predicted_positions) == 3, "应预测3个时间点"
        print(f"   预测100ms: ({prediction.predicted_positions[0][0]:.3f}, {prediction.predicted_positions[0][1]:.3f})")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC17-06] 连续测算速率计算")
    try:
        estimator = MCC17_CoGEstimator()
        pose = FullBodyPose()
        terrain = TerrainContact(
            contact_points=[(-0.1, -0.05, 0.0), (0.1, -0.05, 0.0), (0.1, 0.15, 0.0), (-0.1, 0.15, 0.0)]
        )
        result1 = estimator.estimate(pose, terrain_contact=terrain)
        time.sleep(0.01)  # 10ms间隔
        result2 = estimator.estimate(pose, terrain_contact=terrain)
        # 姿态不变时偏移速率应接近0
        assert abs(result2.offset_velocity_mm_s) < 1.0, f"姿态不变速率应≈0, 实际={result2.offset_velocity_mm_s:.2f}mm/s"
        print(f"   偏移速率: {result2.offset_velocity_mm_s:.2f}mm/s")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")