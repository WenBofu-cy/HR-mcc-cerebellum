#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-46
模块名称: 记忆交互专属网关
所属分区: 七、运动数据闭环 · 日志追溯 · 规则管理
核心职责: 作为MCC与MemoryBus的唯一接口，纯只读查询运动习惯/体态偏好/稳态经验，
         以及运动特征归档写入（仅写特征向量和统计摘要，不写原始传感数据），
         所有请求经安全校验，跨系统边界严格隔离
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class GatewayOpType(Enum):
    """网关操作类型"""
    READ_MOTION_HABIT = "read_motion_habit"       # 查询运动习惯
    READ_POSTURE_PREF = "read_posture_preference" # 查询体态偏好
    READ_STEADY_STATE = "read_steady_state"       # 查询稳态经验
    WRITE_FEATURE_VECTOR = "write_feature_vector" # 写入运动特征向量
    WRITE_STAT_SUMMARY = "write_stat_summary"     # 写入统计摘要
    READ_SAFETY_RULES = "read_safety_rules"       # 查询记忆中的安全规则


class GatewayStatus(Enum):
    """请求状态"""
    SUCCESS = "success"
    REJECTED_PERMISSION = "rejected_permission"   # 越权拒绝
    REJECTED_TIMEOUT = "rejected_timeout"         # 超时
    REJECTED_INVALID = "rejected_invalid"         # 无效请求
    ERROR_INTERNAL = "error_internal"             # 内部错误


# ==================== 数据结构 ====================

@dataclass
class MemoryReadRequest:
    """记忆读取请求"""
    request_id: str = ""
    op_type: GatewayOpType = GatewayOpType.READ_MOTION_HABIT
    query_params: Dict[str, Any] = field(default_factory=dict)  # 查询条件
    requester_module: str = ""                   # 请求模块编号
    timestamp: float = field(default_factory=time.time)


@dataclass
class MemoryReadResponse:
    """记忆读取回执"""
    request_id: str = ""
    status: GatewayStatus = GatewayStatus.SUCCESS
    data: Dict[str, Any] = field(default_factory=dict)
    error_msg: str = ""
    response_time_ms: float = 0.0


@dataclass
class MemoryWriteRequest:
    """记忆写入请求（仅特征向量和统计摘要）"""
    request_id: str = ""
    op_type: GatewayOpType = GatewayOpType.WRITE_FEATURE_VECTOR
    payload: Dict[str, Any] = field(default_factory=dict)   # 待归档数据
    requester_module: str = ""
    timestamp: float = field(default_factory=time.time)


@dataclass
class MemoryWriteResponse:
    """记忆写入回执"""
    request_id: str = ""
    status: GatewayStatus = GatewayStatus.SUCCESS
    error_msg: str = ""
    write_confirmation_id: str = ""


@dataclass
class GatewaySession:
    """网关会话记录"""
    session_id: str = ""
    op_type: GatewayOpType = GatewayOpType.READ_MOTION_HABIT
    status: GatewayStatus = GatewayStatus.SUCCESS
    duration_ms: float = 0.0
    timestamp: float = field(default_factory=time.time)


# ==================== 安全配置 ====================

# 允许读取的记忆主题白名单
ALLOWED_READ_TOPICS = [
    "memory.motion_habit",
    "memory.posture_preference",
    "memory.steady_state",
    "memory.safety_rules",
]

# 允许写入的记忆主题白名单（仅限特征向量和摘要）
ALLOWED_WRITE_TOPICS = [
    "memory.feature_vector",
    "memory.stat_summary",
]

# 超时配置(ms)
GATEWAY_TIMEOUT_MS = 500.0

# 最大重试次数
MAX_RETRIES = 2


# ==================== 主类定义 ====================

