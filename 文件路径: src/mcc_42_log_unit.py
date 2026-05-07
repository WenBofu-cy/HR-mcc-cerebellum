#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-42
模块名称: 小脑内部变更日志单元
所属分区: 七、运动数据闭环 · 日志追溯 · 规则管理
核心职责: 记录小脑内部所有调控事件（姿态调整、平衡干预、反射触发、协同修正、
         模块配置变更等），生成统一格式日志，支持检索与追溯
"""

from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class CerebellumEventType(Enum):
    """小脑事件类型"""
    POSTURE_ADJUSTMENT = "posture_adjustment"         # 姿态调整
    BALANCE_INTERVENTION = "balance_intervention"     # 平衡干预
    REFLEX_TRIGGERED = "reflex_triggered"             # 反射触发
    COORDINATION_CORRECTION = "coordination_correction"  # 协同修正
    TRAJECTORY_SMOOTHING = "trajectory_smoothing"     # 轨迹平滑
    SAFETY_LOCK = "safety_lock"                       # 安全锁定
    CONFIG_CHANGE = "config_change"                   # 模块配置变更
    STATE_TRANSITION = "state_transition"             # 状态切换
    ANOMALY_DETECTED = "anomaly_detected"             # 异常检测
    SYSTEM_EVENT = "system_event"                     # 系统级事件


class EventSeverity(Enum):
    """事件严重级别"""
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


# ==================== 数据结构 ====================

@dataclass
class CerebellumLogEntry:
    """统一日志条目（输出）"""
    entry_id: str = ""
    event_type: CerebellumEventType = CerebellumEventType.SYSTEM_EVENT
    severity: EventSeverity = EventSeverity.INFO
    source_module: str = ""                     # 产生事件的模块编号
    description: str = ""                       # 简要描述
    affected_joints: List[str] = field(default_factory=list)
    data_snapshot: Dict[str, Any] = field(default_factory=dict)  # 相关数据快照
    timestamp: float = field(default_factory=time.time)


@dataclass
class LogQuery:
    """日志查询条件"""
    event_types: Optional[List[CerebellumEventType]] = None
    severities: Optional[List[EventSeverity]] = None
    source_modules: Optional[List[str]] = None
    affected_joints: Optional[List[str]] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    keyword: Optional[str] = None
    max_results: int = 100


# ==================== 主类定义 ====================

class MCC42_CerebellumLogger:
    """
    MCC-42 小脑内部变更日志单元

    负责:
    1. 提供统一日志写入接口，供小脑各模块调用
    2. 自动附加时间戳、模块来源
    3. 按事件类型/严重度/关节/时间分类存储
    4. 支持条件检索与过滤
    5. 超出容量自动归档旧日志
    6. 关键事件（WARNING及以上）触发上层通知
    """

    MAX_LOG_ENTRIES = 10000                # 内存最大条目数
    ARCHIVE_THRESHOLD = 8000               # 超过此值触发归档

    def __init__(self):
        self.module_id = "MCC-42"

        # 日志存储
        self._log_entries: List[CerebellumLogEntry] = []

        # 归档计数
        self._total_archived = 0
        self._total_logged = 0

        # 观察者列表（用于关键事件通知）
        self._observers: List[callable] = []

        print(f"[{self.module_id}] 小脑内部变更日志单元初始化完成")

    # ==================== 日志写入接口 ====================

    def log_event(
        self,
        event_type: CerebellumEventType,
        severity: EventSeverity,
        source_module: str,
        description: str,
        affected_joints: Optional[List[str]] = None,
        data_snapshot: Optional[Dict[str, Any]] = None
    ) -> CerebellumLogEntry:
        """
        记录一条小脑事件日志

        Args:
            event_type: 事件类型
            severity: 严重级别
            source_module: 来源模块编号
            description: 描述
            affected_joints: 涉及的关节列表
            data_snapshot: 相关数据快照

        Returns:
            生成的日志条目
        """
        entry = CerebellumLogEntry(
            entry_id=f"LOG-{uuid.uuid4().hex[:6]}",
            event_type=event_type,
            severity=severity,
            source_module=source_module,
            description=description,
            affected_joints=affected_joints or [],
            data_snapshot=data_snapshot or {},
            timestamp=time.time()
        )

        self._log_entries.append(entry)
        self._total_logged += 1

        # 容量控制
        self._check_capacity()

        # 关键事件通知
        if severity in (EventSeverity.WARNING, EventSeverity.ERROR, EventSeverity.CRITICAL):
            self._notify_observers(entry)

        return entry

    # ==================== 日志检索 ====================

    def query_logs(self, query: LogQuery) -> List[CerebellumLogEntry]:
        """
        按条件检索日志

        Args:
            query: 查询条件

        Returns:
            匹配的日志条目列表（按时间降序）
        """
        results = []

        for entry in reversed(self._log_entries):
            # 事件类型过滤
            if query.event_types and entry.event_type not in query.event_types:
                continue

            # 严重度过滤
            if query.severities and entry.severity not in query.severities:
                continue

            # 来源模块过滤
            if query.source_modules and entry.source_module not in query.source_modules:
                continue

            # 关节过滤（交集非空则匹配）
            if query.affected_joints:
                if not any(j in entry.affected_joints for j in query.affected_joints):
                    continue

            # 时间范围
            if query.start_time and entry.timestamp < query.start_time:
                continue
            if query.end_time and entry.timestamp > query.end_time:
                continue

            # 关键词搜索（在描述中）
            if query.keyword and query.keyword.lower() not in entry.description.lower():
                continue

            results.append(entry)

            if len(results) >= query.max_results:
                break

        return results

    # ==================== 容量控制 ====================

    def _check_capacity(self) -> None:
        """检查日志容量，超限时归档旧条目"""
        if len(self._log_entries) >= self.MAX_LOG_ENTRIES:
            # 保留最近一半
            keep_count = self.MAX_LOG_ENTRIES // 2
            archive_count = len(self._log_entries) - keep_count
            self._log_entries = self._log_entries[-keep_count:]
            self._total_archived += archive_count
            print(f"[{self.module_id}] 日志归档: {archive_count}条, 总归档={self._total_archived}")

    # ==================== 观察者通知 ====================

    def register_observer(self, observer: callable) -> None:
        """注册观察者回调（用于关键事件通知）"""
        self._observers.append(observer)

    def _notify_observers(self, entry: CerebellumLogEntry) -> None:
        """通知所有观察者"""
        for observer in self._observers:
            try:
                observer(entry)
            except Exception:
                pass  # 观察者异常不影响日志记录

    # ==================== 状态查询 ====================

    def get_recent_logs(self, count: int = 20) -> List[CerebellumLogEntry]:
        """获取最近的日志条目"""
        return self._log_entries[-count:] if self._log_entries else []

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_logged": self._total_logged,
            "total_archived": self._total_archived,
            "current_entries": len(self._log_entries),
            "observers_count": len(self._observers),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-42 小脑内部变更日志单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC42-01] 写入并检索日志→返回正确条目")
    try:
        logger = MCC42_CerebellumLogger()
        logger.log_event(
            CerebellumEventType.BALANCE_INTERVENTION,
            EventSeverity.INFO,
            "MCC-19",
            "动态平衡调整: 右倾修正",
            affected_joints=["right_hip", "right_knee"],
            data_snapshot={"offset_deg": 2.5}
        )

        # 检索
        query = LogQuery(
            event_types=[CerebellumEventType.BALANCE_INTERVENTION],
            source_modules=["MCC-19"]
        )
        results = logger.query_logs(query)
        assert len(results) == 1
        assert results[0].severity == EventSeverity.INFO
        assert "右倾修正" in results[0].description
        print(f"   查询结果: {len(results)}条, 描述={results[0].description}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC42-02] 分类筛选→仅返回匹配类型")
    try:
        logger = MCC42_CerebellumLogger()
        logger.log_event(CerebellumEventType.REFLEX_TRIGGERED, EventSeverity.WARNING, "MCC-33", "触觉反射触发")
        logger.log_event(CerebellumEventType.POSTURE_ADJUSTMENT, EventSeverity.INFO, "MCC-14", "体态微调")

        query = LogQuery(event_types=[CerebellumEventType.REFLEX_TRIGGERED])
        results = logger.query_logs(query)
        assert len(results) == 1
        assert results[0].event_type == CerebellumEventType.REFLEX_TRIGGERED
        print(f"   筛选反射类型: {len(results)}条")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC42-03] 容量超限→旧日志归档")
    try:
        logger = MCC42_CerebellumLogger()
        logger.MAX_LOG_ENTRIES = 10        # 加速测试
        logger.ARCHIVE_THRESHOLD = 8

        for i in range(12):
            logger.log_event(
                CerebellumEventType.SYSTEM_EVENT,
                EventSeverity.DEBUG,
                "TEST",
                f"测试日志{i}"
            )

        # 容量超限后应归档，保留最近一半
        assert len(logger._log_entries) <= 5
        assert logger._total_archived > 0
        print(f"   归档: {logger._total_archived}条, 当前保留: {len(logger._log_entries)}条")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC42-04] 关键事件→触发观察者通知")
    try:
        logger = MCC42_CerebellumLogger()
        notified = []

        def test_observer(entry):
            notified.append(entry.description)

        logger.register_observer(test_observer)
        logger.log_event(
            CerebellumEventType.SAFETY_LOCK,
            EventSeverity.CRITICAL,
            "MCC-05",
            "紧急闭锁执行"
        )
        assert len(notified) == 1
        assert "紧急闭锁" in notified[0]
        print(f"   通知内容: {notified[0]}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")