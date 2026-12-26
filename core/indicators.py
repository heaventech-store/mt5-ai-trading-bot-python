from typing import Dict, Any, List, Tuple
import numpy as np
import pandas as pd
from config import (
    EMA_SCALP_FAST,
    EMA_SCALP_SLOW,
    EMA_FAST,
    EMA_SLOW,
    RSI_PERIOD,
    RSI_FAST_PERIOD,
    BB_PERIOD,
    BB_STD_DEV,
    ADX_PERIOD,
    ATR_PERIOD,
)


def compute_ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def compute_rsi(series: pd.Series, period: int = RSI_PERIOD) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi.fillna(50.0)


def compute_bollinger_bands(series: pd.Series, period: int = BB_PERIOD, std_dev: float = BB_STD_DEV):
    mid = series.rolling(window=period, min_periods=period).mean()
    std = series.rolling(window=period, min_periods=period).std(ddof=0)
    upper = mid + (std_dev * std)
    lower = mid - (std_dev * std)
    band_span = (upper - lower).replace(0.0, np.nan)
    pct_b = ((series - lower) / band_span).fillna(0.5)
    width_pct = ((upper - lower) / mid.replace(0.0, np.nan) * 100.0).fillna(0.0)
    return upper.bfill(), mid.bfill(), lower.bfill(), pct_b, width_pct


def compute_atr(df: pd.DataFrame, period: int = ATR_PERIOD) -> pd.Series:
    high = df["high"]
    low = df["low"]
    prev_close = df["close"].shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()


