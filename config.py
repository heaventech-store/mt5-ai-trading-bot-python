from pathlib import Path
import os
import sys
from dotenv import load_dotenv

# Tentukan direktori root baik saat dijalankan via Python maupun PyInstaller EXE
if getattr(sys, "frozen", False):
    ROOT_DIR = Path(sys.executable).resolve().parent
else:
    ROOT_DIR = Path(__file__).resolve().parent

ENV_PATH = ROOT_DIR / ".env"

# Buat .env otomatis dari .env.example jika belum ada
if not ENV_PATH.exists() and not (ROOT_DIR / ".env.txt").exists():
    try:
        example_file = ROOT_DIR / ".env.example"
        if example_file.exists():
            ENV_PATH.write_text(example_file.read_text(encoding="utf-8-sig"), encoding="utf-8")
    except Exception:
        pass

if ENV_PATH.exists():
    load_dotenv(ENV_PATH, override=True)
elif (ROOT_DIR / ".env.txt").exists():
    load_dotenv(ROOT_DIR / ".env.txt", override=True)


def _get_bool(key: str, default: bool = True) -> bool:
    val = os.getenv(key, str(default)).strip().lower()
    return val in ("1", "true", "yes", "on")


def _get_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key, str(default)).strip())
    except ValueError:
        return default


def _get_float(key: str, default: float) -> float:
    try:
        return float(os.getenv(key, str(default)).strip())
    except ValueError:
        return default


# --- Identitas Engine ---
ENGINE_BRAND_NAME = os.getenv("ENGINE_BRAND_NAME", "ZAMAN QUANT AI").strip() or "ZAMAN QUANT AI"
ENGINE_SUBTITLE = (
    os.getenv("ENGINE_SUBTITLE", "5 SPECIALIST STRATEGIES  •  AUTO-FIBO & SMC FVG  •  FREE NEWS & QUANT FALLBACK").strip()
    or "5 SPECIALIST STRATEGIES  •  AUTO-FIBO & SMC FVG  •  FREE NEWS & QUANT FALLBACK"
)
ORDER_COMMENT_PREFIX = os.getenv("ORDER_COMMENT_PREFIX", "ZAMAN_AI").strip() or "ZAMAN_AI"

# --- Simbol & Koneksi MT5 ---
SUPPORTED_BASE_PAIRS = ("XAUUSD", "GBPUSD", "EURUSD", "USDJPY", "BTCUSD", "ETHUSD")
CRYPTO_BASE_PAIRS = ("BTCUSD", "ETHUSD")

PAIR_ALIAS_MAP = {
    "XAUUSD": ("XAUUSD", "XAUUSDm", "XAUUSDc", "XAUUSD.", "XAUUSD.a", "XAUUSD.r", "XAUUSD#", "GOLD", "GOLDm", "GOLDc"),
    "GBPUSD": ("GBPUSD", "GBPUSDm", "GBPUSDc", "GBPUSD.", "GBPUSD.a", "GBPUSD.r", "GBPUSD#", "GBPUSDpro"),
    "EURUSD": ("EURUSD", "EURUSDm", "EURUSDc", "EURUSD.", "EURUSD.a", "EURUSD.r", "EURUSD#", "EURUSDpro"),
    "USDJPY": ("USDJPY", "USDJPYm", "USDJPYc", "USDJPY.", "USDJPY.a", "USDJPY.r", "USDJPY#", "USDJPYpro"),
    "BTCUSD": ("BTCUSD", "#BTCUSD", "BTCUSDm", "BTCUSDc", "BTCUSD.a", "BTCUSD#", "BITCOIN"),
    "ETHUSD": ("ETHUSD", "#ETHUSD", "ETHUSDm", "ETHUSDc", "ETHUSD.a", "ETHUSD#", "ETHEREUM"),
}

MT5_PATH = os.getenv("MT5_PATH", "").strip() or None
REFRESH_INTERVAL_MS = max(550, _get_int("REFRESH_INTERVAL_MS", 900))

_raw_pairs = os.getenv("ENABLED_PAIRS", "XAUUSD,GBPUSD")
ENABLED_PAIRS = [
    p.strip().upper()
    for p in _raw_pairs.split(",")
    if p.strip().upper() in SUPPORTED_BASE_PAIRS
] or ["XAUUSD", "GBPUSD"]

SYMBOL_OVERRIDES = {}
for item in os.getenv("SYMBOL_OVERRIDES", "").split(","):
    if "=" in item:
        k, v = item.split("=", 1)
        if k.strip() and v.strip():
            SYMBOL_OVERRIDES[k.strip().upper()] = v.strip()

