#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-02
模块名称: 运动生理边界闸门
所属分区: 一、小脑顶层总控中枢
核心职责: 锁定躯体生理活动极限、关节活动范围、姿态互斥规则，拦截畸形冲突动作
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time


# ==================== 数据结构 ====================

@dataclass
class JointLimit:
    """单关节生理限制"""
    min_angle: float = 0.0
    max_angle: float = 0.0
    max_velocity: float = 100.0
    max_torque: float = 100.0
    max_acceleration: float = 200.0


@dataclass
class PosePlan:
    """待执行全局姿态方案"""
    plan_id: str
    target_angles: Dict[str, float] = field(default_factory=dict)
    target_velocities: Dict[str, float] = field(default_factory=dict)
    target_accelerations: Dict[str, float] = field(default_factory=dict)
    target_torques: Dict[str, float] = field(default_factory=dict)
    duration: float = 1.0
    timestamp: float = field(default_factory=time.time)


@dataclass
class ValidationResult:
    """姿态合规校验结果"""
    plan_id: str
    is_valid: bool
    violations: List[Dict[str, Any]] = field(default_factory=list)
    clamped_angles: Dict[str, float] = field(default_factory=dict)
    message: str = ""


# ==================== 姿态互斥规则类型 ====================

ConflictRule = Dict[str, Any]  # {joint_a, joint_b, conflict_type, severity}


# ==================== 主类定义 ====================

class MCC02_PhysiologicalGate:
    """
    MCC-02 运动生理边界闸门
    
    负责:
    1. 锁定躯体生理活动极限
    2. 管理关节活动范围
    3. 拦截畸形冲突动作
    4. 仅做上层软约束，不替代硬件限位
    """
    
    CLAMP_TOLERANCE = 0.05
    DEFAULT_LIMIT = JointLimit()
    
    def __init__(self):
        self.module_id = "MCC-02"
        
        # 关节生理限制表: joint_name -> JointLimit
        self._joint_limits: Dict[str, JointLimit] = {}
        
        # 姿态互斥规则表
        self._conflict_rules: List[ConflictRule] = []
        
        # 统计
        self._total_validated = 0
        self._total_rejected = 0
        
        self._load_default_limits()
        print(f"[{self.module_id}] 运动生理边界闸门初始化完成, 关节数={len(self._joint_limits)}")
    
    def _load_default_limits(self):
        """加载出厂默认生理限制"""
        defaults = {
            "shoulder_pitch": JointLimit(-180, 180, 200, 80, 400),
            "shoulder_roll": JointLimit(-90, 90, 200, 60, 400),
            "elbow": JointLimit(0, 150, 180, 50, 350),
            "wrist_pitch": JointLimit(-90, 90, 250, 30, 500),
            "hip_pitch": JointLimit(-120, 60, 180, 120, 350),
            "knee": JointLimit(0, 155, 150, 100, 300),
            "ankle": JointLimit(-50, 30, 200, 80, 400),
            "spine": JointLimit(-30, 45, 100, 150, 200),
        }
        self._joint_limits.update(defaults)
    
    def validate_pose(self, plan: PosePlan) -> ValidationResult:
        """校验姿态方案的合规性"""
        self._total_validated += 1
        violations = []
        clamped_angles = {}
        
        for joint_name, target_angle in plan.target_angles.items():
            limit = self._joint_limits.get(joint_name, self.DEFAULT_LIMIT)
            
            # 角度校验
            if target_angle < limit.min_angle or target_angle > limit.max_angle:
                deviation_pct = min(
                    abs(target_angle - limit.min_angle) / max(1, abs(limit.min_angle)),
                    abs(target_angle - limit.max_angle) / max(1, abs(limit.max_angle))
                )
                
                if deviation_pct < self.CLAMP_TOLERANCE:
                    clamped = max(limit.min_angle, min(limit.max_angle, target_angle))
                    clamped_angles[joint_name] = clamped
                else:
                    violations.append({
                        "joint": joint_name,
                        "type": "angle_out_of_range",
                        "target": target_angle,
                        "limit": (limit.min_angle, limit.max_angle),
                        "deviation_pct": deviation_pct
                    })
            
            # 速度校验
            if joint_name in plan.target_velocities:
                vel = plan.target_velocities[joint_name]
                if abs(vel) > limit.max_velocity:
                    violations.append({
                        "joint": joint_name,
                        "type": "velocity_exceeded",
                        "target": vel,
                        "limit": limit.max_velocity
                    })
            
            # 力矩校验
            if joint_name in plan.target_torques:
                torque = plan.target_torques[joint_name]
                if abs(torque) > limit.max_torque:
                    violations.append({
                        "joint": joint_name,
                        "type": "torque_exceeded",
                        "target": torque,
                        "limit": limit.max_torque
                    })
        
        # 互斥检查
        conflict_violations = self._check_conflicts(plan)
        violations.extend(conflict_violations)
        
        is_valid = len(violations) == 0
        if not is_valid:
            self._total_rejected += 1
        
        return ValidationResult(
            plan_id=plan.plan_id,
            is_valid=is_valid,
            violations=violations,
            clamped_angles=clamped_angles,
            message=f"{'通过' if is_valid else '拒绝'} (违规{len(violations)}项, 钳位{len(clamped_angles)}项)"
        )
    
    def _check_conflicts(self, plan: PosePlan) -> List[Dict[str, Any]]:
        """检查姿态互斥规则"""
        violations = []
        for rule in self._conflict_rules:
            joint_a = rule.get("joint_a", "")
            joint_b = rule.get("joint_b", "")
            if joint_a in plan.target_angles and joint_b in plan.target_angles:
                violations.append({
                    "joint": f"{joint_a}+{joint_b}",
                    "type": "conflict",
                    "detail": rule.get("description", "姿态互斥")
                })
        return violations
    
    def get_joint_limit(self, joint_name: str) -> JointLimit:
        return self._joint_limits.get(joint_name, JointLimit())
    
    def add_conflict_rule(self, rule: ConflictRule) -> None:
        self._conflict_rules.append(rule)
    
    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_validated": self._total_validated,
            "total_rejected": self._total_rejected,
            "joint_count": len(self._joint_limits),
            "conflict_rules_count": len(self._conflict_rules),
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-02 运动生理边界闸门 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC02-01] 合规姿态通过")
    try:
        gate = MCC02_PhysiologicalGate()
        plan = PosePlan(
            plan_id="P001",
            target_angles={"elbow": 60.0, "knee": 45.0},
            target_velocities={"elbow": 50.0},
            target_torques={"elbow": 20.0}
        )
        result = gate.validate_pose(plan)
        assert result.is_valid, f"应通过, 违规={result.violations}"
        print(f"   结果: {result.message}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC02-02] 超限姿态被拒绝")
    try:
        gate = MCC02_PhysiologicalGate()
        plan = PosePlan(
            plan_id="P002",
            target_angles={"elbow": 200.0, "knee": 200.0}
        )
        result = gate.validate_pose(plan)
        assert not result.is_valid, "应被拒绝"
        assert len(result.violations) >= 1
        print(f"   违规项: {len(result.violations)}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC02-03] 微超限被钳位")
    try:
        gate = MCC02_PhysiologicalGate()
        plan = PosePlan(
            plan_id="P003",
            target_angles={"elbow": 152.0}  # elbow限150, 超2°(<5%)
        )
        result = gate.validate_pose(plan)
        assert len(result.clamped_angles) > 0, "应有钳位角度"
        assert result.clamped_angles.get("elbow", 0) == 150.0
        print(f"   钳位: {result.clamped_angles}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")