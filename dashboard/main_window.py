from datetime import datetime
import time
from pathlib import Path
import MetaTrader5 as mt5

from PySide6.QtCore import QTimer, Qt, QDate
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QGridLayout, QTableWidget, QTableWidgetItem, QTextEdit,
    QHeaderView, QTabWidget, QProgressBar, QFileDialog, QMessageBox,
    QInputDialog, QLineEdit, QComboBox, QCheckBox, QDoubleSpinBox, QSpinBox,
    QFormLayout, QScrollArea, QDateEdit
)

from config import (
    ENV_PATH, ENGINE_BRAND_NAME, ENGINE_SUBTITLE, ORDER_COMMENT_PREFIX,
    SUPPORTED_BASE_PAIRS, ENABLED_PAIRS, REFRESH_INTERVAL_MS,
    GEMINI_TIMEOUT_SEC, MIN_GEMINI_CONFIDENCE, ENABLE_GEMINI_VALIDATION,
    ENABLE_GEMINI_NEWS_SEARCH, ALLOW_AUTO_ON_AI_UNAVAILABLE,
    ENABLE_FREE_NEWS_FEED, ENABLE_NEWS_GUARD, NEWS_BLOCK_BEFORE_MIN,
    NEWS_BLOCK_AFTER_MIN, ENABLE_LOCAL_QUANT_FALLBACK,
    AVAILABLE_GEMINI_MODELS, STRATEGY_MODES, STRATEGY_MODE,
    REQUIRE_H1_M30_ALIGNMENT, REQUIRE_M5_CANDLE_CLOSE,
    ENABLE_SMART_REVERSAL, REVERSAL_WATCH_MINUTES, WHIPSAW_COOLDOWN_MINUTES,
    HARD_MAX_OPEN_POSITIONS, DEMO_ONLY, DEMO_TRIAL_UNLIMITED,
    ENABLE_RISK_GUARD, ENABLE_CORRELATION_FILTER,
    ENABLE_DAILY_PROFIT_TARGET, DAILY_PROFIT_TARGET_PCT, AUTO_CLOSE_ON_DAILY_TARGET,
    ENABLE_DAILY_LOSS_LIMIT, RISK_PER_TRADE_PCT, MAX_OPEN_POSITIONS,
    MAX_TRADES_PER_DAY, MAX_DAILY_LOSS_PCT, MIN_RISK_REWARD,
    SL_ATR_MULTIPLIER, ENABLE_ANTI_STOP_HUNT_SL, SL_SR_BUFFER_ATR,
    MAX_SPREAD_GOLD_POINTS, MAX_SPREAD_FOREX_POINTS, MAX_SPREAD_CRYPTO_POINTS,
    MIN_ATR_POINTS, MAX_ATR_POINTS, MAX_ATR_CRYPTO_POINTS,
    ENABLE_SESSION_FILTER, SESSION_START_HOUR_WIB, SESSION_END_HOUR_WIB,
    POST_TRADE_COOLDOWN_SEC, ENABLE_EARLY_TRIGGER, ENABLE_HYBRID_LIMIT,
    PULLBACK_LIMIT_EXPIRY_SEC, INSTANT_MARKET_MAX_RATIO, MAX_PRICE_CHASE_RATIO,
    ENABLE_TRAILING_STOP, BREAKEVEN_TRIGGER_R, TRAILING_ATR_MULTIPLIER, MAGIC_NUMBER,
)
from core.mt5_connector import MT5Connector
from core.market_data import get_multi_timeframe_candles
from core.indicators import enrich_indicators
from core.strategy import MultiPairScalpingStrategy, format_bias_tag
from core.free_news_feed import FreeNewsFeed
from core.gemini_engine import GeminiAIEngine
from core.risk_manager import RiskManager
from core.session_filter import TradingSessionFilter
from core.trade_executor import TradeExecutor
from core.trade_monitor import TradeMonitor
from database.db_manager import DatabaseManager
from dashboard.components import (
    MetricCard, GeminiWorker, ScannerWorker, StrategySelectorWorker,
    NewsRefreshWorker, StrategyApprovalDialog, ZamanLogoWidget, build_brand_icon,
)
from dashboard.chart import CandlestickChartWidget, EquityCurveWidget