# --- Gemini AI & Berita (Free News Engine Default ON, Grounding Default OFF) ---
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip().strip('"').strip("'")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
GEMINI_TIMEOUT_SEC = max(8, _get_int("GEMINI_TIMEOUT_SEC", 18))
GEMINI_COOLDOWN_SEC = max(5, _get_int("GEMINI_COOLDOWN_SEC", 12))
GEMINI_NEWS_CACHE_SEC = max(60, _get_int("GEMINI_NEWS_CACHE_SEC", 300))
MIN_GEMINI_CONFIDENCE = max(0, min(100, _get_int("MIN_GEMINI_CONFIDENCE", 68)))
ENABLE_GEMINI_VALIDATION = _get_bool("ENABLE_GEMINI_VALIDATION", False)
ENABLE_GEMINI_NEWS_SEARCH = _get_bool("ENABLE_GEMINI_NEWS_SEARCH", False)
ALLOW_AUTO_ON_AI_UNAVAILABLE = _get_bool("ALLOW_AUTO_ON_AI_UNAVAILABLE", False)

ENABLE_FREE_NEWS_FEED = _get_bool("ENABLE_FREE_NEWS_FEED", True)
ENABLE_NEWS_GUARD = _get_bool("ENABLE_NEWS_GUARD", True)
NEWS_BLOCK_BEFORE_MIN = max(5, min(120, _get_int("NEWS_BLOCK_BEFORE_MIN", 30)))
NEWS_BLOCK_AFTER_MIN = max(5, min(120, _get_int("NEWS_BLOCK_AFTER_MIN", 20)))
ENABLE_LOCAL_QUANT_FALLBACK = _get_bool("ENABLE_LOCAL_QUANT_FALLBACK", True)

AVAILABLE_GEMINI_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-4-hydrogen",
)

GEMINI_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
)

# --- 5 Strategi Spesialis v10.0 (Nol Tumpang Tindih) ---
STRATEGY_MODES = (
    "TREND_EMA_PULLBACK",
    "FIBONACCI_GOLDEN_OTE",
    "LIQUIDITY_SWEEP_SMC",
    "ASIAN_RANGE_BREAKOUT",
    "MEAN_REVERSION_DIVERGENCE",
)

_LEGACY_MODE_MAP = {
    "H1_M30_FOLLOW_TREND_PRO": "TREND_EMA_PULLBACK",
    "EMA_SCALPING_FAST": "TREND_EMA_PULLBACK",
    "CONSERVATIVE_TREND": "TREND_EMA_PULLBACK",
    "TOP_BOTTOM_REVERSAL": "MEAN_REVERSION_DIVERGENCE",
}
_raw_mode = os.getenv("STRATEGY_MODE", "TREND_EMA_PULLBACK").strip().upper()
if _raw_mode in _LEGACY_MODE_MAP:
    _raw_mode = _LEGACY_MODE_MAP[_raw_mode]
STRATEGY_MODE = _raw_mode if _raw_mode in STRATEGY_MODES else "TREND_EMA_PULLBACK"

REQUIRE_H1_M30_ALIGNMENT = _get_bool("REQUIRE_H1_M30_ALIGNMENT", True)
REQUIRE_M5_CANDLE_CLOSE = _get_bool("REQUIRE_M5_CANDLE_CLOSE", True)
ENABLE_SMART_REVERSAL = _get_bool("ENABLE_SMART_REVERSAL", False)
REVERSAL_WATCH_MINUTES = max(3, min(60, _get_int("REVERSAL_WATCH_MINUTES", 15)))
WHIPSAW_COOLDOWN_MINUTES = max(5, min(120, _get_int("WHIPSAW_COOLDOWN_MINUTES", 20)))

EMA_SCALP_FAST = _get_int("EMA_SCALP_FAST", 9)
EMA_SCALP_SLOW = _get_int("EMA_SCALP_SLOW", 21)
EMA_FAST = _get_int("EMA_FAST", 50)
EMA_SLOW = _get_int("EMA_SLOW", 200)
RSI_PERIOD = _get_int("RSI_PERIOD", 14)
RSI_FAST_PERIOD = _get_int("RSI_FAST_PERIOD", 7)
BB_PERIOD = _get_int("BB_PERIOD", 20)
BB_STD_DEV = _get_float("BB_STD_DEV", 2.0)
ADX_PERIOD = _get_int("ADX_PERIOD", 14)
ATR_PERIOD = _get_int("ATR_PERIOD", 14)
CANDLE_COUNT = max(210, _get_int("CANDLE_COUNT", 240))

TIMEFRAMES = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 60}

