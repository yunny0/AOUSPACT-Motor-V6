# -*- coding: utf-8 -*-
"""
================================================================================
types.py - AOUSPACT Motor Controller 核心类型定义
================================================================================

模块说明:
    本模块定义了 AOUSPACT 电机控制系统中的核心数据类型,包括:
    - FPGA 状态枚举
    - FPGA 命令枚举
    - 电机配置数据类
    - FPGA 状态快照数据类
    - 状态名称映射字典

硬件对应:
    本模块严格对齐 bitfile: AOUSPACT_FPGA终端_motor_ANW7P0D4Vj0.lvbitx
    签名: 08EEC25615F17FFF23696B09DBEF9E62
    目标硬件: PCIe-7856 (Kintex-7)

寄存器映射 (用户寄存器: 6 Controls + 2 Indicators):
    Controls (主机 → FPGA):
        - MotorNum           I32    Switch When Pressed    电机脉冲总数
        - 停止               Bool   Latch When Released    停止触发(一次性)
        - Far        Near    Bool   Switch When Pressed    方向 True=Far
        - motor_fast?        Bool   Switch When Pressed    电机使能信号
        - X_steps_per_Period I32    Switch When Pressed    每周期步数
        - motor_period_us    I32    Switch When Pressed    步进周期(微秒)

    Indicators (FPGA → 主机):
        - stop？             Bool   Switch When Pressed    停止状态读回
        - 步数               I16   Switch When Pressed    步数计数器

注意事项:
    - 寄存器名称中的空格和特殊字符必须与 bitfile 完全一致
    - Bool 类型使用 Latch When Released 触发方式
    - I16 为有符号 16 位整数,范围 -32768 ~ 32767

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class FpgaState(IntEnum):
    """
    FPGA 运行状态枚举。

    状态说明:
        CLOSED   - FPGA 会话未打开,未连接硬件
        OPENED   - FPGA 已打开并就绪,可以配置参数
        RUNNING  - 电机正在运行过程中
        STOPPING - 正在执行停止操作
        FAULT    - 发生错误或故障
    """
    CLOSED = 0      # 未连接/已关闭
    OPENED = 1      # 已打开,可配置
    RUNNING = 2     # 电机运行中
    STOPPING = 3   # 正在停止
    FAULT = 4      # 故障状态


class FpgaCommand(IntEnum):
    """
    FPGA 控制命令枚举。

    命令说明:
        OPEN           - 打开 FPGA 会话连接
        CLOSE          - 关闭 FPGA 会话
        APPLY_CONFIG   - 应用配置参数到 FPGA
        START_MOTOR    - 启动电机运行
        STOP           - 正常停止电机
        EMERGENCY_STOP - 紧急停止电机
        CLEAR_FAULT    - 清除故障状态
        REFRESH_STATUS - 刷新状态 (保留)
    """
    OPEN = 0
    CLOSE = 1
    APPLY_CONFIG = 2
    START_MOTOR = 3
    STOP = 4
    EMERGENCY_STOP = 5
    CLEAR_FAULT = 6
    REFRESH_STATUS = 7


@dataclass
class MotorConfig:
    """
    电机配置数据类。

    属性说明:
        motor_num:         电机脉冲总数 (MotorNum)
                          控制电机总共需要输出的脉冲数
        direction_far:     运动方向 (Far··Near)
                          True = Far (远端), False = Near (近端)
        steps_per_period: 每周期步数 (X_steps_per_Period)
                          每个脉冲周期内要输出的步数
        motor_period_us:  步进周期 (motor_period_us)
                          相邻两步之间的时间间隔,单位微秒

    默认值:
        - 脉冲数: 300
        - 方向: Near (False)
        - 每周期步数: 32
        - 周期: 1000 微秒 (1毫秒)
    """
    motor_num: int = 300            # 电机脉冲总数
    direction_far: bool = False     # 方向: True=Far(远), False=Near(近)
    steps_per_period: int = 32      # 每周期步数
    motor_period_us: int = 1000     # 步进周期(微秒)


@dataclass
class FpgaStatusSnapshot:
    """
    FPGA 状态快照数据类。

    用途:
        在每次状态轮询时从 FPGA 读取当前状态,用于实时监控。

    属性说明:
        state:        当前 FPGA 状态
        stop_readback: 停止信号读回 (stop？)
                       True = 电机已停止/停止信号已触发
        step_count:   当前步数计数器 (步数)
                       已完成的脉冲数
        motor_fast:   电机使能信号读回 (motor_fast?)
                       True = 使能已开启
                       None = 未知/未连接

    轮询机制:
        - 工作线程每 100ms 轮询一次
        - 自动检测电机自然完成 (stop?=True 且之前在 RUNNING)
    """
    state: FpgaState = FpgaState.CLOSED
    stop_readback: bool = False     # 停止状态读回
    step_count: int = 0             # 步数计数器
    motor_fast: bool | None = None # 电机使能当前值


# 状态名称映射:FPGA状态 → 中文显示名称
FPGA_STATE_NAMES: dict[FpgaState, str] = {
    FpgaState.CLOSED: "关闭",
    FpgaState.OPENED: "已打开",
    FpgaState.RUNNING: "运行中",
    FpgaState.STOPPING: "停止中",
    FpgaState.FAULT: "故障",
}
