#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MCC 小脑总线模块
包含两个总线：
1. InternalBus - MCC 54个模块内部协同总线（对标MLNF-Mem MemoryBus）
2. MCCBus - 统一的对外总线接口，管理CerebellumBus和MemoryBus的外部连接

在完整系统中，MemoryBus和CerebellumBus由中间件实现（如ZeroMQ/DDS）。
此处为最小实现，用于模块联调和单元测试。
"""

from typing import Dict, List, Any, Callable, Optional
from dataclasses import dataclass, field
from collections import defaultdict
import time
import uuid


# ==================== 数据结构 ====================

@dataclass
class BusMessage:
    """总线消息"""
    msg_id: str
    source_module: str
    target_module: str
    msg_type: str
    payload: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


# ==================== InternalBus ====================

class InternalBus:
    """
    MCC内部协同总线模拟桩
    供MCC 54个模块之间横向通信，对标MLNF-Mem的MemoryBus内部实现。
    支持: 模块注册、点对点消息投递、广播消息、消息日志
    """

    def __init__(self):
        self._inboxes: Dict[str, List[BusMessage]] = defaultdict(list)
        self._subscribers: Dict[str, Callable] = {}
        self._message_log: List[BusMessage] = []
        self._max_log_size = 1000
        self._total_sent = 0
        self._total_delivered = 0

        print("[MCC-InternalBus] 内部协同总线初始化完成")

    def register_module(self, module_id: str, callback: Callable) -> None:
        """注册模块到总线"""
        if module_id in self._subscribers:
            print(f"[MCC-InternalBus] 警告: 模块 {module_id} 重复注册")
        self._subscribers[module_id] = callback
        print(f"[MCC-InternalBus] 注册模块: {module_id}")

    def send(self, source: str, target: str, msg_type: str,
             payload: Dict[str, Any] = None) -> str:
        """发送点对点消息"""
        msg = BusMessage(
            msg_id=str(uuid.uuid4())[:8],
            source_module=source,
            target_module=target,
            msg_type=msg_type,
            payload=payload or {}
        )
        self._inboxes[target].append(msg)
        self._total_sent += 1
        if len(self._message_log) >= self._max_log_size:
            self._message_log = self._message_log[-self._max_log_size:]
        self._message_log.append(msg)

        # 如果目标模块注册了回调，立即回调
        if target in self._subscribers:
            try:
                self._subscribers[target](msg)
            except Exception:
                pass

        return msg.msg_id

    def broadcast(self, source: str, msg_type: str,
                  payload: Dict[str, Any] = None) -> List[str]:
        """广播消息到所有已注册模块"""
        msg_ids = []
        for target in self._subscribers.keys():
            if target != source:
                msg_id = self.send(source, target, msg_type, payload)
                msg_ids.append(msg_id)
        return msg_ids

    def poll(self, module_id: str, max_messages: int = 10) -> List[BusMessage]:
        """轮询模块收件箱"""
        inbox = self._inboxes[module_id]
        messages = inbox[:max_messages]
        self._inboxes[module_id] = inbox[max_messages:]
        self._total_delivered += len(messages)
        return messages

    def get_stats(self) -> Dict[str, Any]:
        """获取总线统计"""
        return {
            "total_sent": self._total_sent,
            "total_delivered": self._total_delivered,
            "registered_modules": len(self._subscribers),
            "pending_messages": sum(len(inbox) for inbox in self._inboxes.values()),
        }


# ==================== MCCBus ====================

class MCCBus:
    """
    MCC统一对外总线接口

    根据MCC README跨系统通信规则:
    - ECC → 小脑: CerebellumBus（接收意图指令）
    - 小脑 → ECC: CerebellumBus（上报执行状态）
    - 记忆 → 小脑: MemoryBus（只读运动习惯）——经46号网关
    - 小脑 → 记忆: MemoryBus（归档运动特征）——经46号网关

    当前为模拟桩实现，后续替换为真实中间件。
    """

    def __init__(self, internal_bus: InternalBus):
        self._internal_bus = internal_bus

        # 外部总线连接状态
        self._memory_bus_connected = False
        self._cerebellum_bus_connected = False

        # 模拟的外部模块回调
        self._external_callbacks: Dict[str, Callable] = {}

        # 消息记录
        self._sent_to_memory: List[BusMessage] = []
        self._sent_to_ecc: List[BusMessage] = []
        self._received_from_ecc: List[BusMessage] = []

        print("[MCCBus] 对外总线接口初始化完成")

    # ---- 总线连接管理 ----

    def connect_memory_bus(self) -> None:
        """连接到MemoryBus（模拟）"""
        self._memory_bus_connected = True
        print("[MCCBus] 已连接到 MemoryBus")

    def connect_cerebellum_bus(self) -> None:
        """连接到CerebellumBus（模拟）"""
        self._cerebellum_bus_connected = True
        print("[MCCBus] 已连接到 CerebellumBus")

    # ---- 接收来自ECC的意图（CerebellumBus） ----

    def receive_from_ecc(self, msg_type: str,
                         payload: Dict[str, Any]) -> str:
        """
        接收来自ECC的意图指令，通过InternalBus转发给MCC内部模块

        ECC → 小脑的通信内容（按README）:
        - 高阶行为意图
        - 运动风险约束
        - 社交姿态诉求

        转发规则:
        - 意图指令 → MCC-04（运动意图标准化适配单元）
        - 安全急停 → MCC-01（小脑总控调度核心）
        """
        msg_id = str(uuid.uuid4())[:8]

        # 记录
        self._received_from_ecc.append(BusMessage(
            msg_id=msg_id,
            source_module="ECC-12",
            target_module="MCC",
            msg_type=msg_type,
            payload=payload
        ))

        # 根据消息类型路由到对应模块
        if msg_type == "emergency_stop":
            # 急停信号直达MCC-01
            self._internal_bus.send("external", "MCC-01", msg_type, payload)
            print(f"[MCCBus] 收到ECC急停信号 → 转发至MCC-01")
        elif msg_type == "motion_intent":
            # 运动意图转发至MCC-04
            self._internal_bus.send("external", "MCC-04", msg_type, payload)
        elif msg_type == "safety_constraint":
            # 安全约束广播至MCC-01和MCC-02
            self._internal_bus.send("external", "MCC-01", msg_type, payload)
            self._internal_bus.send("external", "MCC-02", msg_type, payload)
        else:
            # 其他类型广播至MCC-01
            self._internal_bus.send("external", "MCC-01", msg_type, payload)

        return msg_id

    # ---- 向ECC上报（CerebellumBus） ----

    def send_to_ecc(self, source_module: str, msg_type: str,
                    payload: Dict[str, Any]) -> str:
        """
        通过CerebellumBus向ECC上报执行状态

        小脑 → ECC 的通信内容（按README）:
        - 运动执行状态
        - 运动质量报告
        - 异常告警
        """
        msg_id = str(uuid.uuid4())[:8]
        msg = BusMessage(
            msg_id=msg_id,
            source_module=source_module,
            target_module="ECC-12",
            msg_type=msg_type,
            payload=payload
        )
        self._sent_to_ecc.append(msg)
        return msg_id

    # ---- 读取记忆数据（MemoryBus，经46号网关） ----

    def read_from_memory(self, query_type: str,
                         params: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        通过MemoryBus读取记忆数据（模拟）

        记忆 → 小脑（只读）:
        - 运动习惯
        - 体态偏好
        - 稳态经验
        """
        if not self._memory_bus_connected:
            return {"error": "MemoryBus未连接"}

        # 模拟返回数据（实际由MCC-46网关处理）
        mock_data = {
            "motion_habit": {
                "preferred_speed": 0.65,
                "habitual_stance": {"shoulder_flexion": 25.0, "elbow_flexion": 85.0}
            },
            "posture_preference": {
                "neutral_spine": 0.0,
                "asymmetry_bias": 2.5
            },
            "steady_state": {
                "stable_cog": (0.01, 0.02, 1.05),
                "balance_margin": 0.85
            },
        }
        return mock_data.get(query_type, {})

    # ---- 写入记忆数据（MemoryBus，经46号网关） ----

    def write_to_memory(self, source_module: str, data_type: str,
                        payload: Dict[str, Any]) -> str:
        """
        通过MemoryBus归档写入运动特征数据

        小脑 → 记忆（归档写入）:
        - 运动特征数据
        - 习惯沉淀
        - 仅允许特征向量和统计摘要，不写原始传感数据
        """
        if not self._memory_bus_connected:
            print("[MCCBus] 警告: MemoryBus未连接，写入失败")
            return ""

        msg_id = str(uuid.uuid4())[:8]
        msg = BusMessage(
            msg_id=msg_id,
            source_module=source_module,
            target_module="MLNF-Mem-46",
            msg_type=f"memory_write.{data_type}",
            payload=payload
        )
        self._sent_to_memory.append(msg)
        return msg_id

    # ---- 获取统计 ----

    def get_stats(self) -> Dict[str, Any]:
        """获取总线统计"""
        return {
            "memory_bus_connected": self._memory_bus_connected,
            "cerebellum_bus_connected": self._cerebellum_bus_connected,
            "received_from_ecc": len(self._received_from_ecc),
            "sent_to_ecc": len(self._sent_to_ecc),
            "sent_to_memory": len(self._sent_to_memory),
            "internal_stats": self._internal_bus.get_stats(),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC 总线模块 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC-BUS-01] InternalBus 点对点消息")
    try:
        bus = InternalBus()
        bus.register_module("MCC-04", lambda msg: None)
        bus.register_module("MCC-01", lambda msg: None)
        msg_id = bus.send("MCC-04", "MCC-01", "test", {"data": "hello"})
        inbox = bus.poll("MCC-01")
        assert len(inbox) == 1
        assert inbox[0].payload["data"] == "hello"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC-BUS-02] InternalBus 广播消息")
    try:
        bus = InternalBus()
        bus.register_module("MCC-01", lambda msg: None)
        bus.register_module("MCC-04", lambda msg: None)
        bus.register_module("MCC-06", lambda msg: None)
        msg_ids = bus.broadcast("MCC-01", "broadcast", {"alert": "test"})
        assert len(msg_ids) == 2
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC-BUS-03] MCCBus 接收ECC意图")
    try:
        internal = InternalBus()
        internal.register_module("MCC-04", lambda msg: None)
        internal.register_module("MCC-01", lambda msg: None)
        mcc_bus = MCCBus(internal)

        msg_id = mcc_bus.receive_from_ecc("motion_intent", {
            "action": "reach",
            "target": "cup"
        })
        assert msg_id != ""
        # 意图应被转发至MCC-04
        inbox = internal.poll("MCC-04")
        assert len(inbox) == 1
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC-BUS-04] MCCBus 急停信号直达MCC-01")
    try:
        internal = InternalBus()
        internal.register_module("MCC-01", lambda msg: None)
        mcc_bus = MCCBus(internal)

        mcc_bus.receive_from_ecc("emergency_stop", {"reason": "safety"})
        inbox = internal.poll("MCC-01")
        assert len(inbox) == 1
        assert inbox[0].msg_type == "emergency_stop"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC-BUS-05] MCCBus 读取记忆数据")
    try:
        internal = InternalBus()
        mcc_bus = MCCBus(internal)
        mcc_bus.connect_memory_bus()

        data = mcc_bus.read_from_memory("motion_habit")
        assert "preferred_speed" in data
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC-BUS-06] MCCBus 未连接记忆总线时读取返回错误")
    try:
        internal = InternalBus()
        mcc_bus = MCCBus(internal)
        # 不连接
        data = mcc_bus.read_from_memory("motion_habit")
        assert "error" in data
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")