def compute_adx(df: pd.DataFrame, period: int = ADX_PERIOD):
    high = df["high"]
    low = df["low"]
    prev_high = high.shift(1)
    prev_low = low.shift(1)
    prev_close = df["close"].shift(1)

    up_move = high - prev_high
    down_move = prev_low - low

    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

    tr = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    atr_smooth = tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean().replace(0.0, np.nan)

    plus_di = 100.0 * pd.Series(plus_dm, index=df.index).ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean() / atr_smooth
    minus_di = 100.0 * pd.Series(minus_dm, index=df.index).ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean() / atr_smooth

    di_sum = (plus_di + minus_di).replace(0.0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / di_sum
    adx = dx.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    return adx.fillna(20.0), plus_di.fillna(20.0), minus_di.fillna(20.0)


def enrich_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Tambahkan seluruh indikator teknikal inti pada DataFrame OHLC."""
    out = df.copy()
    out["ema9"] = compute_ema(out["close"], EMA_SCALP_FAST)
    out["ema21"] = compute_ema(out["close"], EMA_SCALP_SLOW)
    out["ema50"] = compute_ema(out["close"], EMA_FAST)
    out["ema200"] = compute_ema(out["close"], EMA_SLOW)
    out["rsi14"] = compute_rsi(out["close"], RSI_PERIOD)
    out["rsi7"] = compute_rsi(out["close"], RSI_FAST_PERIOD)
    bb_up, bb_mid, bb_low, bb_pct, bb_w = compute_bollinger_bands(out["close"], BB_PERIOD, BB_STD_DEV)
    out["bb_upper"] = bb_up
    out["bb_mid"] = bb_mid
    out["bb_lower"] = bb_low
    out["bb_pct_b"] = bb_pct
    out["bb_width_pct"] = bb_w
    out["atr14"] = compute_atr(out, ATR_PERIOD)
    adx, plus_di, minus_di = compute_adx(out, ADX_PERIOD)
    out["adx14"] = adx
    out["plus_di"] = plus_di
    out["minus_di"] = minus_di
    if "tick_volume" in out.columns:
        vol_ma = out["tick_volume"].rolling(window=20, min_periods=5).mean().replace(0.0, np.nan)
        out["vol_ratio"] = (out["tick_volume"] / vol_ma).fillna(1.0)
    else:
        out["vol_ratio"] = 1.0
    return out


def detect_candle_pattern(df: pd.DataFrame) -> str:
    if df is None or len(df) < 3:
        return "NONE"

    curr = df.iloc[-2]
    prev = df.iloc[-3]

    body = abs(float(curr["close"]) - float(curr["open"]))
    candle_range = max(float(curr["high"]) - float(curr["low"]), 1e-9)
    upper_wick = float(curr["high"]) - max(float(curr["open"]), float(curr["close"]))
    lower_wick = min(float(curr["open"]), float(curr["close"])) - float(curr["low"])

    is_bull = float(curr["close"]) > float(curr["open"])
    is_bear = float(curr["close"]) < float(curr["open"])
    prev_bull = float(prev["close"]) > float(prev["open"])
    prev_bear = float(prev["close"]) < float(prev["open"])

    if is_bull and prev_bear and float(curr["close"]) >= float(prev["open"]) and float(curr["open"]) <= float(prev["close"]):
        return "BULLISH_ENGULFING"
    if is_bear and prev_bull and float(curr["close"]) <= float(prev["open"]) and float(curr["open"]) >= float(prev["close"]):
        return "BEARISH_ENGULFING"

    if lower_wick >= 2.0 * max(body, candle_range * 0.1) and upper_wick <= candle_range * 0.25:
        return "BULLISH_PINBAR"
    if upper_wick >= 2.0 * max(body, candle_range * 0.1) and lower_wick <= candle_range * 0.25:
        return "BEARISH_PINBAR"

    if lower_wick >= 1.25 * max(body, candle_range * 0.12) and (float(curr["close"]) - float(curr["low"])) >= 0.55 * candle_range:
        return "BULLISH_REJECTION"
    if upper_wick >= 1.25 * max(body, candle_range * 0.12) and (float(curr["high"]) - float(curr["close"])) >= 0.55 * candle_range:
        return "BEARISH_REJECTION"

    if is_bull and (body / candle_range) >= 0.55:
        return "BULLISH_MOMENTUM"
    if is_bear and (body / candle_range) >= 0.55:
        return "BEARISH_MOMENTUM"

    return "BULLISH_WEAK" if is_bull else ("BEARISH_WEAK" if is_bear else "DOJI")


def detect_fractal_swings(df: pd.DataFrame, lookback: int = 50, k: int = 3) -> Tuple[List[Tuple[int, float]], List[Tuple[int, float]]]:
    """Deteksi daftar titik swing high dan swing low berbasis fraktal k-candle kiri/kanan."""
    swing_highs: List[Tuple[int, float]] = []
    swing_lows: List[Tuple[int, float]] = []
    if df is None or len(df) < (k * 2 + 5):
        return swing_highs, swing_lows

    sub = df.iloc[-(lookback + 1):-1].reset_index(drop=True)
    n = len(sub)
    highs = sub["high"].astype(float).values
    lows = sub["low"].astype(float).values

    for i in range(k, n - k):
        win_h = highs[i - k: i + k + 1]
        win_l = lows[i - k: i + k + 1]
        if highs[i] >= win_h.max():
            swing_highs.append((i, float(highs[i])))
        if lows[i] <= win_l.min():
            swing_lows.append((i, float(lows[i])))
    return swing_highs, swing_lows


def compute_auto_fibonacci(df: pd.DataFrame, atr_val: float, lookback: int = 55) -> Dict[str, Any]:
    """
    Hitung Auto-Fibonacci Golden Pocket (OTE: 0.500 - 0.618 - 0.705) dari impulse leg terakhir.
    Syarat impulse valid: (High - Low) >= 2.2 * ATR.
    """
    empty = {
        "valid": False, "direction": "NONE",
        "swing_high": 0.0, "swing_low": 0.0,
        "fib_500": 0.0, "fib_618": 0.0, "fib_705": 0.0, "fib_786": 0.0, "ext_n0272": 0.0,
    }
    if df is None or len(df) < 20 or atr_val <= 0:
        return empty

    sub = df.iloc[-(lookback + 1):-1].reset_index(drop=True)
    hi_vals = sub["high"].astype(float).values
    lo_vals = sub["low"].astype(float).values
    hi_idx = int(np.argmax(hi_vals))
    lo_idx = int(np.argmin(lo_vals))
    hi_p = float(hi_vals[hi_idx])
    lo_p = float(lo_vals[lo_idx])
    span = hi_p - lo_p

    if span < (2.2 * atr_val):
        return empty

    if lo_idx < hi_idx:
        # Impulse naik -> mencari pullback BUY di zona retracement
        return {
            "valid": True,
            "direction": "BULL",
            "swing_high": hi_p,
            "swing_low": lo_p,
            "fib_500": hi_p - 0.500 * span,
            "fib_618": hi_p - 0.618 * span,
            "fib_705": hi_p - 0.705 * span,
            "fib_786": hi_p - 0.786 * span,
            "ext_n0272": hi_p + 0.272 * span,
        }
    else:
        # Impulse turun -> mencari pullback SELL di zona retracement
        return {
            "valid": True,
            "direction": "BEAR",
            "swing_high": hi_p,
            "swing_low": lo_p,
            "fib_500": lo_p + 0.500 * span,
            "fib_618": lo_p + 0.618 * span,
            "fib_705": lo_p + 0.705 * span,
            "fib_786": lo_p + 0.786 * span,
            "ext_n0272": lo_p - 0.272 * span,
        }


def detect_fair_value_gaps(df: pd.DataFrame, atr_val: float, max_lookback: int = 28) -> List[Dict[str, Any]]:
    """
    Deteksi Fair Value Gap (FVG) 3-candle SMC:
    - Bullish FVG: Low[t] > High[t-2]
    - Bearish FVG: High[t] < Low[t-2]
    """
    gaps: List[Dict[str, Any]] = []
    if df is None or len(df) < 6 or atr_val <= 0:
        return gaps

    min_gap = 0.22 * atr_val
    sub = df.iloc[-(max_lookback + 1):-1].reset_index(drop=True)
    n = len(sub)

    for i in range(2, n):
        hi_prev2 = float(sub.iloc[i - 2]["high"])
        lo_prev2 = float(sub.iloc[i - 2]["low"])
        hi_curr = float(sub.iloc[i]["high"])
        lo_curr = float(sub.iloc[i]["low"])
        t_val = str(sub.iloc[i]["time"])

        if lo_curr > hi_prev2 and (lo_curr - hi_prev2) >= min_gap:
            gaps.append({
                "type": "BULL",
                "bottom": hi_prev2,
                "top": lo_curr,
                "time": t_val,
                "bars_ago": (n - 1) - i,
            })
        elif hi_curr < lo_prev2 and (lo_prev2 - hi_curr) >= min_gap:
            gaps.append({
                "type": "BEAR",
                "bottom": hi_curr,
                "top": lo_prev2,
                "time": t_val,
                "bars_ago": (n - 1) - i,
            })

    return gaps[-4:]


def detect_rsi_divergence(df: pd.DataFrame, lookback: int = 34) -> str:
    """Deteksi Regular RSI(14) Divergence antara dua swing fraktal terbaru."""
    if df is None or len(df) < lookback + 4 or "rsi14" not in df.columns:
        return "NONE"

    sub = df.iloc[-(lookback + 1):-1].reset_index(drop=True)
    highs = sub["high"].astype(float).values
    lows = sub["low"].astype(float).values
    rsi = sub["rsi14"].astype(float).values
    n = len(sub)

    sh = []
    sl = []
    k = 2
    for i in range(k, n - k):
        if highs[i] >= highs[i - k: i + k + 1].max():
            sh.append((i, float(highs[i]), float(rsi[i])))
        if lows[i] <= lows[i - k: i + k + 1].min():
            sl.append((i, float(lows[i]), float(rsi[i])))

    if len(sh) >= 2:
        p1, h1, r1 = sh[-2]
        p2, h2, r2 = sh[-1]
        if (p2 - p1) >= 4 and h2 > h1 and r2 < (r1 - 2.0) and max(r1, r2) >= 58.0:
            return "BEARISH_DIV"

    if len(sl) >= 2:
        p1, l1, r1 = sl[-2]
        p2, l2, r2 = sl[-1]
        if (p2 - p1) >= 4 and l2 < l1 and r2 > (r1 + 2.0) and min(r1, r2) <= 42.0:
            return "BULLISH_DIV"

    return "NONE"


def compute_asian_range(df_m5: pd.DataFrame) -> Dict[str, Any]:
    """Hitung batas kotak konsolidasi Asian Range (sekitar 30 bar M5 sebelum jendela breakout)."""
    if df_m5 is None or len(df_m5) < 18:
        return {"high": 0.0, "low": 0.0, "span": 0.0, "valid": False}

    # Gunakan 30 candle M5 sebelumnya sebagai referensi kotak konsolidasi yang adaptif terhadap timezone broker
    slice_end = -4 if len(df_m5) >= 38 else -2
    slice_start = max(0, len(df_m5) - 38)
    box = df_m5.iloc[slice_start: slice_end]
    if box.empty:
        return {"high": 0.0, "low": 0.0, "span": 0.0, "valid": False}

    hi = float(box["high"].max())
    lo = float(box["low"].min())
    return {"high": hi, "low": lo, "span": max(0.0, hi - lo), "valid": hi > lo}
