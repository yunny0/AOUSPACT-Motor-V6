# -*- coding: utf-8 -*-
"""
================================================================================
config_manager.py - JSON 配置文件加载/保存模块
================================================================================

功能说明:
    提供电机配置文件的加载和保存功能。
    配置文件格式为 JSON,包含电机运动所需的各项参数。

配置内容:
    - motor_num: 电机脉冲总数
    - direction_far: 运动方向
    - steps_per_period: 每周期步数
    - motor_period_us: 步进周期

文件格式示例:
    {
        "motor_num": 300,
        "direction_far": false,
        "steps_per_period": 32,
        "motor_period_us": 1000
    }

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, fields
from pathlib import Path

from .types import MotorConfig

logger = logging.getLogger(__name__)


class ConfigManager:
    """
    配置文件管理器。

    提供静态方法用于加载和保存电机配置。
    """

    @staticmethod
    def load(path: str | Path) -> MotorConfig:
        """
        从 JSON 文件加载电机配置。

        参数:
            path: 配置文件路径

        返回:
            MotorConfig: 解析后的配置对象

        异常:
            ValueError: 配置文件格式错误或内容无效
            OSError: 文件读取失败

        实现逻辑:
            1. 读取并解析 JSON 文件
            2. 验证 JSON 结构是否为字典
            3. 过滤有效配置字段 (忽略未知字段)
            4. 创建 MotorConfig 对象返回
        """
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            logger.error("配置文件损坏: %s — %s", path, e)
            raise ValueError(f"配置文件格式错误: {path}\n{e}") from e
        except OSError as e:
            logger.error("无法读取配置文件: %s — %s", path, e)
            raise

        # 验证 JSON 根节点类型
        if not isinstance(data, dict):
            raise ValueError(f"配置文件内容不是有效的 JSON 对象: {path}")

        # 获取 MotorConfig 的有效字段
        valid_keys = {fld.name for fld in fields(MotorConfig)}

        # 过滤掉未知字段,只保留有效配置
        filtered = {k: v for k, v in data.items() if k in valid_keys}

        # 创建配置对象
        return MotorConfig(**filtered)

    @staticmethod
    def save(path: str | Path, cfg: MotorConfig) -> None:
        """
        将电机配置保存到 JSON 文件。

        参数:
            path: 配置文件路径
            cfg: 电机配置对象

        实现逻辑:
            1. 将配置对象转换为字典
            2. 序列化为格式化的 JSON
            3. 写入文件 (使用 UTF-8 编码)

        格式化:
            - indent=2: 使用 2 空格缩进
            - ensure_ascii=False: 允许非 ASCII 字符 (如中文)
        """
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(cfg), f, indent=2, ensure_ascii=False)
