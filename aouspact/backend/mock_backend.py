# -*- coding: utf-8 -*-
"""
================================================================================
mock_backend.py - 模拟后端模块
================================================================================

功能说明:
    模拟 FPGA 硬件行为的后端实现,用于无硬件环境下的开发调试。

用途场景:
    - 开发阶段: 没有 FPGA 硬件时测试上位机功能
    - CI/CD: 自动化测试不需要真实硬件
    - 演示: 向客户展示软件功能

模拟行为:
    - MotorNum 用完后自动停止 (stop?=True, state→OPENED)
    - 停止后需重新 apply_config 才能再次启动
    - 所有操作都有日志输出

限制说明:
    - 模拟电机是瞬时完成的 (实际 FPGA 需要真实时间)
    - 不模拟时序问题
    - 不模拟通信延迟

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

import logging

from aouspact.core.types import FpgaState, FpgaStatusSnapshot, MotorConfig

logger = logging.getLogger(__name__)


class MockBackend:
    """
    模拟 FPGA 后端。

    用于在没有真实硬件的情况下模拟 FPGA 的行为,
    帮助开发者和测试人员验证上位机软件的功能。
    """

    def __init__(self):
        """
        初始化模拟后端。

        内部状态:
            - _state: FPGA 运行状态
            - _stop_readback: 停止信号读回
            - _step_count: 模拟步数计数
            - _motor_num: 模拟脉冲总数
            - _config_written: 标记参数是否已下发
        """
        self._state = FpgaState.CLOSED
        self._stop_readback = False
        self._step_count = 0
        self._motor_num = 300       # 模拟脉冲总数
        self._config_written = False  # 模拟"参数是否已经下发到 FPGA"

    @property
    def state(self) -> FpgaState:
        """获取当前 FPGA 状态"""
        return self._state

    def open(self, bitfile: str, resource: str = "RIO0") -> None:
        """
        打开模拟 FPGA 会话。

        参数:
            bitfile: bitfile 文件路径 (模拟中忽略)
            resource: 资源名称 (默认 RIO0)

        模拟行为:
            - 将会话状态设为 OPENED
            - 重置所有内部计数器
        """
        self._state = FpgaState.OPENED
        self._stop_readback = False
        self._step_count = 0
        self._config_written = False
        logger.info("[Mock] Opened: %s @ %s", bitfile, resource)

    def close(self) -> None:
        """
        关闭模拟 FPGA 会话。

        模拟行为:
            - 将会话状态设为 CLOSED
            - 重置所有内部状态
        """
        self._state = FpgaState.CLOSED
        self._stop_readback = False
        self._step_count = 0
        self._config_written = False
        logger.info("[Mock] Closed")

    def apply_config(self, cfg: MotorConfig) -> None:
        """
        应用电机配置参数。

        参数:
            cfg: 电机配置对象

        模拟行为:
            - 保存配置参数
            - 标记配置已下发
            - 输出配置日志
        """
        self._motor_num = cfg.motor_num
        self._config_written = True
        logger.info("[Mock] Config: motor_num=%d, dir=%s, steps=%d, period=%d us",
                    cfg.motor_num, cfg.direction_far, cfg.steps_per_period, cfg.motor_period_us)

    def start_motor(self) -> None:
        """
        启动模拟电机运行。

        前置条件:
            - FPGA 状态必须为 OPENED
            - 配置必须已下发

        模拟行为:
            - 状态设为 RUNNING
            - 重置步数计数
        """
        if not self._config_written:
            raise RuntimeError("请先 apply_config,再启动电机")
        self._state = FpgaState.RUNNING
        self._stop_readback = False
        self._step_count = 0
        logger.info("[Mock] Motor started (motor_num=%d)", self._motor_num)

    def stop(self) -> None:
        """
        停止模拟电机。

        模拟行为:
            - 状态先设为 STOPPING
            - 设置停止信号读回
            - 状态恢复到 OPENED
        """
        self._state = FpgaState.STOPPING
        self._stop_readback = True
        self._state = FpgaState.OPENED
        logger.info("[Mock] Motor stopped, step_count=%d", self._step_count)

    def emergency_stop(self) -> None:
        """
        紧急停止模拟电机。

        与普通 stop 的区别:
            - 保留会话打开状态
            - 用于紧急情况下的快速停止

        模拟行为:
            - 状态设为 STOPPING
            - 设置停止信号读回
            - 状态恢复到 OPENED
        """
        self._state = FpgaState.STOPPING
        self._stop_readback = True
        self._state = FpgaState.OPENED
        logger.info("[Mock] Emergency stop (session kept open)")

    def set_fault(self) -> None:
        """
        设置故障状态。

        模拟行为:
            - 将状态设为 FAULT
        """
        self._state = FpgaState.FAULT

    def clear_fault(self) -> None:
        """
        清除故障状态。

        模拟行为:
            - 状态恢复到 OPENED
            - 重置配置标记
        """
        self._state = FpgaState.OPENED
        self._stop_readback = False
        self._config_written = False

    def snapshot(self) -> FpgaStatusSnapshot:
        """
        获取 FPGA 状态快照。

        返回:
            FpgaStatusSnapshot: 包含当前所有状态信息

        模拟逻辑:
            - RUNNING 状态下,每次调用步数+1
            - 步数达到 MotorNum 后自动停止
            - I16 范围限制 (模 32768)
        """
        if self._state == FpgaState.RUNNING:
            self._step_count += 1
            # 模拟电机自然完成:步数达到 MotorNum 后自动停止
            if self._step_count >= self._motor_num:
                logger.info("[Mock] 电机自然完成: 步数=%d 达到 MotorNum=%d",
                            self._step_count, self._motor_num)
                self._stop_readback = True
                self._state = FpgaState.OPENED

        return FpgaStatusSnapshot(
            state=self._state,
            stop_readback=self._stop_readback,
            step_count=self._step_count % 32768,  # I16 范围限制
        )
