from typing import Dict, Any, List
from PySide6.QtCore import Qt, QThread, Signal, QPointF, QRectF
from PySide6.QtGui import (
    QPixmap, QPainter, QColor, QPen, QLinearGradient, QPolygonF, QIcon
)
from PySide6.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QDialog, QProgressBar,
    QTextEdit, QTableWidget, QTableWidgetItem, QHeaderView, QPushButton
)

from core.market_data import get_daily_open_price
from core.quant_regime import LocalQuantRegimeEngine
from core.strategy import format_bias_tag

STYLE = """
QMainWindow, QWidget, QDialog { background: #0c131d; color: #e7edf5; font-family: 'Segoe UI'; font-size: 12px; }
QFrame#card { background: #152030; border: 1px solid #25364c; border-radius: 10px; }
QFrame#panel { background: #121c2a; border: 1px solid #25364c; border-radius: 10px; }
QFrame#controlbar { background: #111a28; border: 1px solid #283a52; border-radius: 10px; }
QFrame#tickerbar { background: #080f19; border: 1px solid #21344d; border-radius: 8px; }
QLabel#muted { color: #8fa1b7; font-size: 11px; font-weight: 600; }
QLabel#value { color: #f4f7fb; font-size: 15px; font-weight: 700; }
QLabel#heading { color: #f8fafc; font-size: 19px; font-weight: 800; letter-spacing: 0.4px; }
QLabel#section { color: #cbd8e6; font-size: 13px; font-weight: 700; }
QPushButton { background: #2563eb; color: white; border: 0; border-radius: 8px; padding: 7px 12px; font-weight: 600; }
QPushButton:hover { background: #3475ff; }
QPushButton:disabled { background: #2b3a4f; color: #7e90a8; }
QPushButton#secondary { background: #243347; color: #dce6f2; }
QPushButton#secondary:hover { background: #314560; }
QPushButton#ai_selector { background: #1d4ed8; color: #fde047; border: 1px solid #60a5fa; font-weight: 800; }
QPushButton#ai_selector:hover { background: #2563eb; }
QPushButton#preset { background: #1e2e45; color: #fbbf24; border: 1px solid #b45309; font-weight: 700; text-align: left; padding: 9px 12px; }
QPushButton#preset:hover { background: #293e5c; }
QPushButton#success { background: #15803d; color: white; }
QPushButton#success:hover { background: #16a34a; }
QPushButton#warning { background: #b45309; color: white; }
QPushButton#warning:hover { background: #d97706; }
QPushButton#danger { background: #dc2626; color: white; font-weight: 800; }
QPushButton#danger:hover { background: #ef4444; }
QPushButton#auto_off { background: #334155; color: #cbd5e1; border: 1px solid #475569; font-weight: 700; }
QPushButton#auto_off:hover { background: #3f4f66; }
QPushButton#auto_on { background: #16a34a; color: white; border: 1px solid #4ade80; font-weight: 800; }
QPushButton#auto_on:hover { background: #15803d; }
QPushButton#success:disabled, QPushButton#warning:disabled, QPushButton#secondary:disabled, QPushButton#danger:disabled, QPushButton#ai_selector:disabled { background: #2b3a4f; color: #7e90a8; }
QComboBox { background: #1c2a3e; color: #e7edf5; border: 1px solid #324763; border-radius: 8px; padding: 6px 10px; font-weight: 600; min-width: 118px; }
QComboBox::drop-down { border: 0; width: 22px; }
QComboBox QAbstractItemView { background: #162131; color: #e7edf5; selection-background-color: #2563eb; border: 1px solid #324763; }
QDoubleSpinBox, QSpinBox, QDateEdit { background: #1c2a3e; color: #e7edf5; border: 1px solid #324763; border-radius: 7px; padding: 5px 8px; font-weight: 600; }
QCheckBox { spacing: 8px; font-weight: 600; color: #dce6f2; }
QCheckBox::indicator { width: 17px; height: 17px; border-radius: 4px; border: 1px solid #466082; background: #162131; }
QCheckBox::indicator:checked { background: #2563eb; border-color: #60a5fa; }
QTabWidget::pane { border: 1px solid #26364a; border-radius: 8px; background: #101824; top: -1px; }
QTabBar::tab { background: #182436; color: #9ab0c9; padding: 8px 13px; border-top-left-radius: 8px; border-top-right-radius: 8px; margin-right: 4px; font-weight: 600; }
QTabBar::tab:selected { background: #2563eb; color: white; }
QTableWidget { background: #152030; alternate-background-color: #1a273a; gridline-color: #27374d; border: 1px solid #26364a; border-radius: 8px; }
QHeaderView::section { background: #202f44; color: #b7c7da; padding: 6px; border: 0; font-weight: 600; }
QTextEdit { background: #0a1019; color: #b7d0ee; border: 1px solid #26364a; border-radius: 8px; padding: 6px; }
QProgressBar { border: 1px solid #2a3c54; border-radius: 6px; background: #0c131d; text-align: center; color: white; font-weight: 700; }
QProgressBar::chunk { background: #2563eb; border-radius: 5px; }
QScrollArea { border: 0; background: transparent; }
"""


