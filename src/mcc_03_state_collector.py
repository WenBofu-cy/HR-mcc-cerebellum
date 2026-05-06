#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-03
模块名称: 全身运动状态归集中心
所属分区: 一、小脑顶层总控中枢
核心职责: 实时汇总协同进度、平衡状态、动作流畅度、肢体联动质量，统一回传ECC与记忆系统
"""

from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import time


# ==================== 枚举定义 ====================

class BalanceLevel(Enum):
    STABLE = "stable"
    ATTENTION = "attention"
    WARNING = "warning"
    DANGER = "danger"


class DataQuality(Enum):
    FRESH = "fresh"
    STALE = "stale"
    MISSING = "missing"


# ==================== 数据结构 ====================

@dataclass
class ExecutionFeedback:
    """协同执行反馈"""
    action_id: str
    completed_steps: int = 0
    total_steps: int = 0
    progress_pct: float = 0.0
    limb_states: Dict[str, str] = field(default_factory=dict)


@dataclass
class BalanceData:
    """重心平衡数据"""
    cog_position: tuple = (0.0, 0.0, 0.0)
    offset_vector: tuple = (0.0, 0.0, 0.0)
    support_polygon: List[tuple] = field(default_factory=list)
    stability_margin: float = 0.0
    balance_level: BalanceLevel = BalanceLevel.STABLE


@dataclass
class SmoothnessData:
    """动作流畅度指标"""
    overall_score: float = 0.0
    jerk_rms: float = 0.0
    velocity_smoothness: float = 0.0
    acceleration_continuity: float = 0.0
    pause_detected: bool = False


@dataclass
class CoordinationReport:
    """肢体联动质量报告"""
    left_right_symmetry: float = 0.0
    upper_lower_coordination: float = 0.0
    master_slave_precision: float = 0.0


@dataclass
class PoseDeviation:
    """姿态偏差数据"""
    joint_errors: Dict[str, float] = field(default_factory=dict)
    max_error_joint: str = ""
    max_error_value: float = 0.0


@dataclass
class AnomalyMarker:
    """异常标记"""
    anomaly_type: str = ""
    joint_name: str = ""
    severity: str = "LOW"
    timestamp: float = field(default_factory=time.time)


@dataclass
class StateSnapshot:
    """全身运动统一状态快照"""
    action_id: str = ""
    progress_pct: float = 0.0
    balance_level: BalanceLevel = BalanceLevel.STABLE
    smoothness_score: float = 0.0
    coordination_score: float = 0.0
    anomaly_count: int = 0
    data_quality: DataQuality = DataQuality.FRESH
    timestamp: float = field(default_factory=time.time)


# ==================== 主类定义 ====================

class MCC03_StateCollector:
    """
    MCC-03 全身运动状态归集中心
    
    负责:
    1. 汇总协同执行进度
    2. 整合平衡状态与重心数据
    3. 融合动作流畅度指标
    4. 结合肢体联动质量
    5. 监听异常标记
    6. 周期性生成快照并上报
    7. 动作完成后归档运动特征
    """
    
    # 异常累计触发告警阈值
    ANOMALY_ALERT_THRESHOLD = 10
    ANOMALY_TIME_WINDOW = 5.0
    
    # 数据超时判定(秒)
    DATA_STALE_TIMEOUT = 0.05
    
    def __init__(self):
        self.module_id = "MCC-03"
        
        # 各维度数据缓存
        self._execution_feedback: Optional[ExecutionFeedback] = None
        self._balance_data: Optional[BalanceData] = None
        self._smoothness_data: Optional[SmoothnessData] = None
        self._coordination_report: Optional[CoordinationReport] = None
        self._pose_deviation: Optional[PoseDeviation] = None
        
        # 异常标记时间序列
        self._anomaly_markers: List[AnomalyMarker] = []
        
        # 数据时间戳追踪
        self._data_timestamps: Dict[str, float] = {}
        
        # 统计
        self._snapshot_count = 0
        self._archive_count = 0
        
        print(f"[{self.module_id}] 全身运动状态归集中心初始化完成")
    
    # ==================== 数据更新接口 ====================
    
    def update_execution(self, feedback: ExecutionFeedback) -> None:
        """更新协同执行反馈"""
        self._execution_feedback = feedback
        self._data_timestamps["execution"] = time.time()
    
    def update_balance(self, balance: BalanceData) -> None:
        """更新重心平衡数据"""
        self._balance_data = balance
        self._data_timestamps["balance"] = time.time()
    
    def update_smoothness(self, smoothness: SmoothnessData) -> None:
        """更新动作流畅度指标"""
        self._smoothness_data = smoothness
        self._data_timestamps["smoothness"] = time.time()
    
    def update_coordination(self, coordination: CoordinationReport) -> None:
        """更新肢体联动质量报告"""
        self._coordination_report = coordination
        self._data_timestamps["coordination"] = time.time()
    
    def update_pose_deviation(self, deviation: PoseDeviation) -> None:
        """更新姿态偏差数据"""
        self._pose_deviation = deviation
        self._data_timestamps["deviation"] = time.time()
    
    def add_anomaly(self, anomaly: AnomalyMarker) -> None:
        """添加异常标记"""
        self._anomaly_markers.append(anomaly)
        now = time.time()
        self._anomaly_markers = [
            a for a in self._anomaly_markers
            if now - a.timestamp < self.ANOMALY_TIME_WINDOW
        ]
    
    # ==================== 快照生成 ====================
    
    def generate_snapshot(self) -> StateSnapshot:
        """生成全身运动统一状态快照"""
        self._snapshot_count += 1
        now = time.time()
        
        # 获取各维度数据（带降级处理）
        exec_data = self._execution_feedback
        bal_data = self._balance_data
        smooth_data = self._smoothness_data
        coord_data = self._coordination_report
        
        action_id = exec_data.action_id if exec_data else "unknown"
        progress = exec_data.progress_pct if exec_data else 0.0
        balance_level = bal_data.balance_level if bal_data else BalanceLevel.STABLE
        smoothness_score = smooth_data.overall_score if smooth_data else 0.0
        coordination_score = (
            (coord_data.left_right_symmetry + coord_data.upper_lower_coordination + coord_data.master_slave_precision) / 3.0
            if coord_data else 0.0
        )
        anomaly_count = len(self._anomaly_markers)
        
        # 数据质量评估
        data_quality = DataQuality.FRESH
        for key, ts in self._data_timestamps.items():
            if now - ts > self.DATA_STALE_TIMEOUT:
                data_quality = DataQuality.STALE
                break
        
        # 异常告警
        if anomaly_count >= self.ANOMALY_ALERT_THRESHOLD:
            print(f"[{self.module_id}] 异常告警: {anomaly_count}个异常在{self.ANOMALY_TIME_WINDOW}秒内")
        
        return StateSnapshot(
            action_id=action_id,
            progress_pct=progress,
            balance_level=balance_level,
            smoothness_score=smoothness_score,
            coordination_score=coordination_score,
            anomaly_count=anomaly_count,
            data_quality=data_quality
        )
    
    # ==================== 状态查询 ====================
    
    def get_anomaly_count_in_window(self, seconds: float = 5.0) -> int:
        """获取指定时间窗口内的异常数量"""
        now = time.time()
        return sum(1 for a in self._anomaly_markers if now - a.timestamp < seconds)
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "snapshot_count": self._snapshot_count,
            "archive_count": self._archive_count,
            "anomaly_queue_size": len(self._anomaly_markers),
            "data_sources_available": len(self._data_timestamps),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-03 全身运动状态归集中心 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC03-01] 综合各维度数据生成快照")
    try:
        collector = MCC03_StateCollector()
        collector.update_execution(ExecutionFeedback(action_id="ACT-001", completed_steps=3, total_steps=5, progress_pct=60.0))
        collector.update_balance(BalanceData(balance_level=BalanceLevel.STABLE, stability_margin=0.8))
        collector.update_smoothness(SmoothnessData(overall_score=0.85))
        collector.update_coordination(CoordinationReport(left_right_symmetry=0.9, upper_lower_coordination=0.8, master_slave_precision=0.85))
        
        snapshot = collector.generate_snapshot()
        assert snapshot.progress_pct == 60.0, f"进度应为60%, 实际={snapshot.progress_pct}%"
        assert snapshot.balance_level == BalanceLevel.STABLE
        assert snapshot.smoothness_score == 0.85
        assert snapshot.coordination_score > 0.8
        print(f"   进度: {snapshot.progress_pct}%, 平衡: {snapshot.balance_level.value}, 流畅度: {snapshot.smoothness_score:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC03-02] 异常累计触发告警")
    try:
        collector = MCC03_StateCollector()
        for i in range(12):
            collector.add_anomaly(AnomalyMarker(anomaly_type="test", joint_name=f"joint_{i}", severity="LOW"))
        assert collector.get_anomaly_count_in_window(5.0) >= 10, f"异常数应≥10, 实际={collector.get_anomaly_count_in_window(5.0)}"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC03-03] 数据降级-部分模块未更新")
    try:
        collector = MCC03_StateCollector()
        collector.update_balance(BalanceData(balance_level=BalanceLevel.WARNING))
        snapshot = collector.generate_snapshot()
        assert snapshot.progress_pct == 0.0, "未更新的数据应为默认值"
        assert snapshot.balance_level == BalanceLevel.WARNING
        print(f"   平衡等级: {snapshot.balance_level.value}, 进度: {snapshot.progress_pct}%")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")