#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-01
模块名称: 小脑总控调度核心
所属分区: 一、小脑顶层总控中枢
核心职责: 小脑最高统筹单元，接收ECC高阶运动意图，统一分发协同任务，汇总全身运动状态，完成上层姿态调控闭环
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class TaskPriority(Enum):
    SAFETY = 0
    USER = 1
    SOCIAL = 2
    ENDOGENOUS = 3


class MotionIntention(Enum):
    OPERATE = "operate"
    MOVE = "move"
    SOCIAL_GESTURE = "social_gesture"
    EMERGENCY_STOP = "emergency_stop"


# ==================== 数据结构 ====================

@dataclass
class ECCMotionIntent:
    """ECC下发的运动意图"""
    intent_id: str
    intent_type: MotionIntention
    target_object: str = ""
    constraint_params: Dict[str, Any] = field(default_factory=dict)
    priority: TaskPriority = TaskPriority.USER
    timestamp: float = field(default_factory=time.time)


@dataclass
class ModuleStatus:
    """子模块状态上报"""
    module_id: str
    is_healthy: bool = True
    cpu_usage: float = 0.0
    error_count: int = 0
    last_update: float = field(default_factory=time.time)


@dataclass
class BodyPoseFeedback:
    """本体姿态传感反馈"""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_torques: Dict[str, float] = field(default_factory=dict)
    imu_data: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass
class DispatchInstruction:
    """协同调度指令"""
    instruction_id: str
    target_modules: List[str] = field(default_factory=list)
    task_params: Dict[str, Any] = field(default_factory=dict)
    sync_signal: float = 0.0
    priority: TaskPriority = TaskPriority.USER


# ==================== 主类定义 ====================

class MCC01_CerebellumController:
    """
    MCC-01 小脑总控调度核心
    
    负责:
    1. 接收ECC高阶运动意图
    2. 统一分发协同任务
    3. 汇总全身运动状态
    4. 完成上层姿态调控闭环
    5. 紧急制动指令广播
    """
    
    MAX_QUEUE_SIZE = 100
    UNRESPONSIVE_THRESHOLD = 3
    
    def __init__(self):
        self.module_id = "MCC-01"
        self._module_status: Dict[str, ModuleStatus] = {}
        self._latest_pose: Optional[BodyPoseFeedback] = None
        self._intent_queue: List[ECCMotionIntent] = []
        self._active_emergency = False
        self._total_dispatched = 0
        print(f"[{self.module_id}] 小脑总控调度核心初始化完成")
    
    def receive_intention(self, intent: ECCMotionIntent) -> Optional[DispatchInstruction]:
        """接收并处理ECC运动意图"""
        if intent.intent_type == MotionIntention.EMERGENCY_STOP:
            return self._handle_emergency(intent)
        
        if len(self._intent_queue) >= self.MAX_QUEUE_SIZE:
            self._intent_queue.pop(0)
        self._intent_queue.append(intent)
        
        instruction = DispatchInstruction(
            instruction_id=f"DISP-{uuid.uuid4().hex[:6]}",
            target_modules=["MCC-04", "MCC-05", "MCC-06"],
            task_params={"intent_id": intent.intent_id, "intent_type": intent.intent_type.value},
            priority=intent.priority
        )
        self._total_dispatched += 1
        print(f"[{self.module_id}] 分发意图: {intent.intent_type.value} → {instruction.instruction_id}")
        return instruction
    
    def _handle_emergency(self, intent: ECCMotionIntent) -> DispatchInstruction:
        """处理紧急制动"""
        self._active_emergency = True
        print(f"[{self.module_id}] 紧急制动！")
        return DispatchInstruction(
            instruction_id=f"EMERG-{uuid.uuid4().hex[:6]}",
            target_modules=["MCC-02", "MCC-04", "MCC-25", "MCC-33"],
            task_params={"action": "emergency_stop"},
            priority=TaskPriority.SAFETY
        )
    
    def update_module_status(self, status: ModuleStatus) -> None:
        """更新子模块状态"""
        self._module_status[status.module_id] = status
        if not status.is_healthy:
            status.error_count += 1
    
    def update_body_pose(self, pose: BodyPoseFeedback) -> None:
        """更新本体姿态反馈"""
        self._latest_pose = pose
    
    def get_unresponsive_modules(self) -> List[str]:
        """获取无响应的模块列表"""
        now = time.time()
        return [
            mid for mid, status in self._module_status.items()
            if now - status.last_update > 0.03 and status.error_count >= self.UNRESPONSIVE_THRESHOLD
        ]
    
    def is_emergency_active(self) -> bool:
        return self._active_emergency
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_dispatched": self._total_dispatched,
            "monitored_modules": len(self._module_status),
            "unresponsive_modules": len(self.get_unresponsive_modules()),
            "active_emergency": self._active_emergency,
            "queue_size": len(self._intent_queue),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-01 小脑总控调度核心 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC01-01] 接收正常操作意图")
    try:
        ctrl = MCC01_CerebellumController()
        intent = ECCMotionIntent(
            intent_id="INT-001",
            intent_type=MotionIntention.OPERATE,
            target_object="杯子",
            priority=TaskPriority.USER
        )
        result = ctrl.receive_intention(intent)
        assert result is not None, "应返回调度指令"
        assert result.priority == TaskPriority.USER
        assert ctrl._total_dispatched == 1
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC01-02] 接收紧急停止意图")
    try:
        ctrl = MCC01_CerebellumController()
        intent = ECCMotionIntent(
            intent_id="EMERG-001",
            intent_type=MotionIntention.EMERGENCY_STOP,
            priority=TaskPriority.SAFETY
        )
        result = ctrl.receive_intention(intent)
        assert result is not None, "应返回紧急指令"
        assert result.priority == TaskPriority.SAFETY
        assert ctrl.is_emergency_active()
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC01-03] 更新子模块状态与无响应检测")
    try:
        ctrl = MCC01_CerebellumController()
        status = ModuleStatus(module_id="MCC-04", is_healthy=False, error_count=3, last_update=time.time()-0.1)
        ctrl.update_module_status(status)
        unresponsive = ctrl.get_unresponsive_modules()
        assert "MCC-04" in unresponsive, "MCC-04应被检测为无响应"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")