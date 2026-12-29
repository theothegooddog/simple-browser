"""Draws the app icon (a frosty globe in a snowy night sky) and writes icon.icns via iconutil."""
import math
import random
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                         QRadialGradient)

OUT = Path(__file__).parent
app = QGuiApplication(sys.argv)


def draw(size):
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 1024, size / 1024)

    body = QPainterPath()
    body.addRoundedRect(QRectF(100, 100, 824, 824), 185, 185)
    sky = QLinearGradient(QPointF(100, 100), QPointF(924, 924))
    sky.setColorAt(0, QColor("#0e2a66"))
    sky.setColorAt(0.55, QColor("#3a5fd9"))
    sky.setColorAt(1, QColor("#a07cff"))
    p.fillPath(body, sky)
    p.setClipPath(body)

    glow = QRadialGradient(QPointF(330, 250), 520)
    glow.setColorAt(0, QColor(255, 255, 255, 70))
    glow.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillRect(QRectF(100, 100, 824, 824), glow)

    # globe: a soft halo, then the lines
    c, r = QPointF(512, 480), 255
    halo = QRadialGradient(c, r * 1.35)
    halo.setColorAt(0.6, QColor(190, 225, 255, 70))
    halo.setColorAt(1, QColor(190, 225, 255, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(halo)
    p.drawEllipse(c, r * 1.35, r * 1.35)
    lines = QLinearGradient(QPointF(512, 225), QPointF(512, 735))
    lines.setColorAt(0, QColor("#ffffff"))
    lines.setColorAt(1, QColor("#cfe6ff"))
    p.setPen(QPen(lines, 32, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(c, r, r)
    p.drawEllipse(c, r * 0.45, r)
    p.drawLine(QPointF(512 - r, 480), QPointF(512 + r, 480))
    for dy in (-145, 145):
        half = (r * r - dy * dy) ** 0.5
        p.drawLine(QPointF(512 - half, 480 + dy), QPointF(512 + half, 480 + dy))

    # snowdrift along the bottom
    drift = QPainterPath(QPointF(80, 760))
    drift.cubicTo(QPointF(300, 660), QPointF(520, 800), QPointF(700, 720))
    drift.cubicTo(QPointF(820, 670), QPointF(900, 700), QPointF(950, 690))
    drift.lineTo(950, 950)
    drift.lineTo(80, 950)
    drift.closeSubpath()
    snow = QLinearGradient(QPointF(0, 680), QPointF(0, 924))
    snow.setColorAt(0, QColor("#ffffff"))
    snow.setColorAt(1, QColor("#d6e4ff"))
    p.setPen(Qt.PenStyle.NoPen)
    p.fillPath(drift, snow)

    # falling flakes
    rng = random.Random(7)
    p.setBrush(QColor(255, 255, 255, 220))
    for _ in range(26):
        x, y = rng.uniform(140, 890), rng.uniform(140, 680)
        if math.dist((x, y), (512, 480)) < r + 40:
            continue
        rad = rng.uniform(6, 14)
        p.drawEllipse(QPointF(x, y), rad, rad)
    p.end()
    return img


iconset = OUT / "icon.iconset"
iconset.mkdir(exist_ok=True)
for s in (16, 32, 128, 256, 512):
    draw(s).save(str(iconset / f"icon_{s}x{s}.png"))
    draw(s * 2).save(str(iconset / f"icon_{s}x{s}@2x.png"))
subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(OUT / "icon.icns")], check=True)
print("wrote", OUT / "icon.icns")
