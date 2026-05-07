# HR-mcc-cerebellum · MCC 运动小脑

**生物级运动协调中枢**，54 模块 | 8 个分区 | 上层生命体运动控制。

负责肢体协同、平衡稳态、动作节奏、生物反射与运动风格。


## 1. 这是什么？

MCC 运动小脑是 EM-Core 的运动执行中枢。接收 ECC 下发的行为意图，转化为全身协同运动指令，同时处理平衡维持、本能反射、轨迹平滑等实时运动控制。

查看全部模块说明：[spec/README.md](spec/README.md)

MCC 不包含底层硬件控制。逆运动学、PID、电机驱动、硬件限位全部由硬件厂商独立承接。MCC 唯一下行输出是 "目标关节角度 + 上层力矩约束参数"。


## 2. 核心特性

- **八个功能分区**：总控中枢 → 意图转化 → 协同联动 → 重心平衡 → 轨迹平滑 → 本能反射 → 数据闭环 → 外挂扩展
- **本能反射链**：MCC-33 到 MCC-38 构成完整反射弧，不经过 ECC
- **生物运动质感**：轨迹平滑、惯性模拟、姿态渐变、节奏韵律
- **记忆交互网关**：MCC-46 是唯一记忆接口，只读运动习惯，只写特征向量


## 3. 仓库目录

```
HR-mcc-cerebellum/
├── README.md
├── DISCLAIMER.md
├── spec/
│   └── README.md
├── src/
│   ├── __init__.py
│   ├── bus.py
│   ├── module_registry.py
│   └── main.py
├── tests/
└── changelog/
```

- [spec/](spec/) — 54 个模块接口规格
- [spec/README.md](spec/README.md) — 模块分区总览
- [src/](src/) — 54 个模块代码骨架
- [bus.py](src/bus.py) — InternalBus + MCCBus
- [module_registry.py](src/module_registry.py) — 模块注册表
- [main.py](src/main.py) — 最小闭环入口


## 4. 快速开始

1. 阅读 [模块分区总览](spec/README.md) 了解 54 模块八个分区
2. 查看 [接口规格](spec/) 了解各模块输入输出
3. 运行 `python src/main.py` 体验最小闭环（接收意图→适配→执行→反馈→归档记忆）


## 5. 许可证与免责

采用 [CC BY 4.0](https://gitee.com/expanding-research/em-core-hr-spec/blob/master/LICENSE) 协议开源。使用前请阅读 [免责声明](DISCLAIMER.md)。