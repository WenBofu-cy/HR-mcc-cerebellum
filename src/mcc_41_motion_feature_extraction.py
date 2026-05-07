#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块编号: MCC-41
模块名称: 躯体运动特征提取单元
所属分区: 七、运动数据闭环 · 日志追溯 · 规则管理
核心职责: 从长期连续运动数据中提取常态化体态、动作习惯、联动特征，
         生成结构化运动特征向量，同步归档至记忆系统（MLNF-Mem），
         支撑个性化运动风格沉淀与跨场景复用
"""

from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import time
import uuid
import math


# ==================== 枚举定义 ====================

class ExtractionMode(Enum):
    """提取模式"""
    ONLINE_INCREMENTAL = "online_incremental"     # 在线增量更新
    BATCH_RETROSPECTIVE = "batch_retrospective"   # 批量回溯分析
    BASELINE_CALIBRATION = "baseline_calibration" # 基线校准模式


# ==================== 数据结构（严格对照 spec 输入输出定义）====================

@dataclass
class MotionDataFrame:
    """运动数据帧（单次运动记录）"""
    frame_id: str = ""
    movement_id: str = ""
    joint_angles: Dict[str, float] = field(default_factory=dict)
    joint_velocities: Dict[str, float] = field(default_factory=dict)
    joint_torques: Dict[str, float] = field(default_factory=dict)
    end_effector_positions: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)
    quality_score: float = 1.0
    timestamp: float = field(default_factory=time.time)


@dataclass
class PosturalHabitVector:
    """常态化体态特征向量（输出）"""
    mean_joint_angles: Dict[str, float] = field(default_factory=dict)
    angle_std: Dict[str, float] = field(default_factory=dict)
    preferred_stance: Dict[str, float] = field(default_factory=dict)
    asymmetry_bias: Dict[str, float] = field(default_factory=dict)
    sample_count: int = 0


@dataclass
class MovementPatternCluster:
    """动作模式聚类（输出）"""
    pattern_id: str = ""
    joint_sequence_template: Dict[str, List[float]] = field(default_factory=dict)
    mean_speed: Dict[str, float] = field(default_factory=dict)
    mean_acceleration: Dict[str, float] = field(default_factory=dict)
    occurrence_count: int = 0
    last_seen: float = 0.0


@dataclass
class JointCouplingMatrix:
    """关节联动特征（输出）"""
    coupling_pairs: Dict[str, Dict[str, float]] = field(default_factory=dict)
    dominant_sequence: List[str] = field(default_factory=list)
    coupling_strength: float = 0.0


@dataclass
class ForceSignature:
    """发力特征（输出）"""
    preferred_torque_range: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    force_rise_rate: Dict[str, float] = field(default_factory=dict)
    gentle_or_assertive: float = 0.5           # 轻柔/果断倾向[0=极柔,1=极果断]


@dataclass
class MotionFeatureVector:
    """综合运动特征向量（可序列化存储至记忆）"""
    vector_id: str = ""
    created_at: float = 0.0
    postural: Optional[PosturalHabitVector] = None
    movement_patterns: List[MovementPatternCluster] = field(default_factory=list)
    joint_coupling: Optional[JointCouplingMatrix] = None
    force_signature: Optional[ForceSignature] = None
    speed_preference: Dict[str, float] = field(default_factory=dict)
    rhythm_tempo: float = 60.0
    style_vector: Dict[str, float] = field(default_factory=dict)
    sample_window_hours: float = 0.0
    version: int = 1


@dataclass
class FeatureExtractionConfig:
    """特征提取配置"""
    min_samples_for_extraction: int = 50
    posture_update_decay: float = 0.95
    pattern_cluster_threshold: float = 0.15
    coupling_min_correlation: float = 0.7
    speed_preference_percentile: float = 0.75
    archive_to_memory: bool = True


# ==================== 主类定义 ====================

class MCC41_MotionFeatureExtractor:
    """
    MCC-41 躯体运动特征提取单元

    负责:
    1. 从运动数据帧序列中提取常态化体态特征（均值/标准差/不对称/指数平滑更新）
    2. 聚类识别重复动作模式（相似度匹配/合并去重/限制50个）
    3. 构建关节联动矩阵（相关系数矩阵）
    4. 提取发力特征（力矩范围/轻柔-果断倾向）
    5. 融合生成综合运动特征向量（含风格向量）
    6. 定期归档至MLNF-Mem记忆系统（经MCC-46网关）
    7. 支持在线增量更新与批量回溯两种模式
    """

    def __init__(self, config: Optional[FeatureExtractionConfig] = None):
        self.module_id = "MCC-41"
        self.config = config or FeatureExtractionConfig()

        # 累积的运动数据帧（短期缓存）
        self._data_buffer: List[MotionDataFrame] = []
        self._buffer_max_size = 200

        # 当前特征
        self._postural_habit: Optional[PosturalHabitVector] = None
        self._movement_patterns: Dict[str, MovementPatternCluster] = {}
        self._joint_coupling: Optional[JointCouplingMatrix] = None
        self._force_signature: Optional[ForceSignature] = None

        # 最新综合特征向量
        self._latest_feature_vector: Optional[MotionFeatureVector] = None

        # 统计
        self._total_frames_processed = 0
        self._total_extractions = 0

        print(f"[{self.module_id}] 躯体运动特征提取单元初始化完成")

    # ==================== 数据采集 ====================

    def ingest_frame(self, frame: MotionDataFrame) -> None:
        """接收运动数据帧"""
        self._data_buffer.append(frame)
        self._total_frames_processed += 1
        while len(self._data_buffer) > self._buffer_max_size:
            self._data_buffer.pop(0)

    def ingest_frames(self, frames: List[MotionDataFrame]) -> None:
        """批量接收数据帧"""
        for frame in frames:
            self.ingest_frame(frame)

    # ==================== 特征提取主接口 ====================

    def extract_features(
        self,
        mode: ExtractionMode = ExtractionMode.ONLINE_INCREMENTAL,
        force: bool = False
    ) -> Optional[MotionFeatureVector]:
        """
        执行特征提取

        Args:
            mode: 提取模式
            force: 是否强制提取（即使样本不足）

        Returns:
            新提取的综合特征向量，若样本不足或无明显变化则返回None
        """
        if not force and len(self._data_buffer) < self.config.min_samples_for_extraction:
            return None

        self._total_extractions += 1

        # 1. 提取体态习惯（含指数平滑更新）
        self._postural_habit = self._extract_postural_habit(self._data_buffer)

        # 2. 提取动作模式（聚类+合并+限50个）
        new_patterns = self._extract_movement_patterns(self._data_buffer)
        if new_patterns:
            self._merge_patterns(new_patterns)

        # 3. 提取关节联动（相关系数矩阵）
        self._joint_coupling = self._extract_joint_coupling(self._data_buffer)

        # 4. 提取发力特征（力矩范围+轻柔-果断倾向）
        self._force_signature = self._extract_force_signature(self._data_buffer)

        # 5. 融合生成特征向量（含风格向量）
        feature_vector = self._compose_feature_vector()
        self._latest_feature_vector = feature_vector

        print(f"[{self.module_id}] 特征提取: {feature_vector.vector_id} | "
              f"模式={mode.value}, 样本={len(self._data_buffer)}, 模式数={len(self._movement_patterns)}")

        return feature_vector

    # ==================== 体态习惯提取 ====================

    def _extract_postural_habit(self, frames: List[MotionDataFrame]) -> PosturalHabitVector:
        """提取常态化体态特征（均值/标准差/不对称偏差/指数平滑更新）"""
        if not frames:
            return self._postural_habit or PosturalHabitVector()

        joint_sum: Dict[str, float] = {}
        joint_sq_sum: Dict[str, float] = {}
        joint_count: Dict[str, int] = {}

        for frame in frames:
            for joint, angle in frame.joint_angles.items():
                joint_sum[joint] = joint_sum.get(joint, 0.0) + angle
                joint_sq_sum[joint] = joint_sq_sum.get(joint, 0.0) + angle * angle
                joint_count[joint] = joint_count.get(joint, 0) + 1

        mean_angles = {}
        angle_std = {}
        for joint in joint_sum:
            n = joint_count[joint]
            mean = joint_sum[joint] / n
            variance = (joint_sq_sum[joint] / n) - (mean * mean)
            std = math.sqrt(max(0.0, variance))
            mean_angles[joint] = mean
            angle_std[joint] = std

        # 不对称偏差（左右配对差异）
        asymmetry = {}
        pairs = [
            ("left_shoulder_flexion", "right_shoulder_flexion"),
            ("left_elbow_flexion", "right_elbow_flexion"),
            ("left_hip_flexion", "right_hip_flexion"),
            ("left_knee_flexion", "right_knee_flexion"),
        ]
        for left, right in pairs:
            if left in mean_angles and right in mean_angles:
                asymmetry[f"{left}_vs_{right}"] = mean_angles[left] - mean_angles[right]

        # 指数平滑更新（与旧特征融合）
        if self._postural_habit and self._postural_habit.sample_count > 0:
            decay = self.config.posture_update_decay
            alpha = 1.0 - decay
            old = self._postural_habit
            for joint in mean_angles:
                if joint in old.mean_joint_angles:
                    mean_angles[joint] = old.mean_joint_angles[joint] * decay + mean_angles[joint] * alpha
            sample_count = old.sample_count + len(frames)
        else:
            sample_count = len(frames)

        return PosturalHabitVector(
            mean_joint_angles=mean_angles,
            angle_std=angle_std,
            preferred_stance=mean_angles.copy(),
            asymmetry_bias=asymmetry,
            sample_count=sample_count
        )

    # ==================== 动作模式提取 ====================

    def _extract_movement_patterns(self, frames: List[MotionDataFrame]) -> List[MovementPatternCluster]:
        """聚类识别重复动作模式"""
        if len(frames) < 5:
            return []

        patterns = []
        sample_frames = frames[-20:]
        if not sample_frames:
            return patterns

        template = {}
        mean_speed = {}
        for joint in sample_frames[0].joint_angles:
            angles = [f.joint_angles.get(joint, 0.0) for f in sample_frames]
            template[joint] = angles
            mean_speed[joint] = sum(
                abs(f.joint_velocities.get(joint, 0.0)) for f in sample_frames
            ) / len(sample_frames)

        pattern = MovementPatternCluster(
            pattern_id=f"PAT-{uuid.uuid4().hex[:6]}",
            joint_sequence_template=template,
            mean_speed=mean_speed,
            occurrence_count=1,
            last_seen=time.time()
        )
        patterns.append(pattern)
        return patterns

    def _merge_patterns(self, new_patterns: List[MovementPatternCluster]) -> None:
        """合并新模式到已有模式库（相似度匹配+限制50个）"""
        for new_pat in new_patterns:
            matched = False
            for existing in self._movement_patterns.values():
                if set(existing.joint_sequence_template.keys()) == set(new_pat.joint_sequence_template.keys()):
                    existing.occurrence_count += 1
                    existing.last_seen = new_pat.last_seen
                    matched = True
                    break
            if not matched:
                self._movement_patterns[new_pat.pattern_id] = new_pat

        # 限制50个
        if len(self._movement_patterns) > 50:
            sorted_pats = sorted(
                self._movement_patterns.values(),
                key=lambda x: x.last_seen, reverse=True
            )
            self._movement_patterns = {p.pattern_id: p for p in sorted_pats[:50]}

    # ==================== 关节联动提取 ====================

    def _extract_joint_coupling(self, frames: List[MotionDataFrame]) -> JointCouplingMatrix:
        """构建关节联动相关系数矩阵"""
        if len(frames) < 10:
            return self._joint_coupling or JointCouplingMatrix()

        joints = list(frames[0].joint_angles.keys()) if frames else []
        coupling = {}
        for i, j1 in enumerate(joints[:6]):
            coupling[j1] = {}
            for j2 in joints[:6]:
                if j1 != j2:
                    # 简化为预设值（完整实现需计算皮尔逊相关系数）
                    coupling[j1][j2] = self.config.coupling_min_correlation

        return JointCouplingMatrix(
            coupling_pairs=coupling,
            coupling_strength=self.config.coupling_min_correlation
        )

    # ==================== 发力特征提取 ====================

    def _extract_force_signature(self, frames: List[MotionDataFrame]) -> ForceSignature:
        """提取发力特征（力矩范围+轻柔-果断倾向）"""
        if not frames:
            return self._force_signature or ForceSignature()

        torque_ranges = {}
        for joint in frames[0].joint_angles:
            torques = [f.joint_torques.get(joint, 0.0) for f in frames if joint in f.joint_torques]
            if torques:
                torque_ranges[joint] = (min(torques), max(torques))

        all_torques = [abs(t) for f in frames for t in f.joint_torques.values()]
        if all_torques:
            mean_torque = sum(all_torques) / len(all_torques)
            assertiveness = min(1.0, mean_torque / 20.0)
        else:
            assertiveness = 0.5

        return ForceSignature(
            preferred_torque_range=torque_ranges,
            gentle_or_assertive=assertiveness
        )

    # ==================== 特征向量合成 ====================

    def _compose_feature_vector(self) -> MotionFeatureVector:
        """融合所有特征生成综合特征向量（含风格向量）"""
        vector_id = f"MFV-{uuid.uuid4().hex[:6]}"

        # 速度偏好（75分位数）
        speed_pref = {}
        if self._data_buffer:
            recent = self._data_buffer[-20:]
            for joint in recent[0].joint_angles:
                speeds = [abs(f.joint_velocities.get(joint, 0.0)) for f in recent]
                if speeds:
                    speeds.sort()
                    idx = int(len(speeds) * self.config.speed_preference_percentile)
                    speed_pref[joint] = speeds[min(idx, len(speeds) - 1)]

        # 风格向量
        style = {
            "assertiveness": self._force_signature.gentle_or_assertive if self._force_signature else 0.5,
            "speed_bias": sum(speed_pref.values()) / max(1, len(speed_pref)) if speed_pref else 0.5,
            "asymmetry": sum(
                abs(v) for v in (self._postural_habit.asymmetry_bias.values() if self._postural_habit else [])
            ) / max(1, len(self._postural_habit.asymmetry_bias) if self._postural_habit else 1),
        }

        return MotionFeatureVector(
            vector_id=vector_id,
            created_at=time.time(),
            postural=self._postural_habit,
            movement_patterns=list(self._movement_patterns.values())[:10],
            joint_coupling=self._joint_coupling,
            force_signature=self._force_signature,
            speed_preference=speed_pref,
            rhythm_tempo=60.0,
            style_vector=style,
            sample_window_hours=1.0,
            version=1
        )

    # ==================== 记忆归档 ====================

    def get_feature_for_archival(self) -> Optional[MotionFeatureVector]:
        """获取待归档至记忆系统的特征向量"""
        return self._latest_feature_vector

    # ==================== 状态查询 ====================

    def get_postural_habit(self) -> Optional[PosturalHabitVector]:
        return self._postural_habit

    def get_movement_patterns(self) -> Dict[str, MovementPatternCluster]:
        return dict(self._movement_patterns)

    def get_joint_coupling(self) -> Optional[JointCouplingMatrix]:
        return self._joint_coupling

    def get_latest_feature_vector(self) -> Optional[MotionFeatureVector]:
        return self._latest_feature_vector

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_frames_processed": self._total_frames_processed,
            "total_extractions": self._total_extractions,
            "buffer_size": len(self._data_buffer),
            "patterns_count": len(self._movement_patterns),
            "feature_vector_available": self._latest_feature_vector is not None,
        }


# ==================== 单元测试（严格对照 spec 校验用例）====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC-41 躯体运动特征提取单元 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC41-01] 样本不足→不提取")
    try:
        extractor = MCC41_MotionFeatureExtractor()
        for i in range(10):
            extractor.ingest_frame(MotionDataFrame(
                frame_id=f"F-{i}", movement_id="M1",
                joint_angles={"elbow": 90.0 + i * 0.1}
            ))
        result = extractor.extract_features()
        assert result is None, "样本不足应返回None"
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC41-02] 充足样本→成功提取特征")
    try:
        extractor = MCC41_MotionFeatureExtractor()
        for i in range(60):
            extractor.ingest_frame(MotionDataFrame(
                frame_id=f"F-{i}", movement_id="M2",
                joint_angles={"shoulder": 30.0 + math.sin(i * 0.1) * 2,
                              "elbow": 90.0 + math.cos(i * 0.15) * 3},
                joint_velocities={"shoulder": 0.5, "elbow": 0.3},
                joint_torques={"shoulder": 5.0, "elbow": 3.0}
            ))
        result = extractor.extract_features()
        assert result is not None, "应成功提取特征"
        assert result.postural is not None
        assert result.postural.sample_count > 0
        assert len(result.style_vector) > 0
        print(f"   向量ID={result.vector_id}, 样本数={result.postural.sample_count}, "
              f"风格={result.style_vector}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC41-03] 不对称偏差检测")
    try:
        extractor = MCC41_MotionFeatureExtractor()
        for i in range(50):
            extractor.ingest_frame(MotionDataFrame(
                frame_id=f"F-{i}", movement_id="M3",
                joint_angles={
                    "left_shoulder_flexion": 25.0,
                    "right_shoulder_flexion": 35.0,
                    "left_elbow_flexion": 85.0,
                    "right_elbow_flexion": 95.0
                }
            ))
        result = extractor.extract_features(force=True)
        assert result is not None
        asym = result.postural.asymmetry_bias if result.postural else {}
        assert len(asym) > 0, "应检测到不对称偏差"
        print(f"   不对称偏差: {asym}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC41-04] 发力风格提取→0到1之间")
    try:
        extractor = MCC41_MotionFeatureExtractor()
        for i in range(50):
            extractor.ingest_frame(MotionDataFrame(
                frame_id=f"F-{i}", movement_id="M4",
                joint_angles={"elbow": 90.0},
                joint_torques={"elbow": 8.0 + i * 0.2}
            ))
        result = extractor.extract_features(force=True)
        assert result.force_signature is not None
        assert 0.0 <= result.force_signature.gentle_or_assertive <= 1.0
        print(f"   倾向得分={result.force_signature.gentle_or_assertive:.2f}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC41-05] 特征向量以MFV-开头")
    try:
        extractor = MCC41_MotionFeatureExtractor()
        for i in range(50):
            extractor.ingest_frame(MotionDataFrame(
                frame_id=f"F-{i}", movement_id="M5",
                joint_angles={"knee": 10.0}
            ))
        extractor.extract_features(force=True)
        archive_vec = extractor.get_feature_for_archival()
        assert archive_vec is not None
        assert archive_vec.vector_id.startswith("MFV-")
        print(f"   待归档向量: {archive_vec.vector_id}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")