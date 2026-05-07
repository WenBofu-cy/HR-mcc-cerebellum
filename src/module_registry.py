#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MCC 运动小脑 模块注册表 - 54模块统一索引
对标 MLNF-Mem 的 module_registry.py 结构
"""

from typing import Dict, Optional

# 54个模块注册表
# key: 两位数字符串编号
# value: (中文名称, 文件名, 类名)
MODULE_REGISTRY: Dict[str, tuple] = {
    # 一、小脑顶层总控中枢（01-03）
    "01": ("小脑总控调度核心", "mcc_01_core_scheduler", "MCC01_CoreScheduler"),
    "02": ("运动生理边界闸门", "mcc_02_physiological_gate", "MCC02_PhysiologicalGate"),
    "03": ("全身运动状态归集中心", "mcc_03_state_collector", "MCC03_StateCollector"),

    # 二、ECC意图接收·运动意图转化层（04-08）
    "04": ("运动意图标准化适配单元", "mcc_04_intent_adapter", "MCC04_IntentAdapter"),
    "05": ("复合动作时序拆解单元", "mcc_05_sequence_decomposer", "MCC05_SequenceDecomposer"),
    "06": ("运动节奏与韵律统筹单元", "mcc_06_rhythm_coordinator", "MCC06_RhythmCoordinator"),
    "07": ("躯体运动风格调和单元", "mcc_07_style_harmonizer", "MCC07_StyleHarmonizer"),
    "08": ("姿态过渡融合渐变单元", "mcc_08_transition_blender", "MCC08_TransitionBlender"),

    # 三、多肢体全局协同联动核心（09-16）
    "09": ("双侧肢体对称协同单元", "mcc_09_bilateral_sync", "MCC09_BilateralSync"),
    "10": ("躯干四肢整体联动单元", "mcc_10_trunk_limb_linkage", "MCC10_TrunkLimbLinkage"),
    "11": ("精细肢体微协同单元", "mcc_11_fine_coordination", "MCC11_FineCoordination"),
    "12": ("肢体动作冲突消解单元", "mcc_12_conflict_resolver", "MCC12_ConflictResolver"),
    "13": ("多关节联动约束单元", "mcc_13_joint_constraint", "MCC13_JointConstraint"),
    "14": ("全局姿态基准锁定单元", "mcc_14_posture_baseline", "MCC14_PostureBaseline"),
    "15": ("肢体主辅动态分配单元", "mcc_15_limb_role_assigner", "MCC15_LimbRoleAssigner"),
    "16": ("动作平稳收敛收尾单元", "mcc_16_motion_settle", "MCC16_MotionSettle"),

    # 四、全身重心·平衡·稳态控制集群（17-24）
    "17": ("实时全身重心测算单元", "mcc_17_cog_estimator", "MCC17_COGEstimator"),
    "18": ("静态稳态维持单元", "mcc_18_static_stability", "MCC18_StaticStability"),
    "19": ("动态运动平衡调控单元", "mcc_19_dynamic_balance", "MCC19_DynamicBalance"),
    "20": ("地形环境姿态自适应单元", "mcc_20_terrain_adapter", "MCC20_TerrainAdapter"),
    "21": ("外部扰动抗干扰单元", "mcc_21_disturbance_rejection", "MCC21_DisturbanceRejection"),
    "22": ("平衡临界阈值保护单元", "mcc_22_balance_critical", "MCC22_BalanceCritical"),
    "23": ("全身肢体张力均衡单元", "mcc_23_tension_balance", "MCC23_TensionBalance"),
    "24": ("稳态记忆联动复用单元", "mcc_24_steady_state_memory", "MCC24_SteadyStateMemory"),

    # 五、运动轨迹平滑·生物惯性·上层姿态纠偏（25-32）
    "25": ("全身姿态插值生成单元", "mcc_25_pose_interpolation", "MCC25_PoseInterpolation"),
    "26": ("运动顺滑滤波抑制单元", "mcc_26_smooth_filter", "MCC26_SmoothFilter"),
    "27": ("运动姿态误差检测单元", "mcc_27_pose_error_detector", "MCC27_PoseErrorDetector"),
    "28": ("实时姿态闭环纠偏单元", "mcc_28_closed_loop_correction", "MCC28_ClosedLoopCorrection"),
    "29": ("生物运动惯性模拟单元", "mcc_29_inertia_simulator", "MCC29_InertiaSimulator"),
    "30": ("动作幅度自适应缩放单元", "mcc_30_amplitude_scaler", "MCC30_AmplitudeScaler"),
    "31": ("运动执行延迟补偿单元", "mcc_31_delay_compensator", "MCC31_DelayCompensator"),
    "32": ("长时序动作连贯性维持单元", "mcc_32_continuity", "MCC32_Continuity"),

    # 六、躯体本能反射·应激避险·自我保护（33-38）
    "33": ("躯体条件反射触发单元", "mcc_33_reflex", "MCC33_ReflexTrigger"),
    "34": ("快速避险协同协调单元", "mcc_34_rapid_avoidance", "MCC34_RapidAvoidance"),
    "35": ("不适体态自动规避单元", "mcc_35_discomfort_avoidance", "MCC35_DiscomfortAvoidance"),
    "36": ("异常姿态自动回弹单元", "mcc_36_abnormal_posture_rebound", "MCC36_AbnormalPostureRebound"),
    "37": ("近距离肢体防撞避让单元", "mcc_37_proximity_limb_avoidance", "MCC37_ProximityLimbAvoidance"),
    "38": ("反射动作平稳收敛单元", "mcc_38_reflex_settle", "MCC38_ReflexSettle"),

    # 七、运动数据闭环·日志追溯·规则管理（39-46）
    "39": ("运动执行闭环反馈单元", "mcc_39_execution_feedback", "MCC39_ExecutionFeedback"),
    "40": ("生物运动质量评估单元", "mcc_40_quality_evaluation", "MCC40_QualityEvaluation"),
    "41": ("躯体运动特征提取单元", "mcc_41_motion_feature_extraction", "MCC41_MotionFeatureExtraction"),
    "42": ("小脑内部变更日志单元", "mcc_42_log_unit", "MCC42_CerebellumLogger"),
    "43": ("非正常运动状态识别单元", "mcc_43_abnormal_motion", "MCC43_AbnormalMotionDetector"),
    "44": ("轻度运动自愈调节单元", "mcc_44_self_healing", "MCC44_SelfHealingController"),
    "45": ("小脑全局规则配置单元", "mcc_45_global_rules", "MCC45_GlobalRuleConfig"),
    "46": ("记忆交互专属网关", "mcc_46_memory_gateway", "MCC46_MemoryGateway"),

    # 八、小脑外圈·独立外挂扩展隔离区（47-54）
    "47": ("高阶复杂运动技能库", "mcc_47_skill_library", "MCC47_SkillLibrary"),
    "48": ("先天躯体本能模板库", "mcc_48_innate_templates", "MCC48_InnateTemplateLibrary"),
    "49": ("场景专属姿态模板库", "mcc_49_scene_posture_library", "MCC49_ScenePostureLibrary"),
    "50": ("高危姿态永久规避库", "mcc_50_dangerous_posture_blacklist", "MCC50_DangerousPostureBlacklist"),
    "51": ("情绪联动姿态库", "mcc_51_emotion_posture_library", "MCC51_EmotionPostureLibrary"),
    "52": ("个性化步态特征库", "mcc_52_gait_library", "MCC52_GaitLibrary"),
    "53": ("休息舒缓体态库", "mcc_53_rest_posture_library", "MCC53_RestPostureLibrary"),
    "54": ("躯体基础校准参数库", "mcc_54_calibration_library", "MCC54_CalibrationLibrary"),
}

# 分区定义
MODULE_PARTITIONS = {
    "一、总控中枢": ("01", "03"),
    "二、意图转化": ("04", "08"),
    "三、协同联动": ("09", "16"),
    "四、重心平衡": ("17", "24"),
    "五、轨迹平滑": ("25", "32"),
    "六、本能反射": ("33", "38"),
    "七、数据闭环": ("39", "46"),
    "八、外挂扩展": ("47", "54"),
}


def get_module_info(module_id: str) -> Optional[tuple]:
    """获取模块信息：(中文名称, 文件名, 类名)"""
    return MODULE_REGISTRY.get(module_id)


def list_all_modules() -> list:
    """列出所有模块编号"""
    return sorted(MODULE_REGISTRY.keys())


def get_module_count() -> int:
    """获取模块总数"""
    return len(MODULE_REGISTRY)


def list_by_partition(partition: str) -> list:
    """按分区列出模块编号"""
    if partition in MODULE_PARTITIONS:
        start, end = MODULE_PARTITIONS[partition]
        return [str(i).zfill(2) for i in range(int(start), int(end) + 1)]
    return []


def is_external_module(module_id: str) -> bool:
    """判断是否为外挂扩展区模块（47-54）"""
    return "47" <= module_id <= "54"


# ==================== 单元测试 ====================

if __name__ == "__main__":
    print("=" * 60)
    print("MCC 模块注册表 单元测试")
    print("=" * 60)

    passed, failed = 0, 0

    print("\n[TC-REG-01] 注册表应包含54个模块")
    try:
        assert get_module_count() == 54, f"应为54个模块，实际={get_module_count()}"
        print(f"   ✅ PASS（{get_module_count()}个模块）")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC-REG-02] 查询具体模块信息")
    try:
        info = get_module_info("01")
        assert info is not None
        assert info[0] == "小脑总控调度核心"
        print(f"   模块01: {info[0]} → {info[1]}.{info[2]}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC-REG-03] 按分区列出模块")
    try:
        reflex_modules = list_by_partition("六、本能反射")
        assert len(reflex_modules) == 6  # 33-38
        print(f"   本能反射分区: {reflex_modules}")
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print("\n[TC-REG-04] 判断外挂扩展区模块")
    try:
        assert is_external_module("47") is True
        assert is_external_module("54") is True
        assert is_external_module("01") is False
        assert is_external_module("46") is False
        print("   ✅ PASS")
        passed += 1
    except Exception as e:
        print(f"   ❌ FAIL: {e}")
        failed += 1

    print(f"\n测试结果: {passed} PASS, {failed} FAIL")