# --- Risk Management & Hard Risk Ceiling ---
HARD_MAX_OPEN_POSITIONS = 2
DEMO_ONLY = _get_bool("DEMO_ONLY", True)
DEMO_TRIAL_UNLIMITED = _get_bool("DEMO_TRIAL_UNLIMITED", False)
ENABLE_RISK_GUARD = _get_bool("ENABLE_RISK_GUARD", True)
ENABLE_CORRELATION_FILTER = _get_bool("ENABLE_CORRELATION_FILTER", True)
ENABLE_DAILY_PROFIT_TARGET = _get_bool("ENABLE_DAILY_PROFIT_TARGET", True)
DAILY_PROFIT_TARGET_PCT = _get_float("DAILY_PROFIT_TARGET_PCT", 3.00)
AUTO_CLOSE_ON_DAILY_TARGET = _get_bool("AUTO_CLOSE_ON_DAILY_TARGET", False)
ENABLE_DAILY_LOSS_LIMIT = _get_bool("ENABLE_DAILY_LOSS_LIMIT", True)
MAX_DAILY_LOSS_PCT = _get_float("MAX_DAILY_LOSS_PCT", 3.00)

RISK_PER_TRADE_PCT = _get_float("RISK_PER_TRADE_PCT", 1.00)
MAX_OPEN_POSITIONS = _get_int("MAX_OPEN_POSITIONS", 2)
MAX_TRADES_PER_DAY = _get_int("MAX_TRADES_PER_DAY", 6)
MIN_RISK_REWARD = _get_float("MIN_RISK_REWARD", 1.60)
SL_ATR_MULTIPLIER = _get_float("SL_ATR_MULTIPLIER", 1.45)
ENABLE_ANTI_STOP_HUNT_SL = _get_bool("ENABLE_ANTI_STOP_HUNT_SL", True)
SL_SR_BUFFER_ATR = max(0.0, min(1.5, _get_float("SL_SR_BUFFER_ATR", 0.40)))

MAX_SPREAD_GOLD_POINTS = _get_float("MAX_SPREAD_GOLD_POINTS", 42.0)
MAX_SPREAD_FOREX_POINTS = _get_float("MAX_SPREAD_FOREX_POINTS", 25.0)
MAX_SPREAD_CRYPTO_POINTS = _get_float("MAX_SPREAD_CRYPTO_POINTS", 50000.0)
MIN_ATR_POINTS = _get_float("MIN_ATR_POINTS", 10.0)
MAX_ATR_POINTS = _get_float("MAX_ATR_POINTS", 1500.0)
MAX_ATR_CRYPTO_POINTS = _get_float("MAX_ATR_CRYPTO_POINTS", 250000.0)

ENABLE_SESSION_FILTER = _get_bool("ENABLE_SESSION_FILTER", True)
SESSION_START_HOUR_WIB = max(0, min(23, _get_int("SESSION_START_HOUR_WIB", 8)))
SESSION_END_HOUR_WIB = max(0, min(23, _get_int("SESSION_END_HOUR_WIB", 23)))

# --- Eksekusi & Trailing ---
MAGIC_NUMBER = _get_int("MAGIC_NUMBER", 20260410)
ORDER_DEVIATION_POINTS = _get_int("ORDER_DEVIATION_POINTS", 30)
POST_TRADE_COOLDOWN_SEC = max(3, _get_int("POST_TRADE_COOLDOWN_SEC", 15))
DIRECT_INSTANT_EXECUTION = _get_bool("DIRECT_INSTANT_EXECUTION", True)
ENABLE_EARLY_TRIGGER = _get_bool("ENABLE_EARLY_TRIGGER", False)
ENABLE_HYBRID_LIMIT = _get_bool("ENABLE_HYBRID_LIMIT", False)
PULLBACK_LIMIT_EXPIRY_SEC = max(30, min(600, _get_int("PULLBACK_LIMIT_EXPIRY_SEC", 120)))
INSTANT_MARKET_MAX_RATIO = max(0.05, min(0.80, _get_float("INSTANT_MARKET_MAX_RATIO", 0.50)))
MAX_PRICE_CHASE_RATIO = max(0.30, min(2.00, _get_float("MAX_PRICE_CHASE_RATIO", 1.20)))
ENABLE_TRAILING_STOP = _get_bool("ENABLE_TRAILING_STOP", True)
BREAKEVEN_TRIGGER_R = max(0.5, _get_float("BREAKEVEN_TRIGGER_R", 0.80))
TRAILING_ATR_MULTIPLIER = max(0.5, _get_float("TRAILING_ATR_MULTIPLIER", 1.30))

DB_PATH = ROOT_DIR / "database" / "zaman_quant_ai.db"
NEWS_CACHE_PATH = ROOT_DIR / "database" / "ff_calendar_cache.json"
