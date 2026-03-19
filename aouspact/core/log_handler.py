# -*- coding: utf-8 -*-
"""
================================================================================
log_handler.py - Qt 日志处理器模块
================================================================================

功能说明:
    桥接 Python logging 模块与 Qt 信号机制,实现实时 GUI 日志显示。

设计原理:
    - 标准 logging.Handler 无法直接在非 Qt 线程中更新 GUI
    - 通过 Qt 的信号槽机制,将日志消息从后台线程传递到主线程
    - 避免跨线程直接操作 GUI 导致的崩溃问题

工作流程:
    1. logging 记录日志 (可在任何线程)
    2. QtLogHandler.emit() 被调用
    3. 发射 Qt 信号 log_emitted
    4. 主线程接收信号并更新日志显示

线程安全:
    - 使用 Qt 的 QueuedConnection 确保信号在主线程处理
    - 信号携带日志级别和格式化后的消息

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, pyqtSignal


class _LogSignalEmitter(QObject):
    """
    线程安全的 Qt 信号发射器。

    用途:
        作为一个独立的 QObject,用于在非主线程发射 Qt 信号。
        Qt 的信号槽机制本身是线程安全的,配合 QueuedConnection
        可以实现后台线程到主线程的通信。

    信号:
        log_emitted(level, message):
            - level: 日志级别 (int)
            - message: 格式化后的日志消息 (str)
    """
    # 定义日志信号,带两个参数:级别和消息
    log_emitted = pyqtSignal(int, str)


class QtLogHandler(logging.Handler):
    """
    Qt 日志处理器。

    继承自 logging.Handler,用于将 Python logging 的日志消息
    转换为 Qt 信号,实现跨线程的日志传递。

    特性:
        - 格式化: 使用毫秒级时间戳,方便调试时序问题
        - 信号发射: 通过 Qt 信号机制传递到主线程
        - 线程安全: 可以在任何线程中调用 emit()
    """

    def __init__(self, level: int = logging.DEBUG):
        """
        初始化处理器。

        参数:
            level: 日志级别,默认为 DEBUG
        """
        super().__init__(level)

        # 创建信号发射器
        self._emitter = _LogSignalEmitter()

        # 设置日志格式化器
        # 格式: 时间.毫秒  级别    模块名 — 消息
        # 示例: 14:30:25.123  INFO    aouspact.backend — FPGA 会话已打开
        self.setFormatter(logging.Formatter(
            "%(asctime)s.%(msecs)03d  %(levelname)-5s  %(name)s — %(message)s",
            datefmt="%H:%M:%S",
        ))

    @property
    def log_emitted(self) -> pyqtSignal:
        """
        获取日志信号。

        返回:
            Qt 信号,可连接到 GUI 的日志显示组件
        """
        return self._emitter.log_emitted

    def emit(self, record: logging.LogRecord) -> None:
        """
        处理日志记录并发射信号。

        参数:
            record: logging 模块的日志记录对象

        实现逻辑:
            1. 格式化日志消息
            2. 发射 Qt 信号到主线程
            3. 异常处理,避免日志错误导致程序崩溃
        """
        try:
            # 格式化日志消息
            msg = self.format(record)

            # 发射信号 (使用 QueuedConnection 在主线程处理)
            self._emitter.log_emitted.emit(record.levelno, msg)

        except Exception:
            # 避免日志错误影响主程序
            self.handleError(record)
