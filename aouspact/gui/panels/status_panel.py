# -*- coding: utf-8 -*-
"""
================================================================================
status_panel.py - 状态监控面板模块
================================================================================

功能说明:
    中央面板,显示 FPGA 状态和实时日志。

主要组件:
    1. LED 指示灯:
       - 连接: FPGA 会话是否打开
       - 运行中: 电机是否在运行
       - 已停止 (读回): 停止信号状态

    2. 状态信息:
       - 当前状态: FPGA 运行状态
       - 停止信号: stop? 读回值
       - 步数计数: 当前已执行步数
       - motor_fast?: 使能信号状态

    3. 实时日志:
       - 显示所有操作和系统消息
       - 支持日志级别过滤
       - 自动滚动最新消息
       - 超过 5000 条自动清理

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

import logging
from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QTextCursor
from PyQt6.QtWidgets import (
    QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QPushButton, QTextEdit, QVBoxLayout,
)

from aouspact.core.types import FPGA_STATE_NAMES, FpgaState, FpgaStatusSnapshot
from aouspact.gui.widgets.led_indicator import LedIndicator

# 日志级别颜色映射
_LEVEL_COLORS: dict[int, str] = {
    logging.DEBUG:    "#888888",    # 灰色
    logging.INFO:     "#D4D4D4",    # 浅灰
    logging.WARNING:  "#FF9800",    # 橙色
    logging.ERROR:    "#F44336",    # 红色
    logging.CRITICAL: "#FF1744",    # 深红
}


class StatusPanel(QGroupBox):
    """
    状态监控面板。
    """

    def __init__(self, parent=None):
        """
        初始化面板。
        """
        super().__init__("状态监控", parent)
        lay = QVBoxLayout(self)

        # ── LED 指示灯 ──
        led_box = QGroupBox("指示灯")
        grid = QGridLayout(led_box)
        grid.setSpacing(10)

        leds_def: list[tuple[str, str, int, int]] = [
            ("连接", "#4CAF50", 0, 0),           # 绿色
            ("运行中", "#2196F3", 0, 1),          # 蓝色
            ("已停止 (读回)", "#F44336", 1, 0),  # 红色
        ]
        self._leds: dict[str, LedIndicator] = {}
        for name, color, row, col in leds_def:
            led = LedIndicator()
            led.set_color(QColor(color))
            grid.addWidget(led, row, col * 2)
            grid.addWidget(QLabel(name), row, col * 2 + 1)
            self._leds[name] = led
        lay.addWidget(led_box)

        # ── 状态信息 ──
        stats_box = QGroupBox("状态信息")
        sg = QGridLayout(stats_box)

        # 当前状态
        sg.addWidget(QLabel("当前状态:"), 0, 0)
        self._state_label = QLabel("未知")
        self._state_label.setStyleSheet("font-weight:bold; color:#0078D4;")
        sg.addWidget(self._state_label, 0, 1)

        # 停止信号
        sg.addWidget(QLabel("停止信号:"), 1, 0)
        self._stop_label = QLabel("未知")
        self._stop_label.setStyleSheet("font-weight:bold;")
        sg.addWidget(self._stop_label, 1, 1)

        # 步数计数
        sg.addWidget(QLabel("步数计数:"), 2, 0)
        self._step_count_label = QLabel("0")
        self._step_count_label.setStyleSheet("font-weight:bold; color:#2196F3; font-size:14px;")
        sg.addWidget(self._step_count_label, 2, 1)

        # motor_fast
        sg.addWidget(QLabel("motor_fast?:"), 3, 0)
        self._motor_fast_label = QLabel("未知")
        self._motor_fast_label.setStyleSheet("font-weight:bold; color:#9C27B0;")
        sg.addWidget(self._motor_fast_label, 3, 1)

        lay.addWidget(stats_box)

        # ── 实时日志 ──
        log_box = QGroupBox("实时日志")
        log_lay = QVBoxLayout(log_box)

        # 工具栏
        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("级别:"))

        # 日志级别选择
        self._level_combo = QComboBox()
        self._level_combo.addItem("DEBUG",    logging.DEBUG)
        self._level_combo.addItem("INFO",     logging.INFO)
        self._level_combo.addItem("WARNING",  logging.WARNING)
        self._level_combo.addItem("ERROR",    logging.ERROR)
        self._level_combo.setCurrentIndex(0)
        self._level_combo.setFixedWidth(100)
        toolbar.addWidget(self._level_combo)
        toolbar.addStretch()

        # 行数统计
        self._line_count_label = QLabel("0 条")
        self._line_count_label.setStyleSheet("color:#888;")
        toolbar.addWidget(self._line_count_label)

        # 清除按钮
        btn_clear = QPushButton("清除")
        btn_clear.setFixedWidth(60)
        btn_clear.clicked.connect(self._clear_log)
        toolbar.addWidget(btn_clear)
        log_lay.addLayout(toolbar)

        # 日志显示区
        self._log = QTextEdit()
        self._log.setReadOnly(True)
        self._log.setPlaceholderText("等待操作...")
        self._log.setStyleSheet(
            "QTextEdit {"
            "  background:#1E1E1E; color:#D4D4D4;"
            "  font-family:'Cascadia Code','Consolas','Courier New',monospace;"
            "  font-size:12px; border:1px solid #333;"
            "}"
        )
        log_lay.addWidget(self._log)
        lay.addWidget(log_box, stretch=1)

        # 初始化
        self._log_count = 0
        self._min_level = logging.DEBUG
        self._level_combo.currentIndexChanged.connect(self._on_level_changed)

    # ── 公开 API ──

    def update_status(self, snap: FpgaStatusSnapshot) -> None:
        """
        更新状态显示。

        参数:
            snap: FPGA 状态快照
        """
        s = snap.state
        # 更新 LED
        self._leds["连接"].set_on(s in (FpgaState.OPENED, FpgaState.RUNNING, FpgaState.STOPPING))
        self._leds["运行中"].set_on(s == FpgaState.RUNNING)
        self._leds["已停止 (读回)"].set_on(snap.stop_readback)

        # 更新标签
        self._stop_label.setText("是" if snap.stop_readback else "否")
        self._step_count_label.setText(str(snap.step_count))
        if snap.motor_fast is None:
            self._motor_fast_label.setText("未知")
        else:
            self._motor_fast_label.setText("True" if snap.motor_fast else "False")

    def update_state(self, state: FpgaState | int) -> None:
        """
        更新状态标签。

        参数:
            state: FPGA 状态
        """
        s = FpgaState(state)
        self._state_label.setText(FPGA_STATE_NAMES.get(s, "未知"))

    def append_log(self, msg: str, color: str = "#D4D4D4") -> None:
        """
        添加日志消息。

        参数:
            msg: 日志消息
            color: 文字颜色
        """
        ts = datetime.now().strftime("%H:%M:%S.%f")[:12]
        self._append_html(f'<span style="color:#666">{ts}</span>'
                          f'  <span style="color:{color}">{msg}</span>')

    def append_log_record(self, level: int, formatted: str) -> None:
        """
        添加日志记录 (来自 QtLogHandler)。

        参数:
            level: 日志级别
            formatted: 格式化后的消息
        """
        if level < self._min_level:
            return
        color = _LEVEL_COLORS.get(level, "#D4D4D4")
        safe = (formatted.replace("&", "&amp;")
                         .replace("<", "&lt;")
                         .replace(">", "&gt;"))
        self._append_html(f'<span style="color:{color}">{safe}</span>')

    # ── 内部方法 ──

    def _append_html(self, html: str) -> None:
        """
        添加 HTML 到日志区。

        自动滚动到底部,
        超过 5000 条时自动清理。
        """
        self._log.append(html)
        self._log_count += 1
        self._line_count_label.setText(f"{self._log_count} 条")

        # 滚动到底部
        cursor = self._log.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._log.setTextCursor(cursor)

        # 超过 5000 条时清理
        if self._log_count > 5000:
            self._trim_log()

    def _trim_log(self) -> None:
        """
        清理日志 (保留最新 4000 条)。
        """
        cursor = self._log.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        cursor.movePosition(QTextCursor.MoveOperation.Down,
                            QTextCursor.MoveMode.KeepAnchor, 1000)
        cursor.removeSelectedText()
        self._log_count -= 1000

    def _clear_log(self) -> None:
        """
        清除所有日志。
        """
        self._log.clear()
        self._log_count = 0
        self._line_count_label.setText("0 条")

    def _on_level_changed(self, index: int) -> None:
        """
        日志级别改变回调。
        """
        self._min_level = self._level_combo.currentData()
