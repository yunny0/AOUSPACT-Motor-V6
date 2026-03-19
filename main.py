# -*- coding: utf-8 -*-
"""
================================================================================
AOUSPACT Motor V5 Controller - 应用程序入口点
================================================================================

项目说明:
    AOUSPACT Motor Controller 是一款基于 NI FPGA (PCIe-7856 Kintex-7) 的电机控制上位机软件。
    通过 PyQt6 构建图形界面,使用 nifpga 库与 FPGA 硬件通信,实现电机的精确运动控制。

功能特性:
    - 支持真机模式 (连接实际 FPGA 硬件)
    - 支持模拟模式 (Mock Backend,用于无硬件调试开发)
    - 图形化配置电机参数 (脉冲数、步进周期、方向等)
    - 实时状态监控与日志显示

Bitfile 签名: 08EEC25615F17FFF23696B09DBEF9E62

使用方式:
    python main.py              # 连接真实 NI FPGA 后端
    python main.py --mock       # 使用模拟后端 (无需硬件)

依赖项:
    - PyQt6 >= 6.5: 图形用户界面
    - numpy >= 1.24: 数值计算
    - nifpga: NI FPGA 接口库 (仅真机模式需要)
    - NI-RIO 驱动: 硬件驱动 (仅真机模式需要)

作者: AOUSPACT Team
版本: V5
================================================================================
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def ensure_dependencies():
    """
    确保所有必需的 Python 依赖已安装。

    工作流程:
        1. 如果程序以 PyInstaller 打包 (frozen 模式),跳过依赖检查
        2. 尝试导入 setup_env 模块进行依赖检测
        3. 若检测失败,手动尝试安装 PyQt6 和 numpy

    异常处理:
        - 捕获所有异常,确保程序不会因依赖问题崩溃
        - 使用静默安装模式减少控制台输出
    """
    # PyInstaller 打包后的可执行文件不需要检查依赖
    if getattr(sys, 'frozen', False):
        return

    try:
        # 导入环境检测模块
        from setup_env import check_and_install
        # 执行依赖检测和自动安装
        check_and_install(quiet=True)
    except Exception:
        # 必需的包列表
        for pkg in ("PyQt6", "numpy"):
            try:
                # 尝试导入包,确认是否已安装
                __import__(pkg)
            except ImportError:
                # 未安装,使用 pip 安装
                subprocess.check_call(
                    [sys.executable, "-m", "pip", "install", pkg, "-q"]
                )


def main():
    """
    主函数 - 应用程序入口点。

    初始化流程:
        1. 检查并安装依赖
        2. 创建 Qt 应用程序实例
        3. 设置应用程序元数据
        4. 加载样式表 (QSS)
        5. 根据参数选择后端类型 (真机/模拟)
        6. 创建主窗口并显示

    后端选择逻辑:
        - 命令行包含 --mock: 使用 MockBackend (模拟后端)
        - 否则: 尝试加载 RealNifpgaBackend (真机后端)
        - 若 nifpga 未安装,自动降级为模拟模式并提示用户

    样式表加载:
        - 优先从 resources/style.qss 加载
        - 支持 PyInstaller 打包后的资源路径
        - 保持与 LabVIEW 上位机一致的 Material Blue 风格
    """
    # 步骤1: 确保依赖完整
    ensure_dependencies()

    # 步骤2: 创建 Qt 应用程序
    from PyQt6.QtWidgets import QApplication
    app = QApplication(sys.argv)

    # 步骤3: 设置应用程序元数据
    app.setApplicationName("AOUSPACT Motor Controller")
    app.setOrganizationName("AOUSPACT")

    # 步骤4: 确定资源路径
    if getattr(sys, 'frozen', False):
        # PyInstaller 打包模式:从临时目录或可执行文件所在目录加载
        base_dir = Path(getattr(sys, '_MEIPASS', Path(sys.executable).parent))
    else:
        # 开发模式:从脚本所在目录加载
        base_dir = Path(__file__).parent

    # 步骤5: 加载 QSS 样式表
    qss_path = base_dir / "aouspact" / "gui" / "resources" / "style.qss"
    if qss_path.exists():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    # 步骤6: 判断使用哪种后端
    use_mock = "--mock" in sys.argv

    if use_mock:
        # 使用模拟后端 (用于开发调试)
        from aouspact.backend.mock_backend import MockBackend
        backend = MockBackend()
    else:
        # 尝试使用真机后端
        try:
            import nifpga  # noqa: F401
            from aouspact.backend.real_backend import RealNifpgaBackend
            backend = RealNifpgaBackend()
        except Exception:
            # nifpga 未安装或 NI-RIO 驱动缺失,降级为模拟模式
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(
                None, "nifpga 未安装",
                "未检测到 nifpga 包或 NI-RIO 驱动。\n"
                "将以 Mock 模式启动。\n\n"
                "安装真机支持: pip install nifpga",
            )
            from aouspact.backend.mock_backend import MockBackend
            backend = MockBackend()

    # 步骤7: 创建并显示主窗口
    from aouspact.gui.main_window import MainWindow
    window = MainWindow(backend)
    window.show()

    # 步骤8: 进入 Qt 事件循环
    sys.exit(app.exec())


if __name__ == "__main__":
    # 脚本直接运行时的入口点
    main()
