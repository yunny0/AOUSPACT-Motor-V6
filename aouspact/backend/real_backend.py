# -*- coding: utf-8 -*-
"""
================================================================================
real_backend.py - NI FPGA 真机后端模块
================================================================================

功能说明:
    实现与真实 NI FPGA 硬件的通信后端,使用 nifpga 库进行寄存器读写。

硬件对应:
    本模块严格对齐 bitfile: AOUSPACT_FPGA终端_motor_ANW7P0D4Vj0.lvbitx
    签名: 08EEC25615F17FFF23696B09DBEF9E62
    目标硬件: PCIe-7856 (Kintex-7 FPGA)

寄存器映射:
    Controls (主机 → FPGA):
        - MotorNum           I32    offset=98304  Switch When Pressed
        - 停止               Bool   offset=98310  Latch When Released
        - Far        Near    Bool   offset=98314  Switch When Pressed
        - motor_fast?        Bool   offset=98318  Switch When Pressed
        - X_steps_per_Period I32   offset=98320  Switch When Pressed
        - motor_period_us    I32   offset=98324  Switch When Pressed

    Indicators (FPGA → 主机):
        - stop？             Bool   offset=98330  停止状态读回
        - 步数               I16   offset=98334  步数计数器

重要特性 (v6 修复):
    - apply_config: 写入后读回验证通信
    - start_motor: 启动前/后通信验证
    - stop: 寄存器写入之间加 50ms 延时,停止后读回验证
    - snapshot: 自动检测电机自然完成 (stop?=True 时 RUNNING→OPENED)

注意事项:
    - 寄存器名必须与 lvbitx 完全一致 (含空格、特殊字符)
    - 某些操作需要延时以确保 FPGA 处理完成
    - 使用 rearm 机制确保重复启动的可靠性

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

import logging
import time

from aouspact.core.types import FpgaState, FpgaStatusSnapshot, MotorConfig

logger = logging.getLogger(__name__)


class MotorV1Abi:
    """
    寄存器名常量类。

    与 lvbitx 文件中的寄存器名逐字匹配,包括空格和特殊字符。

    控制寄存器 (主机写入 FPGA):
        - MotorNum: 电机脉冲总数
        - 停止: 停止触发信号 (Latch When Released,一次性触发)
        - Far        Near: 运动方向 (8个空格,True=Far)
        - motor_fast?: 电机使能信号
        - X_steps_per_Period: 每周期步数
        - motor_period_us: 步进周期(微秒)

    指示寄存器 (FPGA 读回主机):
        - stop？: 停止状态读回 (全角问号)
        - 步数: 步数计数器 (I16)
    """
    # 控制寄存器
    motor_num = "MotorNum"
    stop = "停止"                            # Latch When Released
    direction = "Far        Near"            # 8 个空格, True=Far
    motor_fast = "motor_fast?"               # 电机使能
    steps_per_period = "X_steps_per_Period"
    motor_period_us = "motor_period_us"

    # 指示寄存器
    stop_readback = "stop？"                 # 全角问号 U+FF1F
    step_count = "步数"                      # I16 指示器


# 需要验证的 8 个用户寄存器集合
_REQUIRED_REGISTERS = {
    MotorV1Abi.motor_num,
    MotorV1Abi.stop,
    MotorV1Abi.direction,
    MotorV1Abi.motor_fast,
    MotorV1Abi.steps_per_period,
    MotorV1Abi.motor_period_us,
    MotorV1Abi.stop_readback,
    MotorV1Abi.step_count,
}


class RealNifpgaBackend:
    """
    NI FPGA 通信后端实现。

    使用 nifpga 库与 PCIe-7856 FPGA 设备通信,
    实现电机的打开、配置、启动、停止等操作。

    操作流程:
        1. open() - 打开 FPGA 会话
        2. apply_config() - 下发参数
        3. start_motor() - 启动电机
        4. stop() - 停止电机
        5. close() - 关闭会话
    """

    def __init__(self, abi: MotorV1Abi | None = None):
        """
        初始化后端。

        参数:
            abi: 寄存器 ABI 定义,默认使用 MotorV1Abi
        """
        self._abi = abi or MotorV1Abi()
        self._session = None
        self._state = FpgaState.CLOSED
        self._vi_running = False
        self._needs_rearm = False
        self._last_config: MotorConfig | None = None
        self._running_seen_active = False
        self._last_diag_log_ts = 0.0
        self._last_diag_signature = None

    # ── 属性 ──

    @property
    def state(self) -> FpgaState:
        """获取当前 FPGA 状态"""
        return self._state

    def _require_session(self) -> None:
        """
        检查 FPGA 会话是否已打开。

        异常:
            RuntimeError: 会话未打开时抛出
        """
        if self._session is None:
            raise RuntimeError("FPGA 会话未打开,请先执行 打开 操作。")

    def set_fault(self) -> None:
        """设置故障状态"""
        self._state = FpgaState.FAULT

    def _reset_fpga_vi(self, session, *, reason: str) -> None:
        """
        显式重置 FPGA VI。

        说明:
            按 NI 文档,未 reset 的 close/abort 可能保留 FPGA VI 之前的状态。
            这会直接导致:
              - 重新打开后第一次自动运动
              - 后续再写同样的 True/配置没有新的状态变化

        参数:
            session: FPGA 会话对象
            reason: 重置原因 (用于日志)
        """
        logger.info("重置 FPGA VI (%s)", reason)
        session.reset()
        time.sleep(0.05)

    def _read_register_safe(self, reg_name: str):
        """
        安全读取寄存器。

        参数:
            reg_name: 寄存器名称

        返回:
            寄存器值,读取失败返回 None
        """
        if self._session is None:
            return None
        try:
            return self._session.registers[reg_name].read()
        except Exception as e:
            logger.debug("读寄存器失败 %r: %s", reg_name, e)
            return None

    def _diag_snapshot(self) -> dict[str, object]:
        """
        获取诊断快照 (读取所有关键寄存器)。

        返回:
            包含所有寄存器当前值的字典
        """
        a = self._abi
        return {
            "state": self._state.name,
            "motor_fast": self._read_register_safe(a.motor_fast),
            "stop_control": self._read_register_safe(a.stop),
            "stop_readback": self._read_register_safe(a.stop_readback),
            "step_count": self._read_register_safe(a.step_count),
            "motor_num": self._read_register_safe(a.motor_num),
            "direction_far": self._read_register_safe(a.direction),
            "steps_per_period": self._read_register_safe(a.steps_per_period),
            "motor_period_us": self._read_register_safe(a.motor_period_us),
        }

    def _log_diag_snapshot(self, label: str, *, level: int = logging.INFO) -> None:
        """
        记录诊断快照到日志。

        参数:
            label: 快照标签 (用于标识时机)
            level: 日志级别
        """
        snap = self._diag_snapshot()
        logger.log(
            level,
            "[DIAG] %s | state=%s motor_fast=%r stop_ctl=%r stop?=%r step_count=%r "
            "motor_num=%r dir_far=%r x_steps=%r period_us=%r",
            label,
            snap["state"],
            snap["motor_fast"],
            snap["stop_control"],
            snap["stop_readback"],
            snap["step_count"],
            snap["motor_num"],
            snap["direction_far"],
            snap["steps_per_period"],
            snap["motor_period_us"],
        )
        return snap

    def _verify_config_readback(self, cfg: MotorConfig, *, label: str) -> None:
        """
        验证配置是否正确写入 FPGA。

        参数:
            cfg: 期望的配置值
            label: 验证时机标签
        """
        snap = self._diag_snapshot()
        mismatches = []
        checks = [
            ("motor_num", snap["motor_num"], cfg.motor_num),
            ("direction_far", snap["direction_far"], cfg.direction_far),
            ("steps_per_period", snap["steps_per_period"], cfg.steps_per_period),
            ("motor_period_us", snap["motor_period_us"], cfg.motor_period_us),
        ]
        for name, actual, expected in checks:
            if actual is not None and actual != expected:
                mismatches.append(f"{name}: expected={expected!r}, actual={actual!r}")

        if mismatches:
            logger.error("[DIAG] %s | 配置读回不一致: %s", label, "; ".join(mismatches))
        else:
            logger.info("[DIAG] %s | 配置读回一致", label)

    def _prime_controls_before_run(self, session) -> None:
        """
        在运行前预置关键控制寄存器。

        目的:
            避免 VI 一启动就误动作
        """
        try:
            session.registers[self._abi.motor_fast].write(False)
            logger.debug("  预置 motor_fast? = False")
        except Exception as e:
            logger.warning("  预置 motor_fast? 失败: %s", e)

        try:
            session.registers[self._abi.stop].write(False)
            logger.debug("  预置 停止 = False")
        except Exception as e:
            logger.warning("  预置 停止 失败: %s", e)

    # ── 打开/关闭 ──

    def _write_motion_config(self, session, cfg: MotorConfig) -> None:
        """
        写入运动配置到 FPGA。

        参数:
            session: FPGA 会话
            cfg: 电机配置
        """
        a = self._abi
        session.registers[a.motor_num].write(cfg.motor_num)
        session.registers[a.direction].write(cfg.direction_far)
        session.registers[a.steps_per_period].write(cfg.steps_per_period)
        session.registers[a.motor_period_us].write(cfg.motor_period_us)

    def _copy_config(self, cfg: MotorConfig) -> MotorConfig:
        """
        复制配置对象。

        参数:
            cfg: 原始配置

        返回:
            配置副本
        """
        return MotorConfig(
            motor_num=cfg.motor_num,
            direction_far=cfg.direction_far,
            steps_per_period=cfg.steps_per_period,
            motor_period_us=cfg.motor_period_us,
        )

    def _mark_rearm_required(self, *, reason: str) -> None:
        """
        标记需要重新初始化 (rearm) FPGA。

        参数:
            reason: 标记原因
        """
        self._vi_running = False
        self._needs_rearm = True
        self._running_seen_active = False
        logger.info("下次启动前将重置 FPGA VI (%s)", reason)

    def _rearm_for_next_start(self) -> None:
        """
        为下次启动重新初始化 FPGA。

        实现:
            1. 重置 FPGA VI
            2. 预置控制寄存器
            3. 重新下发配置
            4. 验证配置
        """
        self._require_session()
        if self._last_config is None:
            raise RuntimeError("找不到已应用的电机参数,请先重置配置再启动")

        logger.info("启动前重置 FPGA VI 并重新下发配置...")
        self._reset_fpga_vi(self._session, reason="rearm-before-start")
        self._prime_controls_before_run(self._session)
        self._write_motion_config(self._session, self._last_config)
        self._log_diag_snapshot("rearm.after_reapply", level=logging.INFO)
        self._verify_config_readback(self._last_config, label="rearm.after_reapply")
        self._needs_rearm = False
        self._vi_running = False

    def open(self, bitfile: str, resource: str = "RIO0") -> None:
        """
        打开 FPGA 会话。

        参数:
            bitfile: bitfile 文件路径
            resource: FPGA 资源名 (NI MAX 中的名称)

        实现流程:
            1. 检测 nifpga 是否安装
            2. 处理非 ASCII 路径 (创建临时副本)
            3. 打开会话引用
            4. 验证寄存器存在
            5. 重置 FPGA VI
            6. 预置控制寄存器
            7. 通信验证

        异常:
            RuntimeError: 打开失败时抛出
        """
        # 防止重复打开
        if self._session is not None:
            logger.warning("检测到已有 FPGA 会话,先关闭旧会话再重新打开")
            self.close()

        # 导入 nifpga
        try:
            from nifpga import Session
        except ImportError as e:
            raise RuntimeError(
                "nifpga 未安装。请运行: pip install nifpga\n"
                "并确保已安装 NI-RIO 驱动。"
            ) from e

        # 处理 Unicode 路径
        actual_bitfile = bitfile
        try:
            bitfile.encode("ascii")
        except UnicodeEncodeError:
            import os, shutil, tempfile
            logger.warning("Bitfile 路径含非 ASCII 字符,创建临时副本: %s", bitfile)
            tmp_dir = tempfile.mkdtemp(prefix="aouspact_")
            tmp_path = os.path.join(tmp_dir, "motor.lvbitx")
            shutil.copy2(bitfile, tmp_path)
            actual_bitfile = tmp_path
            logger.info("临时 Bitfile: %s", actual_bitfile)

        logger.info("打开 FPGA: bitfile=%s, resource=%s", actual_bitfile, resource)

        # 创建会话
        try:
            session = Session(bitfile=actual_bitfile, resource=resource, no_run=True)
        except Exception as e:
            logger.error("Session 创建失败: %s", e)
            raise RuntimeError(
                f"无法打开 FPGA 会话。\n"
                f"Bitfile: {bitfile}\n"
                f"Resource: {resource}\n"
                f"错误: {e}\n\n"
                f"请检查:\n"
                f"1. NI MAX 中资源名是否为 '{resource}'\n"
                f"2. FPGA 设备是否已连接并上电\n"
                f"3. NI-RIO 驱动是否已安装"
            ) from e

        # 验证寄存器
        regs = set(session.registers.keys())
        missing = _REQUIRED_REGISTERS - regs
        if missing:
            logger.error("缺少寄存器: %s", missing)
            logger.error("可用寄存器: %s", regs)
            for r in sorted(regs):
                logger.debug("  寄存器 repr: %r", r)
            session.close()
            raise RuntimeError(
                f"Bitfile 缺少必要寄存器: {missing}\n"
                f"可用寄存器: {regs}\n"
                f"请确认选择了正确版本的 Bitfile"
            )

        # 重置 FPGA VI
        try:
            self._reset_fpga_vi(session, reason="open-before-run")
        except Exception as e:
            logger.error("FPGA VI reset 失败: %s", e)
            session.close()
            raise RuntimeError(
                f"FPGA VI reset 失败: {e}\n"
                f"可能原因: Bitfile 与 FPGA 硬件不匹配,或设备当前状态异常"
            ) from e

        # 预置控制寄存器
        self._prime_controls_before_run(session)

        self._session = session
        self._vi_running = False
        self._needs_rearm = False
        self._last_config = None
        snap = self._log_diag_snapshot("open.after_reference")
        if snap["motor_fast"] not in (None, False):
            logger.warning("[DIAG] open.after_reference | motor_fast? 异常为 True,引用打开后控制量已异常")
        if snap["step_count"] not in (None, 0):
            logger.warning("[DIAG] open.after_reference | 步数初值异常为 %r,VI 可能未真正回到空闲态", snap["step_count"])

        logger.info("寄存器验证通过 (8/8)")

        # 通信验证
        try:
            stop_val = session.registers[self._abi.stop_readback].read()
            step_val = session.registers[self._abi.step_count].read()
            logger.info("通信验证: stop？=%s, 步数=%d", stop_val, step_val)
        except Exception as e:
            logger.error("通信验证失败: %s", e)
            self._session.close()
            self._session = None
            raise RuntimeError(f"FPGA 通信验证失败: {e}")

        self._state = FpgaState.OPENED
        self._vi_running = False
        self._needs_rearm = False
        self._last_config = None
        self._running_seen_active = False
        self._last_diag_log_ts = 0.0
        self._last_diag_signature = None
        logger.info("FPGA 引用已打开(VI 尚未运行): %s @ %s", bitfile, resource)

    def close(self) -> None:
        """
        关闭 FPGA 会话。

        实现:
            1. 重置 FPGA VI
            2. 关闭会话
            3. 重置所有状态
        """
        if self._session is not None:
            logger.info("关闭 FPGA 会话...")
            try:
                self._reset_fpga_vi(self._session, reason="close")
            except Exception as e:
                logger.warning("关闭前 reset 失败,继续尝试关闭会话: %s", e)

            try:
                self._session.close(reset_if_last_session=True)
                logger.info("已关闭 (reset_if_last_session=True)")
            except TypeError:
                try:
                    self._session.close()
                    logger.info("已关闭 (normal)")
                except Exception as e:
                    logger.error("关闭失败: %s", e)
            except Exception as e:
                logger.error("关闭失败: %s", e)
            self._session = None
        self._state = FpgaState.CLOSED
        self._vi_running = False
        self._needs_rearm = False
        self._last_config = None
        self._running_seen_active = False
        self._last_diag_log_ts = 0.0
        self._last_diag_signature = None

    # ── 配置 ──

    def apply_config(self, cfg: MotorConfig) -> None:
        """
        应用电机配置参数到 FPGA。

        参数:
            cfg: 电机配置对象

        实现:
            1. 写入所有配置寄存器
            2. 保存配置副本
            3. 验证写入结果

        异常:
            RuntimeError: 写入失败时抛出
        """
        self._require_session()
        s = self._session
        a = self._abi

        logger.info("写入配置:")
        logger.info("  MotorNum         = %d", cfg.motor_num)
        logger.info("  Direction (Far)  = %s", cfg.direction_far)
        logger.info("  StepsPerPeriod   = %d", cfg.steps_per_period)
        logger.info("  MotorPeriod_us   = %d", cfg.motor_period_us)

        # 写入配置
        self._write_motion_config(s, cfg)
        self._last_config = self._copy_config(cfg)
        self._log_diag_snapshot("apply.after_write", level=logging.INFO)
        self._verify_config_readback(cfg, label="apply.after_write")

        # 验证通信
        try:
            stop_rb = s.registers[a.stop_readback].read()
            step_val = s.registers[a.step_count].read()
            logger.info("配置写入完成, 通信验证: stop？=%s, 步数=%d", stop_rb, step_val)
        except Exception as e:
            logger.error("配置写入后通信验证失败: %s", e)
            raise RuntimeError(f"配置写入后 FPGA 通信丢失: {e}")

    # ── 电机控制 ──

    def start_motor(self) -> None:
        """
        启动电机运行。

        前置条件:
            - FPGA 会话已打开
            - 配置已应用

        实现:
            1. 检查通信
            2. 如需要则重新初始化
            3. 启动 FPGA VI
            4. 写入 False→True 确保上升沿
            5. 验证启动结果

        异常:
            RuntimeError: 启动失败时抛出
        """
        self._require_session()

        # 启动前通信检查
        try:
            stop_rb = self._session.registers[self._abi.stop_readback].read()
            step_val = self._session.registers[self._abi.step_count].read()
            logger.info("启动前: stop？=%s, 步数=%d", stop_rb, step_val)
        except Exception as e:
            logger.error("启动前通信检查失败: %s", e)
            raise RuntimeError(f"FPGA 通信丢失,无法启动: {e}")

        # 必要时重新初始化
        if self._needs_rearm:
            self._rearm_for_next_start()
            try:
                stop_rb = self._session.registers[self._abi.stop_readback].read()
                step_val = self._session.registers[self._abi.step_count].read()
                logger.info("重置后启动前: stop？=%s, 步数=%d", stop_rb, step_val)
            except Exception as e:
                logger.error("重置后启动前验证失败: %s", e)
                raise RuntimeError(f"重置后 FPGA 通信丢失: {e}")

        # 启动 FPGA VI
        if not self._vi_running:
            self._prime_controls_before_run(self._session)
            self._log_diag_snapshot("start.before_run", level=logging.INFO)
            try:
                self._session.run()
            except Exception as e:
                logger.error("启动时 FPGA VI run 失败: %s", e)
                raise RuntimeError(f"启动时 FPGA VI run 失败: {e}") from e
            self._vi_running = True
            time.sleep(0.05)
            self._log_diag_snapshot("start.after_run", level=logging.INFO)

        # 写入 False→True 确保干净的上升沿
        logger.info("启动电机: motor_fast? = False -> True")
        self._session.registers[self._abi.motor_fast].write(False)
        self._log_diag_snapshot("start.after_false", level=logging.INFO)
        time.sleep(0.02)
        self._session.registers[self._abi.motor_fast].write(True)
        self._state = FpgaState.RUNNING
        self._running_seen_active = not stop_rb
        snap = self._log_diag_snapshot("start.after_true", level=logging.INFO)
        if snap["motor_fast"] is not None and snap["motor_fast"] is not True:
            logger.error("[DIAG] start.after_true | motor_fast? 读回不是 True,启动信号没有真正置上")

        # 启动后验证
        time.sleep(0.05)
        try:
            stop_rb = self._session.registers[self._abi.stop_readback].read()
            if not stop_rb:
                self._running_seen_active = True
            logger.info("启动后 50ms: stop？=%s", stop_rb)
        except Exception as e:
            logger.warning("启动后读取验证失败: %s", e)

        self._log_diag_snapshot("start.after_50ms", level=logging.INFO)
        logger.info("状态 → RUNNING")

    def stop(self) -> None:
        """
        停止电机运行。

        实现:
            1. 写入停止信号 (Latch When Released)
            2. 延时等待 FPGA 处理
            3. 关闭电机使能
            4. 延时等待停止完成
            5. 读回验证

        异常:
            操作失败时设置 FAULT 状态并抛出
        """
        self._require_session()
        self._state = FpgaState.STOPPING
        logger.info("停止电机...")
        try:
            # 1) 停止是 Latch When Released: 写 True 后 FPGA 自动复位
            self._session.registers[self._abi.stop].write(True)
            logger.debug("  停止 = True (Latch)")

            # 2) 等待 FPGA 处理 Latch 信号
            time.sleep(0.05)

            # 3) 关闭电机使能
            self._session.registers[self._abi.motor_fast].write(False)
            logger.debug("  motor_fast? = False")

            # 4) 等待 FPGA 完成停止流程
            time.sleep(0.05)

            # 5) 读回验证
            stop_rb = self._session.registers[self._abi.stop_readback].read()
            step_val = self._session.registers[self._abi.step_count].read()
            logger.info("停止后验证: stop？=%s, 步数=%d — 通信正常", stop_rb, step_val)
            self._log_diag_snapshot("stop.after_sequence", level=logging.INFO)
        except Exception as e:
            logger.error("停止时寄存器操作失败: %s → FAULT", e)
            self._state = FpgaState.FAULT
            raise
        self._state = FpgaState.OPENED
        self._mark_rearm_required(reason="stop")
        logger.info("电机已停止 → OPENED")

    def emergency_stop(self) -> None:
        """
        紧急停止电机。

        与普通 stop 的区别:
            - 更快的响应
            - 保留会话打开状态
            - 记录警告日志

        实现:
            1. 立即写入停止信号
            2. 立即关闭使能
            3. 验证通信
            4. 标记需要重新初始化
        """
        logger.warning("紧急停止!")
        self._state = FpgaState.STOPPING
        try:
            if self._session is not None:
                self._session.registers[self._abi.stop].write(True)
                time.sleep(0.02)
                self._session.registers[self._abi.motor_fast].write(False)
                time.sleep(0.05)
                # 紧急停止后尝试验证
                try:
                    stop_rb = self._session.registers[self._abi.stop_readback].read()
                    logger.warning("紧急停止后 stop？=%s", stop_rb)
                except Exception:
                    pass
                self._log_diag_snapshot("estop.after_sequence", level=logging.WARNING)
                self._state = FpgaState.OPENED
                self._mark_rearm_required(reason="emergency-stop")
        except Exception as e:
            logger.error("紧急停止通信异常: %s", e)
            self._state = FpgaState.FAULT
        else:
            logger.warning("紧急停止完成,会话保持打开")

    def clear_fault(self) -> None:
        """
        清除故障状态。

        实现:
            - 状态恢复为 OPENED
            - 重置运行标记
        """
        self._state = FpgaState.OPENED
        self._vi_running = False
        self._needs_rearm = False
        self._running_seen_active = False

    # ── 状态 ──

    def snapshot(self) -> FpgaStatusSnapshot:
        """
        获取 FPGA 状态快照。

        实现:
            1. 读取所有指示寄存器
            2. 检测电机自然完成
            3. 周期性记录诊断日志

        返回:
            FpgaStatusSnapshot: 当前状态
        """
        stop_rb = False
        step_count = 0
        motor_fast = None
        if self._session is not None:
            try:
                stop_rb = self._session.registers[self._abi.stop_readback].read()
                step_count = self._session.registers[self._abi.step_count].read()
                motor_fast = self._session.registers[self._abi.motor_fast].read()
            except Exception as e:
                logger.error("读取状态失败: %s", e)
                self._state = FpgaState.FAULT

            # 检测电机自然完成
            if self._state == FpgaState.RUNNING and not stop_rb:
                self._running_seen_active = True
            elif self._state == FpgaState.RUNNING and self._running_seen_active and stop_rb:
                logger.info("检测到电机自然完成 (stop？=True, 步数=%d), 状态 → OPENED",
                            step_count)
                # 关闭 motor_fast? 以匹配 FPGA 实际状态
                try:
                    self._session.registers[self._abi.motor_fast].write(False)
                except Exception:
                    pass
                self._state = FpgaState.OPENED
                self._mark_rearm_required(reason="natural-complete")

            # 诊断日志 (限频)
            now = time.time()
            diag_sig = (self._state, stop_rb, step_count, motor_fast)
            if (
                diag_sig != self._last_diag_signature
                and (now - self._last_diag_log_ts >= 0.2 or self._state != FpgaState.RUNNING)
            ):
                self._last_diag_signature = diag_sig
                self._last_diag_log_ts = now
                logger.debug(
                    "[DIAG] poll | state=%s motor_fast=%r stop?=%r step_count=%r",
                    self._state.name, motor_fast, stop_rb, step_count,
                )

        return FpgaStatusSnapshot(
            state=self._state,
            stop_readback=stop_rb,
            step_count=step_count,
            motor_fast=motor_fast,
        )
