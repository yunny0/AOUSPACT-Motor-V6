# -*- coding: utf-8 -*-
"""
================================================================================
led_indicator.py - LED 指示灯组件
================================================================================

功能说明:
    圆形 LED 指示灯部件,带渐变和发光效果。

视觉效果:
    - 关闭状态: 灰色圆形
    - 打开状态: 指定颜色圆形,带径向渐变和发光效果

实现:
    - 使用 QPainter 绘制
    - QRadialGradient 实现 3D 效果
    - 发光效果通过半透明外圈实现

作者: AOUSPACT Team
================================================================================
"""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QPainter, QRadialGradient
from PyQt6.QtWidgets import QWidget


class LedIndicator(QWidget):
    """
    圆形 LED 指示灯部件。

    特性:
        - 可自定义颜色
        - 开启/关闭两种状态
        - 3D 渐变视觉效果
        - 开启时有发光效果
    """

    def __init__(self, parent: QWidget | None = None):
        """
        初始化 LED 指示灯。
        """
        super().__init__(parent)
        self._color = QColor("#9E9E9E")  # 默认灰色
        self._on = False  # 默认关闭

    def color(self) -> QColor:
        """获取 LED 颜色"""
        return self._color

    def is_on(self) -> bool:
        """获取 LED 状态"""
        return self._on

    def set_color(self, c: QColor) -> None:
        """
        设置 LED 颜色。

        参数:
            c: QColor 对象
        """
        self._color = c
        self.update()

    def set_on(self, on: bool) -> None:
        """
        设置 LED 状态。

        参数:
            on: True=点亮, False=熄灭
        """
        if self._on != on:
            self._on = on
            self.update()

    def sizeHint(self) -> QSize:
        """推荐大小"""
        return QSize(20, 20)

    def minimumSizeHint(self) -> QSize:
        """最小大小"""
        return QSize(12, 12)

    def paintEvent(self, _event) -> None:
        """
        绘制 LED。

        实现:
            - 开启状态: 使用指定颜色,带径向渐变和发光
            - 关闭状态: 使用灰色,简单渐变
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 计算尺寸
        side = min(self.width(), self.height())
        r = side / 2.0 - 1.0
        cx, cy = self.width() / 2.0, self.height() / 2.0

        if self._on:
            # 开启状态: 指定颜色 + 发光效果
            base = self._color

            # 外圈发光
            glow = QColor(base)
            glow.setAlpha(60)
            painter.setBrush(glow)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(int(cx - r), int(cy - r), int(2 * r), int(2 * r))

            # 内圈渐变
            grad = QRadialGradient(cx, cy, r)
            grad.setColorAt(0.0, base.lighter(160))   # 中心亮
            grad.setColorAt(0.5, base)                # 中间本色
            grad.setColorAt(1.0, base.darker(130))   # 边缘暗
            painter.setBrush(grad)
            painter.drawEllipse(int(cx - r * 0.8), int(cy - r * 0.8),
                                int(2 * r * 0.8), int(2 * r * 0.8))
        else:
            # 关闭状态: 灰色
            off = QColor("#E0E0E0")
            grad = QRadialGradient(cx, cy, r)
            grad.setColorAt(0.0, off.lighter(110))
            grad.setColorAt(1.0, off.darker(110))
            painter.setBrush(grad)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(int(cx - r * 0.8), int(cy - r * 0.8),
                                int(2 * r * 0.8), int(2 * r * 0.8))
        painter.end()
