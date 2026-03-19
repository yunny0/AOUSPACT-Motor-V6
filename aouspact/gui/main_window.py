# -*- coding: utf-8 -*-
"""
================================================================================
main_window.py - 主窗口模块
================================================================================

功能说明:
    AOUSPACT 电机控制器的主窗口。

窗口布局:
    - 左侧: 电机控制面板 (MotorPanel,作为 DockWidget)
    - 中央: 状态监控面板 (StatusPanel)
    - 底部: 状态栏

菜单栏:
    - 文件: 打开/关闭 FPGA、加载/保存配置、退出
    - 帮助: 关于对话框

系统集成:
    - 日志桥接: 使用 QtLogHandler 将 Python logging 连接到 GUI
    - Worker 线程: 独立线程处理 FPGA 通信
    - Aero 效果: Windows 7+ 的窗口边框效果

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

import logging
import sys
import ctypes

from PyQt6.QtCore import Qt, QThread
from PyQt6.QtWidgets import (
    QDockWidget, QFileDialog, QMainWindow, QMessageBox,
)

from aouspact.core.config_manager import ConfigManager
from aouspact.core.log_handler import QtLogHandler
from aouspact.core.types import FpgaState, FpgaStatusSnapshot, FPGA_STATE_NAMES
from aouspact.backend.worker import FpgaWorker
from aouspact.gui.panels.motor_panel import MotorPanel
from aouspact.gui.panels.status_panel import StatusPanel


def _enable_aero(hwnd: int):
    """
    启用 Windows Aero 玻璃效果。

    参数:
        hwnd: 窗口句柄

    实现:
        调用 DwmExtendFrameIntoClientArea API
    """
    if sys.platform == "win32":
        try:
            class MARGINS(ctypes.Structure):
                _fields_ = [("cxLeftWidth", ctypes.c_int),
                            ("cxRightWidth", ctypes.c_int),
                            ("cyTopHeight", ctypes.c_int),
                            ("cyBottomHeight", ctypes.c_int)]
            margins = MARGINS(-1, -1, -1, -1)
            ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
        except Exception:
            pass


class MainWindow(QMainWindow):
    """
    主窗口类。

    管理整个应用程序的 UI 和逻辑协调。
    """

    def __init__(self, backend, parent=None):
        """
        初始化主窗口。

        参数:
            backend: FPGA 后端对象 (MockBackend 或 RealNifpgaBackend)
            parent: 父窗口
        """
        super().__init__(parent)
        self.setWindowTitle("AOUSPACT Motor Controller")
        self.resize(960, 700)

        # 创建面板
        self._motor = MotorPanel()
        self._status = StatusPanel()
        self.setCentralWidget(self._status)

        # 创建停靠窗口和菜单
        self._create_docks()
        self._create_menus()

        # 日志桥接:将 logging 连接到 GUI
        self._log_handler = QtLogHandler(logging.DEBUG)
        self._log_handler.log_emitted.connect(
            self._status.append_log_record, Qt.ConnectionType.QueuedConnection)
        root_logger = logging.getLogger("aouspact")
        root_logger.setLevel(logging.DEBUG)
        root_logger.addHandler(self._log_handler)

        # Worker 线程
        self._thread = QThread(self)
        self._worker = FpgaWorker(backend)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.start)
        self._thread.finished.connect(self._worker.deleteLater)

        # 连接信号槽
        self._wire_signals()
        self._thread.start()
        self.statusBar().showMessage("就绪。请使用 文件 > 打开 连接 FPGA。")
        _enable_aero(int(self.winId()))

    def closeEvent(self, event):
        """
        窗口关闭事件处理。

        实现:
            1. 通知 worker 关闭
            2. 等待线程结束
            3. 必要时强制终止
            4. 清理日志处理器
        """
        from PyQt6.QtCore import QMetaObject, Qt as QtConst
        QMetaObject.invokeMethod(
            self._worker, "shutdown", QtConst.ConnectionType.BlockingQueuedConnection)
        self._thread.quit()
        if not self._thread.wait(3000):
            self._thread.terminate()
            self._thread.wait(1000)
        logging.getLogger("aouspact").removeHandler(self._log_handler)
        event.accept()

    def _create_docks(self):
        """
        创建停靠窗口。
        """
        dock = QDockWidget("运动参数", self)
        dock.setWidget(self._motor)
        dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)

    def _create_menus(self):
        """
        创建菜单栏。
        """
        # 文件菜单
        fm = self.menuBar().addMenu("文件(&F)")
        fm.addAction("打开...", self._on_open)
        fm.addAction("关闭", self._on_close)
        fm.addSeparator()
        fm.addAction("加载配置...", self._on_load_cfg)
        fm.addAction("保存配置...", self._on_save_cfg)
        fm.addSeparator()
        fm.addAction("退出", self.close)

        # 帮助菜单
        hm = self.menuBar().addMenu("帮助(&H)")
        hm.addAction("关于", lambda: QMessageBox.about(
            self, "关于",
            "AOUSPACT Motor Controller\n"
            "基于 FPGA 控制\n"
            "Python + PyQt6 + nifpga\n\n"
            "Bitfile Signature:\n"
            "08EEC25615F17FFF23696B09DBEF9E62",
        ))

    def _wire_signals(self):
        """
        连接信号槽。
        """
        # 面板按钮信号
        self._motor.apply_requested.connect(self._on_apply)
        self._motor.start_requested.connect(self._on_start)
        self._motor.stop_requested.connect(self._on_stop)
        self._motor.emergency_stop_requested.connect(self._on_estop)
        self._motor.exit_requested.connect(self._on_exit_fpga)

        # Worker 信号
        self._worker.state_changed.connect(
            self._on_state, Qt.ConnectionType.QueuedConnection)
        self._worker.status_updated.connect(
            self._on_status, Qt.ConnectionType.QueuedConnection)
        self._worker.error_occurred.connect(
            self._on_error, Qt.ConnectionType.QueuedConnection)
        self._worker.info_message.connect(
            self._on_info, Qt.ConnectionType.QueuedConnection)

    # ── 菜单操作 ──

    def _on_open(self):
        """
        打开 FPGA 操作。
        """
        from aouspact.backend.mock_backend import MockBackend
        # 如果是 Mock 后端,自动使用模拟
        if isinstance(self._worker.backend, MockBackend):
            self._worker.queue_open(bitfile="mock.lvbitx", resource="RIO0")
            self._status.append_log("打开 Mock FPGA...", "#2196F3")
            return
        # 选择 bitfile
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 FPGA Bitfile", "",
            "FPGA Bitfile (*.lvbitx);;All Files (*)")
        if not path:
            return
        # 选择资源
        from PyQt6.QtWidgets import QInputDialog
        resource, ok = QInputDialog.getText(
            self, "NI 资源", "输入 FPGA 资源名 (NI MAX):", text="RIO0")
        if not ok:
            return
        self._worker.queue_open(bitfile=path, resource=resource)
        self._status.append_log(f"打开: {path} @ {resource}...", "#2196F3")

    def _on_close(self):
        """
        关闭 FPGA 操作。
        """
        self._worker.queue_close()
        self._status.append_log("关闭 FPGA 引用...", "#607D8B")

    def _on_load_cfg(self):
        """
        加载配置文件。
        """
        path, _ = QFileDialog.getOpenFileName(self, "加载配置", "", "JSON (*.json)")
        if not path:
            return
        try:
            cfg = ConfigManager.load(path)
        except Exception as e:
            QMessageBox.warning(self, "加载失败", str(e))
            return
        self._motor.from_config(cfg)
        self._status.append_log(f"配置 {path} 已加载")

    def _on_save_cfg(self):
        """
        保存配置文件。
        """
        path, _ = QFileDialog.getSaveFileName(self, "保存配置", "", "JSON (*.json)")
        if not path:
            return
        ConfigManager.save(path, self._motor.to_config())
        self._status.append_log(f"配置已保存到 {path}")

    def _on_apply(self):
        """
        应用配置操作。
        """
        cfg = self._motor.to_config()
        self._worker.queue_apply_config(cfg)
        self._status.append_log("应用配置...", "#2196F3")

    def _on_start(self):
        """
        启动电机操作。
        """
        self._worker.queue_start_motor()
        self._status.append_log("启动电机...", "#4CAF50")

    def _on_stop(self):
        """
        停止电机操作。
        """
        self._worker.queue_stop()
        self._status.append_log("停止电机...", "#FF9800")

    def _on_estop(self):
        """
        紧急停止操作。
        """
        self._worker.request_emergency_stop()
        self._status.append_log("紧急停止!", "#F44336")

    def _on_exit_fpga(self):
        """
        Exit 操作:关闭 FPGA 引用。
        """
        self._worker.queue_close()
        self._status.append_log("Exit: 关闭 FPGA 引用...", "#607D8B")

    # ── 回调处理 ──

    def _on_state(self, state: int):
        """
        状态变化回调。
        """
        self._motor.update_state(state)
        self._status.update_state(state)
        s = FpgaState(state)
        self.statusBar().showMessage(f"FPGA: {FPGA_STATE_NAMES.get(s, '未知')}")
        if s == FpgaState.OPENED:
            self._status.append_log("提示: FPGA 已就绪;如参数有改动请先 [应用],然后 [启动]", "#FF9800")

    def _on_status(self, snap: FpgaStatusSnapshot):
        """
        状态更新回调。
        """
        self._status.update_status(snap)

    def _on_error(self, msg: str):
        """
        错误回调。
        """
        self._status.append_log(f"错误: {msg}", "#F44336")

    def _on_info(self, msg: str):
        """
        信息回调。
        """
        self._status.append_log(msg)
