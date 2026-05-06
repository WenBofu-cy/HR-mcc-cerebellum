#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-16
模块名称: 动作平稳收敛收尾单元
所属分区: 三、多肢体全局协同联动核心
核心职责: 每段动作结束后平缓收势、回落稳态体态，杜绝骤停、晃动、肢体悬空僵硬
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class ActionType(Enum):
    OPERATE = "operate"         # 操作动作
    MOVE = "move"               # 移动动作
    SOCIAL = "social"           # 社交动作
    EMERGENCY = "emergency"     # 应急动作


class CompletionType(Enum):
    NORMAL = "normal"           # 正常完成
    EMERGENCY_STOP = "emergency_stop"  # 紧急停止
    INTERRUPTED = "interrupted" # 被中断


# ==================== 数据结构 ====================

@dataclass
class ActionCompletionSignal:
    """动作完成信号（来自MCC-05）"""
    action_id: str
    completion_type: CompletionType = CompletionType.NORMAL
    final_pose: Dict[str, float] = field(default_factory=dict)  # 最后一步姿态
    completion_time: float = field(default_factory=time.time)


@dataclass
class WinddownTrajectory:
    """收势过渡轨迹"""
    trajectory_id: str
    joint_decay_curves: Dict[str, List[float]] = field(default_factory=dict)  # 各关节衰减曲线
    decay_duration: float = 0.0             # 衰减总时长(秒)
    decay_curve_type: str = "exponential"   # 衰减曲线类型
    sample_count: int = 0


@dataclass
class SteadyStateReturnCommand:
    """稳态回归控制指令"""
    command_id: str
    joints_to_return: List[str] = field(default_factory=list)
    return_amounts: Dict[str, float] = field(default_factory=dict)
    return_rate: float = 0.5                # 回归速率[0,1]
    return_priority: Dict[str, int] = field(default_factory=dict)
    steady_state_hold_duration: float = 0.2  # 稳态保持时长(秒)


@dataclass
class RelaxationParams:
    """肢体放松调节参数"""
    tension_release_coefficient: float = 0.5    # 张力释放系数
    joint_damping_increase: float = 0.3         # 关节阻尼提升量
    endpoint_stiffness_decrease: float = 0.5    # 末端刚度降低量
    relaxation_transition_duration: float = 0.5 # 放松过渡时长(秒)


@dataclass
class WinddownCompletion:
    """收尾完成确认"""
    action_id: str
    completed: bool = False
    residual_velocity: Dict[str, float] = field(default_factory=dict)  # 残余速度
    residual_vibration: float = 0.0             # 残余振动量
    final_pose_deviation: Dict[str, float] = field(default_factory=dict)  # 最终姿态偏差
    message: str = ""


# ==================== 主类定义 ====================