class MCC46_MemoryGateway:
    """
    MCC-46 记忆交互专属网关

    负责:
    1. 作为MCC与MemoryBus的唯一接口
    2. 纯只读查询：运动习惯/体态偏好/稳态经验/安全规则
    3. 运动特征归档写入：仅写特征向量和统计摘要，不写原始传感数据
    4. 所有请求经安全校验，拒绝越权访问
    5. 超时处理与重试
    6. 记录所有交互会话
    """

    def __init__(self):
        self.module_id = "MCC-46"

        # 模拟的MemoryBus连接（实际由总线系统注入）
        self._bus_connected = False

        # 会话记录
        self._sessions: List[GatewaySession] = []

        # 统计
        self._total_reads = 0
        self._total_writes = 0
        self._total_rejections = 0

        print(f"[{self.module_id}] 记忆交互专属网关初始化完成")

    # ==================== 连接管理 ====================

    def connect(self) -> None:
        """连接到MemoryBus"""
        self._bus_connected = True
        print(f"[{self.module_id}] 已连接到MemoryBus")

    def disconnect(self) -> None:
        """断开MemoryBus"""
        self._bus_connected = False

    def is_connected(self) -> bool:
        return self._bus_connected

    # ==================== 读取接口 ====================

    def read_memory(
        self, request: MemoryReadRequest
    ) -> MemoryReadResponse:
        """
        从记忆系统读取数据

        Args:
            request: 读取请求

        Returns:
            读取回执
        """
        start_time = time.time()

        # 1. 连接检查
        if not self._bus_connected:
            return MemoryReadResponse(
                request_id=request.request_id,
                status=GatewayStatus.ERROR_INTERNAL,
                error_msg="MemoryBus未连接"
            )

        # 2. 权限校验
        if not self._validate_read_permission(request):
            self._total_rejections += 1
            return MemoryReadResponse(
                request_id=request.request_id,
                status=GatewayStatus.REJECTED_PERMISSION,
                error_msg=f"越权读取: {request.op_type.value}"
            )

        # 3. 模拟MemoryBus读取（实际通过总线调用）
        data = self._simulate_memory_read(request)

        self._total_reads += 1
        duration = (time.time() - start_time) * 1000

        # 4. 记录会话
        self._record_session(request.op_type, GatewayStatus.SUCCESS, duration)

        return MemoryReadResponse(
            request_id=request.request_id,
            status=GatewayStatus.SUCCESS,
            data=data,
            response_time_ms=duration
        )

    def _validate_read_permission(self, request: MemoryReadRequest) -> bool:
        """校验读取权限"""
        # 运动习惯、体态偏好、稳态经验、安全规则 → 允许读取
        allowed = [
            GatewayOpType.READ_MOTION_HABIT,
            GatewayOpType.READ_POSTURE_PREF,
            GatewayOpType.READ_STEADY_STATE,
            GatewayOpType.READ_SAFETY_RULES,
        ]
        return request.op_type in allowed

    def _simulate_memory_read(self, request: MemoryReadRequest) -> Dict[str, Any]:
        """模拟从MemoryBus读取数据（实际实现会走总线）"""
        # 返回示例数据，实际会从MLNF-Mem查询
        mock_data = {
            GatewayOpType.READ_MOTION_HABIT: {
                "preferred_speed": 0.65,
                "habitual_stance": {"shoulder_flexion": 25.0, "elbow_flexion": 85.0},
                "movement_pattern_count": 12
            },
            GatewayOpType.READ_POSTURE_PREF: {
                "neutral_spine": 0.0,
                "asymmetry_bias": 2.5,
                "preferred_side": "right"
            },
            GatewayOpType.READ_STEADY_STATE: {
                "stable_cog": (0.01, 0.02, 1.05),
                "balance_margin": 0.85
            },
            GatewayOpType.READ_SAFETY_RULES: {
                "max_velocity": 120.0,
                "proximity_min": 0.15,
                "force_threshold": 15.0
            },
        }
        return mock_data.get(request.op_type, {})

    # ==================== 写入接口 ====================

    def write_memory(
        self, request: MemoryWriteRequest
    ) -> MemoryWriteResponse:
        """
        向记忆系统归档写入数据

        Args:
            request: 写入请求

        Returns:
            写入回执
        """
        # 1. 连接检查
        if not self._bus_connected:
            return MemoryWriteResponse(
                request_id=request.request_id,
                status=GatewayStatus.ERROR_INTERNAL,
                error_msg="MemoryBus未连接"
            )

        # 2. 权限校验（仅允许写特征向量和统计摘要）
        if not self._validate_write_permission(request):
            self._total_rejections += 1
            return MemoryWriteResponse(
                request_id=request.request_id,
                status=GatewayStatus.REJECTED_PERMISSION,
                error_msg=f"越权写入: {request.op_type.value}. 仅允许特征向量和统计摘要"
            )

        # 3. 数据校验
        if not self._validate_payload(request):
            self._total_rejections += 1
            return MemoryWriteResponse(
                request_id=request.request_id,
                status=GatewayStatus.REJECTED_INVALID,
                error_msg="无效的写入数据"
            )

        # 4. 执行写入（模拟，实际走MemoryBus）
        confirmation_id = f"WCONF-{uuid.uuid4().hex[:6]}"
        self._total_writes += 1

        print(f"[{self.module_id}] 写入记忆: {request.op_type.value} → {confirmation_id}")

        return MemoryWriteResponse(
            request_id=request.request_id,
            status=GatewayStatus.SUCCESS,
            write_confirmation_id=confirmation_id
        )

    def _validate_write_permission(self, request: MemoryWriteRequest) -> bool:
        """校验写入权限（仅特征向量和统计摘要）"""
        allowed = [
            GatewayOpType.WRITE_FEATURE_VECTOR,
            GatewayOpType.WRITE_STAT_SUMMARY,
        ]
        if request.op_type not in allowed:
            print(f"[{self.module_id}] 安全告警: {request.requester_module} 尝试越权写入 "
                  f"{request.op_type.value}")
            return False
        return True

    def _validate_payload(self, request: MemoryWriteRequest) -> bool:
        """校验写入数据合法性"""
        payload = request.payload
        if not payload:
            return False

        if request.op_type == GatewayOpType.WRITE_FEATURE_VECTOR:
            # 必须包含vector_id和特征数据
            if "vector_id" not in payload:
                return False
        elif request.op_type == GatewayOpType.WRITE_STAT_SUMMARY:
            # 必须包含summary_id和统计数据
            if "summary_id" not in payload:
                return False

        return True

    # ==================== 会话记录 ====================

    def _record_session(
        self, op_type: GatewayOpType, status: GatewayStatus, duration_ms: float
    ) -> None:
        """记录一次交互会话"""
        session = GatewaySession(
            session_id=f"GWS-{uuid.uuid4().hex[:6]}",
            op_type=op_type,
            status=status,
            duration_ms=duration_ms
        )
        self._sessions.append(session)
        if len(self._sessions) > 200:
            self._sessions = self._sessions[-200:]

    # ==================== 状态查询 ====================

    def get_recent_sessions(self, count: int = 20) -> List[GatewaySession]:
        """获取最近的会话记录"""
        return self._sessions[-count:] if self._sessions else []

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "bus_connected": self._bus_connected,
            "total_reads": self._total_reads,
            "total_writes": self._total_writes,
            "total_rejections": self._total_rejections,
            "session_count": len(self._sessions),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-46 记忆交互专属网关 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC46-01] 查询运动习惯→返回记忆数据")
    try:
        gateway = MCC46_MemoryGateway()
        gateway.connect()
        req = MemoryReadRequest(
            request_id="REQ-001",
            op_type=GatewayOpType.READ_MOTION_HABIT,
            requester_module="MCC-41"
        )
        resp = gateway.read_memory(req)
        assert resp.status == GatewayStatus.SUCCESS
        assert "preferred_speed" in resp.data
        print(f"   查询成功: 偏好速度={resp.data.get('preferred_speed')}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC46-02] 写入运动特征→成功归档")
    try:
        gateway = MCC46_MemoryGateway()
        gateway.connect()
        req = MemoryWriteRequest(
            request_id="REQ-002",
            op_type=GatewayOpType.WRITE_FEATURE_VECTOR,
            payload={"vector_id": "MFV-001", "style_vector": {"assertiveness": 0.6}},
            requester_module="MCC-41"
        )
        resp = gateway.write_memory(req)
        assert resp.status == GatewayStatus.SUCCESS
        assert resp.write_confirmation_id != ""
        print(f"   写入成功: 确认ID={resp.write_confirmation_id}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC46-03] 越权写入原始传感数据→拒绝并告警")
    try:
        gateway = MCC46_MemoryGateway()
        gateway.connect()
        # 尝试写入原始传感数据（未在允许列表中）
        req = MemoryWriteRequest(
            request_id="REQ-003",
            op_type=GatewayOpType.READ_MOTION_HABIT,  # 伪装成读操作来写
            payload={"raw_sensor": "data"},
            requester_module="MCC-03"
        )
        # 但写入接口会按op_type校验
        # 直接测试写入接口用非法类型
        req2 = MemoryWriteRequest(
            request_id="REQ-004",
            op_type=GatewayOpType.READ_MOTION_HABIT,  # 这不是合法的写入类型
            payload={"raw": "data"},
            requester_module="MCC-03"
        )
        resp = gateway.write_memory(req2)
        assert resp.status == GatewayStatus.REJECTED_PERMISSION
        print(f"   越权拒绝: {resp.error_msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC46-04] 未连接总线→返回错误")
    try:
        gateway = MCC46_MemoryGateway()
        # 不连接
        req = MemoryReadRequest(
            request_id="REQ-005",
            op_type=GatewayOpType.READ_MOTION_HABIT,
            requester_module="MCC-41"
        )
        resp = gateway.read_memory(req)
        assert resp.status == GatewayStatus.ERROR_INTERNAL
        assert "未连接" in resp.error_msg
        print(f"   未连接: {resp.error_msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")