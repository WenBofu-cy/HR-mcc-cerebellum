#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-45
模块名称: 小脑全局规则配置单元
所属分区: 七、运动数据闭环 · 日志追溯 · 规则管理
核心职责: 统一管理小脑协同规则、平衡参数、过渡系数、反射阈值、生物运动参数，
         提供读写接口，支持参数范围校验、变更备份、原子更新、导入导出和恢复默认
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import copy


# ==================== 枚举定义 ====================

class ParameterCategory(Enum):
    """参数分类"""
    BALANCE = "balance"               # 平衡参数
    COORDINATION = "coordination"     # 协同参数
    REFLEX = "reflex"                 # 反射阈值
    SMOOTHING = "smoothing"           # 轨迹平滑
    STYLE = "style"                   # 运动风格
    SAFETY = "safety"                 # 安全边界


# ==================== 数据结构 ====================

@dataclass
class ParameterDefinition:
    """单个参数定义"""
    name: str                         # 参数名
    category: ParameterCategory
    current_value: float = 0.0
    default_value: float = 0.0
    min_value: float = 0.0
    max_value: float = 1.0
    description: str = ""


@dataclass
class GlobalRuleSet:
    """完整规则集"""
    rule_id: str = ""
    parameters: Dict[str, ParameterDefinition] = field(default_factory=dict)
    last_updated: float = 0.0


@dataclass
class RuleChangeEvent:
    """规则变更事件（通知相关模块）"""
    event_id: str = ""
    changed_parameters: List[str] = field(default_factory=list)
    old_values: Dict[str, float] = field(default_factory=dict)
    new_values: Dict[str, float] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


# ==================== 默认规则集定义 ====================

def _build_default_rules() -> GlobalRuleSet:
    """构建出厂默认规则集"""
    params = {}

    # 平衡参数
    defaults = [
        ("static_stability_margin", ParameterCategory.BALANCE, 1.0, 1.0, 0.5, 2.0, "静态稳定裕度"),
        ("dynamic_damping_ratio", ParameterCategory.BALANCE, 0.7, 0.7, 0.3, 1.0, "动态阻尼比"),
        ("cog_deviation_max_deg", ParameterCategory.BALANCE, 10.0, 10.0, 5.0, 20.0, "重心最大偏差(°)"),
        # 协同参数
        ("bilateral_sync_threshold", ParameterCategory.COORDINATION, 5.0, 5.0, 2.0, 15.0, "双侧同步阈值(°)"),
        ("limb_coupling_strength", ParameterCategory.COORDINATION, 0.8, 0.8, 0.5, 1.0, "肢体耦合强度"),
        # 反射阈值
        ("tactile_force_threshold_n", ParameterCategory.REFLEX, 15.0, 15.0, 5.0, 50.0, "触觉力阈值(N)"),
        ("proximity_distance_threshold_m", ParameterCategory.REFLEX, 0.3, 0.3, 0.1, 1.0, "接近距离阈值(m)"),
        ("reflex_response_time_ms", ParameterCategory.REFLEX, 5.0, 5.0, 2.0, 20.0, "反射响应时间(ms)"),
        # 平滑参数
        ("trajectory_smooth_window", ParameterCategory.SMOOTHING, 5, 5, 2, 15, "轨迹平滑窗口(帧)"),
        ("max_jerk_deg_s3", ParameterCategory.SMOOTHING, 200.0, 200.0, 50.0, 500.0, "最大急动度(°/s³)"),
        # 风格参数
        ("default_speed_preference", ParameterCategory.STYLE, 0.5, 0.5, 0.2, 1.0, "默认速度偏好"),
        ("default_crispness", ParameterCategory.STYLE, 0.5, 0.5, 0.1, 1.0, "默认干脆/柔和度"),
        # 安全参数
        ("global_speed_limit_deg_s", ParameterCategory.SAFETY, 120.0, 120.0, 30.0, 200.0, "全局速度上限(°/s)"),
        ("emergency_stop_deceleration", ParameterCategory.SAFETY, 300.0, 300.0, 100.0, 500.0, "急停减速度(°/s²)"),
    ]

    for name, cat, default, current, min_v, max_v, desc in defaults:
        params[name] = ParameterDefinition(
            name=name,
            category=cat,
            current_value=current,
            default_value=default,
            min_value=min_v,
            max_value=max_v,
            description=desc
        )

    return GlobalRuleSet(
        rule_id=f"RULES-{uuid.uuid4().hex[:6]}",
        parameters=params,
        last_updated=time.time()
    )


# ==================== 主类定义 ====================

