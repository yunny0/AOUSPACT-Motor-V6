# -*- coding: utf-8 -*-
"""
================================================================================
sync_slider.py - 同步滑块组件
================================================================================

功能说明:
    同步的 QSlider + QSpinBox 组合部件。

    滑块和数值框双向同步:
    - 拖动滑块 → 数值框同步更新
    - 修改数值 → 滑块同步移动
    - 两者同步发射 valueChanged 信号

特性:
    - 支持设置后缀 (如 "us", "步" 等)
    - 支持设置范围和默认值
    - 可获取/设置当前值

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSlider, QSpinBox, QWidget
from PyQt6.QtCore import Qt, pyqtSignal


class SyncSlider(QWidget):
    """
    同步滑块部件。

    组合 QSlider 和 QSpinBox,两者值同步变化。
    """

    # 值变化信号
    value_changed = pyqtSignal(int)

    def __init__(self, label: str, min_val: int = 0, max_val: int = 65535,
                 default: int = 0, parent: QWidget | None = None):
        """
        初始化同步滑块。

        参数:
            label: 标签文本
            min_val: 最小值
            max_val: 最大值
            default: 默认值
            parent: 父部件
        """
        super().__init__(parent)

        # 创建子部件
        self._label = QLabel(label, self)
        self._slider = QSlider(Qt.Orientation.Horizontal, self)
        self._spin = QSpinBox(self)

        # 设置标签宽度
        self._label.setMinimumWidth(130)

        # 设置滑块范围和值
        self._slider.setRange(min_val, max_val)
        self._slider.setValue(default)

        # 设置数值框范围和值
        self._spin.setRange(min_val, max_val)
        self._spin.setValue(default)
        self._spin.setFixedWidth(90)

        # 布局
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(self._label)
        lay.addWidget(self._slider, 1)  # 滑块拉伸
        lay.addWidget(self._spin)

        # 连接信号 (双向同步)
        self._slider.valueChanged.connect(self._spin.setValue)
        self._spin.valueChanged.connect(self._slider.setValue)
        self._spin.valueChanged.connect(self.value_changed)

    def value(self) -> int:
        """
        获取当前值。

        返回:
            当前数值
        """
        return self._spin.value()

    def set_value(self, v: int) -> None:
        """
        设置当前值。

        参数:
            v: 数值
        """
        self._spin.setValue(v)

    def set_range(self, min_val: int, max_val: int) -> None:
        """
        设置范围。

        参数:
            min_val: 最小值
            max_val: 最大值
        """
        self._slider.setRange(min_val, max_val)
        self._spin.setRange(min_val, max_val)

    def set_suffix(self, suffix: str) -> None:
        """
        设置数值框后缀。

        参数:
            suffix: 后缀文本,如 "us"、"步" 等
        """
        self._spin.setSuffix(suffix)