def _fmt_num(val, fmt: str = ".5g") -> str:
    if val is None:
        return "-"
    try:
        return format(float(val), fmt)
    except (TypeError, ValueError):
        return "-"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{ENGINE_BRAND_NAME} v10.0 Full — 5 Strategi, Free News & Local Quant Fallback")
        self.setWindowIcon(build_brand_icon(64))
        self.resize(1460, 945)

        self.connector = MT5Connector()
        self.strategy = MultiPairScalpingStrategy()
        self.news_feed = FreeNewsFeed()
        self.gemini = GeminiAIEngine(enable_news_search=ENABLE_GEMINI_NEWS_SEARCH, news_feed=self.news_feed)
        self.gemini.set_free_news(ENABLE_FREE_NEWS_FEED)
        self.risk_manager = RiskManager()
        self.session_filter = TradingSessionFilter()
        self.db = DatabaseManager()
        self.executor = TradeExecutor()
        self.monitor = TradeMonitor(self.db)

        self.enabled_pairs = list(ENABLED_PAIRS)
        self.selected_pair = self.enabled_pairs[0] if self.enabled_pairs else "XAUUSD"
        self.chart_tf = "M5"

        self.strategy_mode = STRATEGY_MODE
        self.require_h1_m30 = REQUIRE_H1_M30_ALIGNMENT
        self.require_m5_close = REQUIRE_M5_CANDLE_CLOSE
        self.smart_reversal_enabled = ENABLE_SMART_REVERSAL
        self.reversal_watch_minutes = REVERSAL_WATCH_MINUTES
        self.whipsaw_cooldown_minutes = WHIPSAW_COOLDOWN_MINUTES

        self.demo_only = DEMO_ONLY
        self.demo_trial_unlimited = DEMO_TRIAL_UNLIMITED
        self.enable_risk_guard = ENABLE_RISK_GUARD
        self.enable_correlation_filter = ENABLE_CORRELATION_FILTER
        self.enable_daily_profit_target = ENABLE_DAILY_PROFIT_TARGET
        self.daily_profit_target_pct = DAILY_PROFIT_TARGET_PCT
        self.auto_close_on_daily_target = AUTO_CLOSE_ON_DAILY_TARGET
        self.enable_daily_loss_limit = ENABLE_DAILY_LOSS_LIMIT
        self.enable_gemini_validation = ENABLE_GEMINI_VALIDATION
        self.enable_gemini_news_search = ENABLE_GEMINI_NEWS_SEARCH
        self.allow_auto_on_ai_unavailable = ALLOW_AUTO_ON_AI_UNAVAILABLE

        self.enable_free_news_feed = ENABLE_FREE_NEWS_FEED
        self.enable_news_guard = ENABLE_NEWS_GUARD
        self.news_before_min = NEWS_BLOCK_BEFORE_MIN
        self.news_after_min = NEWS_BLOCK_AFTER_MIN
        self.enable_local_quant_fallback = ENABLE_LOCAL_QUANT_FALLBACK

        self.risk_per_trade_pct = RISK_PER_TRADE_PCT
        self.max_open_positions = MAX_OPEN_POSITIONS
        self.max_trades_per_day = MAX_TRADES_PER_DAY
        self.max_daily_loss_pct = MAX_DAILY_LOSS_PCT
        self.min_risk_reward = MIN_RISK_REWARD
        self.sl_atr_multiplier = SL_ATR_MULTIPLIER
        self.enable_anti_stop_hunt_sl = ENABLE_ANTI_STOP_HUNT_SL
        self.sl_sr_buffer_atr = SL_SR_BUFFER_ATR
        self.max_spread_gold = MAX_SPREAD_GOLD_POINTS
        self.max_spread_forex = MAX_SPREAD_FOREX_POINTS
        self.max_spread_crypto = MAX_SPREAD_CRYPTO_POINTS
        self.min_atr_points = MIN_ATR_POINTS
        self.min_gemini_confidence = MIN_GEMINI_CONFIDENCE
        self.session_filter_enabled = ENABLE_SESSION_FILTER
        self.session_start_hour = SESSION_START_HOUR_WIB
        self.session_end_hour = SESSION_END_HOUR_WIB

        self.connected = False
        self.monitoring_active = True
        self.auto_trading_enabled = False
        self.trailing_enabled = ENABLE_TRAILING_STOP
        self.emergency_locked = False
        self.daily_target_announced = False

        self.ai_worker = None
        self.selector_worker = None
        self.news_worker = None
        self.scan_worker = None
        self.ai_request_in_flight = False
        self.selector_in_flight = False
        self.news_in_flight = False
        self.active_request_id = 0
        self.scan_in_flight = False
        self.scan_started_ts = 0.0
        self._active_workers = []

        self.last_eval_candle_by_pair = {}
        self.last_exec_candle_by_pair = {}
        self.last_potential_sig_by_pair = {}
        self.last_news_log_pair = {}
        self.last_trade_exec_ts = 0.0
        self._syncing_date_widgets = False

        self.pair_evaluations = {}
        self.pair_candles = {}
        self.pair_symbol_infos = {}
        self.news_guard_map = {}
        self.latest_gemini = None
        self.latest_risk = None
        self.latest_account_ctx = {}
        self.latest_portfolio_stats = {}

        self._build_ui()

        self.ai_watchdog = QTimer(self)
        self.ai_watchdog.setSingleShot(True)
        self.ai_watchdog.timeout.connect(self._on_ai_timeout)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_data)
        self.timer.start(REFRESH_INTERVAL_MS)

        # Auto refresh berita gratis tiap 5 menit
        self.news_timer = QTimer(self)
        self.news_timer.timeout.connect(lambda: self.refresh_free_news(force=False))
        self.news_timer.start(300000)

        self.log(
            f"{ENGINE_BRAND_NAME} v10.0 Full siap! Strategi: {self.strategy_mode} | "
            f"FreeNews: {'ON' if self.enable_free_news_feed else 'OFF'} | "
            f"Grounding: {'ON' if self.enable_gemini_news_search else 'OFF'} | "
            f"QuantFallback: {'ON' if self.enable_local_quant_fallback else 'OFF'}."
        )
        self.log(self.gemini.get_status_message())

        self.connect_mt5()
        self._refresh_trades_and_stats()
        if self.enable_free_news_feed:
            self.refresh_free_news(force=False)

    # ------------------------------------------------------------------
    # UI BUILDER (2x6 METRIC CARDS, 6 TABS, LIVE MACRO TICKER BAR)
    # ------------------------------------------------------------------
    def _build_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        main = QVBoxLayout(root)
        main.setContentsMargins(14, 10, 14, 8)
        main.setSpacing(8)

        # Header
        top = QHBoxLayout()
        brand_row = QHBoxLayout()
        brand_row.setSpacing(11)
        brand_row.addWidget(ZamanLogoWidget(44))
        tbox = QVBoxLayout(); tbox.setSpacing(1)
        title = QLabel(f"{ENGINE_BRAND_NAME} v10.0"); title.setObjectName("heading")
        sub = QLabel(ENGINE_SUBTITLE); sub.setObjectName("muted")
        tbox.addWidget(title); tbox.addWidget(sub)
        brand_row.addLayout(tbox)
        top.addLayout(brand_row)
        top.addStretch()

        self.account_badge = QLabel("ACCOUNT: -")
        self.account_badge.setStyleSheet("color:#cbd8e6;font-weight:700;padding:6px 10px;background:#223044;border-radius:8px;")
        top.addWidget(self.account_badge)

        self.session_badge = QLabel("SESSION: -")
        self.session_badge.setStyleSheet("color:#93c5fd;font-weight:700;padding:6px 10px;background:#1e304a;border-radius:8px;")
        top.addWidget(self.session_badge)

        self.algo_badge = QLabel("ALGO MT5: -")
        self.algo_badge.setStyleSheet("color:#fbbf24;font-weight:700;padding:6px 10px;background:#332b19;border-radius:8px;")
        top.addWidget(self.algo_badge)

        self.status_badge = QLabel("DISCONNECTED")
        self.status_badge.setStyleSheet("color:#ff7b7b;font-weight:700;padding:6px 10px;background:#33232a;border-radius:8px;")
        top.addWidget(self.status_badge)

        self.model_combo = QComboBox()
        models = list(AVAILABLE_GEMINI_MODELS)
        if self.gemini.model and self.gemini.model not in models:
            models.insert(0, self.gemini.model)
        self.model_combo.addItems(models)
        self.model_combo.setCurrentText(self.gemini.model)
        self.model_combo.currentTextChanged.connect(self.on_model_changed)
        top.addWidget(self.model_combo)

        self.api_key_btn = QPushButton("Set API Key"); self.api_key_btn.setObjectName("secondary")
        self.api_key_btn.clicked.connect(self.prompt_set_api_key)
        top.addWidget(self.api_key_btn)

        self.connect_btn = QPushButton("Reconnect MT5"); self.connect_btn.setObjectName("secondary")
        self.connect_btn.clicked.connect(self.connect_mt5)
        top.addWidget(self.connect_btn)
        main.addLayout(top)

        # Control Bar
        cf = QFrame(); cf.setObjectName("controlbar")
        ctrl = QHBoxLayout(cf); ctrl.setContentsMargins(10, 7, 10, 7); ctrl.setSpacing(8)

        self.auto_btn = QPushButton("AUTO TRADING: OFF"); self.auto_btn.setObjectName("auto_off"); self.auto_btn.setMinimumWidth(165)
        self.auto_btn.clicked.connect(self.toggle_auto_trading)
        ctrl.addWidget(self.auto_btn)

        self.selector_btn = QPushButton("AI Pilih Strategi Hari Ini"); self.selector_btn.setObjectName("ai_selector")
        self.selector_btn.clicked.connect(self.trigger_strategy_selector)
        ctrl.addWidget(self.selector_btn)

        lbl_f = QLabel("Fokus:"); lbl_f.setObjectName("muted"); ctrl.addWidget(lbl_f)
        self.pair_combo = QComboBox(); self.pair_combo.setMinimumWidth(100)
        self.pair_combo.addItems(list(SUPPORTED_BASE_PAIRS)); self.pair_combo.setCurrentText(self.selected_pair)
        self.pair_combo.currentTextChanged.connect(self.on_selected_pair_changed)
        ctrl.addWidget(self.pair_combo)

        self.toggle_btn = QPushButton("Pause Monitor"); self.toggle_btn.setObjectName("warning")
        self.toggle_btn.clicked.connect(self.toggle_monitoring)
        ctrl.addWidget(self.toggle_btn)

        self.trailing_btn = QPushButton(f"Trailing: {'ON' if self.trailing_enabled else 'OFF'}"); self.trailing_btn.setObjectName("secondary")
        self.trailing_btn.clicked.connect(self.toggle_trailing)
        ctrl.addWidget(self.trailing_btn)

        self.test_ai_btn = QPushButton("Test Gemini + News"); self.test_ai_btn.setObjectName("success")
        self.test_ai_btn.clicked.connect(self.trigger_manual_gemini_test)
        ctrl.addWidget(self.test_ai_btn)

        self.refresh_news_btn = QPushButton("Refresh Berita"); self.refresh_news_btn.setObjectName("secondary")
        self.refresh_news_btn.clicked.connect(lambda: self.refresh_free_news(force=True))
        ctrl.addWidget(self.refresh_news_btn)

        self.sim_demo_btn = QPushButton("Simulasi Demo"); self.sim_demo_btn.setObjectName("secondary")
        self.sim_demo_btn.clicked.connect(self.trigger_demo_order_simulation)
        ctrl.addWidget(self.sim_demo_btn)
        ctrl.addStretch()

        self.reset_emg_btn = QPushButton("Reset Emergency"); self.reset_emg_btn.setObjectName("secondary"); self.reset_emg_btn.setVisible(False)
        self.reset_emg_btn.clicked.connect(self.reset_emergency_lock)
        ctrl.addWidget(self.reset_emg_btn)

        self.emergency_btn = QPushButton("EMERGENCY STOP"); self.emergency_btn.setObjectName("danger")
        self.emergency_btn.clicked.connect(self.trigger_emergency_stop)
        ctrl.addWidget(self.emergency_btn)
        main.addWidget(cf)

        # Metric Cards (2x6 seimbang: ATR M5 utuh + Strategi Aktif v10.0)
        grid = QGridLayout(); grid.setSpacing(7)
        self.cards = {
            "symbol": MetricCard("FOKUS SYMBOL", self.selected_pair),
            "bid": MetricCard("BID"),
            "ask": MetricCard("ASK"),
            "spread": MetricCard("SPREAD"),
            "atr_m5": MetricCard("ATR M5 (POINTS)"),
            "m15_trend": MetricCard("H1 / M30 / M15 BIAS"),
            "equity": MetricCard("EQUITY"),
            "daily_pnl": MetricCard("DAILY P/L vs TARGET", "0.00"),
            "trades_today": MetricCard("TRADES TODAY", f"0 / {'UNLIMITED' if self.max_trades_per_day == 0 else self.max_trades_per_day}"),
            "open_pos": MetricCard("OPEN POSITIONS", f"0 / {self.max_open_positions}"),
            "active_strat": MetricCard("STRATEGI AKTIF v10.0", self.strategy_mode),
        }
        grid.addWidget(self.cards["symbol"], 0, 0)
        grid.addWidget(self.cards["bid"], 0, 1)
        grid.addWidget(self.cards["ask"], 0, 2)
        grid.addWidget(self.cards["spread"], 0, 3)
        grid.addWidget(self.cards["atr_m5"], 0, 4)
        grid.addWidget(self.cards["m15_trend"], 0, 5)
        grid.addWidget(self.cards["equity"], 1, 0)
        grid.addWidget(self.cards["daily_pnl"], 1, 1)
        grid.addWidget(self.cards["trades_today"], 1, 2)
        grid.addWidget(self.cards["open_pos"], 1, 3)
        grid.addWidget(self.cards["active_strat"], 1, 4, 1, 2)
        self.cards["active_strat"].set_value(self.strategy_mode, "#fbbf24")
        main.addLayout(grid)

        # Main Tabs
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_scanner_tab(), "Multi-Pair Scanner & AI Engine")
        self.tabs.addTab(self._build_chart_tab(), "Live Tick Chart (Fibo/FVG Pro)")
        self.tabs.addTab(self._build_positions_tab(), "Posisi Aktif & Jurnal Transaksi")
        self.tabs.addTab(self._build_candles_tab(), "Candles & Indikator")
        self.tabs.addTab(self._build_portfolio_stats_tab(), "Statistik Portofolio")
        self.tabs.addTab(self._build_settings_tab(), "Settings & Account Mode")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        main.addWidget(self.tabs, 1)

        # Live Macro Ticker Bar
        tf = QFrame(); tf.setObjectName("tickerbar")
        t_lay = QHBoxLayout(tf); t_lay.setContentsMargins(10, 5, 10, 5); t_lay.setSpacing(8)
        b_live = QLabel("● MACRO LIVE")
        b_live.setStyleSheet("color:#4ade80;font-weight:800;font-size:11px;padding:2px 7px;background:#12291e;border-radius:4px;")
        t_lay.addWidget(b_live)
        self.ticker_chips = {}
        for sym in ("XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "BTCUSD", "ETHUSD", "DXY"):
            lbl = QLabel(f"{sym}: --")
            lbl.setStyleSheet("color:#cbd5e1;font-family:Consolas;font-size:11px;font-weight:700;padding:2px 6px;background:#111d2e;border-radius:4px;")
            self.ticker_chips[sym] = lbl
            t_lay.addWidget(lbl)
        t_lay.addStretch()
        self.news_status_lbl = QLabel("News Feed: Menunggu sync...")
        self.news_status_lbl.setObjectName("muted")
        t_lay.addWidget(self.news_status_lbl)
        main.addWidget(tf)

        # Footer Status
        bottom = QHBoxLayout()
        self.footer_left = QLabel(""); self.footer_left.setObjectName("muted")
        self._update_footer_summary()
        bottom.addWidget(self.footer_left)
        bottom.addStretch()
        self.footer_status = QLabel(f"● {ENGINE_BRAND_NAME} v10.0 READY  |  AUTO TRADING OFF (STANDBY)")
        self.footer_status.setStyleSheet("color:#fbbf24;font-weight:700;")
        bottom.addWidget(self.footer_status)
        main.addLayout(bottom)

    def _build_scanner_tab(self) -> QWidget:
        tab = QWidget()
        layout = QHBoxLayout(tab); layout.setContentsMargins(10, 10, 10, 10); layout.setSpacing(12)

        lp = QFrame(); lp.setObjectName("panel"); ll = QVBoxLayout(lp)
        s_lbl = QLabel("1. MULTI-PAIR LIVE SCANNER — BIAS TEGAS: UP / DN / SD (KLIK BARIS UNTUK FOKUS)")
        s_lbl.setObjectName("section"); ll.addWidget(s_lbl)

        self.scanner_table = QTableWidget(0, 9)
        self.scanner_table.setHorizontalHeaderLabels(["PAIR", "BROKER SYM", "STATUS", "SPREAD", "H1/M30/M15", "M5 SETUP", "TRIGGER", "ATR (PTS)", "KANDIDAT"])
        self.scanner_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.scanner_table.setAlternatingRowColors(True); self.scanner_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.scanner_table.setMaximumHeight(168)
        self.scanner_table.cellClicked.connect(self._on_scanner_row_clicked)
        ll.addWidget(self.scanner_table)

        self.local_signal_label = QLabel(f"KANDIDAT LOKAL ({self.selected_pair}): WAIT")
        self.local_signal_label.setStyleSheet("font-size:14px;font-weight:700;padding:8px;background:#1e2c40;border-radius:8px;color:#facc15;")
        ll.addWidget(self.local_signal_label)

        self.strategy_detail = QTextEdit(); self.strategy_detail.setReadOnly(True); self.strategy_detail.setMaximumHeight(125)
        ll.addWidget(self.strategy_detail)

        lh = QHBoxLayout()
        llog = QLabel("ACTIVITY LOG (TELEMETRI REAL-TIME: SETUP → NEWS GUARD → AI/QUANT → EKSEKUSI)")
        llog.setObjectName("muted"); lh.addWidget(llog); lh.addStretch()
        b_clr = QPushButton("Clear Log"); b_clr.setObjectName("secondary"); b_clr.setStyleSheet("padding:3px 9px;font-size:11px;")
        b_clr.clicked.connect(lambda: self.logs.clear()); lh.addWidget(b_clr)
        ll.addLayout(lh)

        self.logs = QTextEdit(); self.logs.setReadOnly(True)
        ll.addWidget(self.logs, 1)
        layout.addWidget(lp, 6)

        rp = QFrame(); rp.setObjectName("panel"); rl = QVBoxLayout(rp)
        a_lbl = QLabel("2. GEMINI AI ANALYST (FREE NEWS + RSS / GROUNDING)")
        a_lbl.setObjectName("section"); rl.addWidget(a_lbl)

        self.ai_decision_label = QLabel("KEPUTUSAN AI: MENUNGGU KANDIDAT / TEST MANUAL")
        self.ai_decision_label.setStyleSheet("font-size:13px;font-weight:700;padding:8px;background:#1e2c40;border-radius:8px;color:#93c5fd;")
        rl.addWidget(self.ai_decision_label)

        crow = QHBoxLayout(); cl = QLabel("AI Confidence:"); cl.setObjectName("muted"); crow.addWidget(cl)
        self.conf_bar = QProgressBar(); self.conf_bar.setRange(0, 100); self.conf_bar.setValue(0); self.conf_bar.setFormat("%p%")
        crow.addWidget(self.conf_bar, 1); rl.addLayout(crow)

        self.ai_detail = QTextEdit(); self.ai_detail.setReadOnly(True); self.ai_detail.setMaximumHeight(165)
        self.ai_detail.setPlainText(f"{ENGINE_BRAND_NAME} v10.0 memadukan 5 Strategi Spesialis, Forex Factory JSON + Google News RSS gratis, dan Local Quant Regime Fallback (anti-503/429).")
        rl.addWidget(self.ai_detail)

        r_lbl = QLabel("3. DETERMINISTIC RISK, NEWS GUARD & ANTI-STOP HUNT")
        r_lbl.setObjectName("section"); rl.addWidget(r_lbl)

        self.risk_status_label = QLabel("STATUS RISK GUARD: STANDBY")
        self.risk_status_label.setStyleSheet("font-size:13px;font-weight:700;padding:8px 10px;background:#1e2c40;border-radius:8px;color:#cbd8e6;")
        rl.addWidget(self.risk_status_label)

        self.risk_detail = QTextEdit(); self.risk_detail.setReadOnly(True)
        rl.addWidget(self.risk_detail, 1)
        layout.addWidget(rp, 4)
        return tab

    def _build_chart_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab); layout.setContentsMargins(10, 10, 10, 10); layout.setSpacing(8)
        bar = QHBoxLayout()
        bar.addWidget(QLabel("TF:"))
        for tf in ("M1", "M5", "M15", "M30", "H1"):
            b = QPushButton(tf); b.setObjectName("secondary"); b.setMaximumWidth(52)
            b.clicked.connect(lambda checked=False, t=tf: self._set_chart_timeframe(t))
            bar.addWidget(b)
        bar.addSpacing(8)
        bz1 = QPushButton("Zoom +"); bz1.setObjectName("secondary"); bz1.clicked.connect(lambda: self.chart_widget.zoom_in()); bar.addWidget(bz1)
        bz2 = QPushButton("Zoom -"); bz2.setObjectName("secondary"); bz2.clicked.connect(lambda: self.chart_widget.zoom_out()); bar.addWidget(bz2)
        bar.addSpacing(10)
        self.chk_chart_fibo = QCheckBox("Auto-Fibo"); self.chk_chart_fibo.setChecked(True)
        self.chk_chart_fibo.toggled.connect(self._toggle_chart_overlays); bar.addWidget(self.chk_chart_fibo)
        self.chk_chart_fvg = QCheckBox("SMC FVG"); self.chk_chart_fvg.setChecked(True)
        self.chk_chart_fvg.toggled.connect(self._toggle_chart_overlays); bar.addWidget(self.chk_chart_fvg)
        self.chk_chart_asian = QCheckBox("Asian Box"); self.chk_chart_asian.setChecked(True)
        self.chk_chart_asian.toggled.connect(self._toggle_chart_overlays); bar.addWidget(self.chk_chart_asian)
        bar.addStretch()
        layout.addLayout(bar)
        self.chart_widget = CandlestickChartWidget()
        layout.addWidget(self.chart_widget, 1)
        return tab

    def _toggle_chart_overlays(self):
        self.chart_widget.show_fibo = self.chk_chart_fibo.isChecked()
        self.chart_widget.show_fvg = self.chk_chart_fvg.isChecked()
        self.chart_widget.show_asian = self.chk_chart_asian.isChecked()
        self.chart_widget.update()

    def _build_positions_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab); layout.setContentsMargins(10, 10, 10, 10); layout.setSpacing(8)
        tb = QHBoxLayout()
        lo = QLabel("POSISI AKTIF DI METATRADER 5 (SEMUA PAIR)"); lo.setObjectName("section"); tb.addWidget(lo); tb.addStretch()
        bc = QPushButton("Close Semua Posisi Bot"); bc.setObjectName("warning"); bc.clicked.connect(self._close_all_bot_clicked); tb.addWidget(bc)
        layout.addLayout(tb)

        self.positions_table = QTableWidget(0, 11)
        self.positions_table.setHorizontalHeaderLabels(["TICKET", "SYMBOL", "SUMBER", "TYPE", "LOT", "OPEN", "CURRENT", "SL", "TP", "PROFIT", "AKSI"])
        self.positions_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.positions_table.setAlternatingRowColors(True); self.positions_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.positions_table.setMaximumHeight(180); layout.addWidget(self.positions_table)

        jb = QHBoxLayout()
        self.trade_stats_label = QLabel("JURNAL TRANSAKSI v10.0 | Closed: 0")
        self.trade_stats_label.setObjectName("section"); jb.addWidget(self.trade_stats_label); jb.addStretch()
        self.date_preset_combo = QComboBox(); self.date_preset_combo.setMinimumWidth(100)
        self.date_preset_combo.addItems(["Semua", "Hari Ini", "Kemarin", "7 Hari", "30 Hari", "Custom"])
        self.date_preset_combo.currentTextChanged.connect(lambda p: self._on_date_preset_changed(p))
        jb.addWidget(self.date_preset_combo)
        self.date_from = QDateEdit(QDate.currentDate().addDays(-7)); self.date_from.setCalendarPopup(True); self.date_from.setDisplayFormat("yyyy-MM-dd")
        self.date_from.dateChanged.connect(lambda _: self._on_custom_date_changed()); jb.addWidget(self.date_from)
        jb.addWidget(QLabel("s/d"))
        self.date_to = QDateEdit(QDate.currentDate()); self.date_to.setCalendarPopup(True); self.date_to.setDisplayFormat("yyyy-MM-dd")
        self.date_to.dateChanged.connect(lambda _: self._on_custom_date_changed()); jb.addWidget(self.date_to)
        ba = QPushButton("Terapkan"); ba.setObjectName("secondary"); ba.clicked.connect(self._refresh_trades_and_stats); jb.addWidget(ba)
        bs = QPushButton("Sync MT5"); bs.setObjectName("secondary"); bs.clicked.connect(self._sync_mt5_history_clicked); jb.addWidget(bs)
        be = QPushButton("Export CSV"); be.clicked.connect(self._export_trades_csv); jb.addWidget(be)
        layout.addLayout(jb)

        self.trades_table = QTableWidget(0, 13)
        self.trades_table.setHorizontalHeaderLabels(["OPEN TIME", "CLOSE TIME", "TICKET", "SYMBOL", "STRATEGI", "DIR", "LOT", "ENTRY", "SL", "TP", "CLOSE", "PROFIT", "STATUS"])
        self.trades_table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.trades_table.horizontalHeader().setStretchLastSection(True)
        self.trades_table.setAlternatingRowColors(True); self.trades_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.trades_table, 1)
        return tab

    def _build_candles_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab); layout.setContentsMargins(10, 10, 10, 10)
        self.candle_table = QTableWidget(0, 11)
        self.candle_table.setHorizontalHeaderLabels(["TIME", "TF", "OPEN", "HIGH", "LOW", "CLOSE", "EMA 9", "EMA 21", "RSI 7", "ADX 14", "ATR 14"])
        self.candle_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.candle_table.setAlternatingRowColors(True); self.candle_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.candle_table)
        return tab

    def _build_portfolio_stats_tab(self) -> QWidget:
        tab = QWidget(); layout = QVBoxLayout(tab); layout.setContentsMargins(12, 10, 12, 10); layout.setSpacing(9)
        bar = QHBoxLayout()
        lbl = QLabel("STATISTIK PORTOFOLIO, KURVA EKUITAS, PERFORMA PER PAIR & PER STRATEGI (10 KOLOM)")
        lbl.setObjectName("section"); bar.addWidget(lbl); bar.addStretch()
        self.stats_preset_combo = QComboBox(); self.stats_preset_combo.setMinimumWidth(105)
        self.stats_preset_combo.addItems(["Semua", "Hari Ini", "Kemarin", "7 Hari", "30 Hari", "Custom"])
        self.stats_preset_combo.currentTextChanged.connect(lambda p: self._on_date_preset_changed(p))
        bar.addWidget(self.stats_preset_combo)
        br = QPushButton("Refresh"); br.setObjectName("secondary"); br.clicked.connect(self._refresh_trades_and_stats); bar.addWidget(br)
        bex = QPushButton("Export Pair CSV"); bex.clicked.connect(lambda: self._export_stats_csv("pair")); bar.addWidget(bex)
        bes = QPushButton("Export Strategi CSV"); bes.clicked.connect(lambda: self._export_stats_csv("strategy")); bar.addWidget(bes)
        layout.addLayout(bar)

        kg = QGridLayout(); kg.setSpacing(6)
        self.stat_cards = {
            "total": MetricCard("TOTAL CLOSED", "0"),
            "win_pct": MetricCard("WIN (%)", "0.0%"),
            "loss_pct": MetricCard("LOSS (%)", "0.0%"),
            "winrate": MetricCard("WINRATE", "0.0%"),
            "net_pnl": MetricCard("NET P/L", "0.00"),
            "pf": MetricCard("PROFIT FACTOR", "0.00"),
            "payoff": MetricCard("PAYOFF RATIO", "0.00"),
            "avg_win": MetricCard("AVG WIN", "0.00"),
            "avg_loss": MetricCard("AVG LOSS", "0.00"),
            "max_dd": MetricCard("MAX DRAWDOWN", "0.00"),
        }
        for (_, card), rc in zip(self.stat_cards.items(), [(0,0),(0,1),(0,2),(0,3),(0,4),(1,0),(1,1),(1,2),(1,3),(1,4)]):
            kg.addWidget(card, *rc)
        layout.addLayout(kg)

        ef = QFrame(); ef.setObjectName("panel"); el = QVBoxLayout(ef); el.setContentsMargins(6, 6, 6, 6)
        self.equity_widget = EquityCurveWidget(); el.addWidget(self.equity_widget)
        layout.addWidget(ef, 5)

        sub_tabs = QTabWidget()
        self.pair_stats_table = QTableWidget(0, 10)
        self.pair_stats_table.setHorizontalHeaderLabels(["PAIR", "CLOSED", "WIN", "LOSS", "WINRATE %", "AVG WIN", "AVG LOSS", "PROFIT FACTOR", "NET P/L", "EVALUASI"])
        self.pair_stats_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.pair_stats_table.setAlternatingRowColors(True); self.pair_stats_table.setEditTriggers(QTableWidget.NoEditTriggers)
        sub_tabs.addTab(self.pair_stats_table, "Performa Per Pair (10 Kolom)")

        self.strat_stats_table = QTableWidget(0, 10)
        self.strat_stats_table.setHorizontalHeaderLabels(["STRATEGI", "CLOSED", "WIN", "LOSS", "WINRATE %", "AVG WIN", "AVG LOSS", "PROFIT FACTOR", "NET P/L", "EVALUASI"])
        self.strat_stats_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.strat_stats_table.setAlternatingRowColors(True); self.strat_stats_table.setEditTriggers(QTableWidget.NoEditTriggers)
        sub_tabs.addTab(self.strat_stats_table, "Performa Per Strategi (strategy_used)")
        layout.addWidget(sub_tabs, 4)
        return tab

    def _build_settings_tab(self) -> QWidget:
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        cont = QWidget(); outer = QHBoxLayout(cont); outer.setContentsMargins(12, 12, 12, 12); outer.setSpacing(14)

        pl = QFrame(); pl.setObjectName("panel"); ll = QVBoxLayout(pl)
        ll.addWidget(self._section("1. PRESET PROFIL MODAL (1-KLIK)"))
        for lbl, key in (
            ("Preset A: Uji Disiplin Demo v10.0 (XAUUSD & GBPUSD • MaxPos 2 • Free News)", "DEMO"),
            ("Preset B: Real Deposit Rp100k — Akun CENT (~625 USC) [Disiplin Ketat]", "REAL_CENT_100K"),
            ("Preset C: Real Modal Kecil ($10 - $100 Akun Standard • MaxPos 1)", "REAL_STD_MICRO"),
        ):
            b = QPushButton(lbl); b.setObjectName("preset"); b.clicked.connect(lambda _=False, k=key: self._apply_capital_preset(k)); ll.addWidget(b)

        ll.addSpacing(6); ll.addWidget(self._section("2. STRATEGI SPESIALIS, BERITA GRATIS & QUANT FALLBACK"))
        sf = QFormLayout()
        self.mode_combo = QComboBox(); self.mode_combo.addItems(list(STRATEGY_MODES)); self.mode_combo.setCurrentText(self.strategy_mode)
        sf.addRow("Strategi Aktif (5 Spesialis):", self.mode_combo)
        ll.addLayout(sf)

        self.chk_h1_m30 = QCheckBox("Wajib Konfirmasi Tren H1 & M30 (Anti-Lawan Arus)"); self.chk_h1_m30.setChecked(self.require_h1_m30); ll.addWidget(self.chk_h1_m30)
        self.chk_m5_close = QCheckBox("Eksekusi di Candle M5 Tutup (Bebas Noise M1)"); self.chk_m5_close.setChecked(self.require_m5_close); ll.addWidget(self.chk_m5_close)
        self.chk_free_news = QCheckBox("Aktifkan Free News Feed (Forex Factory JSON + Google News RSS — Gratis Tanpa CC)"); self.chk_free_news.setChecked(self.enable_free_news_feed); ll.addWidget(self.chk_free_news)
        self.chk_news_guard = QCheckBox("Aktifkan Red-Folder News Guard (Tahan entry saat berita High-Impact)"); self.chk_news_guard.setChecked(self.enable_news_guard); ll.addWidget(self.chk_news_guard)
        self.chk_quant_fb = QCheckBox("Aktifkan Local Quant Regime Fallback (Anti-503/504 untuk AI Selector)"); self.chk_quant_fb.setChecked(self.enable_local_quant_fallback); ll.addWidget(self.chk_quant_fb)
        self.chk_gemini_val = QCheckBox("Wajib Validasi Gemini AI Sebelum Eksekusi Order"); self.chk_gemini_val.setChecked(self.enable_gemini_validation); ll.addWidget(self.chk_gemini_val)
        self.chk_ai_bypass = QCheckBox("Izinkan Auto-Trade lanjut jika server Gemini 503/timeout (default OFF)"); self.chk_ai_bypass.setChecked(self.allow_auto_on_ai_unavailable); ll.addWidget(self.chk_ai_bypass)
        self.chk_news_search = QCheckBox("Aktifkan Google Search Grounding (Hanya jika API Key berbayar/billing aktif)"); self.chk_news_search.setChecked(self.enable_gemini_news_search); ll.addWidget(self.chk_news_search)
        self.chk_anti_stophunt = QCheckBox("Aktifkan SL Anti-Stop Hunt (Swing S/R M5 + Buffer ATR)"); self.chk_anti_stophunt.setChecked(self.enable_anti_stop_hunt_sl); ll.addWidget(self.chk_anti_stophunt)
        self.smart_rev_check = QCheckBox("Aktifkan Smart Confirmed Reversal (Max 1x Flip pasca-SL)"); self.smart_rev_check.setChecked(self.smart_reversal_enabled); ll.addWidget(self.smart_rev_check)

        ll.addSpacing(6); ll.addWidget(self._section("3. PAIR AKTIF & FILTER JAM SESI (WIB)"))
        self.pair_checks = {}
        pair_grid = QGridLayout()
        for idx, bp in enumerate(SUPPORTED_BASE_PAIRS):
            cb = QCheckBox(bp); cb.setChecked(bp in self.enabled_pairs); self.pair_checks[bp] = cb
            pair_grid.addWidget(cb, idx // 3, idx % 3)
        ll.addLayout(pair_grid)

        self.session_check = QCheckBox("Aktifkan Filter Jam Sesi Trading Forex/Gold"); self.session_check.setChecked(self.session_filter_enabled); ll.addWidget(self.session_check)
        sef = QFormLayout()
        self.spin_sess_start = QSpinBox(); self.spin_sess_start.setRange(0, 23); self.spin_sess_start.setValue(self.session_start_hour); sef.addRow("Jam Mulai (WIB):", self.spin_sess_start)
        self.spin_sess_end = QSpinBox(); self.spin_sess_end.setRange(0, 23); self.spin_sess_end.setValue(self.session_end_hour); sef.addRow("Jam Selesai (WIB):", self.spin_sess_end)
        self.spin_news_bef = QSpinBox(); self.spin_news_bef.setRange(5, 120); self.spin_news_bef.setValue(self.news_before_min); sef.addRow("News Guard Sebelum Rilis (mnt):", self.spin_news_bef)
        self.spin_news_aft = QSpinBox(); self.spin_news_aft.setRange(5, 120); self.spin_news_aft.setValue(self.news_after_min); sef.addRow("News Guard Sesudah Rilis (mnt):", self.spin_news_aft)
        ll.addLayout(sef); ll.addStretch()

        pr = QFrame(); pr.setObjectName("panel"); rl = QVBoxLayout(pr)
        rl.addWidget(self._section("4. MANAJEMEN RISIKO & HARD RISK CEILING"))
        self.demo_only_check = QCheckBox("Wajib Akun DEMO (DEMO_ONLY = True)"); self.demo_only_check.setChecked(self.demo_only); rl.addWidget(self.demo_only_check)
        self.chk_trial_unlimited = QCheckBox("Buka Batas Trial Demo (Hati-hati: Matikan Batas Rugi & Max Trade)"); self.chk_trial_unlimited.setChecked(self.demo_trial_unlimited); rl.addWidget(self.chk_trial_unlimited)
        self.chk_risk_guard = QCheckBox("Aktifkan Risk Guard Filter (Spread, ATR & Anti-Whipsaw)"); self.chk_risk_guard.setChecked(self.enable_risk_guard); rl.addWidget(self.chk_risk_guard)
        self.chk_corr_filter = QCheckBox("Aktifkan Filter Korelasi USD Multi-Pair"); self.chk_corr_filter.setChecked(self.enable_correlation_filter); rl.addWidget(self.chk_corr_filter)
        self.chk_daily_target = QCheckBox("Aktifkan Target Profit Harian (Auto-Stop saat tercapai)"); self.chk_daily_target.setChecked(self.enable_daily_profit_target); rl.addWidget(self.chk_daily_target)
        self.chk_auto_close_target = QCheckBox("Auto-Close Semua Posisi saat Target Profit Tercapai"); self.chk_auto_close_target.setChecked(self.auto_close_on_daily_target); rl.addWidget(self.chk_auto_close_target)
        self.chk_daily_loss = QCheckBox("Aktifkan Batas Rugi Harian (Max Daily Loss)"); self.chk_daily_loss.setChecked(self.enable_daily_loss_limit); rl.addWidget(self.chk_daily_loss)

        fm = QFormLayout()
        self.spin_target_pct = QDoubleSpinBox(); self.spin_target_pct.setRange(0.25, 100.0); self.spin_target_pct.setSingleStep(0.25); self.spin_target_pct.setValue(self.daily_profit_target_pct); fm.addRow("Target Profit Harian (% Equity):", self.spin_target_pct)
        self.spin_daily_loss = QDoubleSpinBox(); self.spin_daily_loss.setRange(0.25, 100.0); self.spin_daily_loss.setSingleStep(0.25); self.spin_daily_loss.setValue(self.max_daily_loss_pct); fm.addRow("Batas Rugi Harian (% Equity):", self.spin_daily_loss)
        self.spin_risk = QDoubleSpinBox(); self.spin_risk.setRange(0.05, 5.0); self.spin_risk.setSingleStep(0.05); self.spin_risk.setDecimals(2); self.spin_risk.setValue(self.risk_per_trade_pct); fm.addRow("Risiko per Transaksi (% Equity):", self.spin_risk)
        self.spin_max_pos = QSpinBox(); self.spin_max_pos.setRange(1, 10); self.spin_max_pos.setValue(self.max_open_positions); fm.addRow("Maks Posisi Aktif (Disarankan <= 2):", self.spin_max_pos)
        self.spin_max_trades = QSpinBox(); self.spin_max_trades.setRange(0, 500); self.spin_max_trades.setSpecialValueText("Unlimited (0)"); self.spin_max_trades.setValue(self.max_trades_per_day); fm.addRow("Maks Transaksi/Hari (0=Unlimited):", self.spin_max_trades)
        self.spin_rr = QDoubleSpinBox(); self.spin_rr.setRange(1.0, 5.0); self.spin_rr.setSingleStep(0.1); self.spin_rr.setValue(self.min_risk_reward); fm.addRow("Risk / Reward Minimum (1:X):", self.spin_rr)
        self.spin_sl_mult = QDoubleSpinBox(); self.spin_sl_mult.setRange(0.8, 3.5); self.spin_sl_mult.setSingleStep(0.05); self.spin_sl_mult.setDecimals(2); self.spin_sl_mult.setValue(self.sl_atr_multiplier); fm.addRow("SL ATR Multiplier (Dasar):", self.spin_sl_mult)
        self.spin_sr_buf = QDoubleSpinBox(); self.spin_sr_buf.setRange(0.0, 1.5); self.spin_sr_buf.setSingleStep(0.05); self.spin_sr_buf.setDecimals(2); self.spin_sr_buf.setValue(self.sl_sr_buffer_atr); fm.addRow("Buffer Anti-Stop Hunt (x ATR):", self.spin_sr_buf)
        self.spin_spread_gold = QDoubleSpinBox(); self.spin_spread_gold.setRange(5.0, 200.0); self.spin_spread_gold.setValue(self.max_spread_gold); fm.addRow("Maks Spread XAUUSD (pts):", self.spin_spread_gold)
        self.spin_spread_fx = QDoubleSpinBox(); self.spin_spread_fx.setRange(2.0, 100.0); self.spin_spread_fx.setValue(self.max_spread_forex); fm.addRow("Maks Spread Forex Major (pts):", self.spin_spread_fx)
        self.spin_min_atr = QDoubleSpinBox(); self.spin_min_atr.setRange(5.0, 200.0); self.spin_min_atr.setValue(self.min_atr_points); fm.addRow("Min Volatilitas ATR M5 (pts):", self.spin_min_atr)
        self.spin_conf = QSpinBox(); self.spin_conf.setRange(50, 95); self.spin_conf.setValue(self.min_gemini_confidence); fm.addRow("Confidence Minimum Gemini (%):", self.spin_conf)
        rl.addLayout(fm); rl.addStretch()

        save_btn = QPushButton("Simpan Semua Pengaturan v10.0 ke .env"); save_btn.setObjectName("success")
        save_btn.clicked.connect(self._save_settings_clicked); rl.addWidget(save_btn)

        outer.addWidget(pl, 5); outer.addWidget(pr, 5)
        scroll.setWidget(cont)
        return scroll

    @staticmethod
    def _section(text: str) -> QLabel:
        l = QLabel(text); l.setObjectName("section"); return l

    # ------------------------------------------------------------------
    # FREE NEWS FEED & AI DAILY STRATEGY SELECTOR
    # ------------------------------------------------------------------
    def refresh_free_news(self, force: bool = False):
        if self.news_in_flight:
            return
        self.news_in_flight = True
        self.refresh_news_btn.setEnabled(False)
        worker = NewsRefreshWorker(self.news_feed, self.enabled_pairs, force=force)
        self.news_worker = worker
        self._active_workers.append(worker)
        worker.finished_signal.connect(self._on_news_refreshed)
        worker.finished.connect(lambda w=worker: self._cleanup_worker(w))
        worker.start()

    def _on_news_refreshed(self, res: dict):
        self.news_in_flight = False
        self.refresh_news_btn.setEnabled(True)
        st = res.get("calendar_status", "-")
        hl_cnt = len(res.get("macro_headlines", []))
        self.news_status_lbl.setText(f"{st} | RSS: {hl_cnt} berita")
        self.log(f"[FREE NEWS] {st} | Headline macro: {hl_cnt} ({res.get('fetched_at', '-')}).")

    def trigger_strategy_selector(self):
        if self.selector_in_flight:
            self.log("AI Strategy Selector sedang berjalan, harap tunggu...")
            return
        if not self.pair_evaluations:
            QMessageBox.information(self, "Data Belum Siap", "Tunggu beberapa detik sampai quote MT5 terbaca.")
            return

        sess_ok, sess_name, _ = self.session_filter.check_session(self.session_filter_enabled, self.session_start_hour, self.session_end_hour, is_crypto=False)
        snap = {"session_name": sess_name, "session_ok": sess_ok, "pairs": {}}
        for bp, ev in self.pair_evaluations.items():
            snap["pairs"][bp] = {
                "h1_trend": ev.h1_trend, "m30_trend": ev.m30_trend, "m15_trend": ev.m15_trend,
                "h1_adx": ev.metrics.get("h1_adx14", 0), "m30_adx": ev.metrics.get("m30_adx14", 0),
                "m5_adx": ev.metrics.get("m5_adx14", 0), "m5_bb_width_pct": ev.metrics.get("m5_bb_width_pct", 0),
                "spread_pts": round(ev.spread_points, 1),
                "fibo_in_golden_zone": bool(ev.metrics.get("fibo_in_golden_zone")),
                "fvg_count": int(ev.metrics.get("fvg_count", 0)),
                "divergence": ev.divergence,
            }

        stats_14d = self.db.get_strategy_stats_recent(days=14)
        self.selector_in_flight = True
        self.selector_btn.setEnabled(False)
        self.selector_btn.setText("Menganalisis Rezim...")
        mode_lbl = "Free News" if self.enable_free_news_feed else "Teknikal"
        self.log(f"[AI SELECTOR] Meminta rekomendasi strategi harian ({sess_name}) + {mode_lbl}...")

        worker = StrategySelectorWorker(
            self.gemini, self.news_feed, snap, stats_14d, self.enabled_pairs,
            use_grounding=self.enable_gemini_news_search,
            enable_free_news=self.enable_free_news_feed,
            enable_local_fallback=self.enable_local_quant_fallback,
        )
        self.selector_worker = worker
        self._active_workers.append(worker)
        worker.finished_signal.connect(self._on_strategy_selector_finished)
        worker.finished.connect(lambda w=worker: self._cleanup_worker(w))
        worker.start()

    def _on_strategy_selector_finished(self, rec: dict):
        self.selector_in_flight = False
        self.selector_btn.setEnabled(True)
        self.selector_btn.setText("AI Pilih Strategi Hari Ini")

        if not rec.get("ok"):
            err_msg = rec.get("error", "Gagal menghubungi AI Strategy Selector.")
            self.log(f"[AI SELECTOR GAGAL] {err_msg}")
            QMessageBox.warning(self, "AI Strategy Selector Gagal", err_msg[:1200])
            return

        if rec.get("fallback_reason"):
            self.log(f"[SELECTOR FALLBACK] {rec['fallback_reason'][:260]}")

        curr_cfg = {
            "strategy_mode": self.strategy_mode, "enabled_pairs": self.enabled_pairs,
            "require_h1_m30": self.require_h1_m30, "sl_sr_buffer_atr": self.sl_sr_buffer_atr,
            "max_open_positions": self.max_open_positions, "risk_pct": self.risk_per_trade_pct,
            "daily_loss_pct": self.max_daily_loss_pct, "demo_only": self.demo_only,
        }
        dlg = StrategyApprovalDialog(self, curr_cfg, rec)
        if dlg.exec() != StrategyApprovalDialog.Accepted or dlg.choice == "CANCEL":
            self.log(f"[AI REGIME REJECTED] Rekomendasi {rec.get('recommended_strategy')} ({rec.get('daily_regime')}) dibatalkan pengguna.")
            return

        rec_strat = rec.get("recommended_strategy", self.strategy_mode)
        if rec_strat == "STANDBY_NO_TRADE":
            self.auto_trading_enabled = False
            self._refresh_auto_button_style()
            self.log("[AI REGIME STANDBY] Market dinilai rawan/choppy — Auto Trading dimatikan atas persetujuan pengguna.")
            return

        self.mode_combo.setCurrentText(rec_strat)
        if dlg.choice == "APPLY_ALL":
            rec_pairs = [p for p in rec.get("recommended_pairs", self.enabled_pairs) if p in SUPPORTED_BASE_PAIRS]
            if rec_pairs:
                for bp, cb in self.pair_checks.items():
                    cb.setChecked(bp in rec_pairs)
            self.chk_h1_m30.setChecked(bool(rec.get("require_h1_m30", self.require_h1_m30)))
            self.spin_sr_buf.setValue(max(0.30, min(0.55, float(rec.get("sl_sr_buffer_atr", self.sl_sr_buffer_atr)))))
            # Hard Risk Ceiling: max_open_positions selalu <= 2
            self.spin_max_pos.setValue(max(1, min(HARD_MAX_OPEN_POSITIONS, int(rec.get("max_open_positions", 2)))))

        self._save_settings_clicked(show_popup=False)
        self.log(f"[AI REGIME APPLIED • {dlg.choice}] Strategi={self.strategy_mode} | Pair={','.join(self.enabled_pairs)} | Buffer={self.sl_sr_buffer_atr:.2f}x | MaxPos={self.max_open_positions}")

    # ------------------------------------------------------------------
    # DATE FILTER & STATS (10-COLUMN PAIR & STRATEGY)
    # ------------------------------------------------------------------
    def _on_date_preset_changed(self, preset: str):
        if self._syncing_date_widgets:
            return
        self._syncing_date_widgets = True
        try:
            self.date_preset_combo.setCurrentText(preset)
            if hasattr(self, "stats_preset_combo"):
                self.stats_preset_combo.setCurrentText(preset)
            today = QDate.currentDate()
            if preset == "Hari Ini":
                self.date_from.setDate(today); self.date_to.setDate(today)
            elif preset == "Kemarin":
                y = today.addDays(-1); self.date_from.setDate(y); self.date_to.setDate(y)
            elif preset == "7 Hari":
                self.date_from.setDate(today.addDays(-7)); self.date_to.setDate(today)
            elif preset == "30 Hari":
                self.date_from.setDate(today.addDays(-30)); self.date_to.setDate(today)
        finally:
            self._syncing_date_widgets = False
        self._refresh_trades_and_stats()

    def _on_custom_date_changed(self):
        if self._syncing_date_widgets:
            return
        self._syncing_date_widgets = True
        try:
            self.date_preset_combo.setCurrentText("Custom")
            if hasattr(self, "stats_preset_combo"):
                self.stats_preset_combo.setCurrentText("Custom")
        finally:
            self._syncing_date_widgets = False

    def _get_filtered_rows(self):
        if not hasattr(self, "date_preset_combo") or self.date_preset_combo.currentText() == "Semua":
            return self.db.get_recent_trades(limit=5000)
        d1, d2 = self.date_from.date().toString("yyyy-MM-dd"), self.date_to.date().toString("yyyy-MM-dd")
        return self.db.get_filtered_trades(min(d1, d2), max(d1, d2), limit=5000)

    def _fill_group_table(self, tbl: QTableWidget, group_rows: list, key_name: str):
        tbl.setRowCount(len(group_rows))
        for i, row in enumerate(group_rows):
            eval_txt = (
                "MESIN PROFIT" if (row["net_pnl"] > 0 and row["profit_factor"] >= 1.2)
                else ("SELEKTIF" if row["net_pnl"] >= 0 else "KURANGI / OFF")
            )
            vals = [
                str(row[key_name]), str(row["closed"]), str(row["wins"]), str(row["losses"]),
                f"{row['winrate']:.1f}%", f"+{row['avg_win']:.2f}", f"-{row['avg_loss']:.2f}",
                f"{row['profit_factor']:.2f}", f"{row['net_pnl']:+.2f}", eval_txt,
            ]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                it.setTextAlignment(Qt.AlignCenter)
                if c == 8:
                    it.setForeground(QColor("#4ade80") if row["net_pnl"] >= 0 else QColor("#f87171"))
                elif c == 9:
                    it.setForeground(QColor("#4ade80") if "PROFIT" in eval_txt else (QColor("#fbbf24") if "SELEKTIF" in eval_txt else QColor("#f87171")))
                tbl.setItem(i, c, it)

    def _refresh_trades_and_stats(self):
        rows = self._get_filtered_rows()
        st = self.db.compute_portfolio_stats(rows)
        self.latest_portfolio_stats = st
        preset_txt = self.date_preset_combo.currentText() if hasattr(self, "date_preset_combo") else "Semua"
        self.trade_stats_label.setText(
            f"JURNAL [{preset_txt}] | Closed: {st['total_closed']} | W/L: {st['wins']}/{st['losses']} | WR: {st['winrate']:.1f}% | Net: {st['net_pnl']:+.2f}"
        )
        show_rows = rows[:250]
        self.trades_table.setRowCount(len(show_rows))
        for r, row in enumerate(show_rows):
            pnl_v = row.get("profit_usd")
            vals = [
                str(row.get("opened_at") or "-"), str(row.get("closed_at") or "-"), str(row.get("ticket") or "-"),
                str(row.get("symbol") or "-"), str(row.get("strategy_used") or "LEGACY"), str(row.get("direction") or "-"),
                _fmt_num(row.get("lot_size"), ".2f"), _fmt_num(row.get("entry_price"), ".5g"),
                _fmt_num(row.get("stop_loss"), ".5g"), _fmt_num(row.get("take_profit"), ".5g"),
                _fmt_num(row.get("close_price"), ".5g"), _fmt_num(pnl_v, "+.2f"), str(row.get("status") or "-"),
            ]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c == 11 and pnl_v is not None:
                    it.setForeground(QColor("#4ade80") if float(pnl_v) >= 0 else QColor("#f87171"))
                self.trades_table.setItem(r, c, it)

        self.stat_cards["total"].set_value(str(st["total_closed"]))
        self.stat_cards["win_pct"].set_value(f"{st['win_pct']:.1f}% ({st['wins']})", "#4ade80")
        self.stat_cards["loss_pct"].set_value(f"{st['loss_pct']:.1f}% ({st['losses']})", "#f87171")
        self.stat_cards["winrate"].set_value(f"{st['winrate']:.1f}%", "#4ade80" if st["winrate"] >= 50 else "#fbbf24")
        self.stat_cards["net_pnl"].set_value(f"{st['net_pnl']:+.2f}", "#4ade80" if st["net_pnl"] >= 0 else "#f87171")
        self.stat_cards["pf"].set_value(f"{st['profit_factor']:.2f}", "#4ade80" if st["profit_factor"] >= 1.35 else ("#fbbf24" if st["profit_factor"] >= 1.0 else "#f87171"))
        self.stat_cards["payoff"].set_value(f"{st['payoff_ratio']:.2f}", "#4ade80" if st["payoff_ratio"] >= 1.15 else "#fbbf24")
        self.stat_cards["avg_win"].set_value(f"+{st['avg_win']:.2f}", "#4ade80")
        self.stat_cards["avg_loss"].set_value(f"-{st['avg_loss']:.2f}", "#f87171")
        self.stat_cards["max_dd"].set_value(f"-{st['max_drawdown']:.2f}", "#f87171" if st["max_drawdown"] > 0 else "#cbd5e1")
        self.equity_widget.update_curve(st["equity_curve"])
        self._fill_group_table(self.pair_stats_table, st["pair_rows"], "pair")
        self._fill_group_table(self.strat_stats_table, st["strategy_rows"], "strategy")

    def _update_macro_ticker_bar(self, macro_quotes: dict, dxy_info: dict = None):
        for sym in ("XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "BTCUSD", "ETHUSD"):
            chip = self.ticker_chips.get(sym)
            q = macro_quotes.get(sym)
            if not chip:
                continue
            if not q:
                chip.setText(f"{sym}: N/A"); continue
            pct = float(q["pct"]); arrow = "▲" if pct > 0 else ("▼" if pct < 0 else "•")
            col = "#4ade80" if pct > 0 else ("#f87171" if pct < 0 else "#cbd5e1")
            chip.setText(f"{sym} {q['bid']:.{q['digits']}f} {arrow}{pct:+.2f}%")
            chip.setStyleSheet(f"color:{col};font-family:Consolas;font-size:11px;font-weight:700;padding:2px 6px;background:#111d2e;border-radius:4px;")
        dxy_chip = self.ticker_chips.get("DXY")
        if dxy_chip and dxy_info:
            pct = float(dxy_info["pct"]); arrow = "▲" if pct > 0 else ("▼" if pct < 0 else "•")
            col = "#4ade80" if pct > 0 else ("#f87171" if pct < 0 else "#cbd5e1")
            dxy_chip.setText(f"{dxy_info['label']} {dxy_info['bid']:.2f} {arrow}{pct:+.2f}%")
            dxy_chip.setStyleSheet(f"color:{col};font-family:Consolas;font-size:11px;font-weight:700;padding:2px 6px;background:#16243a;border-radius:4px;")

    # ------------------------------------------------------------------
    # PRESETS, SETTINGS & CONTROLS
    # ------------------------------------------------------------------
    def _apply_capital_preset(self, preset_name: str):
        for bp, cb in self.pair_checks.items():
            cb.setChecked(bp in ("XAUUSD", "GBPUSD"))
        self.mode_combo.setCurrentText("TREND_EMA_PULLBACK")
        self.chk_h1_m30.setChecked(True)
        self.chk_m5_close.setChecked(True)
        self.chk_free_news.setChecked(True)
        self.chk_news_guard.setChecked(True)
        self.chk_quant_fb.setChecked(True)
        self.chk_news_search.setChecked(False)
        self.chk_ai_bypass.setChecked(False)
        self.chk_anti_stophunt.setChecked(True)
        self.chk_risk_guard.setChecked(True)
        self.chk_corr_filter.setChecked(True)
        self.chk_daily_target.setChecked(True)
        self.chk_daily_loss.setChecked(True)
        self.smart_rev_check.setChecked(False)
        self.spin_sr_buf.setValue(0.40)
        self.spin_sl_mult.setValue(1.45)
        self.spin_rr.setValue(1.60)
        self.spin_risk.setValue(1.00)
        self.spin_spread_gold.setValue(42.0)
        self.spin_spread_fx.setValue(25.0)
        self.spin_min_atr.setValue(10.0)
        if preset_name == "DEMO":
            self.demo_only_check.setChecked(True); self.chk_trial_unlimited.setChecked(False)
            self.spin_max_pos.setValue(2); self.spin_max_trades.setValue(6)
            self.spin_target_pct.setValue(3.00); self.spin_daily_loss.setValue(3.00); self.spin_conf.setValue(68)
            self.log("Preset A (Uji Disiplin Demo v10.0) dimuat. Klik 'Simpan Semua Pengaturan v10.0 ke .env'.")
        elif preset_name == "REAL_CENT_100K":
            self.demo_only_check.setChecked(False); self.chk_trial_unlimited.setChecked(False)
            self.spin_max_pos.setValue(2); self.spin_max_trades.setValue(6)
            self.spin_target_pct.setValue(2.50); self.spin_daily_loss.setValue(2.50); self.spin_conf.setValue(74)
            self.log("Preset B (Real Cent Rp100k) dimuat. Klik 'Simpan Semua Pengaturan v10.0 ke .env'.")
        else:
            self.demo_only_check.setChecked(False); self.chk_trial_unlimited.setChecked(False)
            self.spin_max_pos.setValue(1); self.spin_max_trades.setValue(4)
            self.spin_target_pct.setValue(3.00); self.spin_daily_loss.setValue(3.00); self.spin_conf.setValue(78)
            self.log("Preset C (Real Standard Micro) dimuat. Klik 'Simpan Semua Pengaturan v10.0 ke .env'.")

    def _save_settings_clicked(self, show_popup: bool = True):
        chosen = [bp for bp, cb in self.pair_checks.items() if cb.isChecked()]
        if not chosen:
            QMessageBox.warning(self, "Pair Kosong", "Pilih minimal satu pair.")
            return
        new_demo = self.demo_only_check.isChecked()
        if not new_demo and self.demo_only:
            if QMessageBox.question(self, "Konfirmasi Mode Real", "Matikan pengaman DEMO_ONLY?", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                self.demo_only_check.setChecked(True); return

        self.enabled_pairs = chosen
        if self.selected_pair not in self.enabled_pairs:
            self.selected_pair = self.enabled_pairs[0]
            self.pair_combo.setCurrentText(self.selected_pair)

        self.strategy_mode = self.mode_combo.currentText().strip().upper()
        self.require_h1_m30 = self.chk_h1_m30.isChecked()
        self.require_m5_close = self.chk_m5_close.isChecked()
        self.enable_free_news_feed = self.chk_free_news.isChecked()
        self.gemini.set_free_news(self.enable_free_news_feed)
        self.enable_news_guard = self.chk_news_guard.isChecked()
        self.enable_local_quant_fallback = self.chk_quant_fb.isChecked()
        self.enable_gemini_validation = self.chk_gemini_val.isChecked()
        self.allow_auto_on_ai_unavailable = self.chk_ai_bypass.isChecked()
        self.enable_gemini_news_search = self.chk_news_search.isChecked()
        self.gemini.set_news_search(self.enable_gemini_news_search)
        self.enable_anti_stop_hunt_sl = self.chk_anti_stophunt.isChecked()
        self.smart_reversal_enabled = self.smart_rev_check.isChecked()

        self.demo_only = new_demo
        self.demo_trial_unlimited = self.chk_trial_unlimited.isChecked()
        self.enable_risk_guard = self.chk_risk_guard.isChecked()
        self.enable_correlation_filter = self.chk_corr_filter.isChecked()
        self.enable_daily_profit_target = self.chk_daily_target.isChecked()
        self.auto_close_on_daily_target = self.chk_auto_close_target.isChecked()
        self.enable_daily_loss_limit = self.chk_daily_loss.isChecked()

        self.daily_profit_target_pct = float(self.spin_target_pct.value())
        self.max_daily_loss_pct = float(self.spin_daily_loss.value())
        self.risk_per_trade_pct = float(self.spin_risk.value())
        self.max_open_positions = int(self.spin_max_pos.value())
        self.max_trades_per_day = int(self.spin_max_trades.value())
        self.min_risk_reward = float(self.spin_rr.value())
        self.sl_atr_multiplier = float(self.spin_sl_mult.value())
        self.sl_sr_buffer_atr = float(self.spin_sr_buf.value())
        self.max_spread_gold = float(self.spin_spread_gold.value())
        self.max_spread_forex = float(self.spin_spread_fx.value())
        self.min_atr_points = float(self.spin_min_atr.value())
        self.min_gemini_confidence = int(self.spin_conf.value())
        self.session_filter_enabled = self.session_check.isChecked()
        self.session_start_hour = int(self.spin_sess_start.value())
        self.session_end_hour = int(self.spin_sess_end.value())
        self.news_before_min = int(self.spin_news_bef.value())
        self.news_after_min = int(self.spin_news_aft.value())
        self.daily_target_announced = False

        updates = {
            "ENABLED_PAIRS": ",".join(self.enabled_pairs),
            "STRATEGY_MODE": self.strategy_mode,
            "REQUIRE_H1_M30_ALIGNMENT": "true" if self.require_h1_m30 else "false",
            "REQUIRE_M5_CANDLE_CLOSE": "true" if self.require_m5_close else "false",
            "ENABLE_FREE_NEWS_FEED": "true" if self.enable_free_news_feed else "false",
            "ENABLE_NEWS_GUARD": "true" if self.enable_news_guard else "false",
            "NEWS_BLOCK_BEFORE_MIN": str(self.news_before_min),
            "NEWS_BLOCK_AFTER_MIN": str(self.news_after_min),
            "ENABLE_LOCAL_QUANT_FALLBACK": "true" if self.enable_local_quant_fallback else "false",
            "ENABLE_GEMINI_VALIDATION": "true" if self.enable_gemini_validation else "false",
            "ALLOW_AUTO_ON_AI_UNAVAILABLE": "true" if self.allow_auto_on_ai_unavailable else "false",
            "ENABLE_GEMINI_NEWS_SEARCH": "true" if self.enable_gemini_news_search else "false",
            "ENABLE_ANTI_STOP_HUNT_SL": "true" if self.enable_anti_stop_hunt_sl else "false",
            "SL_ATR_MULTIPLIER": f"{self.sl_atr_multiplier:.2f}",
            "SL_SR_BUFFER_ATR": f"{self.sl_sr_buffer_atr:.2f}",
            "ENABLE_SMART_REVERSAL": "true" if self.smart_reversal_enabled else "false",
            "DEMO_ONLY": "true" if self.demo_only else "false",
            "DEMO_TRIAL_UNLIMITED": "true" if self.demo_trial_unlimited else "false",
            "ENABLE_RISK_GUARD": "true" if self.enable_risk_guard else "false",
            "ENABLE_CORRELATION_FILTER": "true" if self.enable_correlation_filter else "false",
            "ENABLE_DAILY_PROFIT_TARGET": "true" if self.enable_daily_profit_target else "false",
            "AUTO_CLOSE_ON_DAILY_TARGET": "true" if self.auto_close_on_daily_target else "false",
            "ENABLE_DAILY_LOSS_LIMIT": "true" if self.enable_daily_loss_limit else "false",
            "DAILY_PROFIT_TARGET_PCT": f"{self.daily_profit_target_pct:.2f}",
            "MAX_DAILY_LOSS_PCT": f"{self.max_daily_loss_pct:.2f}",
            "RISK_PER_TRADE_PCT": f"{self.risk_per_trade_pct:.2f}",
            "MAX_OPEN_POSITIONS": str(self.max_open_positions),
            "MAX_TRADES_PER_DAY": str(self.max_trades_per_day),
            "MIN_RISK_REWARD": f"{self.min_risk_reward:.2f}",
            "MAX_SPREAD_GOLD_POINTS": f"{self.max_spread_gold:.1f}",
            "MAX_SPREAD_FOREX_POINTS": f"{self.max_spread_forex:.1f}",
            "MIN_ATR_POINTS": f"{self.min_atr_points:.1f}",
            "MIN_GEMINI_CONFIDENCE": str(self.min_gemini_confidence),
            "ENABLE_SESSION_FILTER": "true" if self.session_filter_enabled else "false",
            "SESSION_START_HOUR_WIB": str(self.session_start_hour),
            "SESSION_END_HOUR_WIB": str(self.session_end_hour),
        }
        try:
            for k, v in updates.items():
                self._update_env_var(k, v)
            self.last_eval_candle_by_pair.clear()
            self.last_exec_candle_by_pair.clear()
            self.cards["active_strat"].set_value(self.strategy_mode, "#fbbf24")
            self._update_footer_summary()
            self.log(f"Pengaturan v10.0 disimpan! Strategi={self.strategy_mode} | FreeNews={self.enable_free_news_feed} | Grounding={self.enable_gemini_news_search} | MaxPos={self.max_open_positions}")
            if show_popup:
                QMessageBox.information(self, "Tersimpan", "Pengaturan ZAMAN QUANT AI v10.0 Full berhasil disimpan ke .env dan langsung aktif.")
        except Exception as exc:
            QMessageBox.critical(self, "Error", f"Gagal menyimpan .env: {exc}")

    def _update_footer_summary(self):
        self.footer_left.setText(
            f"v10.0 {self.strategy_mode} | H1+M30:{'ON' if self.require_h1_m30 else 'OFF'} | "
            f"FreeNews:{'ON' if self.enable_free_news_feed else 'OFF'} | Grounding:{'ON' if self.enable_gemini_news_search else 'OFF'} | "
            f"NewsGuard:{'ON' if self.enable_news_guard else 'OFF'} | MaxPos:{self.max_open_positions}"
        )

    def on_selected_pair_changed(self, pair_name: str):
        if pair_name in SUPPORTED_BASE_PAIRS:
            self.selected_pair = pair_name; self._render_focused_pair()

    def _on_scanner_row_clicked(self, row: int, col: int):
        it = self.scanner_table.item(row, 0)
        if it and it.text().strip().upper() in SUPPORTED_BASE_PAIRS:
            self.pair_combo.setCurrentText(it.text().strip().upper())

    def _set_chart_timeframe(self, tf: str):
        self.chart_tf = tf; self._render_focused_pair()

    def _on_tab_changed(self, idx: int):
        if idx in (2, 4):
            self._refresh_trades_and_stats()

    def log(self, message: str):
        self.logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] {message}")

    def _refresh_auto_button_style(self):
        if self.emergency_locked:
            self.auto_btn.setText("LOCKED (EMERGENCY)"); self.auto_btn.setObjectName("danger")
            self.footer_status.setText(f"● {ENGINE_BRAND_NAME} v10.0 | EMERGENCY LOCK AKTIF"); self.footer_status.setStyleSheet("color:#ff7b7b;font-weight:700;")
        elif self.auto_trading_enabled:
            self.auto_btn.setText("AUTO TRADING: ON"); self.auto_btn.setObjectName("auto_on")
            self.footer_status.setText(f"● {ENGINE_BRAND_NAME} v10.0 ({'DEMO' if self.demo_only else 'REAL'}) | AUTO TRADING AKTIF"); self.footer_status.setStyleSheet("color:#55d6a0;font-weight:700;")
        else:
            self.auto_btn.setText("AUTO TRADING: OFF"); self.auto_btn.setObjectName("auto_off")
            self.footer_status.setText(f"● {ENGINE_BRAND_NAME} v10.0 READY | STANDBY"); self.footer_status.setStyleSheet("color:#fbbf24;font-weight:700;")
        self.auto_btn.style().unpolish(self.auto_btn); self.auto_btn.style().polish(self.auto_btn)

    def toggle_auto_trading(self):
        if self.emergency_locked:
            QMessageBox.warning(self, "Emergency Lock", "Klik 'Reset Emergency' terlebih dahulu."); return
        if not self.auto_trading_enabled:
            if not self.connector.ensure_connected():
                QMessageBox.warning(self, "MT5 Belum Terhubung", "Hubungkan MetaTrader 5 terlebih dahulu."); return
            acc = self.connector.get_account_info()
            if self.demo_only and not self.connector.is_demo_account(acc):
                QMessageBox.critical(self, "Diblokir (DEMO_ONLY)", "Pengaman DEMO_ONLY aktif! Akun BUKAN DEMO."); return
            if not self.connector.is_algo_trading_allowed():
                QMessageBox.warning(self, "Algo Trading OFF", "Aktifkan tombol 'Algo Trading' di MT5 hingga hijau."); return
            self.auto_trading_enabled = True; self.daily_target_announced = False; self.last_eval_candle_by_pair.clear()
            self.log(f">>> {ENGINE_BRAND_NAME} v10.0 AUTO TRADING AKTIF ({','.join(self.enabled_pairs)}) | Strategi: {self.strategy_mode}")
        else:
            self.auto_trading_enabled = False
            self.log(f">>> {ENGINE_BRAND_NAME} v10.0 AUTO TRADING DIMATIKAN.")
        self._refresh_auto_button_style()

    def trigger_emergency_stop(self):
        self.auto_trading_enabled = False; self.emergency_locked = True; self.reset_emg_btn.setVisible(True); self._refresh_auto_button_style()
        self.log("!!! EMERGENCY STOP DITEKAN: Menutup semua posisi bot...")
        if self.connector.ensure_connected():
            _, msgs = self.executor.close_all_bot_positions(demo_only=self.demo_only, include_manual=False)
            for m in msgs:
                self.log(f"[EMERGENCY] {m}")
            self.monitor.sync_closed_trades(False, self.reversal_watch_minutes, self.whipsaw_cooldown_minutes)
            self._refresh_trades_and_stats()
        QMessageBox.warning(self, "EMERGENCY STOP AKTIF", "Auto Trading dimatikan dan seluruh posisi bot ditutup.")

    def reset_emergency_lock(self):
        self.emergency_locked = False; self.reset_emg_btn.setVisible(False); self._refresh_auto_button_style(); self.log("Emergency lock direset.")

    def toggle_trailing(self):
        self.trailing_enabled = not self.trailing_enabled
        self.trailing_btn.setText(f"Trailing: {'ON' if self.trailing_enabled else 'OFF'}")
        self.log(f"Break-Even & Trailing Stop: {'ON' if self.trailing_enabled else 'OFF'}.")

    def _close_all_bot_clicked(self):
        if not self.connector.ensure_connected():
            return
        closed, msgs = self.executor.close_all_bot_positions(demo_only=self.demo_only, include_manual=False)
        for m in msgs:
            self.log(m)
        if closed == 0 and not msgs:
            self.log("Tidak ada posisi bot terbuka.")
        self.monitor.sync_closed_trades(self.smart_reversal_enabled, self.reversal_watch_minutes, self.whipsaw_cooldown_minutes)
        self._refresh_trades_and_stats()

    def _close_single_position(self, ticket: int):
        if not self.connector.ensure_connected():
            return
        target = next((p for p in self.connector.get_all_open_positions(bot_only=False) if int(p.ticket) == int(ticket)), None)
        if target is None:
            return
        _, msg = self.executor.close_position(target, demo_only=self.demo_only, reason="MANUAL_UI")
        self.log(msg)
        self.monitor.sync_closed_trades(self.smart_reversal_enabled, self.reversal_watch_minutes, self.whipsaw_cooldown_minutes)
        self._refresh_trades_and_stats()

    def _sync_mt5_history_clicked(self):
        if not self.connector.ensure_connected():
            return
        cnt = self.monitor.sync_mt5_history_to_db(self.connector.reverse_map, days=90)
        self.log(f"[SYNC MT5] {cnt} riwayat transaksi baru ditarik ke SQLite.")
        self._refresh_trades_and_stats()

    def prompt_set_api_key(self):
        key, ok = QInputDialog.getText(self, "Set Gemini API Key", "Paste Gemini API Key (opsional untuk Free Tier tanpa CC):", QLineEdit.Password)
        if not ok or not (key or "").strip():
            return
        cleaned = key.strip().strip('"').strip("'")
        try:
            self._update_env_var("GEMINI_API_KEY", cleaned)
            self.gemini.set_api_key(cleaned)
            self.log(self.gemini.get_status_message())
            QMessageBox.information(self, "API Key Tersimpan", f"GEMINI_API_KEY disimpan ke:\n{ENV_PATH}")
        except Exception as exc:
            QMessageBox.critical(self, "Gagal Menyimpan", str(exc))

    def on_model_changed(self, model_name: str):
        cleaned = (model_name or "").strip()
        if not cleaned:
            return
        self.gemini.set_model(cleaned)
        try:
            self._update_env_var("GEMINI_MODEL", cleaned)
            self.log(f"Model Gemini diganti ke: {cleaned}.")
        except Exception:
            pass

    @staticmethod
    def _update_env_var(var_name: str, value: str):
        env_file = ENV_PATH
        if env_file.exists():
            lines = env_file.read_text(encoding="utf-8-sig").splitlines()
        elif (env_file.parent / ".env.example").exists():
            lines = (env_file.parent / ".env.example").read_text(encoding="utf-8-sig").splitlines()
        else:
            lines = []
        updated, new_lines, prefix = False, [], f"{var_name}="
        for line in lines:
            if line.strip().startswith(prefix):
                new_lines.append(f"{var_name}={value}"); updated = True
            else:
                new_lines.append(line)
        if not updated:
            new_lines.append(f"{var_name}={value}")
        env_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    def toggle_monitoring(self):
        self.monitoring_active = not self.monitoring_active
        self.toggle_btn.setText("Pause Monitor" if self.monitoring_active else "Resume Monitor")
        self.toggle_btn.setObjectName("warning" if self.monitoring_active else "success")
        self.toggle_btn.style().unpolish(self.toggle_btn); self.toggle_btn.style().polish(self.toggle_btn)
        self.log("Monitoring dilanjutkan." if self.monitoring_active else "Monitoring dijeda.")

    def connect_mt5(self):
        ok, message = self.connector.connect()
        self.connected = ok
        if ok:
            self.status_badge.setText("CONNECTED" if self.connector.symbol_map else "NO SYMBOLS")
            self.status_badge.setStyleSheet("color:#55d6a0;font-weight:700;padding:6px 10px;background:#19372f;border-radius:8px;")
            self.log(message)
            imported = self.monitor.sync_mt5_history_to_db(self.connector.reverse_map, days=90)
            if imported > 0:
                self.log(f"[AUTO-SYNC] {imported} riwayat transaksi MT5 ditarik ke jurnal.")
                self._refresh_trades_and_stats()
        else:
            self.status_badge.setText("DISCONNECTED")
            self.status_badge.setStyleSheet("color:#ff7b7b;font-weight:700;padding:6px 10px;background:#33232a;border-radius:8px;")
            self.log(message)

    # ------------------------------------------------------------------
    # MAIN ASYNC SCANNER LOOP
    # ------------------------------------------------------------------
    def refresh_data(self):
        if not self.monitoring_active:
            return
        if self.scan_in_flight:
            if (time.time() - self.scan_started_ts) > 10.0:
                self.scan_in_flight = False
            else:
                return
        self.scan_in_flight = True; self.scan_started_ts = time.time()
        worker = ScannerWorker(
            self.connector, self.strategy, self.monitor, self.executor, self.session_filter, self.news_feed,
            get_multi_timeframe_candles, SUPPORTED_BASE_PAIRS, self.enabled_pairs, self.strategy_mode,
            self.require_h1_m30, self.require_m5_close, ENABLE_EARLY_TRIGGER, self.smart_reversal_enabled,
            self.reversal_watch_minutes, self.whipsaw_cooldown_minutes, self.session_filter_enabled,
            self.session_start_hour, self.session_end_hour, self.demo_only, self.trailing_enabled,
            self.emergency_locked, self.sl_atr_multiplier, BREAKEVEN_TRIGGER_R, TRAILING_ATR_MULTIPLIER,
            self.enable_news_guard, self.news_before_min, self.news_after_min,
        )
        self.scan_worker = worker
        self._active_workers.append(worker)
        worker.scan_completed.connect(self._on_scan_completed)
        worker.finished.connect(lambda w=worker: self._cleanup_worker(w))
        worker.start()

    def _cleanup_worker(self, worker):
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        if self.scan_worker is worker:
            self.scan_worker = None; self.scan_in_flight = False
        if self.ai_worker is worker:
            self.ai_worker = None
        if self.selector_worker is worker:
            self.selector_worker = None
        if self.news_worker is worker:
            self.news_worker = None
        worker.deleteLater()

    def _on_scan_completed(self, data: dict):
        try:
            self._process_scan_payload(data)
        except Exception as exc:
            self.log(f"[ERROR SIKLUS] {exc}")
        finally:
            self.scan_in_flight = False

    def _process_scan_payload(self, data: dict):
        if data.get("error"):
            self.log(f"[SCANNER] {data['error']}"); return
        if not data.get("connected", False):
            if self.connected:
                self.log("Koneksi MT5 terputus! Auto Trading dimatikan otomatis.")
            self.connected = False
            self.status_badge.setText("DISCONNECTED")
            self.status_badge.setStyleSheet("color:#ff7b7b;font-weight:700;padding:6px 10px;background:#33232a;border-radius:8px;")
            if self.auto_trading_enabled:
                self.auto_trading_enabled = False; self._refresh_auto_button_style()
            return
        if data.get("no_symbols"):
            self.connected = True
            self.status_badge.setText("NO SYMBOLS")
            self.status_badge.setStyleSheet("color:#fbbf24;font-weight:700;padding:6px 10px;background:#332b19;border-radius:8px;")
            return
        if not self.auto_trading_enabled:
            self.last_eval_candle_by_pair.clear()

        self.connected = True
        self.status_badge.setText("CONNECTED")
        self.status_badge.setStyleSheet("color:#55d6a0;font-weight:700;padding:6px 10px;background:#19372f;border-radius:8px;")

        is_demo, algo_allowed = data["is_demo"], data["algo_allowed"]
        mode_label, login, equity, curr_code = data["mode_label"], data["login"], data["equity"], data["currency"]
        sess_ok, sess_name, sess_msg, daily = data["session_ok"], data["session_name"], data["session_msg"], data["daily"]

        if is_demo or not self.demo_only:
            self.account_badge.setText(f"ACCOUNT: {mode_label} ({login})")
            self.account_badge.setStyleSheet("color:#55d6a0;font-weight:700;padding:6px 10px;background:#19372f;border-radius:8px;")
        else:
            self.account_badge.setText(f"ACCOUNT: {mode_label} (LOCKED)")
            self.account_badge.setStyleSheet("color:#fca5a5;font-weight:700;padding:6px 10px;background:#451a1a;border-radius:8px;")
            if self.auto_trading_enabled:
                self.auto_trading_enabled = False; self._refresh_auto_button_style()

        self.algo_badge.setText("ALGO MT5: READY" if algo_allowed else "ALGO MT5: OFF")
        self.algo_badge.setStyleSheet(
            "color:#55d6a0;font-weight:700;padding:6px 10px;background:#19372f;border-radius:8px;" if algo_allowed
            else "color:#ff7b7b;font-weight:700;padding:6px 10px;background:#33232a;border-radius:8px;"
        )
        self.session_badge.setText(f"SESSION: {sess_name}" if sess_ok else f"SESSION: {sess_name} (HOLD)")
        self.session_badge.setStyleSheet(
            "color:#93c5fd;font-weight:700;padding:6px 10px;background:#1e304a;border-radius:8px;" if sess_ok
            else "color:#fbbf24;font-weight:700;padding:6px 10px;background:#332b19;border-radius:8px;"
        )

        if data.get("sync_logs"):
            for sl in data["sync_logs"]:
                self.log(sl)
            self._refresh_trades_and_stats()
        for tl in data.get("trail_logs", []):
            self.log(tl)

        target_usd = equity * (self.daily_profit_target_pct / 100.0)
        pnl_val = daily["daily_total_pnl"]
        if self.enable_daily_profit_target and target_usd > 0 and pnl_val >= target_usd:
            if not self.daily_target_announced:
                self.daily_target_announced = True
                self.log(f"★★★ TARGET PROFIT HARIAN TERCAPAI ({pnl_val:+.2f} >= +{target_usd:.2f} {curr_code})!")
                if self.auto_close_on_daily_target:
                    _, close_msgs = self.executor.close_all_bot_positions(demo_only=self.demo_only, include_manual=False)
                    for cm in close_msgs:
                        self.log(f"[TARGET CLOSE] {cm}")
            if self.auto_trading_enabled:
                self.auto_trading_enabled = False; self._refresh_auto_button_style()

        is_trial_open = (is_demo and self.demo_trial_unlimited)
        max_loss_usd = equity * (self.max_daily_loss_pct / 100.0)
        if self.auto_trading_enabled and self.enable_daily_loss_limit and (not is_trial_open) and max_loss_usd > 0 and pnl_val <= -max_loss_usd:
            self.auto_trading_enabled = False; self._refresh_auto_button_style()
            self.log(f"!!! DAILY LOSS LIMIT TERCAPAI ({pnl_val:+.2f} <= -{max_loss_usd:.2f}). Auto Trading dimatikan.")

        self.cards["equity"].set_value(f"{equity:,.2f} {curr_code}")
        self.cards["daily_pnl"].set_value(
            f"{pnl_val:+,.2f}" + (f" / +{target_usd:.2f}" if self.enable_daily_profit_target else ""),
            "#55d6a0" if pnl_val > 0 else ("#ff7b7b" if pnl_val < 0 else "#e7edf5"),
        )
        self.cards["trades_today"].set_value(f"{daily['trades_today']} / {'UNLIMITED' if (is_trial_open or self.max_trades_per_day == 0) else self.max_trades_per_day}")
        self.cards["open_pos"].set_value(f"{daily['bot_open_count']} / {self.max_open_positions}", "#93c5fd" if daily["bot_open_count"] > 0 else "#f4f7fb")

        self.latest_account_ctx = {
            "is_demo": is_demo, "algo_allowed": algo_allowed, "session_allowed": sess_ok, "session_reason": sess_msg,
            "equity": equity, "free_margin": data["free_margin"], "bot_positions": daily["bot_positions"],
            "trades_today": daily["trades_today"], "daily_pnl_usd": pnl_val,
        }
        self.pair_evaluations = data["pair_evaluations"]
        self.pair_candles = data["pair_candles"]
        self.pair_symbol_infos = data["symbol_infos"]
        self.news_guard_map = data.get("news_guard_map", {})

        self._update_positions_table(data["pos_rows"])
        self._update_scanner_table(data["scanner_rows"])
        self._update_macro_ticker_bar(data.get("macro_quotes", {}), data.get("dxy_info"))

        for bp, (nb, n_reason) in self.news_guard_map.items():
            if bp in self.enabled_pairs and nb and self.last_news_log_pair.get(bp) != n_reason:
                self.last_news_log_pair[bp] = n_reason
                self.log(f"[NEWS GUARD • {bp}] Entry ditahan: {n_reason}")

        for bp, ev in self.pair_evaluations.items():
            if bp not in self.enabled_pairs:
                continue
            if ev.candidate_signal == "WAIT" and ev.m5_setup != "NONE":
                pot_sig = f"{ev.m5_setup}:{ev.m1_trigger}:{ev.candle_time_m1}"
                if self.last_potential_sig_by_pair.get(bp) != pot_sig:
                    self.last_potential_sig_by_pair[bp] = pot_sig
                    self.log(f"[POTENSI • {bp}] Setup {ev.m5_setup} (H1={ev.h1_trend}, M30={ev.m30_trend}, ADX={ev.metrics.get('m5_adx14', 0):.1f})")

        self._render_focused_pair()

        valid_candidates = data["valid_candidates"]
        now_ts = time.time()
        if valid_candidates and not self.emergency_locked and daily["bot_open_count"] < self.max_open_positions:
            valid_candidates.sort(key=lambda item: item[0].signal_score, reverse=True)
            for cand_ev, is_rev_match, cand_sess_ok, cand_sess_name, cand_sess_msg in valid_candidates:
                if self.last_eval_candle_by_pair.get(cand_ev.base_pair) == cand_ev.candle_time_m1:
                    continue
                s_info = self.pair_symbol_infos.get(cand_ev.base_pair)
                is_crypto = self.connector.is_crypto_pair(cand_ev.base_pair)
                max_sp = self.max_spread_crypto if is_crypto else (self.max_spread_gold if cand_ev.base_pair == "XAUUSD" else self.max_spread_forex)
                max_atr = MAX_ATR_CRYPTO_POINTS if is_crypto else MAX_ATR_POINTS
                nb, n_reason = self.news_guard_map.get(cand_ev.base_pair, (False, ""))

                pre_plan = self.risk_manager.evaluate_trade_plan(
                    base_pair=cand_ev.base_pair, broker_symbol=cand_ev.broker_symbol, action=cand_ev.candidate_signal,
                    is_demo_account=is_demo, demo_only=self.demo_only, demo_trial_unlimited=self.demo_trial_unlimited,
                    enable_risk_guard=self.enable_risk_guard, enable_correlation_filter=self.enable_correlation_filter,
                    enable_daily_profit_target=self.enable_daily_profit_target, daily_profit_target_pct=self.daily_profit_target_pct,
                    enable_daily_loss_limit=self.enable_daily_loss_limit, equity=equity, free_margin=data["free_margin"],
                    bid=cand_ev.bid, ask=cand_ev.ask, spread_points=cand_ev.spread_points, max_spread_points=max_sp,
                    atr_m5=cand_ev.metrics["m5_atr14"], atr_m5_points=cand_ev.metrics["m5_atr_points"],
                    min_atr_points=self.min_atr_points, max_atr_points=max_atr, symbol_info=s_info,
                    open_bot_positions=daily["bot_positions"], max_open_positions=self.max_open_positions,
                    trades_today=daily["trades_today"], max_trades_per_day=self.max_trades_per_day,
                    daily_pnl_usd=pnl_val, max_daily_loss_pct=self.max_daily_loss_pct,
                    risk_per_trade_pct=self.risk_per_trade_pct, min_risk_reward=self.min_risk_reward,
                    sl_atr_multiplier=self.sl_atr_multiplier, min_gemini_confidence=self.min_gemini_confidence,
                    gemini_result=None, algo_trading_allowed=algo_allowed, session_allowed=cand_sess_ok,
                    session_reason=cand_sess_msg, reverse_symbol_map=self.connector.reverse_map,
                    whipsaw_cooldown_sec=self.monitor.get_whipsaw_remaining_sec(cand_ev.base_pair),
                    enable_anti_stop_hunt_sl=self.enable_anti_stop_hunt_sl, sl_sr_buffer_atr=self.sl_sr_buffer_atr,
                    swing_high_m5=cand_ev.metrics.get("m5_swing_high", 0.0), swing_low_m5=cand_ev.metrics.get("m5_swing_low", 0.0),
                    news_blocked=nb, news_block_reason=n_reason,
                    custom_sl_price=cand_ev.custom_sl_price, custom_tp_price=cand_ev.custom_tp_price,
                    allow_auto_on_ai_unavailable=self.allow_auto_on_ai_unavailable,
                )
                trig_mode = "SMART_REVERSAL" if is_rev_match else cand_ev.strategy_used
                if not pre_plan.approved:
                    self.last_eval_candle_by_pair[cand_ev.base_pair] = cand_ev.candle_time_m1
                    blk_msg = pre_plan.blocks[0] if pre_plan.blocks else "Ditolak Risk Guard"
                    self.log(f"[DITAHAN RISK • {cand_ev.base_pair}] {blk_msg}")
                    self.db.save_signal(
                        trigger_mode=trig_mode, strategy_eval=cand_ev,
                        gemini_result={"decision": "WAIT", "confidence": 0, "market_condition": cand_sess_name, "risk_warning": "CAUTION", "reason": blk_msg},
                        risk_plan=pre_plan,
                    )
                    continue

                if not self.auto_trading_enabled:
                    continue
                if self.last_exec_candle_by_pair.get(cand_ev.base_pair) == cand_ev.candle_time_m1:
                    self.last_eval_candle_by_pair[cand_ev.base_pair] = cand_ev.candle_time_m1; continue
                if not is_rev_match and (now_ts - self.last_trade_exec_ts) < POST_TRADE_COOLDOWN_SEC:
                    continue

                if self.enable_gemini_validation and self.gemini.is_configured:
                    if not self.ai_request_in_flight:
                        self.last_eval_candle_by_pair[cand_ev.base_pair] = cand_ev.candle_time_m1
                        self._run_gemini_async(cand_ev.gemini_payload, "AUTO_CANDIDATE", cand_ev, pre_plan, force_refresh=False)
                    break

                sig_price = cand_ev.ask if cand_ev.candidate_signal == "BUY" else cand_ev.bid
                self.last_eval_candle_by_pair[cand_ev.base_pair] = cand_ev.candle_time_m1
                self.log(f"[SINYAL v10.0 • {cand_ev.strategy_used}] {cand_ev.candidate_signal} {cand_ev.base_pair} | SL: {pre_plan.sl_mode_label}")
                ok_exec, exec_msg, details = self.executor.execute_hybrid_sniper_order(
                    risk_plan=pre_plan, signal_price=sig_price, ema9_m1=cand_ev.metrics.get("m1_ema9", 0.0),
                    demo_only=self.demo_only, comment=f"{ORDER_COMMENT_PREFIX}_{cand_ev.base_pair}_{pre_plan.action}",
                    hybrid_limit_enabled=ENABLE_HYBRID_LIMIT, instant_max_ratio=INSTANT_MARKET_MAX_RATIO,
                    max_chase_ratio=MAX_PRICE_CHASE_RATIO, limit_expiry_sec=PULLBACK_LIMIT_EXPIRY_SEC,
                )
                self.log(exec_msg)
                if ok_exec and details:
                    self.last_exec_candle_by_pair[cand_ev.base_pair] = cand_ev.candle_time_m1
                    self.last_trade_exec_ts = time.time()
                    if is_rev_match:
                        self.monitor.clear_reversal_watch(cand_ev.base_pair)
                    if details.get("exec_type") == "PENDING_LIMIT":
                        self.monitor.register_pending_order(int(details["ticket"]), PULLBACK_LIMIT_EXPIRY_SEC)
                    self.db.record_open_trade(details, note=f"v10.0 {trig_mode} ({pre_plan.sl_mode_label})", strategy_used=cand_ev.strategy_used)
                    self._refresh_trades_and_stats()
                break

    def _render_focused_pair(self):
        ev = self.pair_evaluations.get(self.selected_pair)
        candles_map = self.pair_candles.get(self.selected_pair)
        if not ev:
            self.cards["symbol"].set_value(f"{self.selected_pair} (N/A)"); return

        digits = ev.digits
        is_crypto = self.connector.is_crypto_pair(ev.base_pair)
        max_sp = self.max_spread_crypto if is_crypto else (self.max_spread_gold if ev.base_pair == "XAUUSD" else self.max_spread_forex)
        max_atr = MAX_ATR_CRYPTO_POINTS if is_crypto else MAX_ATR_POINTS
        self.cards["symbol"].set_value(f"{ev.base_pair} ({ev.broker_symbol})")
        self.cards["bid"].set_value(f"{ev.bid:.{digits}f}")
        self.cards["ask"].set_value(f"{ev.ask:.{digits}f}")
        self.cards["spread"].set_value(f"{ev.spread_points:.1f} pts", "#55d6a0" if ev.spread_points <= max_sp else "#ff7b7b")
        self.cards["atr_m5"].set_value(f"{ev.metrics['m5_atr_points']:.0f} pts")
        bias_txt = f"{format_bias_tag(ev.h1_trend)} / {format_bias_tag(ev.m30_trend)} / {format_bias_tag(ev.m15_trend)}"
        tc = "#55d6a0" if (ev.h1_trend == "BULLISH" and ev.m30_trend == "BULLISH") else ("#ff7b7b" if (ev.h1_trend == "BEARISH" and ev.m30_trend == "BEARISH") else "#facc15")
        self.cards["m15_trend"].set_value(bias_txt, tc)

        sc = "#55d6a0" if ev.candidate_signal == "BUY" else ("#ff7b7b" if ev.candidate_signal == "SELL" else "#facc15")
        sbg = "#17382d" if ev.candidate_signal == "BUY" else ("#3a1e24" if ev.candidate_signal == "SELL" else "#2a2719")
        self.local_signal_label.setText(f"KANDIDAT LOKAL ({ev.base_pair} • {ev.strategy_used}): {ev.candidate_signal}")
        self.local_signal_label.setStyleSheet(f"font-size:13.5px;font-weight:700;padding:8px;background:{sbg};border-radius:8px;color:{sc};")

        m = ev.metrics
        lines = [
            f"Bias {bias_txt} | ADX H1={m['h1_adx14']} M30={m['m30_adx14']} M5={m['m5_adx14']} | BB={m['m5_bb_pct']}% | ATR={m['m5_atr_points']:.0f} pts",
        ] + [f" • {r}" for r in ev.reasons]
        self.strategy_detail.setPlainText("\n".join(lines))

        if candles_map:
            self._update_candles_table(candles_map, digits)
            tf_k = self.chart_tf if self.chart_tf in candles_map else "M5"
            df_c = enrich_indicators(candles_map[tf_k])
            ov = next(({"entry": float(p.price_open), "sl": float(p.sl), "tp": float(p.tp)} for p in self.latest_account_ctx.get("bot_positions", []) if p.symbol == ev.broker_symbol), None)
            self.chart_widget.update_chart(
                df=df_c, symbol_label=f"{ev.base_pair} ({ev.broker_symbol})", timeframe_label=tf_k, digits=digits,
                bid=ev.bid, ask=ev.ask, position_overlay=ov,
                signal_marker={"dir": ev.candidate_signal} if ev.candidate_signal in ("BUY", "SELL") else None,
                swing_sr={"low": m.get("m5_swing_low"), "high": m.get("m5_swing_high")},
                fibo_data=ev.fibo_data, fvg_zones=ev.fvg_zones, asian_range=ev.asian_range,
            )

        if self.latest_account_ctx:
            s_info = self.pair_symbol_infos.get(ev.base_pair)
            ai_pair = self.latest_gemini if (self.latest_gemini and self.latest_gemini.get("_base_pair") == ev.base_pair) else None
            nb, n_reason = self.news_guard_map.get(ev.base_pair, (False, ""))
            plan = self.risk_manager.evaluate_trade_plan(
                base_pair=ev.base_pair, broker_symbol=ev.broker_symbol, action=ev.candidate_signal,
                is_demo_account=self.latest_account_ctx["is_demo"], demo_only=self.demo_only, demo_trial_unlimited=self.demo_trial_unlimited,
                enable_risk_guard=self.enable_risk_guard, enable_correlation_filter=self.enable_correlation_filter,
                enable_daily_profit_target=self.enable_daily_profit_target, daily_profit_target_pct=self.daily_profit_target_pct,
                enable_daily_loss_limit=self.enable_daily_loss_limit, equity=self.latest_account_ctx["equity"],
                free_margin=self.latest_account_ctx["free_margin"], bid=ev.bid, ask=ev.ask, spread_points=ev.spread_points,
                max_spread_points=max_sp, atr_m5=ev.metrics["m5_atr14"], atr_m5_points=ev.metrics["m5_atr_points"],
                min_atr_points=self.min_atr_points, max_atr_points=max_atr, symbol_info=s_info,
                open_bot_positions=self.latest_account_ctx["bot_positions"], max_open_positions=self.max_open_positions,
                trades_today=self.latest_account_ctx["trades_today"], max_trades_per_day=self.max_trades_per_day,
                daily_pnl_usd=self.latest_account_ctx["daily_pnl_usd"], max_daily_loss_pct=self.max_daily_loss_pct,
                risk_per_trade_pct=self.risk_per_trade_pct, min_risk_reward=self.min_risk_reward,
                sl_atr_multiplier=self.sl_atr_multiplier, min_gemini_confidence=self.min_gemini_confidence,
                gemini_result=ai_pair, algo_trading_allowed=self.latest_account_ctx["algo_allowed"],
                session_allowed=True if is_crypto else self.latest_account_ctx["session_allowed"],
                session_reason=self.latest_account_ctx["session_reason"], reverse_symbol_map=self.connector.reverse_map,
                whipsaw_cooldown_sec=self.monitor.get_whipsaw_remaining_sec(ev.base_pair),
                enable_anti_stop_hunt_sl=self.enable_anti_stop_hunt_sl, sl_sr_buffer_atr=self.sl_sr_buffer_atr,
                swing_high_m5=m.get("m5_swing_high", 0.0), swing_low_m5=m.get("m5_swing_low", 0.0),
                news_blocked=nb, news_block_reason=n_reason,
                custom_sl_price=ev.custom_sl_price, custom_tp_price=ev.custom_tp_price,
                allow_auto_on_ai_unavailable=self.allow_auto_on_ai_unavailable,
            )
            self.latest_risk = plan; self._update_risk_panel(plan)

    # ------------------------------------------------------------------
    # GEMINI ANALYST & DEMO SIMULATION
    # ------------------------------------------------------------------
    def trigger_manual_gemini_test(self):
        ev = self.pair_evaluations.get(self.selected_pair)
        if not ev:
            QMessageBox.information(self, "Info", f"Belum ada data market untuk {self.selected_pair}."); return
        if self.ai_request_in_flight:
            self.log("Permintaan Gemini sebelumnya masih berjalan..."); return
        self.log(f"Uji analisis Gemini + News pada {ev.base_pair} (Model: {self.gemini.model})...")
        self._run_gemini_async(ev.gemini_payload, "MANUAL_TEST", ev, None, force_refresh=True)

    def trigger_demo_order_simulation(self):
        if not self.connector.ensure_connected():
            QMessageBox.warning(self, "MT5 Belum Terhubung", "Hubungkan MetaTrader 5 terlebih dahulu."); return
        acc = self.connector.get_account_info()
        if not self.connector.is_demo_account(acc):
            QMessageBox.critical(self, "Khusus Demo", "Simulasi hanya diizinkan pada akun DEMO."); return
        if not self.connector.is_algo_trading_allowed():
            QMessageBox.warning(self, "Algo Trading OFF", "Aktifkan tombol 'Algo Trading' di toolbar atas MT5 hingga hijau."); return
        ev = self.pair_evaluations.get(self.selected_pair)
        if not ev or not self.latest_account_ctx:
            return
        sim_dir = "BUY" if ev.metrics["m5_close"] >= ev.metrics["m5_ema9"] else "SELL"
        if QMessageBox.question(self, f"Simulasi Demo ({ev.base_pair})", f"Kirim 1 order uji {sim_dir} di akun DEMO ({acc.login})?\nStrategi: {ev.strategy_used}", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        s_info = self.connector.get_symbol_info(ev.broker_symbol)
        is_crypto = self.connector.is_crypto_pair(ev.base_pair)
        plan = self.risk_manager.evaluate_trade_plan(
            ev.base_pair, ev.broker_symbol, sim_dir, True, True, True, False, False, False, 100.0, False,
            self.latest_account_ctx["equity"], self.latest_account_ctx["free_margin"], ev.bid, ev.ask, ev.spread_points,
            self.max_spread_crypto if is_crypto else (self.max_spread_gold if ev.base_pair == "XAUUSD" else self.max_spread_forex),
            ev.metrics["m5_atr14"], ev.metrics["m5_atr_points"], 0.0, MAX_ATR_CRYPTO_POINTS if is_crypto else MAX_ATR_POINTS,
            s_info, self.latest_account_ctx["bot_positions"], 10, 0, 0, 0.0, 100.0, self.risk_per_trade_pct,
            self.min_risk_reward, self.sl_atr_multiplier, 50, None, True, True, "", self.connector.reverse_map, 0,
            self.enable_anti_stop_hunt_sl, self.sl_sr_buffer_atr, ev.metrics.get("m5_swing_high", 0.0), ev.metrics.get("m5_swing_low", 0.0),
        )
        if plan.approved:
            ok, msg, details = self.executor.execute_market_order(plan, demo_only=True, comment=f"{ORDER_COMMENT_PREFIX}_SIM_{ev.base_pair}")
            self.log(msg)
            if ok and details:
                self.db.record_open_trade(details, note="Simulasi Order Demo v10.0", strategy_used=ev.strategy_used)
                self._refresh_trades_and_stats()
                QMessageBox.information(self, "Simulasi Berhasil", f"{msg}\n\nCek tab 'Posisi Aktif & Jurnal Transaksi' dan 'Statistik Portofolio'.")
        else:
            QMessageBox.warning(self, "Simulasi Ditolak", "\n".join(plan.blocks))

    def _run_gemini_async(self, payload: dict, trigger_mode: str, eval_snapshot, pre_risk_plan=None, force_refresh: bool = False):
        self.ai_request_in_flight = True; self.active_request_id += 1; req_id = self.active_request_id
        self.test_ai_btn.setEnabled(False); self.test_ai_btn.setText("Menganalisis...")
        self.model_combo.setEnabled(False)
        self.ai_decision_label.setText(f"KEPUTUSAN AI ({eval_snapshot.base_pair}): MENGANALISIS...")
        self.ai_watchdog.start((GEMINI_TIMEOUT_SEC * 4 + 10) * 1000)
        worker = GeminiWorker(self.gemini, payload, trigger_mode, eval_snapshot, pre_risk_plan, req_id, self.enable_gemini_news_search, force_refresh)
        self.ai_worker = worker; self._active_workers.append(worker)
        worker.finished_signal.connect(self._on_gemini_finished)
        worker.finished.connect(lambda w=worker: self._cleanup_worker(w))
        worker.start()

    def _on_ai_timeout(self):
        if not self.ai_request_in_flight:
            return
        self.ai_request_in_flight = False; self.active_request_id += 1
        self.test_ai_btn.setEnabled(True); self.test_ai_btn.setText("Test Gemini + News"); self.model_combo.setEnabled(True)
        self.ai_decision_label.setText("KEPUTUSAN AI: TIMEOUT (COBA LAGI)")
        self.ai_decision_label.setStyleSheet("font-size:13px;font-weight:700;padding:8px;background:#3a1e24;border-radius:8px;color:#ff7b7b;")
        self.log("[TIMEOUT] Permintaan Gemini AI melewati batas waktu.")

    def _on_gemini_finished(self, result: dict, trigger_mode: str, ev, pre_risk_plan, req_id: int):
        if req_id != self.active_request_id:
            return
        self.ai_watchdog.stop(); self.ai_request_in_flight = False
        self.test_ai_btn.setEnabled(True); self.test_ai_btn.setText("Test Gemini + News"); self.model_combo.setEnabled(True)

        if result.get("fallback_reason"):
            self.log(f"[NEWS/AI FALLBACK] {result['fallback_reason'][:260]}")

        result["_base_pair"] = ev.base_pair
        self.latest_gemini = result
        decision = result.get("decision", "WAIT")
        conf = int(result.get("confidence", 0))
        cond = result.get("market_condition", "-")
        warn = result.get("risk_warning", "-")
        reason = result.get("reason", "-")
        source = result.get("source", "-")
        latency_ms = int(result.get("latency_ms", 0))
        cache_tag = " [CACHE]" if result.get("cached") else ""

        color_map = {"BUY": "#55d6a0", "SELL": "#ff7b7b", "WAIT": "#facc15"}
        bg_map = {"BUY": "#17382d", "SELL": "#3a1e24", "WAIT": "#332c19"}
        self.ai_decision_label.setText(f"AI [{ev.base_pair}]: {decision} | {cond} | RISK: {warn}")
        self.ai_decision_label.setStyleSheet(f"font-size:13px;font-weight:700;padding:8px;background:{bg_map.get(decision, '#1e2c40')};border-radius:8px;color:{color_map.get(decision, '#e7edf5')};")
        self.conf_bar.setValue(conf)
        lines = [
            f"Pair/Sumber : {ev.base_pair} ({ev.broker_symbol}) • {source}{cache_tag}",
            f"Waktu       : {datetime.now().strftime('%H:%M:%S')} ({latency_ms} ms) | Conf: {conf}% (Min: {self.min_gemini_confidence}%)",
            f"Analisis AI : {reason}",
        ]
        if result.get("news_sources"):
            lines.append("Headline Sumber Berita:")
            for ns in result["news_sources"][:3]:
                lines.append(f" • {ns.get('title', '-')}")
        self.ai_detail.setPlainText("\n".join(lines))

        if not self.latest_account_ctx:
            return
        is_auto = (trigger_mode == "AUTO_CANDIDATE")
        if not result.get("ok", False) and is_auto and not self.allow_auto_on_ai_unavailable:
            self.last_eval_candle_by_pair.pop(ev.base_pair, None)

        s_info = self.pair_symbol_infos.get(ev.base_pair) or self.connector.get_symbol_info(ev.broker_symbol)
        is_crypto = self.connector.is_crypto_pair(ev.base_pair)
        max_sp = self.max_spread_crypto if is_crypto else (self.max_spread_gold if ev.base_pair == "XAUUSD" else self.max_spread_forex)
        max_atr = MAX_ATR_CRYPTO_POINTS if is_crypto else MAX_ATR_POINTS
        nb, n_reason = self.news_guard_map.get(ev.base_pair, (False, ""))
        eval_action = ev.candidate_signal if is_auto else decision

        risk_plan = self.risk_manager.evaluate_trade_plan(
            base_pair=ev.base_pair, broker_symbol=ev.broker_symbol, action=eval_action,
            is_demo_account=self.latest_account_ctx["is_demo"], demo_only=self.demo_only, demo_trial_unlimited=self.demo_trial_unlimited,
            enable_risk_guard=self.enable_risk_guard, enable_correlation_filter=self.enable_correlation_filter,
            enable_daily_profit_target=self.enable_daily_profit_target, daily_profit_target_pct=self.daily_profit_target_pct,
            enable_daily_loss_limit=self.enable_daily_loss_limit, equity=self.latest_account_ctx["equity"],
            free_margin=self.latest_account_ctx["free_margin"], bid=ev.bid, ask=ev.ask, spread_points=ev.spread_points,
            max_spread_points=max_sp, atr_m5=ev.metrics["m5_atr14"], atr_m5_points=ev.metrics["m5_atr_points"],
            min_atr_points=self.min_atr_points, max_atr_points=max_atr, symbol_info=s_info,
            open_bot_positions=self.latest_account_ctx["bot_positions"], max_open_positions=self.max_open_positions,
            trades_today=self.latest_account_ctx["trades_today"], max_trades_per_day=self.max_trades_per_day,
            daily_pnl_usd=self.latest_account_ctx["daily_pnl_usd"], max_daily_loss_pct=self.max_daily_loss_pct,
            risk_per_trade_pct=self.risk_per_trade_pct, min_risk_reward=self.min_risk_reward,
            sl_atr_multiplier=self.sl_atr_multiplier, min_gemini_confidence=self.min_gemini_confidence,
            gemini_result=result, algo_trading_allowed=self.latest_account_ctx["algo_allowed"],
            session_allowed=True if is_crypto else self.latest_account_ctx["session_allowed"],
            session_reason=self.latest_account_ctx["session_reason"], reverse_symbol_map=self.connector.reverse_map,
            whipsaw_cooldown_sec=self.monitor.get_whipsaw_remaining_sec(ev.base_pair),
            enable_anti_stop_hunt_sl=self.enable_anti_stop_hunt_sl, sl_sr_buffer_atr=self.sl_sr_buffer_atr,
            swing_high_m5=ev.metrics.get("m5_swing_high", 0.0), swing_low_m5=ev.metrics.get("m5_swing_low", 0.0),
            news_blocked=nb, news_block_reason=n_reason,
            custom_sl_price=ev.custom_sl_price, custom_tp_price=ev.custom_tp_price,
            allow_auto_on_ai_unavailable=self.allow_auto_on_ai_unavailable,
        )
        self.latest_risk = risk_plan; self._update_risk_panel(risk_plan)
        self.db.save_signal(trigger_mode, ev, result, risk_plan)

        if not risk_plan.approved:
            self.log(f"[AI {'AUTO' if is_auto else 'TEST'} • {ev.base_pair}] {decision} ({conf}%) -> DITAHAN ({risk_plan.blocks[0] if risk_plan.blocks else 'Ditolak'}).")
            return
        if not is_auto:
            self.log(f"Gemini [{ev.base_pair} • MANUAL_TEST]: {decision} ({conf}%) -> LOLOS VALIDASI (mode uji manual).")
            return
        if self.auto_trading_enabled and not self.emergency_locked:
            sig_price = ev.ask if risk_plan.action == "BUY" else ev.bid
            ok_exec, exec_msg, details = self.executor.execute_hybrid_sniper_order(
                risk_plan=risk_plan, signal_price=sig_price, ema9_m1=ev.metrics.get("m1_ema9", 0.0),
                demo_only=self.demo_only, comment=f"{ORDER_COMMENT_PREFIX}_{ev.base_pair}_{decision}",
                hybrid_limit_enabled=ENABLE_HYBRID_LIMIT, instant_max_ratio=INSTANT_MARKET_MAX_RATIO,
                max_chase_ratio=MAX_PRICE_CHASE_RATIO, limit_expiry_sec=PULLBACK_LIMIT_EXPIRY_SEC,
            )
            self.log(exec_msg)
            if ok_exec and details:
                self.last_exec_candle_by_pair[ev.base_pair] = ev.candle_time_m1
                self.last_trade_exec_ts = time.time()
                if details.get("exec_type") == "PENDING_LIMIT":
                    self.monitor.register_pending_order(int(details["ticket"]), PULLBACK_LIMIT_EXPIRY_SEC)
                self.db.record_open_trade(details, note=f"v10.0 AI {decision} ({conf}%)", strategy_used=ev.strategy_used)
                self._refresh_trades_and_stats()

    # ------------------------------------------------------------------
    # TABLE UPDATES & EXPORTS
    # ------------------------------------------------------------------
    def _update_scanner_table(self, rows: list):
        self.scanner_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                it = QTableWidgetItem(str(val)); it.setTextAlignment(Qt.AlignCenter)
                if c == 2 and str(val) == "NEWS HOLD":
                    it.setForeground(QColor("#f87171"))
                elif c == 2 and str(val).startswith("REV->"):
                    it.setForeground(QColor("#38bdf8"))
                elif c == 2 and str(val).startswith("CD("):
                    it.setForeground(QColor("#fbbf24"))
                if c == 8:
                    if val == "BUY":
                        it.setForeground(QColor("#4ade80"))
                    elif val == "SELL":
                        it.setForeground(QColor("#f87171"))
                self.scanner_table.setItem(r, c, it)
        self.scanner_table.viewport().update()

    def _update_risk_panel(self, plan):
        if plan.approved:
            self.risk_status_label.setText(f"RISK GUARD ({plan.base_pair}): APPROVED ({plan.action} {plan.lot_size:.2f} LOT)")
            self.risk_status_label.setStyleSheet("font-size:13px;font-weight:700;padding:8px 10px;background:#17382d;border-radius:8px;color:#55d6a0;")
        else:
            self.risk_status_label.setText(f"RISK GUARD ({plan.base_pair}): BLOCKED / STANDBY")
            self.risk_status_label.setStyleSheet("font-size:13px;font-weight:700;padding:8px 10px;background:#33232a;border-radius:8px;color:#ff9f9f;")
        lines = [
            f"Pair / Arah    : {plan.base_pair} ({plan.broker_symbol}) • {plan.action}",
            f"Mode SL        : {plan.sl_mode_label}",
            f"Lot Otomatis   : {plan.lot_size:.2f} lot (Target: {plan.planned_risk_usd:.2f} | Aktual: {plan.actual_risk_usd:.2f} / {plan.actual_risk_pct:.2f}%)",
            f"Entry / SL / TP: {plan.entry_price} | SL: {plan.stop_loss} | TP: {plan.take_profit} (R:R 1:{plan.risk_reward})",
        ]
        if plan.warnings:
            lines.append("\nPeringatan:"); lines.extend([f" ! {w}" for w in plan.warnings])
        if plan.blocks:
            lines.append("\nAlasan Penahanan:"); lines.extend([f" × {b}" for b in plan.blocks])
        self.risk_detail.setPlainText("\n".join(lines))

    def _update_positions_table(self, pos_rows: list):
        self.positions_table.setRowCount(len(pos_rows))
        for r, p in enumerate(pos_rows):
            d = int(p.get("digits", 2)); is_bot = int(p.get("magic", 0)) == MAGIC_NUMBER
            pnl = float(p["profit"])
            vals = [str(p["ticket"]), p["symbol"], ENGINE_BRAND_NAME if is_bot else "MANUAL", "BUY" if p["type"] == mt5.POSITION_TYPE_BUY else "SELL",
                    f"{p['volume']:.2f}", f"{p['price_open']:.{d}f}", f"{p['price_current']:.{d}f}", f"{p['sl']:.{d}f}" if p["sl"] else "-",
                    f"{p['tp']:.{d}f}" if p["tp"] else "-", f"{pnl:+.2f}"]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val); it.setTextAlignment(Qt.AlignCenter)
                if c == 9:
                    it.setForeground(QColor("#4ade80") if pnl >= 0 else QColor("#f87171"))
                self.positions_table.setItem(r, c, it)
            cb = QPushButton("Close"); cb.setObjectName("danger"); cb.setStyleSheet("padding:4px 8px;font-size:11px;")
            cb.clicked.connect(lambda _=False, t=int(p["ticket"]): self._close_single_position(t))
            self.positions_table.setCellWidget(r, 10, cb)

    def _update_candles_table(self, candles_map: dict, digits: int):
        rows = []
        for tf in ("H1", "M30", "M15", "M5"):
            if tf not in candles_map:
                continue
            for _, c in enrich_indicators(candles_map[tf]).tail(4).iterrows():
                rows.append((c["time"].strftime("%H:%M"), tf, f"{float(c['open']):.{digits}f}", f"{float(c['high']):.{digits}f}",
                             f"{float(c['low']):.{digits}f}", f"{float(c['close']):.{digits}f}", f"{float(c['ema9']):.{digits}f}",
                             f"{float(c['ema21']):.{digits}f}", f"{float(c['rsi7']):.1f}", f"{float(c['adx14']):.1f}", f"{float(c['atr14']):.{digits}f}"))
        self.candle_table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, val in enumerate(row):
                it = QTableWidgetItem(str(val))
                if c == 1:
                    it.setTextAlignment(Qt.AlignCenter)
                self.candle_table.setItem(r, c, it)

    def _export_trades_csv(self):
        fp, _ = QFileDialog.getSaveFileName(self, "Export Jurnal Transaksi v10.0", str(Path.home() / "zaman_quant_v10_jurnal.csv"), "CSV Files (*.csv)")
        if fp:
            cnt = self.db.export_trades_csv(Path(fp), rows=self._get_filtered_rows())
            QMessageBox.information(self, "Export Selesai", f"{cnt} baris transaksi disimpan ke:\n{fp}")

    def _export_stats_csv(self, mode: str = "pair"):
        key = "pair_rows" if mode == "pair" else "strategy_rows"
        fp, _ = QFileDialog.getSaveFileName(self, f"Export Statistik {mode}", str(Path.home() / f"zaman_quant_v10_stat_{mode}.csv"), "CSV Files (*.csv)")
        if fp:
            cnt = self.db.export_portfolio_stats_csv(Path(fp), group_rows=self.latest_portfolio_stats.get(key, []))
            QMessageBox.information(self, "Export Selesai", f"{cnt} baris statistik disimpan ke:\n{fp}")

    def closeEvent(self, event):
        self.timer.stop(); self.news_timer.stop(); self.ai_watchdog.stop()
        for w in list(self._active_workers):
            if w.isRunning():
                w.wait(1500)
        self.connector.shutdown()
        event.accept()
