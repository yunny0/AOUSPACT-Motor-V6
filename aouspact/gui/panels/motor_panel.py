# -*- coding: utf-8 -*-
"""
================================================================================
motor_panel.py - 电机控制面板模块
================================================================================

功能说明:
    左侧停靠面板,提供电机参数配置和控制按钮。

参数设置:
    - 电机脉冲数 (MotorNum): 1-100000
    - 每周期步数 (X_steps_per_Period): 1-10000
    - 电机周期 (motor_period_us): 1-1000000 微秒
    - 方向: Far (远) / Near (近)

控制按钮:
    - 应用: 下发参数到 FPGA
    - 启动: 开始电机运行
    - 停止: 正常停止
    - 紧急停止: 立即停止
    - Exit: 关闭 FPGA 连接

按钮状态:
    根据 FPGA 状态自动启用/禁用按钮:
    - CLOSED: 所有按钮禁用
    - OPENED: 应用/启动可用,停止禁用
    - RUNNING: 停止可用,其他禁用

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QCheckBox, QGroupBox, QPushButton, QVBoxLayout, QGridLayout,
)
from PyQt6.QtCore import pyqtSignal

from aouspact.core.types import MotorConfig
from aouspact.gui.widgets.sync_slider import SyncSlider


class MotorPanel(QGroupBox):
    """
    电机控制面板。
    """

    # Qt 信号定义
    apply_requested = pyqtSignal()           # 请求应用配置
    start_requested = pyqtSignal()             # 请求启动电机
    stop_requested = pyqtSignal()              # 请求停止电机
    emergency_stop_requested = pyqtSignal()    # 请求紧急停止
    exit_requested = pyqtSignal()              # 请求退出

    def __init__(self, parent=None):
        """
        初始化面板。
        """
        super().__init__("电机控制面板", parent)
        lay = QVBoxLayout(self)

        # ── 运动参数 ──
        param_box = QGroupBox("运动参数")
        param_lay = QVBoxLayout(param_box)

        # 电机脉冲数滑条
        self._motor_num = SyncSlider("电机脉冲数 (MotorNum)", 1, 100000, 300)

        # 每周期步数滑条
        self._steps_per_period = SyncSlider("每周期步数 (X_steps_per_Period)", 1, 10000, 32)

        # 电机周期滑条
        self._motor_period_us = SyncSlider("电机周期 (motor_period_us)", 1, 1000000, 1000)
        self._motor_period_us.set_suffix(" us")

        param_lay.addWidget(self._motor_num)
        param_lay.addWidget(self._steps_per_period)
        param_lay.addWidget(self._motor_period_us)
        lay.addWidget(param_box)

        # ── 方向设置 ──
        mode_box = QGroupBox("模式设置")
        mode_lay = QVBoxLayout(mode_box)
        self._direction_far = QCheckBox("方向: Far (远)")
        self._direction_far.setToolTip("选中 = Far, 不选 = Near\n寄存器: Far        Near")
        mode_lay.addWidget(self._direction_far)
        lay.addWidget(mode_box)

        # ── 控制按钮 ──
        ctrl_box = QGroupBox("控制")
        ctrl_lay = QGridLayout(ctrl_box)

        # 创建按钮
        self._btn_apply = QPushButton("⚙ 应用")
        self._btn_start = QPushButton("▶ 启动")
        self._btn_stop = QPushButton("⏹ 停止")
        self._btn_estop = QPushButton("⚠ 紧急停止")
        self._btn_exit = QPushButton("⇦ Exit")

        # 启动按钮样式 (绿色渐变)
        self._btn_start.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #4CAF50, stop:1 #2E7D32); }"
            "QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #66BB6A, stop:1 #388E3C); }"
            "QPushButton:pressed { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #2E7D32, stop:1 #1B5E20); }"
        )

        # 停止按钮样式 (橙色渐变)
        self._btn_stop.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FF9800, stop:1 #E65100); }"
            "QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FFA726, stop:1 #F57C00); }"
            "QPushButton:pressed { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #E65100, stop:1 #BF360C); }"
        )

        # 紧急停止按钮样式 (红色渐变)
        self._btn_estop.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #F44336, stop:1 #C62828); }"
            "QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #EF5350, stop:1 #D32F2F); }"
            "QPushButton:pressed { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #C62828, stop:1 #b71c1c); }"
        )

        # Exit 按钮样式 (灰色渐变)
        self._btn_exit.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #607D8B, stop:1 #37474F); }"
            "QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #78909C, stop:1 #455A64); }"
            "QPushButton:pressed { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #37474F, stop:1 #263238); }"
        )

        # 布局按钮
        ctrl_lay.addWidget(self._btn_apply, 0, 0)
        ctrl_lay.addWidget(self._btn_start, 0, 1)
        ctrl_lay.addWidget(self._btn_stop, 1, 0)
        ctrl_lay.addWidget(self._btn_estop, 1, 1)
        ctrl_lay.addWidget(self._btn_exit, 2, 0, 1, 2)
        lay.addWidget(ctrl_box)

        # 连接信号
        self._btn_apply.clicked.connect(self.apply_requested)
        self._btn_start.clicked.connect(self.start_requested)
        self._btn_stop.clicked.connect(self.stop_requested)
        self._btn_estop.clicked.connect(self.emergency_stop_requested)
        self._btn_exit.clicked.connect(self.exit_requested)

        # 初始状态:按钮全部禁用
        self._update_buttons(enabled=False)

    # ── 状态更新 ──

    def _update_buttons(self, enabled: bool, running: bool = False) -> None:
        """
        更新按钮启用状态。

        参数:
            enabled: 整体是否启用
            running: 电机是否在运行
        """
        self._btn_apply.setEnabled(enabled and not running)
        self._btn_start.setEnabled(enabled and not running)
        self._btn_stop.setEnabled(enabled and running)
        self._btn_estop.setEnabled(enabled)
        self._btn_exit.setEnabled(enabled)

    def update_state(self, state: int) -> None:
        """
        根据 FPGA 状态更新按钮。

        参数:
            state: FPGA 状态值
        """
        from aouspact.core.types import FpgaState
        s = FpgaState(state)
        if s == FpgaState.CLOSED:
            self._update_buttons(enabled=False)
        elif s == FpgaState.OPENED:
            self._update_buttons(enabled=True, running=False)
        elif s == FpgaState.RUNNING:
            self._update_buttons(enabled=True, running=True)
        else:
            self._update_buttons(enabled=False)

    # ── 配置转换 ──

    def to_config(self) -> MotorConfig:
        """
        获取当前 UI 配置为 MotorConfig 对象。

        返回:
            MotorConfig: 包含所有参数的配置对象
        """
        return MotorConfig(
            motor_num=self._motor_num.value(),
            direction_far=self._direction_far.isChecked(),
            steps_per_period=self._steps_per_period.value(),
            motor_period_us=self._motor_period_us.value(),
        )

    def from_config(self, cfg: MotorConfig) -> None:
        """
        从配置对象设置 UI。

        参数:
            cfg: 电机配置对象
        """
        self._motor_num.set_value(cfg.motor_num)
        self._direction_far.setChecked(cfg.direction_far)
        self._steps_per_period.set_value(cfg.steps_per_period)
        self._motor_period_us.set_value(cfg.motor_period_us)
