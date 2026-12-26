import time
from typing import Dict, Tuple, Optional
import MetaTrader5 as mt5
import pandas as pd
from config import CANDLE_COUNT


TF_MAP = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
}

# Cache harga Open D1 (update tiap 60 detik) untuk menghitung % perubahan harian di Ticker Bar
_D1_OPEN_CACHE: Dict[str, Tuple[float, float]] = {}


def get_candles(symbol: str, timeframe_name: str, count: int = CANDLE_COUNT):
    if timeframe_name not in TF_MAP:
        raise ValueError(f"Timeframe tidak didukung: {timeframe_name}")

    rates = mt5.copy_rates_from_pos(symbol, TF_MAP[timeframe_name], 0, count)
    if rates is None:
        return None, f"Gagal mengambil candle {symbol} {timeframe_name}: {mt5.last_error()}"

    df = pd.DataFrame(rates)
    if df.empty:
        return df, None

    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df, None


def get_multi_timeframe_candles(symbol: str, count: int = CANDLE_COUNT):
    data = {}
    for tf in ("H1", "M30", "M15", "M5", "M1"):
        df, err = get_candles(symbol, tf, count)
        if err:
            return None, err
        if df is None or df.empty:
            return None, f"Data candle {tf} kosong untuk {symbol}."
        data[tf] = df
    return data, None


def get_daily_open_price(symbol: str) -> Optional[float]:
    now = time.time()
    cached = _D1_OPEN_CACHE.get(symbol)
    if cached and (now - cached[1]) < 60.0:
        return cached[0]
    try:
        rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_D1, 0, 1)
        if rates is not None and len(rates) > 0:
            open_price = float(rates[0]["open"])
            if open_price > 0:
                _D1_OPEN_CACHE[symbol] = (open_price, now)
                return open_price
    except Exception:
        pass
    return cached[0] if cached else None
