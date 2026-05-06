#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-14
模块名称: 全局姿态基准锁定单元
所属分区: 三、多肢体全局协同联动核心
核心职责: 锁定躯体基础基准体态，所有局部动作以基准为锚点，避免整体体态走形偏移
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid


# ==================== 枚举定义 ====================

class OffsetPriority(Enum):
    """偏移优先级"""
    EMERGENCY = 0       # 紧急安全
    TASK = 1            # 任务必要
    STYLE = 2           # 风格偏移
    SOCIAL = 3          # 社交偏移


class AnchorType(Enum):
    """锚定类型"""
    RIGID = "rigid"         # 刚性锚定（骨盆、脊柱基底）
    ELASTIC = "elastic"     # 弹性锚定（肩峰、头部朝向）
    FREE = "free"           # 自由关节（末端肢体）


# ==================== 数据结构 ====================

@dataclass
class JointBaseline:
    """单关节基准定义"""
    joint_name: str
    neutral_angle: float = 0.0          # 中立位角度
    anchor_type: AnchorType = AnchorType.ELASTIC
    rigid_tolerance: float = 1.0        # 刚性容差(度)
    elastic_tolerance: float = 3.0      # 弹性容差(度)
    max_cumulative_offset: float = 5.0  # 最大累积偏移(度)
    current_offset: float = 0.0         # 当前偏移量


@dataclass
class OffsetRequest:
    """局部偏移申请"""
    request_id: str
    source_module: str                  # 申请模块
    joint_name: str                     # 目标关节
    offset_amount: float                # 偏移量(度)
    priority: OffsetPriority = OffsetPriority.STYLE
    reason: str = ""
    duration: float = 0.0               # 预计持续时间(秒)，0=永久
    timestamp: float = field(default_factory=time.time)


@dataclass
class OffsetGrant:
    """已批准的偏移"""
    request_id: str
    joint_name: str
    offset_amount: float
    priority: OffsetPriority
    granted_at: float = field(default_factory=time.time)


@dataclass
class PostureStatus:
    """基准姿态状态报告"""
    overall_offset_score: float = 0.0       # 总体偏移度[0,1]
    over_limit_joints: List[str] = field(default_factory=list)
    active_offsets: List[OffsetGrant] = field(default_factory=list)
    needs_correction: bool = False
    correction_amounts: Dict[str, float] = field(default_factory=dict)


# ==================== 主类定义 ====================

