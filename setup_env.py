# -*- coding: utf-8 -*-
"""
================================================================================
setup_env.py - AOUSPACT Motor V1 环境依赖检测与安装脚本
================================================================================

功能说明:
    本脚本用于检测和安装 AOUSPACT Motor Controller 所需的 Python 环境依赖。
    可单独运行进行环境检查,也可被 main.py 或 build.bat 自动调用。

检测内容:
    1. Python 版本 (需要 >= 3.10 的 64 位 Python)
    2. pip 包依赖 (PyQt6, numpy, nifpga)
    3. NI-RIO 驱动 (仅 Windows,仅真机模式需要)

使用方式:
    python setup_env.py          # 检测 + 自动安装缺失包
    python setup_env.py --check  # 仅检测,不安装
    python setup_env.py --quiet  # 安静模式(只输出错误)

返回值:
    0: 所有必需依赖就绪
    1: 缺少必需依赖

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

import subprocess
import sys
import importlib
import platform
import struct
from pathlib import Path


# ============================================================================
# 依赖定义
# ============================================================================
# 格式: (import名称, pip包名, 最低版本, 是否必需)
# - 必需: 缺少时自动安装
# - 可选: 缺少时仅提示,不自动安装

REQUIREMENTS: list[tuple[str, str, str, bool]] = [
    ("PyQt6",   "PyQt6",   "6.5",  True),   # Qt图形界面框架
    ("numpy",   "numpy",   "1.24", True),   # 数值计算库
    ("nifpga",  "nifpga",  "",     False),  # NI FPGA接口 (可选,真机模式需要)
]


# ============================================================================
# 检测工具函数
# ============================================================================

def _check_python() -> list[str]:
    """
    检测 Python 环境是否满足要求。

    检测项:
        1. Python 版本必须 >= 3.10
        2. 必须是 64 位 Python

    返回:
        问题列表,空列表表示没有问题
    """
    issues = []
    major, minor = sys.version_info[:2]

    # 检查 Python 版本
    if (major, minor) < (3, 10):
        issues.append(f"Python >= 3.10 required, found {major}.{minor}")

    # 检查 Python 位数
    if struct.calcsize("P") * 8 != 64:
        issues.append("需要 64 位 Python")

    return issues


def _import_version(module: str) -> str | None:
    """
    尝试导入模块并获取其版本号。

    参数:
        module: 模块的 import 名称

    返回:
        - 版本字符串 (如 "6.5.0")
        - "installed" (无法获取版本但导入成功)
        - None (导入失败)

    特殊处理:
        - PyQt6: 使用 PYQT_VERSION_STR 获取版本
    """
    try:
        mod = importlib.import_module(module)

        # PyQt6 特殊处理:使用 Qt 内置版本常量
        if module == "PyQt6":
            try:
                from PyQt6.QtCore import PYQT_VERSION_STR
                return PYQT_VERSION_STR
            except Exception:
                pass

        # 尝试常见版本属性
        for attr in ("__version__", "VERSION", "version"):
            v = getattr(mod, attr, None)
            if v:
                return str(v)

        # 无法获取版本,但模块已安装
        return "installed"

    except ImportError:
        return None


def _meets_min_version(installed: str, minimum: str) -> bool:
    """
    比较已安装版本是否满足最低版本要求。

    参数:
        installed: 已安装的版本字符串
        minimum: 最低要求的版本字符串

    返回:
        True: 版本满足要求
        False: 版本过低

    实现逻辑:
        1. 最低版本为空:总是返回 True
        2. 使用 packaging.version 进行语义化版本比较
        3. 如果失败,回退为简单的数字比较
    """
    if not minimum or installed in ("installed",):
        return True

    try:
        # 使用专业的版本比较库
        from packaging.version import Version
        return Version(installed) >= Version(minimum)
    except Exception:
        # 回退方案:比较版本号的前几段
        def _tup(s):
            parts = s.split(".")
            return tuple(int(x) for x in parts[:3] if x.isdigit())

        return _tup(installed) >= _tup(minimum)


def _ni_rio_installed() -> bool | None:
    """
    检测 NI-RIO 驱动是否已安装 (仅 Windows)。

    检测方法:
        检查 Windows 注册表中是否存在 NI-RIO 相关键值

    返回:
        - True: NI-RIO 已安装
        - False: NI-RIO 未安装
        - None: 非 Windows 系统,跳过检测
    """
    if platform.system() != "Windows":
        return None

    try:
        import winreg
        # 检查 64位 和 32位 注册表视图
        for hive in (winreg.HKEY_LOCAL_MACHINE,):
            for path in (
                r"SOFTWARE\National Instruments\NI-RIO",
                r"SOFTWARE\WOW6432Node\National Instruments\NI-RIO",
            ):
                try:
                    with winreg.OpenKey(hive, path):
                        return True
                except FileNotFoundError:
                    continue
        return False
    except Exception:
        return None


# ============================================================================
# 安装函数
# ============================================================================

def _pip_install(packages: list[str], quiet: bool = False) -> bool:
    """
    使用 pip 安装指定的包列表。

    参数:
        packages: 要安装的 pip 包名列表
        quiet: 是否使用静默模式

    返回:
        True: 安装成功
        False: 安装失败
    """
    cmd = [sys.executable, "-m", "pip", "install", *packages]
    if quiet:
        cmd += ["-q"]
    result = subprocess.run(cmd)
    return result.returncode == 0


# ============================================================================
# 主流程
# ============================================================================

def check_and_install(
    check_only: bool = False,
    quiet: bool = False,
) -> bool:
    """
    检测所有依赖,缺失时自动安装。

    参数:
        check_only: True=仅检测不安装, False=检测并安装
        quiet: True=静默模式只输出错误, False=显示详细信息

    返回:
        True: 所有必需依赖就绪或已安装
        False: 缺少必需依赖

    检测流程:
        1. 检查 Python 版本
        2. 检查 pip 包是否安装及版本
        3. 检查 NI-RIO 驱动 (仅 Windows)
        4. 自动安装缺失的必需包
    """
    def log(msg: str):
        """日志输出函数"""
        if not quiet:
            print(msg)

    # 打印标题
    log("=" * 54)
    log("  AOUSPACT Motor V1 — 环境检测")
    log("=" * 54)

    # 1. Python 版本检测
    py_issues = _check_python()
    if py_issues:
        for iss in py_issues:
            print(f"[ERROR] {iss}")
        return False
    log(f"[OK] Python {sys.version.split()[0]}  ({platform.architecture()[0]})")

    # 2. pip 包检测
    missing_required: list[str] = []   # 缺少的必需包
    missing_optional: list[str] = []  # 缺少的可选包

    for import_name, pip_name, min_ver, required in REQUIREMENTS:
        ver = _import_version(import_name)
        if ver is None:
            # 包未安装
            status = "未安装"
            if required:
                missing_required.append(pip_name)
                log(f"[MISS] {pip_name:<18} {status}")
            else:
                missing_optional.append(pip_name)
                log(f"[OPT ] {pip_name:<18} {status}  (可选,真机模式需要)")
        elif min_ver and not _meets_min_version(ver, min_ver):
            # 版本过低
            status = f"v{ver} < v{min_ver} (需升级)"
            if required:
                missing_required.append(f"{pip_name}>={min_ver}")
                log(f"[WARN] {pip_name:<18} {status}")
            else:
                log(f"[WARN] {pip_name:<18} {status}")
        else:
            # 版本满足要求
            log(f"[OK ] {pip_name:<18} v{ver}")

    # 3. NI-RIO 驱动检测
    ni_status = _ni_rio_installed()
    if ni_status is True:
        log("[OK ] NI-RIO 驱动          已安装")
    elif ni_status is False:
        log("[OPT] NI-RIO 驱动          未安装  (真机模式需要,Mock 模式不需要)")
        log("      下载: https://www.ni.com/downloads  搜索 NI-RIO")
    else:
        log("[OPT] NI-RIO 驱动          跳过检测 (非 Windows)")

    log("")

    # 4. 安装缺失的必需包
    if not check_only and missing_required:
        log(f"[自动安装] 必需依赖: {', '.join(missing_required)}")
        if not _pip_install(missing_required, quiet=quiet):
            print("[ERROR] 自动安装失败,请手动运行:")
            print(f"        pip install {' '.join(missing_required)}")
            return False
        log("[OK] 必需依赖安装完成")
        log("")

    # 5. 提示可选包
    if not check_only and missing_optional:
        log(f"[跳过] 可选依赖未安装: {', '.join(missing_optional)}")
        log("       如需真机模式,请运行: pip install nifpga")
        log("")

    # 6. 最终状态判断
    all_required_ok = len(missing_required) == 0 or not check_only
    if all_required_ok and not check_only:
        log("[READY] 环境检测完成,应用可以启动。")
    elif check_only and missing_required:
        log(f"[WARN] 缺少必需依赖: {', '.join(missing_required)}")

    log("=" * 54)
    return len(missing_required) == 0 or not check_only


# ============================================================================
# 命令行入口
# ============================================================================

if __name__ == "__main__":
    # 解析命令行参数
    check_only = "--check" in sys.argv
    quiet      = "--quiet" in sys.argv

    # 执行检测并返回退出码
    ok = check_and_install(check_only=check_only, quiet=quiet)
    sys.exit(0 if ok else 1)
