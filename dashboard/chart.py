from typing import Optional, List, Dict, Any
import pandas as pd
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QPen, QColor, QFont, QPainterPath, QLinearGradient
from PySide6.QtWidgets import QWidget

from config import ENGINE_BRAND_NAME


class CandlestickChartWidget(QWidget):
    """MT5 Pro Candlestick Chart v10.0: BB, EMA 9/21/50/200, Fibo Golden Zone, FVG, Asian Range, S/R, Entry/SL/TP."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(390)
        self.setMouseTracking(True)
        self.full_df: Optional[pd.DataFrame] = None
        self.df: Optional[pd.DataFrame] = None
        self.visible_bars: int = 85
        self.symbol_label: str = "-"
        self.timeframe_label: str = "M5"
        self.digits: int = 2
        self.bid: Optional[float] = None
        self.ask: Optional[float] = None
        self.position_overlay: Optional[dict] = None
        self.signal_marker: Optional[dict] = None
        self.swing_sr: Optional[dict] = None
        self.fibo_data: Optional[dict] = None
        self.fvg_zones: List[Dict[str, Any]] = []
        self.asian_range: Optional[dict] = None
        self.show_fibo: bool = True
        self.show_fvg: bool = True
        self.show_asian: bool = True
        self.mouse_pos: Optional[QPointF] = None

    def set_zoom_bars(self, bars: int):
        self.visible_bars = max(35, min(180, int(bars)))
        if self.full_df is not None:
            self.df = self.full_df.tail(self.visible_bars).copy()
        self.update()

    def zoom_in(self):
        self.set_zoom_bars(self.visible_bars - 15)

    def zoom_out(self):
        self.set_zoom_bars(self.visible_bars + 15)

    def wheelEvent(self, event):
        if event.angleDelta().y() > 0:
            self.zoom_in()
        elif event.angleDelta().y() < 0:
            self.zoom_out()
        event.accept()

    def mouseMoveEvent(self, event):
        self.mouse_pos = event.position()
        self.update()

    def leaveEvent(self, event):
        self.mouse_pos = None
        self.update()

    def update_chart(
        self,
        df: pd.DataFrame,
        symbol_label: str,
        timeframe_label: str,
        digits: int = 2,
        bid: Optional[float] = None,
        ask: Optional[float] = None,
        position_overlay: Optional[dict] = None,
        signal_marker: Optional[dict] = None,
        swing_sr: Optional[dict] = None,
        fibo_data: Optional[dict] = None,
        fvg_zones: List[Dict[str, Any]] = None,
        asian_range: Optional[dict] = None,
    ):
        if df is not None and not df.empty:
            live_df = df.copy()
            if bid is not None and bid > 0:
                b = float(bid)
                last_idx = live_df.index[-1]
                live_df.at[last_idx, "close"] = b
                if b > float(live_df.at[last_idx, "high"]):
                    live_df.at[last_idx, "high"] = b
                if b < float(live_df.at[last_idx, "low"]):
                    live_df.at[last_idx, "low"] = b
            self.full_df = live_df
            self.df = live_df.tail(self.visible_bars).copy()
        else:
            self.full_df = None
            self.df = None

        self.symbol_label = symbol_label
        self.timeframe_label = timeframe_label
        self.digits = digits
        self.bid = bid
        self.ask = ask
        self.position_overlay = position_overlay
        self.signal_marker = signal_marker
        self.swing_sr = swing_sr
        self.fibo_data = fibo_data
        self.fvg_zones = list(fvg_zones or [])
        self.asian_range = asian_range
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.rect()
        painter.fillRect(rect, QColor("#080e17"))

        if self.df is None or len(self.df) < 5:
            painter.setPen(QColor("#8fa1b7"))
            painter.setFont(QFont("Segoe UI", 11))
            painter.drawText(rect, Qt.AlignCenter, f"{ENGINE_BRAND_NAME} v10.0 — Menunggu data candlestick live dari MT5...")
            return

        left_pad, right_pad, top_pad, bottom_pad = 16, 90, 44, 30
        plot_w = max(50, rect.width() - left_pad - right_pad)
        plot_h = max(50, rect.height() - top_pad - bottom_pad)
        plot_rect = QRectF(left_pad, top_pad, plot_w, plot_h)

        lows = [float(self.df["low"].min())]
        highs = [float(self.df["high"].max())]
        for col in ("ema9", "ema21", "ema50", "ema200", "bb_upper", "bb_lower"):
            if col in self.df.columns:
                lows.append(float(self.df[col].min()))
                highs.append(float(self.df[col].max()))
        if self.bid is not None:
            lows.append(float(self.bid)); highs.append(float(self.bid))
        if self.ask is not None:
            highs.append(float(self.ask))
        if self.position_overlay:
            for k in ("entry", "sl", "tp"):
                val = self.position_overlay.get(k)
                if val and val > 0:
                    lows.append(float(val)); highs.append(float(val))
        if self.swing_sr:
            for k in ("low", "high"):
                val = self.swing_sr.get(k)
                if val and val > 0:
                    lows.append(float(val)); highs.append(float(val))

        min_p, max_p = min(lows), max(highs)
        span = max(max_p - min_p, 1e-6)
        min_p -= span * 0.06
        max_p += span * 0.06
        span = max_p - min_p

        def price_to_y(price: float) -> float:
            return plot_rect.bottom() - ((price - min_p) / span) * plot_rect.height()

        def y_to_price(y_val: float) -> float:
            return min_p + ((plot_rect.bottom() - y_val) / max(1.0, plot_rect.height())) * span

        grid_pen = QPen(QColor("#182436"), 1, Qt.DashLine)
        painter.setFont(QFont("Consolas", 9))
        for i in range(7):
            pv = min_p + (span * i / 6.0)
            yy = price_to_y(pv)
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(plot_rect.left(), yy), QPointF(plot_rect.right(), yy))
            painter.setPen(QColor("#8fa1b7"))
            painter.drawText(QRectF(plot_rect.right() + 6, yy - 8, right_pad - 10, 16), Qt.AlignLeft | Qt.AlignVCenter, f"{pv:.{self.digits}f}")

        n = len(self.df)
        slot_w = plot_rect.width() / n
        body_w = max(2.5, min(13.0, slot_w * 0.66))

        # Overlay Asian Range Box
        if self.show_asian and self.asian_range and self.asian_range.get("valid"):
            y_hi = price_to_y(float(self.asian_range["high"]))
            y_lo = price_to_y(float(self.asian_range["low"]))
            box_x = plot_rect.left() + max(0, n - 38) * slot_w
            box_w = min(34 * slot_w, plot_rect.right() - box_x)
            painter.fillRect(QRectF(box_x, min(y_hi, y_lo), box_w, abs(y_lo - y_hi)), QColor(56, 189, 248, 16))
            painter.setPen(QPen(QColor(56, 189, 248, 95), 1.0, Qt.DashLine))
            painter.drawRect(QRectF(box_x, min(y_hi, y_lo), box_w, abs(y_lo - y_hi)))

        # Overlay Fair Value Gap (FVG) SMC
        if self.show_fvg and self.fvg_zones:
            for g in self.fvg_zones:
                yt = price_to_y(float(g["top"]))
                yb = price_to_y(float(g["bottom"]))
                gx = plot_rect.left() + max(0, n - int(g.get("bars_ago", 6)) - 2) * slot_w
                gw = plot_rect.right() - gx
                col_fill = QColor(34, 197, 94, 28) if g["type"] == "BULL" else QColor(239, 68, 68, 28)
                col_line = QColor(74, 222, 128, 120) if g["type"] == "BULL" else QColor(248, 113, 113, 120)
                painter.fillRect(QRectF(gx, min(yt, yb), gw, max(2.0, abs(yb - yt))), col_fill)
                painter.setPen(QPen(col_line, 1.0, Qt.DotLine))
                painter.drawLine(QPointF(gx, min(yt, yb)), QPointF(plot_rect.right(), min(yt, yb)))
                painter.drawLine(QPointF(gx, max(yt, yb)), QPointF(plot_rect.right(), max(yt, yb)))

        # Overlay Auto-Fibonacci Golden Pocket (0.500 - 0.618 - 0.705)
        if self.show_fibo and self.fibo_data and self.fibo_data.get("valid"):
            y50 = price_to_y(float(self.fibo_data["fib_500"]))
            y618 = price_to_y(float(self.fibo_data["fib_618"]))
            y705 = price_to_y(float(self.fibo_data["fib_705"]))
            y786 = price_to_y(float(self.fibo_data["fib_786"]))
            z_top, z_bot = min(y50, y705), max(y50, y705)
            painter.fillRect(QRectF(plot_rect.left(), z_top, plot_rect.width(), max(2.0, z_bot - z_top)), QColor(245, 158, 11, 20))
            painter.setFont(QFont("Consolas", 8))
            for y_lvl, lbl_f, hx in ((y50, "FIB 0.500", "#fbbf24"), (y618, "FIB 0.618", "#f59e0b"), (y705, "FIB 0.705", "#fb923c"), (y786, "FIB 0.786", "#ef4444")):
                if plot_rect.top() <= y_lvl <= plot_rect.bottom():
                    painter.setPen(QPen(QColor(hx), 1.0, Qt.DashLine))
                    painter.drawLine(QPointF(plot_rect.left(), y_lvl), QPointF(plot_rect.right(), y_lvl))
                    painter.setPen(QColor(hx))
                    painter.drawText(QPointF(plot_rect.left() + 6, y_lvl - 2), lbl_f)

        time_step = max(8, n // 7)
        painter.setFont(QFont("Consolas", 9))
        for idx in range(0, n, time_step):
            cx = plot_rect.left() + (idx + 0.5) * slot_w
            painter.setPen(QPen(QColor("#141f30"), 1, Qt.DotLine))
            painter.drawLine(QPointF(cx, plot_rect.top()), QPointF(cx, plot_rect.bottom()))
            t_val = self.df.iloc[idx]["time"]
            t_str = t_val.strftime("%H:%M") if hasattr(t_val, "strftime") else str(t_val)[-8:-3]
            painter.setPen(QColor("#64748b"))
            painter.drawText(QRectF(cx - 22, plot_rect.bottom() + 4, 44, 18), Qt.AlignCenter, t_str)

        bull_c, bear_c = QColor("#22c55e"), QColor("#ef4444")
        ema9_pts, ema21_pts, ema50_pts, ema200_pts, bb_up_pts, bb_low_pts = [], [], [], [], [], []

        for idx, (_, row) in enumerate(self.df.iterrows()):
            cx = plot_rect.left() + (idx + 0.5) * slot_w
            o_v, h_v, l_v, c_v = float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"])
            if "bb_upper" in row and pd.notna(row["bb_upper"]):
                bb_up_pts.append(QPointF(cx, price_to_y(float(row["bb_upper"]))))
            if "bb_lower" in row and pd.notna(row["bb_lower"]):
                bb_low_pts.append(QPointF(cx, price_to_y(float(row["bb_lower"]))))
            col = bull_c if c_v >= o_v else bear_c
            painter.setPen(QPen(col, 1.3))
            painter.drawLine(QPointF(cx, price_to_y(h_v)), QPointF(cx, price_to_y(l_v)))
            yo, yc = price_to_y(o_v), price_to_y(c_v)
            painter.fillRect(QRectF(cx - body_w / 2.0, min(yo, yc), body_w, max(1.6, abs(yc - yo))), col)
            for key, arr in (("ema9", ema9_pts), ("ema21", ema21_pts), ("ema50", ema50_pts), ("ema200", ema200_pts)):
                if key in row and pd.notna(row[key]):
                    arr.append(QPointF(cx, price_to_y(float(row[key]))))

        if len(bb_up_pts) >= 2 and len(bb_up_pts) == len(bb_low_pts):
            path = QPainterPath()
            path.moveTo(bb_up_pts[0])
            for pt in bb_up_pts[1:]:
                path.lineTo(pt)
            for pt in reversed(bb_low_pts):
                path.lineTo(pt)
            path.closeSubpath()
            painter.fillPath(path, QColor(167, 139, 250, 16))
            painter.setPen(QPen(QColor("#a78bfa"), 1.2, Qt.DashLine))
            for i in range(len(bb_up_pts) - 1):
                painter.drawLine(bb_up_pts[i], bb_up_pts[i + 1])
                painter.drawLine(bb_low_pts[i], bb_low_pts[i + 1])

        for pts, pen in (
            (ema200_pts, QPen(QColor("#64748b"), 1.4, Qt.DotLine)),
            (ema50_pts, QPen(QColor("#c084fc"), 1.5)),
            (ema21_pts, QPen(QColor("#f59e0b"), 1.8)),
            (ema9_pts, QPen(QColor("#38bdf8"), 1.9)),
        ):
            if len(pts) >= 2:
                painter.setPen(pen)
                for i in range(len(pts) - 1):
                    painter.drawLine(pts[i], pts[i + 1])

        if self.swing_sr:
            painter.setFont(QFont("Consolas", 8))
            if self.swing_sr.get("high"):
                yh = price_to_y(float(self.swing_sr["high"]))
                painter.setPen(QPen(QColor(245, 158, 11, 160), 1.1, Qt.DashLine))
                painter.drawLine(QPointF(plot_rect.left(), yh), QPointF(plot_rect.right(), yh))
                painter.setPen(QColor("#fbbf24"))
                painter.drawText(QPointF(plot_rect.right() - 140, yh - 3), f"SR-H M5: {float(self.swing_sr['high']):.{self.digits}f}")
            if self.swing_sr.get("low"):
                yl = price_to_y(float(self.swing_sr["low"]))
                painter.setPen(QPen(QColor(56, 189, 248, 160), 1.1, Qt.DashLine))
                painter.drawLine(QPointF(plot_rect.left(), yl), QPointF(plot_rect.right(), yl))
                painter.setPen(QColor("#38bdf8"))
                painter.drawText(QPointF(plot_rect.right() - 140, yl + 11), f"SR-L M5: {float(self.swing_sr['low']):.{self.digits}f}")

        if self.ask and self.ask > 0:
            ya = price_to_y(float(self.ask))
            painter.setPen(QPen(QColor("#f87171"), 1.0, Qt.DotLine))
            painter.drawLine(QPointF(plot_rect.left(), ya), QPointF(plot_rect.right(), ya))
        if self.bid and self.bid > 0:
            yb = price_to_y(float(self.bid))
            painter.setPen(QPen(QColor("#60a5fa"), 1.2))
            painter.drawLine(QPointF(plot_rect.left(), yb), QPointF(plot_rect.right(), yb))
            painter.fillRect(QRectF(plot_rect.right() + 4, yb - 9, right_pad - 6, 18), QColor("#2563eb"))
            painter.setPen(QColor("#ffffff"))
            painter.setFont(QFont("Consolas", 9))
            painter.drawText(QRectF(plot_rect.right() + 6, yb - 9, right_pad - 10, 18), Qt.AlignLeft | Qt.AlignVCenter, f"{float(self.bid):.{self.digits}f}")

        if self.signal_marker and self.signal_marker.get("dir") in ("BUY", "SELL"):
            s_dir = self.signal_marker["dir"]
            cx_l = plot_rect.left() + (n - 1.5) * slot_w
            rs = self.df.iloc[-2]
            if s_dir == "BUY":
                painter.setPen(QColor("#4ade80"))
                painter.drawText(QRectF(cx_l - 30, min(plot_rect.bottom() - 8, price_to_y(float(rs["low"])) + 14) - 8, 60, 16), Qt.AlignCenter, "▲ BUY")
            else:
                painter.setPen(QColor("#f87171"))
                painter.drawText(QRectF(cx_l - 30, max(plot_rect.top() + 8, price_to_y(float(rs["high"])) - 14) - 8, 60, 16), Qt.AlignCenter, "▼ SELL")

        if self.position_overlay:
            for key, hx, tag in (("entry", "#a855f7", "ENTRY"), ("sl", "#ef4444", "SL"), ("tp", "#22c55e", "TP")):
                val = self.position_overlay.get(key)
                if val and val > 0:
                    yv = price_to_y(float(val))
                    painter.setPen(QPen(QColor(hx), 1.3, Qt.DashDotLine))
                    painter.drawLine(QPointF(plot_rect.left(), yv), QPointF(plot_rect.right(), yv))
                    painter.setPen(QColor(hx))
                    painter.drawText(QPointF(plot_rect.left() + 6, yv - 4), f"{tag}: {float(val):.{self.digits}f}")

        last_row = self.df.iloc[-1]
        adx_val = float(last_row.get("adx14", 20.0))
        rsi7_val = float(last_row.get("rsi7", 50.0))
        reg_txt = "SIDEWAYS" if adx_val < 20.0 else "TRENDING"
        painter.setFont(QFont("Segoe UI", 10, QFont.Bold))
        painter.setPen(QColor("#f4f7fb"))
        painter.drawText(QPointF(left_pad, 20), f"{ENGINE_BRAND_NAME} v10.0 | {self.symbol_label} ({self.timeframe_label})")
        painter.setPen(QColor("#38bdf8")); painter.drawText(QPointF(left_pad + 320, 20), "— EMA9")
        painter.setPen(QColor("#f59e0b")); painter.drawText(QPointF(left_pad + 382, 20), "— EMA21")
        painter.setPen(QColor("#c084fc")); painter.drawText(QPointF(left_pad + 448, 20), "— EMA50")
        painter.setPen(QColor("#a78bfa")); painter.drawText(QPointF(left_pad + 516, 20), "--- BB(20,2)")
        painter.setPen(QColor("#4ade80") if reg_txt == "TRENDING" else QColor("#fbbf24"))
        painter.drawText(QPointF(left_pad + 605, 20), f"ADX14: {adx_val:.1f} ({reg_txt}) | RSI7: {rsi7_val:.1f}")

        if self.mouse_pos is not None and plot_rect.contains(self.mouse_pos):
            mx, my = self.mouse_pos.x(), self.mouse_pos.y()
            idx_h = max(0, min(n - 1, int((mx - plot_rect.left()) / slot_w)))
            cxh = plot_rect.left() + (idx_h + 0.5) * slot_w
            hr = self.df.iloc[idx_h]
            painter.setPen(QPen(QColor("#475569"), 1.0, Qt.DashLine))
            painter.drawLine(QPointF(cxh, plot_rect.top()), QPointF(cxh, plot_rect.bottom()))
            painter.drawLine(QPointF(plot_rect.left(), my), QPointF(plot_rect.right(), my))
            painter.fillRect(QRectF(plot_rect.right() + 4, my - 9, right_pad - 6, 18), QColor("#334155"))
            painter.setPen(QColor("#f8fafc")); painter.setFont(QFont("Consolas", 9))
            painter.drawText(QRectF(plot_rect.right() + 6, my - 9, right_pad - 10, 18), Qt.AlignLeft | Qt.AlignVCenter, f"{y_to_price(my):.{self.digits}f}")
            th = hr["time"].strftime("%H:%M") if hasattr(hr["time"], "strftime") else str(hr["time"])
            painter.setPen(QColor("#93c5fd"))
            painter.drawText(
                QPointF(left_pad, 37),
                f"[{th}] O:{float(hr['open']):.{self.digits}f} H:{float(hr['high']):.{self.digits}f} L:{float(hr['low']):.{self.digits}f} C:{float(hr['close']):.{self.digits}f} | RSI7:{float(hr.get('rsi7', 50)):.1f} ADX:{float(hr.get('adx14', 20)):.1f}",
            )


class EquityCurveWidget(QWidget):
    """Grafik Kurva Ekuitas kumulatif interaktif (QFont strictly int)."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(200)
        self.setMouseTracking(True)
        self.points_data: List[Dict[str, Any]] = []
        self.mouse_pos: Optional[QPointF] = None

    def update_curve(self, equity_curve: List[Dict[str, Any]]):
        self.points_data = list(equity_curve or [])
        self.update()

    def mouseMoveEvent(self, event):
        self.mouse_pos = event.position()
        self.update()

    def leaveEvent(self, event):
        self.mouse_pos = None
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = self.rect()
        p.fillRect(rect, QColor("#080e17"))

        if not self.points_data:
            p.setPen(QColor("#8fa1b7")); p.setFont(QFont("Segoe UI", 10))
            p.drawText(rect, Qt.AlignCenter, "Belum ada transaksi selesai pada rentang tanggal ini.")
            return

        left_pad, right_pad, top_pad, bot_pad = 58, 22, 30, 26
        plot = QRectF(left_pad, top_pad, max(60, rect.width() - left_pad - right_pad), max(60, rect.height() - top_pad - bot_pad))
        vals = [0.0] + [float(pt["cum"]) for pt in self.points_data]
        min_v, max_v = min(vals), max(vals)
        span = max(max_v - min_v, 1.0)
        min_v -= span * 0.12; max_v += span * 0.12; span = max_v - min_v

        def v_to_y(v: float) -> float:
            return plot.bottom() - ((v - min_v) / span) * plot.height()

        p.setFont(QFont("Consolas", 8))
        for i in range(5):
            vv = min_v + (span * i / 4.0)
            yy = v_to_y(vv)
            p.setPen(QPen(QColor("#1a2940"), 1, Qt.DashLine))
            p.drawLine(QPointF(plot.left(), yy), QPointF(plot.right(), yy))
            p.setPen(QColor("#8fa1b7"))
            p.drawText(QRectF(4, yy - 8, left_pad - 10, 16), Qt.AlignRight | Qt.AlignVCenter, f"{vv:+.1f}")

        y0 = v_to_y(0.0) if (min_v <= 0.0 <= max_v) else plot.bottom()
        if min_v <= 0.0 <= max_v:
            p.setPen(QPen(QColor("#475569"), 1.2))
            p.drawLine(QPointF(plot.left(), y0), QPointF(plot.right(), y0))

        n = len(vals)
        coords = [QPointF(plot.left() + (i / max(1, n - 1)) * plot.width(), v_to_y(vals[i])) for i in range(n)]
        final_cum = vals[-1]
        line_col = QColor("#22c55e") if final_cum >= 0 else QColor("#ef4444")

        fill = QPainterPath()
        fill.moveTo(coords[0].x(), y0)
        for pt in coords:
            fill.lineTo(pt)
        fill.lineTo(coords[-1].x(), y0)
        fill.closeSubpath()
        grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
        if final_cum >= 0:
            grad.setColorAt(0.0, QColor(34, 197, 94, 70)); grad.setColorAt(1.0, QColor(34, 197, 94, 6))
        else:
            grad.setColorAt(0.0, QColor(239, 68, 68, 12)); grad.setColorAt(1.0, QColor(239, 68, 68, 70))
        p.fillPath(fill, grad)

        p.setPen(QPen(line_col, 2.2))
        for i in range(len(coords) - 1):
            p.drawLine(coords[i], coords[i + 1])
        p.setBrush(line_col); p.setPen(Qt.NoPen); p.drawEllipse(coords[-1], 4.0, 4.0)

        p.setPen(QColor("#cbd5e1")); p.setFont(QFont("Segoe UI", 9, QFont.Bold))
        p.drawText(QPointF(left_pad, 19), f"KURVA EKUITAS KUMULATIF ({len(self.points_data)} Trade) • Net P/L: {final_cum:+.2f}")

        if self.mouse_pos is not None and plot.contains(self.mouse_pos):
            ratio = max(0.0, min(1.0, (self.mouse_pos.x() - plot.left()) / max(1.0, plot.width())))
            idx = max(1, min(n - 1, int(round(ratio * (n - 1)))))
            cx, cy = coords[idx].x(), coords[idx].y()
            d = self.points_data[idx - 1]
            p.setPen(QPen(QColor("#64748b"), 1.0, Qt.DashLine))
            p.drawLine(QPointF(cx, plot.top()), QPointF(cx, plot.bottom()))
            p.setBrush(QColor("#f8fafc")); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(cx, cy), 4.0, 4.0)
            p.setPen(QColor("#93c5fd")); p.setFont(QFont("Consolas", 9))
            p.drawText(QPointF(left_pad + 330, 19), f"#{idx} [{d['label']}] {d['pair']} ({d['strategy']}) P/L:{d['pnl']:+.2f} | Kum:{d['cum']:+.2f}")