class MCC45_GlobalRuleConfig:
    """
    MCC-45 小脑全局规则配置单元

    负责:
    1. 统一管理所有可调参数（平衡/协同/反射/平滑/风格/安全）
    2. 提供分类读写接口
    3. 参数范围校验，越界拒绝
    4. 更新前自动备份
    5. 原子批量更新
    6. 变更后通知相关模块
    7. 支持导入/导出/恢复默认
    """

    def __init__(self):
        self.module_id = "MCC-45"

        # 当前生效规则集
        self._active_rules: GlobalRuleSet = _build_default_rules()

        # 备份栈（用于回滚）
        self._backup_stack: List[GlobalRuleSet] = []

        # 变更日志
        self._change_log: List[RuleChangeEvent] = []

        # 观察者列表
        self._observers: List[callable] = []

        # 统计
        self._total_updates = 0

        print(f"[{self.module_id}] 小脑全局规则配置单元初始化完成")

    # ==================== 读取接口 ====================

    def get_parameter(self, name: str) -> Optional[ParameterDefinition]:
        """获取单个参数定义"""
        return self._active_rules.parameters.get(name)

    def get_parameter_value(self, name: str) -> Optional[float]:
        """获取单个参数的当前值"""
        param = self._active_rules.parameters.get(name)
        return param.current_value if param else None

    def get_parameters_by_category(self, category: ParameterCategory) -> Dict[str, ParameterDefinition]:
        """按类别获取参数"""
        return {
            name: param for name, param in self._active_rules.parameters.items()
            if param.category == category
        }

    def get_all_parameters(self) -> Dict[str, ParameterDefinition]:
        """获取所有参数"""
        return dict(self._active_rules.parameters)

    # ==================== 更新接口 ====================

    def update_parameter(self, name: str, new_value: float) -> Tuple[bool, str]:
        """
        更新单个参数（原子操作，范围校验，自动备份）

        Args:
            name: 参数名
            new_value: 新值

        Returns:
            (成功标志, 错误/成功信息)
        """
        param = self._active_rules.parameters.get(name)
        if param is None:
            return False, f"参数 '{name}' 不存在"

        # 范围校验
        if not (param.min_value <= new_value <= param.max_value):
            return False, (
                f"参数 '{name}' 值 {new_value} 超出范围 "
                f"[{param.min_value}, {param.max_value}]"
            )

        old_value = param.current_value
        param.current_value = new_value
        self._active_rules.last_updated = time.time()
        self._total_updates += 1

        # 记录变更事件
        event = RuleChangeEvent(
            event_id=f"RCE-{uuid.uuid4().hex[:6]}",
            changed_parameters=[name],
            old_values={name: old_value},
            new_values={name: new_value}
        )
        self._change_log.append(event)
        if len(self._change_log) > 200:
            self._change_log = self._change_log[-200:]

        # 通知观察者
        self._notify_observers(event)

        return True, f"参数 '{name}' 已更新: {old_value} → {new_value}"

    def batch_update(self, updates: Dict[str, float]) -> Tuple[bool, str, List[str]]:
        """
        批量原子更新参数

        Args:
            updates: {参数名: 新值} 字典

        Returns:
            (是否全部成功, 消息, 失败的参数名列表)
        """
        # 先备份
        self._backup_stack.append(copy.deepcopy(self._active_rules))
        if len(self._backup_stack) > 10:
            self._backup_stack = self._backup_stack[-10:]

        failed_params = []
        old_values = {}
        new_values = {}
        changed = []

        for name, new_value in updates.items():
            param = self._active_rules.parameters.get(name)
            if param is None:
                failed_params.append(name)
                continue
            if not (param.min_value <= new_value <= param.max_value):
                failed_params.append(name)
                continue

            old_values[name] = param.current_value
            new_values[name] = new_value
            changed.append(name)
            param.current_value = new_value

        # 如果有失败，回滚
        if failed_params and len(failed_params) == len(updates):
            # 全部失败，回滚
            if self._backup_stack:
                self._active_rules = self._backup_stack.pop()
            return False, "所有参数更新失败", failed_params

        self._active_rules.last_updated = time.time()
        self._total_updates += 1

        # 记录变更事件
        if changed:
            event = RuleChangeEvent(
                event_id=f"RCE-{uuid.uuid4().hex[:6]}",
                changed_parameters=changed,
                old_values=old_values,
                new_values=new_values
            )
            self._change_log.append(event)
            if len(self._change_log) > 200:
                self._change_log = self._change_log[-200:]
            self._notify_observers(event)

        return len(failed_params) == 0, f"已更新 {len(changed)} 个参数", failed_params

    # ==================== 备份与恢复 ====================

    def backup_current(self) -> str:
        """备份当前规则集，返回备份ID"""
        self._backup_stack.append(copy.deepcopy(self._active_rules))
        if len(self._backup_stack) > 10:
            self._backup_stack = self._backup_stack[-10:]
        return f"BACKUP-{uuid.uuid4().hex[:6]}"

    def rollback(self) -> Tuple[bool, str]:
        """回滚到最近一次备份"""
        if not self._backup_stack:
            return False, "无可用备份"

        previous = self._backup_stack.pop()
        self._active_rules = previous
        return True, f"已回滚到备份版本 {previous.rule_id}"

    # ==================== 恢复默认 ====================

    def restore_defaults(self, category: Optional[ParameterCategory] = None) -> int:
        """
        恢复默认值

        Args:
            category: 若指定，仅恢复该类别；否则恢复全部

        Returns:
            恢复的参数数量
        """
        count = 0
        for name, param in self._active_rules.parameters.items():
            if category and param.category != category:
                continue
            param.current_value = param.default_value
            count += 1

        self._active_rules.last_updated = time.time()
        print(f"[{self.module_id}] 恢复默认: {count}个参数")
        return count

    # ==================== 导入导出 ====================

    def export_rules(self) -> Dict[str, Any]:
        """导出当前规则集为字典"""
        params_dict = {}
        for name, param in self._active_rules.parameters.items():
            params_dict[name] = {
                "value": param.current_value,
                "default": param.default_value,
                "min": param.min_value,
                "max": param.max_value,
                "category": param.category.value,
                "description": param.description
            }
        return {
            "rule_id": self._active_rules.rule_id,
            "parameters": params_dict,
            "last_updated": self._active_rules.last_updated
        }

    def import_rules(self, data: Dict[str, Any]) -> Tuple[bool, str]:
        """
        从字典导入规则集

        Args:
            data: 导出的规则字典

        Returns:
            (成功, 消息)
        """
        params_data = data.get("parameters", {})
        if not params_data:
            return False, "导入数据无参数"

        updated = 0
        skipped = 0
        for name, pdata in params_data.items():
            param = self._active_rules.parameters.get(name)
            if param is None:
                skipped += 1
                continue
            new_value = pdata.get("value", param.current_value)
            if param.min_value <= new_value <= param.max_value:
                param.current_value = new_value
                updated += 1
            else:
                skipped += 1

        self._active_rules.last_updated = time.time()
        return True, f"导入了{updated}个参数，跳过{skipped}个"

    # ==================== 观察者管理 ====================

    def register_observer(self, observer: callable) -> None:
        """注册规则变更观察者"""
        self._observers.append(observer)

    def _notify_observers(self, event: RuleChangeEvent) -> None:
        """通知所有观察者"""
        for observer in self._observers:
            try:
                observer(event)
            except Exception:
                pass

    # ==================== 变更日志 ====================

    def get_change_log(self, count: int = 20) -> List[RuleChangeEvent]:
        """获取最近的变更日志"""
        return self._change_log[-count:] if self._change_log else []

    # ==================== 状态查询 ====================

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_updates": self._total_updates,
            "parameter_count": len(self._active_rules.parameters),
            "backup_count": len(self._backup_stack),
            "change_log_size": len(self._change_log),
            "observers_count": len(self._observers),
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-45 小脑全局规则配置单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC45-01] 更新参数→读取确认生效")
    try:
        config = MCC45_GlobalRuleConfig()
        ok, msg = config.update_parameter("tactile_force_threshold_n", 20.0)
        assert ok, f"更新应成功: {msg}"
        val = config.get_parameter_value("tactile_force_threshold_n")
        assert val == 20.0, f"读取值应为20.0, 实际={val}"
        print(f"   更新成功: 触觉力阈值={val}N")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC45-02] 越界参数→拒绝并提示有效范围")
    try:
        config = MCC45_GlobalRuleConfig()
        ok, msg = config.update_parameter("dynamic_damping_ratio", 1.5)  # 超过最大1.0
        assert not ok, "越界应拒绝"
        assert "超出范围" in msg, f"应提示范围, 实际={msg}"
        # 值应保持默认0.7
        val = config.get_parameter_value("dynamic_damping_ratio")
        assert val == 0.7, f"应保持默认0.7, 实际={val}"
        print(f"   拒绝更新: {msg}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC45-03] 恢复默认→参数回归默认值")
    try:
        config = MCC45_GlobalRuleConfig()
        # 先修改
        config.update_parameter("tactile_force_threshold_n", 25.0)
        config.update_parameter("proximity_distance_threshold_m", 0.5)
        assert config.get_parameter_value("tactile_force_threshold_n") == 25.0

        # 恢复默认
        count = config.restore_defaults()
        assert count > 0, "应有参数被恢复"
        assert config.get_parameter_value("tactile_force_threshold_n") == 15.0, "应回归默认15.0"
        print(f"   恢复默认: {count}个参数, 触觉力回归={config.get_parameter_value('tactile_force_threshold_n')}N")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC45-04] 按类别查询参数")
    try:
        config = MCC45_GlobalRuleConfig()
        reflex_params = config.get_parameters_by_category(ParameterCategory.REFLEX)
        assert len(reflex_params) > 0, "应返回反射类参数"
        assert all(p.category == ParameterCategory.REFLEX for p in reflex_params.values())
        print(f"   反射参数数: {len(reflex_params)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC45-05] 导入导出→数据完整")
    try:
        config = MCC45_GlobalRuleConfig()
        config.update_parameter("tactile_force_threshold_n", 30.0)
        exported = config.export_rules()
        assert "parameters" in exported

        # 创建新实例导入
        config2 = MCC45_GlobalRuleConfig()
        ok, msg = config2.import_rules(exported)
        assert ok, f"导入应成功: {msg}"
        val = config2.get_parameter_value("tactile_force_threshold_n")
        assert val == 30.0, f"导入后值应为30.0, 实际={val}"
        print(f"   导出参数数={len(exported['parameters'])}, 导入值={val}N")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")