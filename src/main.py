#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MCC 运动小脑 主入口
最小闭环验证：接收ECC意图 → 标准化适配 → 执行反馈 → 写入记忆

EM-Core 具身记忆与认知核心
原创提出者：文波福 | V2.3
"""

import time
import sys
from typing import Dict, Any, Optional

# 总线
from src.bus import InternalBus, MCCBus

# 模块注册
from src.module_registry import (
    MODULE_REGISTRY, get_module_count, list_by_partition, is_external_module
)

# 核心模块（按需导入）
# 在实际工程中，以下导入会在模块注册时动态加载
# 此处为最小闭环验证，仅导入需要的几个模块


class MCCMainController:
    """
    MCC 小脑主控制器

    最小闭环流程:
    1. 初始化 InternalBus + MCCBus
    2. 加载54个模块
    3. ECC下发意图 → MCC-04标准化 → MCC-05拆解 → MCC-06统筹节奏
    4. 执行结果 → MCC-39生成反馈 → MCC-46写入记忆
    """

    def __init__(self):
        self.module_id = "MCC-MAIN"

        # 总线初始化
        self.internal_bus = InternalBus()
        self.mcc_bus = MCCBus(self.internal_bus)

        # 模块实例存储
        self._modules: Dict[str, Any] = {}

        # 统计
        self._total_cycles = 0

        print(f"[{self.module_id}] MCC 小脑主控制器初始化完成")
        print(f"[{self.module_id}] 模块总数: {get_module_count()}")
        print(f"[{self.module_id}] 分区数: 8")

    # ==================== 模块加载 ====================

    def load_module(self, module_id: str) -> bool:
        """加载单个模块"""
        info = MODULE_REGISTRY.get(module_id)
        if not info:
            print(f"[{self.module_id}] 模块 {module_id} 不在注册表中")
            return False

        name, filename, classname = info

        # 尝试动态导入
        try:
            module = __import__(f"src.{filename}", fromlist=[classname])
            cls = getattr(module, classname)
            instance = cls()

            # 注册到总线
            self.internal_bus.register_module(
                module_id,
                lambda msg, mid=module_id: self._handle_message(mid, msg)
            )

            self._modules[module_id] = instance
            print(f"[{self.module_id}] 加载模块 {module_id}: {name} ({classname})")
            return True

        except ImportError as e:
            print(f"[{self.module_id}] 导入模块 {module_id} 失败: {e}")
            return False
        except Exception as e:
            print(f"[{self.module_id}] 实例化模块 {module_id} 失败: {e}")
            return False

    def load_all_modules(self) -> Dict[str, bool]:
        """加载所有54个模块"""
        results = {}
        for module_id in MODULE_REGISTRY.keys():
            results[module_id] = self.load_module(module_id)
        loaded = sum(1 for v in results.values() if v)
        print(f"[{self.module_id}] 模块加载完成: {loaded}/{get_module_count()} 成功")
        return results

    def load_partition(self, partition: str) -> Dict[str, bool]:
        """加载指定分区的模块"""
        results = {}
        for module_id in list_by_partition(partition):
            results[module_id] = self.load_module(module_id)
        loaded = sum(1 for v in results.values() if v)
        print(f"[{self.module_id}] 分区 '{partition}' 加载: {loaded}/{len(results)} 成功")
        return results

    # ==================== 消息处理 ====================

    def _handle_message(self, target_id: str, msg) -> None:
        """处理总线消息（模块回调）"""
        pass  # 实际由各模块的 callback 处理

    # ==================== 最小闭环验证 ====================

    def run_minimal_loop(self) -> Dict[str, Any]:
        """
        运行最小闭环验证

        流程:
        1. 模拟ECC下发一个运动意图
        2. 意图被接收并解析
        3. 生成执行反馈
        4. 反馈写入记忆
        """
        self._total_cycles += 1
        print(f"\n[{self.module_id}] === 最小闭环 #{self._total_cycles} ===")

        result = {
            "cycle": self._total_cycles,
            "steps": {}
        }

        # 步骤1: 模拟ECC下发意图
        print(f"[{self.module_id}] 步骤1: 接收ECC意图")
        intent = {
            "action": "reach_forward",
            "target_object": "cup",
            "priority": 3,
            "timing": {"max_duration_ms": 2000}
        }
        msg_id = self.mcc_bus.receive_from_ecc("motion_intent", intent)
        result["steps"]["intent_received"] = msg_id

        # 步骤2: 模拟MCC-04标准化适配
        print(f"[{self.module_id}] 步骤2: 标准化运动意图")
        adapted = {
            "original": intent,
            "target_joints": {"shoulder_flexion": 45.0, "elbow_flexion": 30.0},
            "speed_scale": 1.0
        }
        result["steps"]["intent_adapted"] = adapted

        # 步骤3: 模拟MCC-39生成执行反馈
        print(f"[{self.module_id}] 步骤3: 生成执行反馈")
        feedback = {
            "status": "completed",
            "completion_level": "full_success",
            "max_angle_error_deg": 1.5,
            "duration_ms": 1800
        }
        result["steps"]["execution_feedback"] = feedback

        # 步骤4: 模拟MCC-46写入记忆
        print(f"[{self.module_id}] 步骤4: 写入记忆系统")
        self.mcc_bus.connect_memory_bus()
        write_id = self.mcc_bus.write_to_memory(
            "MCC-46", "feature_vector",
            {"vector_id": f"MFV-{self._total_cycles}", "skill": "reach_forward"}
        )
        result["steps"]["memory_write"] = write_id

        print(f"[{self.module_id}] 闭环完成！")
        return result

    # ==================== 状态查询 ====================

    def get_loaded_modules(self) -> list:
        """获取已加载的模块列表"""
        return list(self._modules.keys())

    def get_module_instance(self, module_id: str) -> Optional[Any]:
        """获取模块实例"""
        return self._modules.get(module_id)

    def get_stats(self) -> Dict[str, Any]:
        """获取系统统计"""
        return {
            "total_cycles": self._total_cycles,
            "loaded_modules": len(self._modules),
            "total_modules": get_module_count(),
            "bus_stats": self.mcc_bus.get_stats(),
        }


# ==================== 入口 ====================

def main():
    """MCC 小脑主入口"""
    print("=" * 60)
    print("MCC-Cerebellum 运动小脑 V2.3")
    print("EM-Core 具身记忆与认知核心")
    print("原创提出者：文波福")
    print("=" * 60)

    # 创建主控制器
    controller = MCCMainController()

    # 连接外部总线
    controller.mcc_bus.connect_memory_bus()
    controller.mcc_bus.connect_cerebellum_bus()

    # 运行最小闭环
    result = controller.run_minimal_loop()

    print("\n" + "=" * 60)
    print("最小闭环验证结果:")
    for step, value in result["steps"].items():
        print(f"  {step}: {value}")
    print("=" * 60)

    print(f"\n总线统计: {controller.mcc_bus.get_stats()}")
    print(f"\n模块总数: {get_module_count()}")
    print("外挂扩展区模块 (47-54):")
    for mid in list_by_partition("八、外挂扩展"):
        info = MODULE_REGISTRY.get(mid, ("?", "?", "?"))
        print(f"  MCC-{mid}: {info[0]}")

    return 0


if __name__ == "__main__":
    sys.exit(main())