def render_brand_pixmap(size: int = 46) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    k = float(size) / 80.0

    bg_grad = QLinearGradient(8 * k, 6 * k, 72 * k, 74 * k)
    bg_grad.setColorAt(0.0, QColor("#1e3150"))
    bg_grad.setColorAt(1.0, QColor("#09101c"))
    gold_grad = QLinearGradient(14 * k, 14 * k, 66 * k, 66 * k)
    gold_grad.setColorAt(0.0, QColor("#fde047"))
    gold_grad.setColorAt(0.5, QColor("#f59e0b"))
    gold_grad.setColorAt(1.0, QColor("#b45309"))

    outer_poly = QPolygonF([
        QPointF(24 * k, 5 * k), QPointF(56 * k, 5 * k), QPointF(75 * k, 24 * k), QPointF(75 * k, 56 * k),
        QPointF(56 * k, 75 * k), QPointF(24 * k, 75 * k), QPointF(5 * k, 56 * k), QPointF(5 * k, 24 * k),
    ])
    p.setBrush(bg_grad)
    p.setPen(QPen(gold_grad, max(1.8, 3.0 * k)))
    p.drawPolygon(outer_poly)

    # Aksen candlestick hijau & biru di belakang huruf Z
    p.setPen(QPen(QColor(34, 197, 94, 110), max(1.0, 1.8 * k)))
    p.drawLine(QPointF(22 * k, 18 * k), QPointF(22 * k, 62 * k))
    p.fillRect(QRectF(19 * k, 28 * k, 6 * k, 18 * k), QColor(34, 197, 94, 95))
    p.setPen(QPen(QColor(56, 189, 248, 110), max(1.0, 1.8 * k)))
    p.drawLine(QPointF(58 * k, 18 * k), QPointF(58 * k, 62 * k))
    p.fillRect(QRectF(55 * k, 24 * k, 6 * k, 22 * k), QColor(56, 189, 248, 95))

    p.setPen(QPen(gold_grad, max(3.0, 7.2 * k), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawLine(QPointF(22 * k, 24 * k), QPointF(58 * k, 24 * k))
    p.drawLine(QPointF(58 * k, 24 * k), QPointF(25 * k, 56 * k))
    p.drawLine(QPointF(25 * k, 56 * k), QPointF(59 * k, 56 * k))

    pulse = QLinearGradient(16 * k, 52 * k, 64 * k, 23 * k)
    pulse.setColorAt(0.0, QColor("#38bdf8"))
    pulse.setColorAt(1.0, QColor("#4ade80"))
    p.setPen(QPen(pulse, max(1.4, 2.6 * k), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawLine(QPointF(16 * k, 52 * k), QPointF(32 * k, 41 * k))
    p.drawLine(QPointF(32 * k, 41 * k), QPointF(44 * k, 45 * k))
    p.drawLine(QPointF(44 * k, 45 * k), QPointF(64 * k, 23 * k))

    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#4ade80"))
    p.drawEllipse(QPointF(64 * k, 23 * k), 3.4 * k, 3.4 * k)
    p.setBrush(QColor("#fde047"))
    p.drawEllipse(QPointF(22 * k, 24 * k), 2.6 * k, 2.6 * k)
    p.end()
    return pm


def build_brand_icon(size: int = 64) -> QIcon:
    return QIcon(render_brand_pixmap(size))


class ZamanLogoWidget(QLabel):
    def __init__(self, size: int = 44):
        super().__init__()
        self.setFixedSize(size, size)
        self.setPixmap(render_brand_pixmap(size))


class MetricCard(QFrame):
    def __init__(self, title: str, value: str = "-"):
        super().__init__()
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 6, 9, 6)
        layout.setSpacing(2)
        self.title = QLabel(title)
        self.title.setObjectName("muted")
        self.value = QLabel(value)
        self.value.setObjectName("value")
        layout.addWidget(self.title)
        layout.addWidget(self.value)

    def set_value(self, value: str, color: str = None):
        self.value.setText(str(value))
        col = color or "#f4f7fb"
        self.value.setStyleSheet(f"color: {col}; font-size: 14px; font-weight: 700;")


class NewsRefreshWorker(QThread):
    finished_signal = Signal(dict)

    def __init__(self, news_feed, active_pairs: List[str], force: bool = False):
        super().__init__()
        self.news_feed = news_feed
        self.active_pairs = list(active_pairs)
        self.force = force

    def run(self):
        try:
            res = self.news_feed.refresh_all(active_pairs=self.active_pairs, force=self.force)
        except Exception as exc:
            res = {"ok_calendar": False, "calendar_status": f"Error berita: {exc}", "events_count": 0, "macro_headlines": [], "pair_headlines": {}}
        self.finished_signal.emit(res)


class GeminiWorker(QThread):
    finished_signal = Signal(dict, str, object, object, int)

    def __init__(self, engine, payload: dict, trigger_mode: str, eval_snapshot, pre_risk_plan, request_id: int, use_news_search: bool = False, force_refresh: bool = False):
        super().__init__()
        self.engine = engine
        self.payload = payload
        self.trigger_mode = trigger_mode
        self.eval_snapshot = eval_snapshot
        self.pre_risk_plan = pre_risk_plan
        self.request_id = request_id
        self.use_news_search = use_news_search
        self.force_refresh = force_refresh

    def run(self):
        try:
            result = self.engine.analyze_market(self.payload, use_news_search=self.use_news_search, force_refresh=self.force_refresh)
        except Exception as exc:
            result = {
                "ok": False, "source": "WORKER_ERROR", "latency_ms": 0, "decision": "WAIT",
                "confidence": 0, "market_condition": "UNKNOWN", "reason": f"Worker error: {exc}",
                "risk_warning": "HIGH_RISK", "news_sources": [], "fallback_reason": str(exc), "all_errors": [str(exc)], "cached": False,
            }
        self.finished_signal.emit(result, self.trigger_mode, self.eval_snapshot, self.pre_risk_plan, self.request_id)


class StrategySelectorWorker(QThread):
    """Worker pemilih strategi harian: coba Gemini dahulu -> fallback otomatis ke LocalQuantRegimeEngine."""
    finished_signal = Signal(dict)

    def __init__(
        self,
        gemini_engine,
        news_feed,
        regime_snapshot: Dict[str, Any],
        strategy_stats_14d: List[Dict[str, Any]],
        current_pairs: List[str],
        use_grounding: bool = False,
        enable_free_news: bool = True,
        enable_local_fallback: bool = True,
    ):
        super().__init__()
        self.gemini_engine = gemini_engine
        self.news_feed = news_feed
        self.regime_snapshot = regime_snapshot
        self.strategy_stats_14d = strategy_stats_14d
        self.current_pairs = list(current_pairs)
        self.use_grounding = use_grounding
        self.enable_free_news = enable_free_news
        self.enable_local_fallback = enable_local_fallback

    def run(self):
        try:
            news_data = self.news_feed.build_daily_macro_summary() if self.enable_free_news else {"text": "", "has_high_impact_soon": False}
            gemini_res = {"ok": False, "error": "Gemini API Key kosong.", "all_errors": ["API Key kosong"]}
            if self.gemini_engine.is_configured:
                gemini_res = self.gemini_engine.recommend_daily_strategy(
                    regime_snapshot=self.regime_snapshot,
                    strategy_stats_14d=self.strategy_stats_14d,
                    news_summary_data=news_data,
                    use_news_search=self.use_grounding,
                )

            if gemini_res.get("ok"):
                self.finished_signal.emit(gemini_res)
                return

            if self.enable_local_fallback:
                local_res = LocalQuantRegimeEngine.recommend_daily_strategy(
                    regime_snapshot=self.regime_snapshot,
                    news_summary_text=news_data.get("text", ""),
                    has_high_impact_news=bool(news_data.get("has_high_impact_soon", False)),
                    strategy_stats_14d=self.strategy_stats_14d,
                    current_pairs=self.current_pairs,
                )
                local_res["fallback_reason"] = gemini_res.get("error", "Gemini sedang tidak tersedia (503/504).")
                local_res["all_errors"] = gemini_res.get("all_errors", [])
                self.finished_signal.emit(local_res)
                return

            self.finished_signal.emit(gemini_res)
        except Exception as exc:
            self.finished_signal.emit({"ok": False, "error": f"Selector Worker Error: {exc}", "all_errors": [str(exc)]})


class StrategyApprovalDialog(QDialog):
    """Dialog Human-in-the-Loop perbandingan setelan Lama vs Rekomendasi Baru (Hard Risk Ceiling)."""

    def __init__(self, parent, current_cfg: Dict[str, Any], rec: Dict[str, Any]):
        super().__init__(parent)
        self.setWindowTitle("Persetujuan AI Strategy Selector — ZAMAN QUANT AI v10.0")
        self.setMinimumWidth(720)
        self.choice = "CANCEL"

        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        rec_strat = rec.get("recommended_strategy", "TREND_EMA_PULLBACK")
        regime = rec.get("daily_regime", "UNKNOWN")
        hdr = QLabel(f"REZIM TERDETEKSI: {regime}   →   REKOMENDASI: {rec_strat}")
        hdr.setStyleSheet("font-size:14px;font-weight:800;color:#fbbf24;padding:9px;background:#1e2c40;border-radius:8px;")
        lay.addWidget(hdr)

        src = rec.get("source", "-")
        lat = int(rec.get("latency_ms", 0))
        info_lbl = QLabel(f"Sumber: {src}  •  Waktu Respon: {lat} ms")
        info_lbl.setStyleSheet("color:#93c5fd;font-weight:700;")
        lay.addWidget(info_lbl)

        conf_row = QHBoxLayout()
        conf_row.addWidget(QLabel("Confidence Rekomendasi:"))
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(int(rec.get("confidence", 0)))
        bar.setFormat("%p%")
        conf_row.addWidget(bar, 1)
        lay.addLayout(conf_row)

        detail_lines = [
            f"Ringkasan Berita / Kalender : {rec.get('news_summary', '-')}",
            f"Alasan Strategi             : {rec.get('reason', '-')}",
        ]
        if rec.get("fallback_reason"):
            detail_lines.append(f"\nCatatan Fallback / Server Gemini : {rec['fallback_reason']}")
        if rec.get("all_errors"):
            detail_lines.append("Detail Percobaan Model:")
            for e in rec["all_errors"]:
                detail_lines.append(f" • {e}")

        det = QTextEdit()
        det.setReadOnly(True)
        det.setMaximumHeight(135)
        det.setPlainText("\n".join(detail_lines))
        lay.addWidget(det)

        lay.addWidget(QLabel("PERBANDINGAN SETELAN (LAMA VS REKOMENDASI BARU)"))
        rows = [
            ("Strategi Aktif", str(current_cfg["strategy_mode"]), str(rec_strat)),
            ("Pair Aktif", ", ".join(current_cfg["enabled_pairs"]), ", ".join(rec.get("recommended_pairs", current_cfg["enabled_pairs"]))),
            ("Wajib Align H1+M30", "ON" if current_cfg["require_h1_m30"] else "OFF", "ON" if rec.get("require_h1_m30", True) else "OFF"),
            ("Buffer Anti-Stop Hunt", f"{current_cfg['sl_sr_buffer_atr']:.2f}x ATR", f"{float(rec.get('sl_sr_buffer_atr', 0.40)):.2f}x ATR"),
            ("Max Posisi Aktif (<= 2)", str(current_cfg["max_open_positions"]), str(min(2, int(rec.get("max_open_positions", 2))))),
            ("Risiko / Batas Rugi / DEMO", f"{current_cfg['risk_pct']:.2f}% / {current_cfg['daily_loss_pct']:.2f}% / {'DEMO' if current_cfg['demo_only'] else 'REAL'}", "TERKUNCI (Hard Risk Ceiling)"),
        ]

        tbl = QTableWidget(len(rows), 4)
        tbl.setHorizontalHeaderLabels(["PARAMETER", "SETELAN LAMA", "REKOMENDASI BARU", "STATUS"])
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tbl.setEditTriggers(QTableWidget.NoEditTriggers)
        tbl.setMaximumHeight(205)
        for i, (k, old_v, new_v) in enumerate(rows):
            st_txt = "Terkunci" if "TERKUNCI" in new_v else ("Tetap" if old_v == new_v else "Berubah")
            for c, txt in enumerate((k, old_v, new_v, st_txt)):
                it = QTableWidgetItem(txt)
                it.setTextAlignment(Qt.AlignCenter)
                if c == 3:
                    it.setForeground(QColor("#38bdf8") if st_txt == "Terkunci" else (QColor("#fbbf24") if st_txt == "Berubah" else QColor("#94a3b8")))
                tbl.setItem(i, c, it)
        lay.addWidget(tbl)

        tip = QLabel("Tips Disiplin Mentor: Gunakan selector ini maks 1x per sesi utama (Asia 08:00, London 13:45, NY 18:45 WIB) agar tidak terkena strategy hopping.")
        tip.setObjectName("muted")
        lay.addWidget(tip)

        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Batal / Tolak")
        btn_cancel.setObjectName("secondary")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)
        btn_row.addStretch()

        btn_only = QPushButton("Terapkan Hanya Mode Strategi")
        btn_only.clicked.connect(lambda: self._accept_with("MODE_ONLY"))
        btn_row.addWidget(btn_only)

        btn_all = QPushButton("Setujui & Terapkan Otomatis")
        btn_all.setObjectName("success")
        btn_all.clicked.connect(lambda: self._accept_with("APPLY_ALL"))
        btn_row.addWidget(btn_all)
        lay.addLayout(btn_row)

    def _accept_with(self, mode: str):
        self.choice = mode
        self.accept()


class ScannerWorker(QThread):
    scan_completed = Signal(dict)

    def __init__(
        self, connector, strategy, monitor, executor, session_filter, news_feed, get_multi_tf_fn,
        supported_pairs: tuple, enabled_pairs: list, strategy_mode: str, require_h1_m30: bool,
        require_m5_close: bool, early_trigger_enabled: bool, smart_reversal_enabled: bool,
        reversal_watch_minutes: int, whipsaw_cooldown_minutes: int, session_filter_enabled: bool,
        session_start_hour: int, session_end_hour: int, demo_only: bool, trailing_enabled: bool,
        emergency_locked: bool, sl_atr_mult: float, be_trigger_r: float, trail_atr_mult: float,
        enable_news_guard: bool, news_before_min: int, news_after_min: int,
    ):
        super().__init__()
        self.connector = connector
        self.strategy = strategy
        self.monitor = monitor
        self.executor = executor
        self.session_filter = session_filter
        self.news_feed = news_feed
        self.get_multi_tf_fn = get_multi_tf_fn
        self.supported_pairs = supported_pairs
        self.enabled_pairs = list(enabled_pairs)
        self.strategy_mode = strategy_mode
        self.require_h1_m30 = require_h1_m30
        self.require_m5_close = require_m5_close
        self.early_trigger_enabled = early_trigger_enabled
        self.smart_reversal_enabled = smart_reversal_enabled
        self.reversal_watch_minutes = reversal_watch_minutes
        self.whipsaw_cooldown_minutes = whipsaw_cooldown_minutes
        self.session_filter_enabled = session_filter_enabled
        self.session_start_hour = session_start_hour
        self.session_end_hour = session_end_hour
        self.demo_only = demo_only
        self.trailing_enabled = trailing_enabled
        self.emergency_locked = emergency_locked
        self.sl_atr_mult = sl_atr_mult
        self.be_trigger_r = be_trigger_r
        self.trail_atr_mult = trail_atr_mult
        self.enable_news_guard = enable_news_guard
        self.news_before_min = news_before_min
        self.news_after_min = news_after_min

    def run(self):
        try:
            if not self.connector.ensure_connected():
                self.scan_completed.emit({"connected": False})
                return
            if not self.connector.symbol_map:
                self.connector.map_all_pairs()
                if not self.connector.symbol_map:
                    self.scan_completed.emit({"connected": True, "no_symbols": True})
                    return
            account = self.connector.get_account_info()
            if not account:
                self.scan_completed.emit({"connected": False})
                return

            is_demo = self.connector.is_demo_account(account)
            algo_allowed = self.connector.is_algo_trading_allowed()
            mode_label = self.connector.get_account_mode_label(account)

            pending_logs = self.monitor.cleanup_expired_pending_orders(self.executor, demo_only=self.demo_only)
            sync_logs = pending_logs + self.monitor.sync_closed_trades(
                self.smart_reversal_enabled, self.reversal_watch_minutes, self.whipsaw_cooldown_minutes
            )
            daily = self.monitor.get_daily_stats()

            pos_rows = []
            for p in daily["all_positions"]:
                si = self.connector.get_symbol_info(p.symbol)
                pos_rows.append({
                    "ticket": int(p.ticket), "symbol": p.symbol, "magic": int(getattr(p, "magic", 0)),
                    "type": int(p.type), "volume": float(p.volume), "price_open": float(p.price_open),
                    "price_current": float(p.price_current), "sl": float(p.sl), "tp": float(p.tp),
                    "profit": float(p.profit) + float(p.swap), "digits": int(si.digits) if si else 2,
                })

            atr_by_symbol, scanner_rows, valid_candidates = {}, [], []
            pair_evaluations, pair_candles, symbol_infos, macro_quotes, news_guard_map = {}, {}, {}, {}, {}

            for bp in self.supported_pairs:
                is_enabled = bp in self.enabled_pairs
                is_crypto = self.connector.is_crypto_pair(bp)
                sess_ok, sess_name, sess_msg = self.session_filter.check_session(
                    enabled=self.session_filter_enabled, start_hour_wib=self.session_start_hour,
                    end_hour_wib=self.session_end_hour, is_crypto=is_crypto,
                )
                nb, n_reason, _ = self.news_feed.check_red_folder_guard(
                    bp, enabled=self.enable_news_guard, before_min=self.news_before_min, after_min=self.news_after_min
                )
                news_guard_map[bp] = (nb, n_reason)

                broker_sym = self.connector.get_broker_symbol(bp)
                if not broker_sym:
                    scanner_rows.append((bp, "-", "NOT FOUND", "-", "-", "-", "-", "-", "WAIT"))
                    continue
                tick = self.connector.get_tick(broker_sym)
                s_info = self.connector.get_symbol_info(broker_sym)
                if not tick or not s_info:
                    scanner_rows.append((bp, broker_sym, "NO TICK", "-", "-", "-", "-", "-", "WAIT"))
                    continue

                digits = int(s_info.digits)
                point = float(s_info.point) if s_info.point else 0.01
                bid, ask = float(tick.bid), float(tick.ask)
                d1_open = get_daily_open_price(broker_sym)
                pct_day = ((bid - d1_open) / d1_open * 100.0) if (d1_open and d1_open > 0) else 0.0
                macro_quotes[bp] = {"bid": bid, "digits": digits, "pct": round(pct_day, 2)}

                candles_map, err = self.get_multi_tf_fn(broker_sym)
                if err or not candles_map:
                    scanner_rows.append((bp, broker_sym, "NO DATA", "-", "-", "-", "-", "-", "WAIT"))
                    continue
                spread_pts = (ask - bid) / point if point else 0.0

                ev = self.strategy.evaluate(
                    base_pair=bp, broker_symbol=broker_sym, candles_map=candles_map, bid=bid, ask=ask,
                    spread_points=spread_pts, digits=digits, point=point, strategy_mode=self.strategy_mode,
                    require_h1_m30=self.require_h1_m30, require_m5_close=self.require_m5_close,
                    allow_early_trigger=self.early_trigger_enabled,
                )

                rev_watch = self.monitor.get_reversal_watch(bp) if self.smart_reversal_enabled else None
                whipsaw_rem = self.monitor.get_whipsaw_remaining_sec(bp)
                is_rev_match = bool(rev_watch and ev.candidate_signal == rev_watch["target_dir"])
                ev.gemini_payload["is_smart_reversal_watch"] = is_rev_match
                if is_rev_match:
                    ev.signal_score += 20
                    ev.reasons.append(f"[SMART REVERSAL] Arah cocok pembalikan pasca-SL #{rev_watch['from_ticket']}")

                pair_evaluations[bp] = ev
                pair_candles[bp] = candles_map
                symbol_infos[bp] = s_info
                atr_by_symbol[broker_sym] = ev.metrics["m5_atr14"]

                if not is_enabled:
                    status_txt = "PAUSED"
                elif nb:
                    status_txt = "NEWS HOLD"
                elif whipsaw_rem > 0:
                    status_txt = f"CD({max(1, whipsaw_rem // 60)}m)"
                elif rev_watch:
                    status_txt = f"REV->{rev_watch['target_dir']}"
                else:
                    status_txt = "ACTIVE"

                tf_bias = f"{format_bias_tag(ev.h1_trend)}/{format_bias_tag(ev.m30_trend)}/{format_bias_tag(ev.m15_trend)}"
                scanner_rows.append((
                    bp, broker_sym, status_txt, f"{spread_pts:.1f} pts", tf_bias,
                    ev.m5_setup, ev.m1_trigger, f"{ev.metrics['m5_atr_points']:.0f}", ev.candidate_signal,
                ))
                if is_enabled and sess_ok and ev.candidate_signal in ("BUY", "SELL"):
                    valid_candidates.append((ev, is_rev_match, sess_ok, sess_name, sess_msg))

            dxy_info = None
            if self.connector.dxy_broker_symbol:
                dtick = self.connector.get_tick(self.connector.dxy_broker_symbol)
                if dtick and dtick.bid > 0:
                    dopen = get_daily_open_price(self.connector.dxy_broker_symbol)
                    dpct = ((float(dtick.bid) - dopen) / dopen * 100.0) if (dopen and dopen > 0) else 0.0
                    dxy_info = {"label": "DXY", "bid": float(dtick.bid), "pct": round(dpct, 2)}
            if dxy_info is None:
                eu, uj, gb = macro_quotes.get("EURUSD"), macro_quotes.get("USDJPY"), macro_quotes.get("GBPUSD")
                if eu and uj and gb and eu["bid"] > 0 and uj["bid"] > 0 and gb["bid"] > 0:
                    dxy_val = 50.14348112 * (eu["bid"] ** -0.576) * (uj["bid"] ** 0.136) * (gb["bid"] ** -0.119)
                    dxy_pct = (-0.576 * eu["pct"]) + (0.136 * uj["pct"]) + (-0.119 * gb["pct"])
                    dxy_info = {"label": "DXY*", "bid": dxy_val, "pct": round(dxy_pct, 2)}

            trail_logs = []
            if daily["bot_open_count"] > 0 and self.trailing_enabled and not self.emergency_locked:
                trail_logs = self.monitor.manage_trailing_stop(
                    atr_by_symbol, self.executor, self.demo_only, self.trailing_enabled,
                    self.sl_atr_mult, self.be_trigger_r, self.trail_atr_mult,
                )

            fx_ok, fx_sess, fx_msg = self.session_filter.check_session(
                self.session_filter_enabled, self.session_start_hour, self.session_end_hour, is_crypto=False
            )
            self.scan_completed.emit({
                "connected": True, "no_symbols": False, "login": int(account.login),
                "currency": str(getattr(account, "currency", "USD")), "equity": float(account.equity),
                "free_margin": float(account.margin_free), "is_demo": is_demo, "algo_allowed": algo_allowed,
                "mode_label": mode_label, "session_ok": fx_ok, "session_name": fx_sess, "session_msg": fx_msg,
                "sync_logs": sync_logs, "trail_logs": trail_logs, "daily": daily, "pos_rows": pos_rows,
                "scanner_rows": scanner_rows, "valid_candidates": valid_candidates,
                "pair_evaluations": pair_evaluations, "pair_candles": pair_candles,
                "symbol_infos": symbol_infos, "macro_quotes": macro_quotes, "dxy_info": dxy_info,
                "news_guard_map": news_guard_map,
            })
        except Exception as exc:
            self.scan_completed.emit({"connected": True, "error": str(exc)})