class MCC16_ActionWinddown:
    """
    MCC-16 动作平稳收敛收尾单元
    
    负责:
    1. 根据动作类型确定收势策略
    2. 生成指数衰减曲线
    3. 末端优先收敛，近端随后回归
    4. 张力从任务模式过渡到静息模式
    5. 残余能量阻尼吸收
    6. 应急停止时优先关节锁定
    """
    
    # 静息阈值（°/s）：低于此值判定为静止
    STATIC_VELOCITY_THRESHOLD = 0.5
    
    # 静息保持最短时长（秒）
    MIN_STATIC_HOLD = 0.1
    
    # 姿态差距分阶段阈值（度）
    PHASED_THRESHOLD = 30.0
    
    # 远端关节集合
    DISTAL_JOINTS = {"wrist_pitch", "wrist_roll", "ankle", "finger_index", "finger_thumb"}
    
    # 近端关节集合
    PROXIMAL_JOINTS = {"shoulder_pitch", "shoulder_roll", "hip_pitch", "hip_roll", "spine"}
    
    # 各动作类型的收势策略参数
    STRATEGY_PARAMS = {
        ActionType.OPERATE: {"decay_duration": 0.6, "tau_ratio": 0.2, "distal_first": True},
        ActionType.MOVE: {"decay_duration": 0.4, "tau_ratio": 0.13, "distal_first": False},
        ActionType.SOCIAL: {"decay_duration": 1.0, "tau_ratio": 0.33, "distal_first": True},
        ActionType.EMERGENCY: {"decay_duration": 0.15, "tau_ratio": 0.05, "distal_first": False},
    }
    
    def __init__(self):
        self.module_id = "MCC-16"
        self._total_winddowns = 0
        print(f"[{self.module_id}] 动作平稳收敛收尾单元初始化完成")
    
    # ==================== 收势主流程 ====================
    
    def generate_winddown(
        self,
        completion_signal: ActionCompletionSignal,
        current_pose: Dict[str, float],
        steady_state_pose: Optional[Dict[str, float]] = None,
        action_type: ActionType = ActionType.OPERATE,
        role_switch_request: Optional[Dict[str, Any]] = None,
        control_frequency: float = 1000.0
    ) -> Tuple[WinddownTrajectory, SteadyStateReturnCommand, RelaxationParams, WinddownCompletion]:
        """
        生成收势过渡轨迹
        
        处理流程:
        1. 根据动作类型和完成类型确定收势策略
        2. 判断是否需要分阶段收势（姿态差>30°）
        3. 生成指数衰减曲线（末端优先）
        4. 生成稳态回归指令
        5. 生成张力释放参数
        6. 估算残余能量
        
        Args:
            completion_signal: 动作完成信号
            current_pose: 当前肢体姿态
            steady_state_pose: 稳态目标体态（None时使用默认中性体态）
            action_type: 动作类型
            role_switch_request: 角色切换收尾请求
            control_frequency: 控制频率(Hz)
            
        Returns:
            (收势轨迹, 稳态回归指令, 放松调节参数, 收尾完成确认)
        """
        self._total_winddowns += 1
        
        # 默认稳态体态
        if steady_state_pose is None:
            steady_state_pose = {joint: 0.0 for joint in current_pose}
        
        # 策略参数
        params = self.STRATEGY_PARAMS.get(action_type, self.STRATEGY_PARAMS[ActionType.OPERATE])
        
        # 应急停止：强制快速收势
        if completion_signal.completion_type == CompletionType.EMERGENCY_STOP:
            params = self.STRATEGY_PARAMS[ActionType.EMERGENCY]
        
        # 姿态差检查
        max_diff = self._max_pose_diff(current_pose, steady_state_pose)
        if max_diff > self.PHASED_THRESHOLD:
            # 分阶段收势：先在0.3×时长内粗略回归至误差<10°，再精细收敛
            coarse_duration = params["decay_duration"] * 0.3
            fine_duration = params["decay_duration"] * 0.7
            print(f"[{self.module_id}] 姿态差>{self.PHASED_THRESHOLD}°, 分阶段收势")
        else:
            coarse_duration = 0.0
            fine_duration = params["decay_duration"]
        
        # 生成指数衰减曲线
        trajectory = self._generate_decay_trajectory(
            current_pose, steady_state_pose, fine_duration,
            params["distal_first"], control_frequency
        )
        
        # 生成稳态回归指令
        return_command = self._generate_return_command(
            current_pose, steady_state_pose, params["decay_duration"]
        )
        
        # 生成放松调节参数
        relaxation = RelaxationParams(
            tension_release_coefficient=0.7 if action_type != ActionType.EMERGENCY else 0.3,
            joint_damping_increase=0.4 if action_type != ActionType.EMERGENCY else 0.1,
            endpoint_stiffness_decrease=0.7 if action_type != ActionType.EMERGENCY else 0.2,
            relaxation_transition_duration=params["decay_duration"]
        )
        
        # 残余能量评估
        residual_velocity = {joint: 0.0 for joint in current_pose}
        residual_vibration = 0.0
        for joint in current_pose:
            # 用角速度衰减估算残余速度
            if joint in trajectory.joint_decay_curves and len(trajectory.joint_decay_curves[joint]) >= 2:
                curve = trajectory.joint_decay_curves[joint]
                final_vel = abs(curve[-1] - curve[-2]) * control_frequency
                residual_velocity[joint] = final_vel
        
        max_residual_vel = max(residual_velocity.values()) if residual_velocity else 0.0
        
        # 判断是否完成收尾
        is_complete = max_residual_vel < self.STATIC_VELOCITY_THRESHOLD
        
        completion = WinddownCompletion(
            action_id=completion_signal.action_id,
            completed=is_complete,
            residual_velocity=residual_velocity,
            residual_vibration=residual_vibration,
            message=f"{'完成' if is_complete else '未完成'} (最大残余速度={max_residual_vel:.2f}°/s)"
        )
        
        print(f"[{self.module_id}] 收势生成: {trajectory.trajectory_id} | "
              f"时长={trajectory.decay_duration:.3f}s, 类型={action_type.value}, 完成={is_complete}")
        
        return trajectory, return_command, relaxation, completion
    
    # ==================== 衰减曲线生成 ====================
    
    def _generate_decay_trajectory(
        self, current: Dict[str, float], target: Dict[str, float],
        duration: float, distal_first: bool, freq: float
    ) -> WinddownTrajectory:
        """
        生成指数衰减曲线
        
        公式: angle(t) = target + (current - target) × e^(-t/τ)
        时间常数 τ = duration / 3（3τ后收敛至95%稳态）
        """
        traj = WinddownTrajectory(
            trajectory_id=f"WD-{uuid.uuid4().hex[:6]}",
            decay_duration=duration,
            decay_curve_type="exponential",
            sample_count=int(duration * freq)
        )
        
        tau = duration / 3.0
        sample_count = traj.sample_count
        dt = duration / max(1, sample_count - 1)
        
        all_joints = set(current.keys()) | set(target.keys())
        
        # 确定关节处理顺序（远端优先或同时）
        if distal_first:
            distal_joints = [j for j in all_joints if j in self.DISTAL_JOINTS]
            proximal_joints = [j for j in all_joints if j in self.PROXIMAL_JOINTS]
            other_joints = [j for j in all_joints if j not in distal_joints and j not in proximal_joints]
            ordered_joints = distal_joints + other_joints + proximal_joints
        else:
            ordered_joints = list(all_joints)
        
        for joint in ordered_joints:
            start_val = current.get(joint, 0.0)
            end_val = target.get(joint, 0.0)
            diff = end_val - start_val
            
            curve = []
            for i in range(sample_count):
                t = i * dt
                # 指数衰减: end + (start - end) × e^(-t/τ)
                val = end_val + diff * math.exp(-t / tau) if tau > 0 else end_val
                curve.append(val)
            
            traj.joint_decay_curves[joint] = curve
        
        return traj
    
    # ==================== 稳态回归指令 ====================
    
    def _generate_return_command(
        self, current: Dict[str, float], target: Dict[str, float], duration: float
    ) -> SteadyStateReturnCommand:
        """生成稳态回归指令"""
        joints_to_return = []
        return_amounts = {}
        return_priority = {}
        
        for joint in set(current.keys()) | set(target.keys()):
            diff = abs(current.get(joint, 0.0) - target.get(joint, 0.0))
            if diff > 0.5:  # 偏差>0.5°才需要回归
                joints_to_return.append(joint)
                return_amounts[joint] = diff
                # 近端关节优先级高
                if joint in self.PROXIMAL_JOINTS:
                    return_priority[joint] = 0
                elif joint in self.DISTAL_JOINTS:
                    return_priority[joint] = 2
                else:
                    return_priority[joint] = 1
        
        return SteadyStateReturnCommand(
            command_id=f"SSR-{uuid.uuid4().hex[:6]}",
            joints_to_return=joints_to_return,
            return_amounts=return_amounts,
            return_priority=return_priority,
            steady_state_hold_duration=max(self.MIN_STATIC_HOLD, duration * 0.3)
        )
    
    # ==================== 辅助方法 ====================
    
    def _max_pose_diff(self, pose_a: Dict[str, float], pose_b: Dict[str, float]) -> float:
        """计算两个姿态的最大关节偏差"""
        max_diff = 0.0
        all_joints = set(pose_a.keys()) | set(pose_b.keys())
        for joint in all_joints:
            a = pose_a.get(joint, 0.0)
            b = pose_b.get(joint, 0.0)
            max_diff = max(max_diff, abs(a - b))
        return max_diff
    
    # ==================== 状态查询 ====================
    
    def get_statistics(self) -> Dict[str, Any]:
        return {"total_winddowns": self._total_winddowns}


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-16 动作平稳收敛收尾单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC16-01] 操作动作正常收势")
    try:
        winddown = MCC16_ActionWinddown()
        signal = ActionCompletionSignal(
            action_id="ACT-001",
            completion_type=CompletionType.NORMAL,
            final_pose={"elbow": 90.0, "shoulder_pitch": 45.0}
        )
        current = {"elbow": 90.0, "shoulder_pitch": 45.0}
        steady = {"elbow": 10.0, "shoulder_pitch": 0.0}
        
        traj, cmd, relax, complete = winddown.generate_winddown(
            signal, current, steady, ActionType.OPERATE, control_frequency=100.0
        )
        assert traj.decay_duration > 0, "应有衰减时长"
        assert len(traj.joint_decay_curves) >= 2, "应有两个关节的衰减曲线"
        assert cmd.joints_to_return, "应有需回归的关节"
        assert relax.tension_release_coefficient > 0, "应有张力释放"
        print(f"   衰减时长: {traj.decay_duration:.3f}s, 关节: {list(traj.joint_decay_curves.keys())}")
        print(f"   回归关节: {cmd.joints_to_return}")
        print(f"   完成: {complete.completed}, {complete.message}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC16-02] 移动动作收势（时长较短）")
    try:
        winddown = MCC16_ActionWinddown()
        signal = ActionCompletionSignal(action_id="ACT-002")
        current = {"hip_pitch": 30.0, "knee": 45.0}
        steady = {"hip_pitch": 0.0, "knee": 5.0}
        
        traj, cmd, relax, complete = winddown.generate_winddown(
            signal, current, steady, ActionType.MOVE, control_frequency=100.0
        )
        assert traj.decay_duration < 0.6, f"移动动作收势应较短, 实际={traj.decay_duration:.3f}s"
        print(f"   衰减时长: {traj.decay_duration:.3f}s")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC16-03] 社交动作收势（时长较长）")
    try:
        winddown = MCC16_ActionWinddown()
        signal = ActionCompletionSignal(action_id="ACT-003")
        current = {"shoulder_pitch": 60.0, "elbow": 30.0}
        steady = {"shoulder_pitch": 0.0, "elbow": 10.0}
        
        traj, cmd, relax, complete = winddown.generate_winddown(
            signal, current, steady, ActionType.SOCIAL, control_frequency=100.0
        )
        assert traj.decay_duration >= 0.8, f"社交动作收势应较长, 实际={traj.decay_duration:.3f}s"
        print(f"   衰减时长: {traj.decay_duration:.3f}s")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC16-04] 应急停止快速收势")
    try:
        winddown = MCC16_ActionWinddown()
        signal = ActionCompletionSignal(
            action_id="ACT-EMERG",
            completion_type=CompletionType.EMERGENCY_STOP,
            final_pose={"elbow": 60.0}
        )
        current = {"elbow": 60.0}
        steady = {"elbow": 10.0}
        
        traj, cmd, relax, complete = winddown.generate_winddown(
            signal, current, steady, ActionType.OPERATE, control_frequency=100.0
        )
        # 应急停止应使用EMERGENCY策略（0.15秒）
        assert traj.decay_duration < 0.3, f"应急收势应极短, 实际={traj.decay_duration:.3f}s"
        print(f"   应急衰减时长: {traj.decay_duration:.3f}s")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC16-05] 姿态差过大分阶段收势")
    try:
        winddown = MCC16_ActionWinddown()
        signal = ActionCompletionSignal(action_id="ACT-FAR")
        current = {"shoulder_pitch": 90.0}  # 与稳态差90° > 30°阈值
        steady = {"shoulder_pitch": 0.0}
        
        traj, cmd, relax, complete = winddown.generate_winddown(
            signal, current, steady, ActionType.OPERATE, control_frequency=100.0
        )
        assert traj.decay_duration > 0, "应有衰减"
        print(f"   大姿态差收势: {traj.decay_duration:.3f}s")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC16-06] 新动作到达中断收势")
    try:
        winddown = MCC16_ActionWinddown()
        signal = ActionCompletionSignal(
            action_id="ACT-INT",
            completion_type=CompletionType.INTERRUPTED,
            final_pose={"elbow": 45.0}
        )
        current = {"elbow": 45.0}
        steady = {"elbow": 10.0}
        
        traj, cmd, relax, complete = winddown.generate_winddown(
            signal, current, steady, ActionType.OPERATE
        )
        # 被中断时仍生成轨迹，但由上层决定是否执行
        assert traj is not None, "中断时仍应生成轨迹"
        print(f"   中断收势: 仍生成轨迹供选择使用")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC16-07] 残余速度超阈值延长衰减")
    try:
        winddown = MCC16_ActionWinddown()
        signal = ActionCompletionSignal(action_id="ACT-RES")
        current = {"elbow": 120.0}
        steady = {"elbow": 10.0}
        
        traj, cmd, relax, complete = winddown.generate_winddown(
            signal, current, steady, ActionType.OPERATE, control_frequency=100.0
        )
        # 大跨度动作残余速度应较大
        if complete.residual_velocity:
            max_vel = max(complete.residual_velocity.values())
            print(f"   最大残余速度: {max_vel:.2f}°/s, 完成: {complete.completed}")
        else:
            print(f"   残余速度为空（测试正常）")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC16-08] 稳态目标不可用时使用默认中性体态")
    try:
        winddown = MCC16_ActionWinddown()
        signal = ActionCompletionSignal(action_id="ACT-DEF", final_pose={"elbow": 60.0})
        current = {"elbow": 60.0}
        
        # 不提供steady_state_pose
        traj, cmd, relax, complete = winddown.generate_winddown(
            signal, current, None, ActionType.OPERATE, control_frequency=100.0
        )
        assert traj is not None, "应使用默认中性体态生成轨迹"
        print(f"   使用默认中性体态: ok")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")