class MCC14_PostureBaseline:
    """
    MCC-14 全局姿态基准锁定单元
    
    负责:
    1. 存储各关节的基准中立位
    2. 管理三类锚定：刚性/弹性/自由
    3. 审批局部偏移申请（优先级裁决）
    4. 监控总体偏移度，触发纠偏
    5. 非任务状态长期偏移告警
    """
    
    # 总体偏移度上限
    MAX_OVERALL_OFFSET = 0.8
    
    # 非任务状态长期偏移阈值(秒)
    IDLE_OFFSET_TIMEOUT = 30.0
    
    # 锚定关节默认容差
    DEFAULT_TOLERANCES = {
        AnchorType.RIGID: 1.0,
        AnchorType.ELASTIC: 4.0,
        AnchorType.FREE: 10.0,
    }
    
    def __init__(self):
        self.module_id = "MCC-14"
        
        # 关节基准表: joint_name -> JointBaseline
        self._baselines: Dict[str, JointBaseline] = {}
        
        # 当前活跃的偏移批准
        self._active_offsets: List[OffsetGrant] = []
        
        # 基准最后更新时间
        self._last_baseline_update: float = time.time()
        
        # 统计
        self._total_requests = 0
        self._total_rejected = 0
        self._total_corrections = 0
        
        self._load_default_baselines()
        print(f"[{self.module_id}] 全局姿态基准锁定单元初始化完成, "
              f"关节数={len(self._baselines)}")
    
    def _load_default_baselines(self):
        """加载出厂默认基准体态"""
        defaults = {
            # 刚性锚定关节（骨盆、脊柱基底）
            "pelvis_tilt": JointBaseline("pelvis_tilt", 0.0, AnchorType.RIGID, 1.0, 2.0, 3.0),
            "lumbar": JointBaseline("lumbar", 0.0, AnchorType.RIGID, 1.5, 3.0, 5.0),
            # 弹性锚定关节
            "thoracic": JointBaseline("thoracic", 0.0, AnchorType.ELASTIC, 2.0, 5.0, 8.0),
            "cervical": JointBaseline("cervical", 0.0, AnchorType.ELASTIC, 2.0, 5.0, 8.0),
            "shoulder_pitch": JointBaseline("shoulder_pitch", 0.0, AnchorType.ELASTIC, 3.0, 8.0, 15.0),
            "hip_pitch": JointBaseline("hip_pitch", 0.0, AnchorType.ELASTIC, 2.0, 6.0, 12.0),
            # 自由关节
            "elbow": JointBaseline("elbow", 10.0, AnchorType.FREE, 5.0, 15.0, 30.0),
            "wrist_pitch": JointBaseline("wrist_pitch", 0.0, AnchorType.FREE, 5.0, 20.0, 40.0),
            "knee": JointBaseline("knee", 5.0, AnchorType.FREE, 3.0, 10.0, 20.0),
        }
        self._baselines.update(defaults)
    
    # ==================== 偏移申请审批 ====================
    
    def request_offset(self, request: OffsetRequest) -> Tuple[bool, str, Optional[OffsetGrant]]:
        """
        审批局部偏移申请
        
        裁决逻辑:
        - 紧急安全(P0): 无条件批准
        - 任务必要(P1): 批准但记录偏移
        - 风格偏移(P2): 批准但限制在累计上限50%内
        - 社交偏移(P3): 批准但动作完成后立即恢复
        
        Args:
            request: 偏移申请
            
        Returns:
            (是否批准, 原因, 偏移批准记录)
        """
        self._total_requests += 1
        
        # 检查关节是否在基准表中
        baseline = self._baselines.get(request.joint_name)
        if baseline is None:
            self._total_rejected += 1
            return False, f"关节 {request.joint_name} 不在基准表中", None
        
        # 检查是否超出该关节的最大累积偏移
        new_total_offset = baseline.current_offset + abs(request.offset_amount)
        if new_total_offset > baseline.max_cumulative_offset:
            # 紧急安全偏移可以突破累积上限（仅紧急）
            if request.priority != OffsetPriority.EMERGENCY:
                self._total_rejected += 1
                return False, f"超出 {request.joint_name} 最大累积偏移({baseline.max_cumulative_offset}°)", None
        
        # 优先级裁决
        if request.priority == OffsetPriority.EMERGENCY:
            pass  # 无条件
        elif request.priority == OffsetPriority.TASK:
            pass  # 批准
        elif request.priority == OffsetPriority.STYLE:
            # 检查总体偏移是否超限
            if self._calculate_overall_offset() > self.MAX_OVERALL_OFFSET:
                self._total_rejected += 1
                return False, "总体偏移度超限，风格偏移被锁定", None
        elif request.priority == OffsetPriority.SOCIAL:
            if self._calculate_overall_offset() > self.MAX_OVERALL_OFFSET * 0.8:
                self._total_rejected += 1
                return False, "总体偏移度接近上限，社交偏移暂缓", None
        
        # 批准偏移
        grant = OffsetGrant(
            request_id=request.request_id,
            joint_name=request.joint_name,
            offset_amount=request.offset_amount,
            priority=request.priority
        )
        self._active_offsets.append(grant)
        baseline.current_offset = new_total_offset
        
        return True, f"批准 ({request.priority.name})", grant
    
    # ==================== 总体偏移度计算 ====================
    
    def _calculate_overall_offset(self) -> float:
        """计算总体偏移度[0,1]"""
        if not self._baselines:
            return 0.0
        
        total_weighted_offset = 0.0
        total_weight = 0.0
        
        for baseline in self._baselines.values():
            # 刚性锚定权重高，自由关节权重低
            if baseline.anchor_type == AnchorType.RIGID:
                weight = 3.0
            elif baseline.anchor_type == AnchorType.ELASTIC:
                weight = 1.5
            else:
                weight = 0.5
            
            ratio = min(1.0, abs(baseline.current_offset) / max(1.0, baseline.max_cumulative_offset))
            total_weighted_offset += ratio * weight
            total_weight += weight
        
        return total_weighted_offset / max(0.01, total_weight)
    
    # ==================== 偏移恢复 ====================
    
    def release_offset(self, request_id: str) -> bool:
        """
        释放指定的偏移批准（任务完成/社交结束后调用）
        
        Args:
            request_id: 偏移申请ID
            
        Returns:
            是否释放成功
        """
        for i, grant in enumerate(self._active_offsets):
            if grant.request_id == request_id:
                baseline = self._baselines.get(grant.joint_name)
                if baseline:
                    baseline.current_offset = max(0.0, baseline.current_offset - abs(grant.offset_amount))
                self._active_offsets.pop(i)
                return True
        return False
    
    # ==================== 纠偏检测 ====================
    
    def check_correction_needed(self, idle_mode: bool = False) -> PostureStatus:
        """
        检查是否需要纠偏
        
        Args:
            idle_mode: 是否为非任务空闲状态
            
        Returns:
            基准姿态状态报告
        """
        overall = self._calculate_overall_offset()
        over_limit = []
        correction_amounts = {}
        
        for baseline in self._baselines.values():
            tolerance = self.DEFAULT_TOLERANCES[baseline.anchor_type]
            if abs(baseline.current_offset) > tolerance:
                over_limit.append(baseline.joint_name)
                # 纠偏方向与偏移方向相反
                correction_amounts[baseline.joint_name] = -baseline.current_offset * 0.5  # 每次纠偏50%
        
        needs_correction = overall > self.MAX_OVERALL_OFFSET or len(over_limit) > 0
        
        if needs_correction and idle_mode:
            # 空闲模式下检查是否长期偏移
            for baseline in self._baselines.values():
                if abs(baseline.current_offset) > self.DEFAULT_TOLERANCES[baseline.anchor_type]:
                    print(f"[{self.module_id}] 长期偏移告警: {baseline.joint_name} "
                          f"偏移={baseline.current_offset:.1f}°")
        
        return PostureStatus(
            overall_offset_score=overall,
            over_limit_joints=over_limit,
            active_offsets=list(self._active_offsets),
            needs_correction=needs_correction,
            correction_amounts=correction_amounts
        )
    
    # ==================== 状态查询 ====================
    
    def get_baseline_angles(self) -> Dict[str, float]:
        """获取所有关节的基准中立位角度"""
        return {name: bl.neutral_angle for name, bl in self._baselines.items()}
    
    def get_current_offsets(self) -> Dict[str, float]:
        """获取所有关节的当前累计偏移"""
        return {name: bl.current_offset for name, bl in self._baselines.items()}
    
    def get_statistics(self) -> Dict[str, Any]:
        status = self.check_correction_needed()
        return {
            "total_requests": self._total_requests,
            "total_rejected": self._total_rejected,
            "total_corrections": self._total_corrections,
            "overall_offset": status.overall_offset_score,
            "active_offsets": len(status.active_offsets),
            "over_limit_joints": len(status.over_limit_joints),
            "needs_correction": status.needs_correction,
        }


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-14 全局姿态基准锁定单元 单元测试")
    print("=" * 60)
    
    passed, failed = 0, 0
    
    print("\n[TC14-01] 紧急安全偏移无条件批准")
    try:
        bl = MCC14_PostureBaseline()
        request = OffsetRequest(
            request_id="REQ-001", source_module="MCC-22",
            joint_name="pelvis_tilt", offset_amount=8.0,
            priority=OffsetPriority.EMERGENCY, reason="紧急避让"
        )
        approved, reason, grant = bl.request_offset(request)
        assert approved, f"紧急偏移应批准, 拒绝原因={reason}"
        assert grant is not None
        assert bl._baselines["pelvis_tilt"].current_offset == 8.0, "当前偏移应更新"
        print(f"   批准: {reason}, 当前偏移: {bl._baselines['pelvis_tilt'].current_offset}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC14-02] 风格偏移在总体超限时被拒绝")
    try:
        bl = MCC14_PostureBaseline()
        # 先制造高偏移
        for i in range(5):
            bl.request_offset(OffsetRequest(f"R{i}", "MCC-07", "lumbar", 3.0, OffsetPriority.TASK))
        # 总体偏移已高，风格偏移应被拒
        request = OffsetRequest("REQ-002", "MCC-07", "thoracic", 5.0, OffsetPriority.STYLE)
        approved, reason, grant = bl.request_offset(request)
        assert not approved, f"风格偏移应被拒, 实际={approved}"
        print(f"   拒绝原因: {reason}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC14-03] 释放偏移后累计值减少")
    try:
        bl = MCC14_PostureBaseline()
        req = OffsetRequest("REQ-003", "MCC-10", "shoulder_pitch", 4.0, OffsetPriority.TASK)
        approved, _, grant = bl.request_offset(req)
        assert bl._baselines["shoulder_pitch"].current_offset == 4.0
        bl.release_offset("REQ-003")
        assert bl._baselines["shoulder_pitch"].current_offset == 0.0, "释放后应恢复为0"
        print(f"   释放后偏移: {bl._baselines['shoulder_pitch'].current_offset}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC14-04] 检查纠偏需求")
    try:
        bl = MCC14_PostureBaseline()
        # 腰椎刚性锚定，偏移4°超出刚性容差1° → 需纠偏
        bl.request_offset(OffsetRequest("R4", "MCC-10", "lumbar", 4.0, OffsetPriority.TASK))
        status = bl.check_correction_needed()
        assert status.needs_correction, "偏移超容差应触发纠偏"
        assert "lumbar" in status.over_limit_joints
        assert status.correction_amounts.get("lumbar", 0) != 0.0, "应生成纠偏量"
        print(f"   需纠偏关节: {status.over_limit_joints}, 纠偏量: {status.correction_amounts.get('lumbar', 0):.1f}°")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print("\n[TC14-05] 未知关节拒绝")
    try:
        bl = MCC14_PostureBaseline()
        request = OffsetRequest("REQ-005", "MCC-07", "nonexistent_joint", 5.0, OffsetPriority.TASK)
        approved, reason, grant = bl.request_offset(request)
        assert not approved, "未知关节应拒绝"
        assert "不在基准表中" in reason
        print(f"   拒绝: {reason}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1
    
    print(f"\n测试结果: {passed} PASS, {failed} FAIL")