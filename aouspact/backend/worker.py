# -*- coding: utf-8 -*-
"""
================================================================================
worker.py - FPGA 通信工作线程模块
================================================================================

功能说明:
    使用 QThread + QObject 实现 FPGA 通信的工作线程。
    采用命令队列机制,确保所有操作在独立线程中顺序执行,
    避免阻塞主 GUI 线程。

设计原理:
    - Qt 的 GUI 必须在主线程中运行
    - FPGA 通信可能耗时较长,会阻塞 GUI
    - 使用工作线程 + 命令队列解耦

命令队列机制:
    - 主线程通过 queue_* 方法将命令加入队列
    - 工作线程通过 100ms 定时器轮询处理队列
    - 队列操作使用 QMutex 保护,保证线程安全

控制时序:
    - OPEN 后先 APPLY_CONFIG 下发参数
    - START_MOTOR 仅在参数已下发后把运行命令发给下位机
    - STOP / EMERGENCY_STOP 停止运动但不自动关闭 FPGA 引用
    - CLOSE / Exit 专门用于关闭 FPGA 会话

信号定义:
    - state_changed: FPGA 状态变化时发射
    - status_updated: 状态快照更新时发射 (100ms一次)
    - error_occurred: 发生错误时发射
    - info_message: 普通信息提示时发射

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

import logging
from collections import deque
from typing import Any

from PyQt6.QtCore import QMutex, QMutexLocker, QObject, QTimer, pyqtSignal, pyqtSlot

from aouspact.core.types import FpgaCommand, FpgaState, FpgaStatusSnapshot, MotorConfig

logger = logging.getLogger(__name__)


class FpgaWorker(QObject):
    """
    FPGA 通信工作线程。

    在独立线程中处理所有 FPGA 相关的命令,
    并通过信号与主线程通信更新 GUI。
    """

    # Qt 信号定义
    state_changed = pyqtSignal(int)           # 状态变化信号
    status_updated = pyqtSignal(object)       # 状态更新信号
    error_occurred = pyqtSignal(str)          # 错误信号
    info_message = pyqtSignal(str)            # 信息信号

    def __init__(self, backend: Any):
        """
        初始化工作线程。

        参数:
            backend: FPGA 后端对象 (MockBackend 或 RealNifpgaBackend)
        """
        super().__init__()
        self._backend = backend
        self._queue: deque[tuple[FpgaCommand, dict]] = deque()  # 命令队列
        self._mutex = QMutex()  # 队列互斥锁
        self._timer: QTimer | None = None
        self._last_state = FpgaState.CLOSED
        self._config_applied = False
        self._last_config: MotorConfig | None = None

    def _validate_config(self, cfg: MotorConfig) -> str | None:
        """
        验证电机配置参数的有效性。

        参数:
            cfg: 电机配置对象

        返回:
            None: 验证通过
            str: 错误信息
        """
        if not isinstance(cfg.direction_far, bool):
            return "方向参数必须是布尔值"
        if cfg.motor_num < 1:
            return "电机脉冲数必须 >= 1"
        if cfg.steps_per_period < 1:
            return "每周期步数必须 >= 1"
        if cfg.motor_period_us < 1:
            return "电机周期不能为 0 (建议 ≥ 100 us)"
        return None

    @property
    def backend(self) -> Any:
        """获取后端对象"""
        return self._backend

    # ── 队列 API (主线程调用) ──

    def _enqueue(self, cmd: FpgaCommand, **kwargs: Any) -> None:
        """
        将命令加入队列。

        参数:
            cmd: 命令类型
            **kwargs: 命令参数
        """
        with QMutexLocker(self._mutex):
            self._queue.append((cmd, kwargs))

    def queue_open(self, bitfile: str = "", resource: str = "RIO0") -> None:
        """
        队列:打开 FPGA 会话。
        """
        self._enqueue(FpgaCommand.OPEN, bitfile=bitfile, resource=resource)

    def queue_close(self) -> None:
        """
        队列:关闭 FPGA 会话。
        """
        self._enqueue(FpgaCommand.CLOSE)

    def queue_apply_config(self, cfg: MotorConfig) -> None:
        """
        队列:应用电机配置。
        """
        self._enqueue(FpgaCommand.APPLY_CONFIG, cfg=cfg)

    def queue_start_motor(self) -> None:
        """
        队列:启动电机。
        """
        self._enqueue(FpgaCommand.START_MOTOR)

    def queue_stop(self) -> None:
        """
        队列:停止电机。
        """
        self._enqueue(FpgaCommand.STOP)

    def queue_clear_fault(self) -> None:
        """
        队列:清除故障。
        """
        self._enqueue(FpgaCommand.CLEAR_FAULT)

    def request_emergency_stop(self) -> None:
        """
        请求紧急停止。

        特殊处理:
            - 清除当前队列中的所有命令
            - 插入紧急停止命令到队列头部
        """
        with QMutexLocker(self._mutex):
            self._queue.clear()
            self._queue.appendleft((FpgaCommand.EMERGENCY_STOP, {}))

    # ── 工作线程入口/退出 ──

    @pyqtSlot()
    def start(self) -> None:
        """
        启动工作线程。

        初始化 100ms 轮询定时器,
        定期处理命令队列和发布状态。
        """
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(100)  # 100ms 轮询间隔

    @pyqtSlot()
    def shutdown(self) -> None:
        """
        关闭工作线程。

        停止定时器并关闭 FPGA 会话。
        """
        if self._timer:
            self._timer.stop()
        try:
            self._backend.close()
        except Exception:
            pass

    # ── 内部逻辑 ──

    def _poll(self) -> None:
        """
        轮询处理函数。

        每 100ms 调用一次:
        1. 处理命令队列
        2. 发布状态更新
        """
        self._drain_queue()
        self._publish_status()

    def _drain_queue(self) -> None:
        """
        处理命令队列。

        循环取出并执行队列中的命令,
        直到队列为空。
        """
        while True:
            with QMutexLocker(self._mutex):
                if not self._queue:
                    return
                cmd, kwargs = self._queue.popleft()
            self._handle(cmd, kwargs)

    def _handle(self, cmd: FpgaCommand, kwargs: dict) -> None:
        """
        处理单个命令。

        参数:
            cmd: 命令类型
            kwargs: 命令参数

        实现:
            根据命令类型调用相应的后端方法,
            并处理结果和异常。
        """
        try:
            cur = self._backend.state
            logger.info("命令: %s (状态: %s)", cmd.name, cur.name)

            if cmd == FpgaCommand.OPEN:
                # 打开 FPGA 会话
                bf = kwargs.get("bitfile", "")
                res = kwargs.get("resource", "RIO0")
                logger.info("打开: bitfile=%s, resource=%s", bf, res)
                self._backend.open(bf, res)
                self._config_applied = False
                self._last_config = None
                self.info_message.emit("FPGA 会话已打开")

            elif cmd == FpgaCommand.CLOSE:
                # 关闭 FPGA 会话
                self._backend.close()
                self._config_applied = False
                self._last_config = None
                self.info_message.emit("FPGA 会话已关闭")

            elif cmd == FpgaCommand.APPLY_CONFIG:
                # 应用配置
                if cur != FpgaState.OPENED:
                    self.error_occurred.emit("请先打开 FPGA 再应用配置")
                    return
                cfg = kwargs["cfg"]
                err = self._validate_config(cfg)
                if err is not None:
                    self.error_occurred.emit(err)
                    return
                self._backend.apply_config(cfg)
                self._last_config = cfg
                self._config_applied = True
                self.info_message.emit("配置已应用")

            elif cmd == FpgaCommand.START_MOTOR:
                # 启动电机
                if cur != FpgaState.OPENED:
                    self.error_occurred.emit("请先打开 FPGA")
                    return
                if not self._config_applied or self._last_config is None:
                    self.error_occurred.emit("请先应用配置,再启动电机")
                    return
                self._backend.start_motor()
                self.info_message.emit("电机已启动")

            elif cmd == FpgaCommand.STOP:
                # 停止电机
                if cur != FpgaState.RUNNING:
                    self.error_occurred.emit("电机未在运行")
                    return
                self._backend.stop()
                self.info_message.emit("电机已停止")

            elif cmd == FpgaCommand.EMERGENCY_STOP:
                # 紧急停止
                logger.warning("紧急停止!")
                self._backend.emergency_stop()
                self.info_message.emit("紧急停止已执行")

            elif cmd == FpgaCommand.CLEAR_FAULT:
                # 清除故障
                self._backend.clear_fault()
                self._config_applied = False   # 清除故障后也需重新配置
                self.info_message.emit("故障已清除")

            elif cmd == FpgaCommand.REFRESH_STATUS:
                # 刷新状态 (空操作)
                pass

        except Exception as e:
            # 捕获所有异常,设置故障状态
            logger.exception("命令 %s 失败", cmd.name)
            self._backend.set_fault()
            self._config_applied = False
            self.error_occurred.emit(f"{cmd.name}: {e}")

        # 状态变化时发出信号
        new = self._backend.state
        if new != self._last_state:
            self._last_state = new
            self.state_changed.emit(int(new))

    def _publish_status(self) -> None:
        """
        发布状态快照。

        获取 FPGA 状态快照并通过信号发出。
        每次轮询都会调用,实现实时状态显示。
        """
        try:
            snap = self._backend.snapshot()
            self.status_updated.emit(snap)
            if snap.state != self._last_state:
                self._last_state = snap.state
                self.state_changed.emit(int(snap.state))
        except Exception as e:
            self.error_occurred.emit(f"状态轮询失败: {e}")
