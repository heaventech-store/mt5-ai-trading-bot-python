from dataclasses import dataclass, field
from typing import Dict, Any, List
import pandas as pd

from core.indicators import (
    enrich_indicators,
    detect_candle_pattern,
    compute_auto_fibonacci,
    detect_fair_value_gaps,
    detect_rsi_divergence,
    compute_asian_range,
)


def format_bias_tag(trend: str) -> str:
    t = str(trend or "").upper()
    if t == "BULLISH":
        return "UP"
    if t == "BEARISH":
        return "DN"
    return "SD"


@dataclass
class StrategyEvaluation:
    base_pair: str
    broker_symbol: str
    digits: int
    point: float
    strategy_used: str
    candidate_signal: str
    signal_score: int
    setup_style: str
    regime_label: str
    h1_trend: str
    m30_trend: str
    m15_trend: str
    m5_setup: str
    m1_trigger: str
    candle_pattern_m1: str
    candle_pattern_m5: str
    spread_points: float
    bid: float
    ask: float
    metrics: Dict[str, Any] = field(default_factory=dict)
    reasons: List[str] = field(default_factory=list)
    gemini_payload: Dict[str, Any] = field(default_factory=dict)
    fibo_data: Dict[str, Any] = field(default_factory=dict)
    fvg_zones: List[Dict[str, Any]] = field(default_factory=list)
    asian_range: Dict[str, Any] = field(default_factory=dict)
    divergence: str = "NONE"
    custom_sl_price: float = 0.0
    custom_tp_price: float = 0.0
    candle_time_m1: str = ""
    is_early_trigger: bool = False


class MultiPairScalpingStrategy:
    """
    ZAMAN QUANT AI v10.0 — 5 Strategi Spesialis Tanpa Tumpang Tindih:
    1. TREND_EMA_PULLBACK
    2. FIBONACCI_GOLDEN_OTE
    3. LIQUIDITY_SWEEP_SMC
    4. ASIAN_RANGE_BREAKOUT
    5. MEAN_REVERSION_DIVERGENCE
    """

    def evaluate(
        self,
        base_pair: str,
        broker_symbol: str,
        candles_map: Dict[str, pd.DataFrame],
        bid: float,
        ask: float,
        spread_points: float,
        digits: int = 2,
        point: float = 0.01,
        strategy_mode: str = "TREND_EMA_PULLBACK",
        require_h1_m30: bool = True,
        require_m5_close: bool = True,
        allow_early_trigger: bool = False,
    ) -> StrategyEvaluation:
        df_h1 = enrich_indicators(candles_map["H1"])
        df_m30 = enrich_indicators(candles_map["M30"])
        df_m15 = enrich_indicators(candles_map["M15"])
        df_m5 = enrich_indicators(candles_map["M5"])
        df_m1 = enrich_indicators(candles_map["M1"])

        c_h1 = df_h1.iloc[-2]
        c_m30 = df_m30.iloc[-2]
        c15 = df_m15.iloc[-2]
        c5 = df_m5.iloc[-2]
        c5_prev = df_m5.iloc[-3]

        use_forming_m1 = (not require_m5_close) and allow_early_trigger and len(df_m1) >= 4
        if use_forming_m1:
            c1 = df_m1.iloc[-1]
            c1_prev = df_m1.iloc[-2]
            df_m1_pat = pd.concat([df_m1, df_m1.iloc[[-1]]], ignore_index=True)
        else:
            c1 = df_m1.iloc[-2]
            c1_prev = df_m1.iloc[-3]
            df_m1_pat = df_m1

        pat_m5 = detect_candle_pattern(df_m5)
        pat_m1 = detect_candle_pattern(df_m1_pat)
        safe_point = point if point > 0 else 0.01

        # 1. H1, M30, M15 BIAS
        adx_h1 = float(c_h1["adx14"])
        if float(c_h1["ema21"]) > float(c_h1["ema50"]) and float(c_h1["close"]) > float(c_h1["ema50"]):
            h1_trend = "BULLISH"
        elif float(c_h1["ema21"]) < float(c_h1["ema50"]) and float(c_h1["close"]) < float(c_h1["ema50"]):
            h1_trend = "BEARISH"
        else:
            h1_trend = "SIDEWAYS"

        adx_m30 = float(c_m30["adx14"])
        rsi_m30 = float(c_m30["rsi14"])
        if float(c_m30["ema9"]) > float(c_m30["ema21"]) and float(c_m30["close"]) > float(c_m30["ema21"]):
            m30_trend = "BULLISH"
        elif float(c_m30["ema9"]) < float(c_m30["ema21"]) and float(c_m30["close"]) < float(c_m30["ema21"]):
            m30_trend = "BEARISH"
        else:
            m30_trend = "SIDEWAYS"

        if float(c15["ema9"]) > float(c15["ema21"]) and float(c15["close"]) > float(c15["ema21"]):
            m15_trend = "BULLISH"
        elif float(c15["ema9"]) < float(c15["ema21"]) and float(c15["close"]) < float(c15["ema21"]):
            m15_trend = "BEARISH"
        else:
            m15_trend = "SIDEWAYS"

        # 2. METRIK M5 & STRUKTUR KOMPLEKS (Fibo, FVG, Divergence, Asian Range)
        atr_m5 = max(float(c5["atr14"]), safe_point * 5.0)
        atr_m5_points = atr_m5 / safe_point
        atr_m15 = max(float(c15["atr14"]), safe_point * 5.0)
        adx_m5 = float(c5["adx14"])
        rsi_m5 = float(c5["rsi14"])
        rsi7_m5 = float(c5["rsi7"])
        bb_up_m5 = float(c5["bb_upper"])
        bb_mid_m5 = float(c5["bb_mid"])
        bb_low_m5 = float(c5["bb_lower"])
        bb_pct_m5 = float(c5["bb_pct_b"])
        bb_width_m5 = float(c5["bb_width_pct"])
        vol_ratio_m5 = float(c5["vol_ratio"])

        swing_slice = df_m5.iloc[-12:-2] if len(df_m5) >= 14 else df_m5.iloc[:-1]
        swing_high_m5 = float(swing_slice["high"].max()) if not swing_slice.empty else float(c5["high"])
        swing_low_m5 = float(swing_slice["low"].min()) if not swing_slice.empty else float(c5["low"])

        fibo_data = compute_auto_fibonacci(df_m15, atr_m15, lookback=50)
        if not fibo_data.get("valid"):
            fibo_data = compute_auto_fibonacci(df_m5, atr_m5, lookback=55)
        fvg_zones = detect_fair_value_gaps(df_m5, atr_m5, max_lookback=28)
        divergence = detect_rsi_divergence(df_m5, lookback=34)
        asian_range = compute_asian_range(df_m5)

        regime_label = "SIDEWAYS_RANGE" if max(adx_m30, adx_m5) < 20.0 else "TRENDING_STRONG"

        bull_m5_ok = pat_m5 in ("BULLISH_ENGULFING", "BULLISH_PINBAR", "BULLISH_REJECTION", "BULLISH_MOMENTUM") or float(c5["close"]) > float(c5["open"])
        bear_m5_ok = pat_m5 in ("BEARISH_ENGULFING", "BEARISH_PINBAR", "BEARISH_REJECTION", "BEARISH_MOMENTUM") or float(c5["close"]) < float(c5["open"])
        bull_m1_ok = pat_m1 in ("BULLISH_ENGULFING", "BULLISH_PINBAR", "BULLISH_REJECTION", "BULLISH_MOMENTUM") or (float(c1["close"]) > float(c1["open"]) and pat_m1 != "DOJI")
        bear_m1_ok = pat_m1 in ("BEARISH_ENGULFING", "BEARISH_PINBAR", "BEARISH_REJECTION", "BEARISH_MOMENTUM") or (float(c1["close"]) < float(c1["open"]) and pat_m1 != "DOJI")

        if require_h1_m30:
            allow_buy = (h1_trend == "BULLISH" and m30_trend == "BULLISH")
            allow_sell = (h1_trend == "BEARISH" and m30_trend == "BEARISH")
        else:
            allow_buy = True
            allow_sell = True

        mode = (strategy_mode or "TREND_EMA_PULLBACK").upper()
        candidate = "WAIT"
        m5_setup = "NONE"
        m1_trigger = "NONE"
        setup_style = "NONE"
        score = 0
        custom_sl = 0.0
        custom_tp = 0.0
        reasons: List[str] = [
            f"Top-Down: H1={h1_trend} (ADX={adx_h1:.1f}) | M30={m30_trend} (ADX={adx_m30:.1f}) | M15={m15_trend}"
        ]

        fibo_in_zone = False
        if fibo_data.get("valid"):
            z_lo = min(fibo_data["fib_500"], fibo_data["fib_705"])
            z_hi = max(fibo_data["fib_500"], fibo_data["fib_705"])
            fibo_in_zone = (z_lo - 0.15 * atr_m5) <= float(c5["close"]) <= (z_hi + 0.15 * atr_m5)

        # ------------------------------------------------------------------
        # STRATEGI 1: TREND_EMA_PULLBACK
        # ------------------------------------------------------------------
        if mode == "TREND_EMA_PULLBACK":
            recent_m5 = df_m5.iloc[-6:-1]
            if allow_buy and adx_m30 >= 18.0:
                pb_buy = (
                    float(c5["ema9"]) > float(c5["ema21"])
                    and float(c5["close"]) >= float(c5["ema21"])
                    and float(recent_m5["low"].min()) <= float(c5["ema9"]) + 0.45 * atr_m5
                    and (40.0 <= rsi7_m5 <= 70.0)
                    and bull_m5_ok
                )
                if pb_buy:
                    m5_setup = "EMA_PULLBACK_BUY"
                    score = 80
                    if require_m5_close or (float(c1["close"]) > float(c1["ema9"]) and bull_m1_ok):
                        m1_trigger = "M5_CLOSED_CONFIRMED" if require_m5_close else "M1_EMA9_CONFIRMED"
                        candidate, setup_style, score = "BUY", "TREND_EMA_PULLBACK", 90
                        reasons.append(f"EMA Pullback BUY valid ({pat_m5}, ADX M30={adx_m30:.1f}, RSI7={rsi7_m5:.1f})")
            elif allow_sell and adx_m30 >= 18.0:
                pb_sell = (
                    float(c5["ema9"]) < float(c5["ema21"])
                    and float(c5["close"]) <= float(c5["ema21"])
                    and float(recent_m5["high"].max()) >= float(c5["ema9"]) - 0.45 * atr_m5
                    and (30.0 <= rsi7_m5 <= 60.0)
                    and bear_m5_ok
                )
                if pb_sell:
                    m5_setup = "EMA_PULLBACK_SELL"
                    score = 80
                    if require_m5_close or (float(c1["close"]) < float(c1["ema9"]) and bear_m1_ok):
                        m1_trigger = "M5_CLOSED_CONFIRMED" if require_m5_close else "M1_EMA9_CONFIRMED"
                        candidate, setup_style, score = "SELL", "TREND_EMA_PULLBACK", 90
                        reasons.append(f"EMA Pullback SELL valid ({pat_m5}, ADX M30={adx_m30:.1f}, RSI7={rsi7_m5:.1f})")

        # ------------------------------------------------------------------
        # STRATEGI 2: FIBONACCI_GOLDEN_OTE (0.500 - 0.618 - 0.705)
        # ------------------------------------------------------------------
        elif mode == "FIBONACCI_GOLDEN_OTE":
            if fibo_data.get("valid"):
                fdir = fibo_data["direction"]
                z_lo = min(fibo_data["fib_500"], fibo_data["fib_705"])
                z_hi = max(fibo_data["fib_500"], fibo_data["fib_705"])
                touched = (float(c5["low"]) <= z_hi and float(c5["high"]) >= z_lo) or (float(c5_prev["low"]) <= z_hi and float(c5_prev["high"]) >= z_lo)

                if fdir == "BULL" and allow_buy and touched and bull_m5_ok and float(c5["close"]) >= z_lo:
                    m5_setup = "FIBO_OTE_BUY"
                    m1_trigger = "M5_FIBO_REJECTION" if require_m5_close else ("M1_CONFIRMED" if bull_m1_ok else "WAIT_M1")
                    if m1_trigger != "WAIT_M1":
                        candidate, setup_style, score = "BUY", "FIBONACCI_GOLDEN_OTE", 93
                        custom_sl = float(fibo_data["fib_786"]) - (0.30 * atr_m5)
                        custom_tp = float(fibo_data["ext_n0272"])
                        reasons.append(f"Auto-Fibo BULL Golden Zone [{z_lo:.{digits}f}-{z_hi:.{digits}f}] + {pat_m5}")
                elif fdir == "BEAR" and allow_sell and touched and bear_m5_ok and float(c5["close"]) <= z_hi:
                    m5_setup = "FIBO_OTE_SELL"
                    m1_trigger = "M5_FIBO_REJECTION" if require_m5_close else ("M1_CONFIRMED" if bear_m1_ok else "WAIT_M1")
                    if m1_trigger != "WAIT_M1":
                        candidate, setup_style, score = "SELL", "FIBONACCI_GOLDEN_OTE", 93
                        custom_sl = float(fibo_data["fib_786"]) + (0.30 * atr_m5)
                        custom_tp = float(fibo_data["ext_n0272"])
                        reasons.append(f"Auto-Fibo BEAR Golden Zone [{z_lo:.{digits}f}-{z_hi:.{digits}f}] + {pat_m5}")

        # ------------------------------------------------------------------
        # STRATEGI 3: LIQUIDITY_SWEEP_SMC (Sweep + FVG)
        # ------------------------------------------------------------------
        elif mode == "LIQUIDITY_SWEEP_SMC":
            recent_bull_fvg = any(g["type"] == "BULL" and g["bars_ago"] <= 8 for g in fvg_zones)
            recent_bear_fvg = any(g["type"] == "BEAR" and g["bars_ago"] <= 8 for g in fvg_zones)

            sweep_buy = float(c5["low"]) < swing_low_m5 and float(c5["close"]) > swing_low_m5 and bull_m5_ok
            sweep_sell = float(c5["high"]) > swing_high_m5 and float(c5["close"]) < swing_high_m5 and bear_m5_ok

            if allow_buy and sweep_buy and (recent_bull_fvg or pat_m5 in ("BULLISH_PINBAR", "BULLISH_ENGULFING", "BULLISH_REJECTION")):
                m5_setup = "SMC_SWEEP_FVG_BUY" if recent_bull_fvg else "SMC_SWEEP_BUY"
                m1_trigger = "M5_CLOSED_SMC" if require_m5_close else ("M1_CONFIRMED" if bull_m1_ok else "WAIT_M1")
                if m1_trigger != "WAIT_M1":
                    candidate, setup_style, score = "BUY", "LIQUIDITY_SWEEP_SMC", 92
                    custom_sl = float(c5["low"]) - (0.35 * atr_m5)
                    reasons.append(f"SMC Liquidity Sweep bawah {swing_low_m5:.{digits}f} + FVG={'YA' if recent_bull_fvg else 'TIDAK'}")
            elif allow_sell and sweep_sell and (recent_bear_fvg or pat_m5 in ("BEARISH_PINBAR", "BEARISH_ENGULFING", "BEARISH_REJECTION")):
                m5_setup = "SMC_SWEEP_FVG_SELL" if recent_bear_fvg else "SMC_SWEEP_SELL"
                m1_trigger = "M5_CLOSED_SMC" if require_m5_close else ("M1_CONFIRMED" if bear_m1_ok else "WAIT_M1")
                if m1_trigger != "WAIT_M1":
                    candidate, setup_style, score = "SELL", "LIQUIDITY_SWEEP_SMC", 92
                    custom_sl = float(c5["high"]) + (0.35 * atr_m5)
                    reasons.append(f"SMC Liquidity Sweep atas {swing_high_m5:.{digits}f} + FVG={'YA' if recent_bear_fvg else 'TIDAK'}")

        # ------------------------------------------------------------------
        # STRATEGI 4: ASIAN_RANGE_BREAKOUT
        # ------------------------------------------------------------------
        elif mode == "ASIAN_RANGE_BREAKOUT":
            if asian_range.get("valid"):
                a_hi = float(asian_range["high"])
                a_lo = float(asian_range["low"])
                bo_buy = float(c5["close"]) > a_hi and float(c5_prev["close"]) <= a_hi and vol_ratio_m5 >= 1.25 and bull_m5_ok
                bo_sell = float(c5["close"]) < a_lo and float(c5_prev["close"]) >= a_lo and vol_ratio_m5 >= 1.25 and bear_m5_ok
                if bo_buy and (not require_h1_m30 or h1_trend != "BEARISH"):
                    m5_setup = "ASIAN_BO_BUY"
                    m1_trigger = "M5_VOL_BREAKOUT"
                    candidate, setup_style, score = "BUY", "ASIAN_RANGE_BREAKOUT", 89
                    reasons.append(f"Breakout Asian High {a_hi:.{digits}f} dengan volume {vol_ratio_m5:.2f}x")
                elif bo_sell and (not require_h1_m30 or h1_trend != "BULLISH"):
                    m5_setup = "ASIAN_BO_SELL"
                    m1_trigger = "M5_VOL_BREAKOUT"
                    candidate, setup_style, score = "SELL", "ASIAN_RANGE_BREAKOUT", 89
                    reasons.append(f"Breakout Asian Low {a_lo:.{digits}f} dengan volume {vol_ratio_m5:.2f}x")

        # ------------------------------------------------------------------
        # STRATEGI 5: MEAN_REVERSION_DIVERGENCE (BB + RSI Divergence)
        # ------------------------------------------------------------------
        elif mode == "MEAN_REVERSION_DIVERGENCE":
            sideways_ok = (adx_m30 < 22.0 and adx_m5 < 22.0)
            if sideways_ok:
                near_low_bb = float(c5["low"]) <= bb_low_m5 + (0.15 * atr_m5) or bb_pct_m5 <= 0.18
                near_high_bb = float(c5["high"]) >= bb_up_m5 - (0.15 * atr_m5) or bb_pct_m5 >= 0.82

                if near_low_bb and bull_m5_ok and float(c5["close"]) > bb_low_m5 and (divergence == "BULLISH_DIV" or rsi7_m5 <= 32.0):
                    m5_setup = "BB_RSI_DIV_BUY" if divergence == "BULLISH_DIV" else "BB_OVERSOLD_BUY"
                    m1_trigger = "M5_REENTRY_BB"
                    candidate, setup_style, score = "BUY", "MEAN_REVERSION_DIVERGENCE", 90 if divergence == "BULLISH_DIV" else 84
                    custom_sl = float(c5["low"]) - (0.35 * atr_m5)
                    custom_tp = float(bb_mid_m5)
                    reasons.append(f"Mean-Reversion BUY (BB={bb_pct_m5*100:.0f}%, RSI7={rsi7_m5:.1f}, Div={divergence})")
                elif near_high_bb and bear_m5_ok and float(c5["close"]) < bb_up_m5 and (divergence == "BEARISH_DIV" or rsi7_m5 >= 68.0):
                    m5_setup = "BB_RSI_DIV_SELL" if divergence == "BEARISH_DIV" else "BB_OVERBOUGHT_SELL"
                    m1_trigger = "M5_REENTRY_BB"
                    candidate, setup_style, score = "SELL", "MEAN_REVERSION_DIVERGENCE", 90 if divergence == "BEARISH_DIV" else 84
                    custom_sl = float(c5["high"]) + (0.35 * atr_m5)
                    custom_tp = float(bb_mid_m5)
                    reasons.append(f"Mean-Reversion SELL (BB={bb_pct_m5*100:.0f}%, RSI7={rsi7_m5:.1f}, Div={divergence})")

        if len(reasons) == 1:
            fibo_txt = (
                f"Fibo[{fibo_data['direction']}] Golden=[{min(fibo_data['fib_500'], fibo_data['fib_705']):.{digits}f}-{max(fibo_data['fib_500'], fibo_data['fib_705']):.{digits}f}]"
                if fibo_data.get("valid") else "Fibo=NONE"
            )
            reasons.append(f"Struktur: {fibo_txt} | FVG={len(fvg_zones)} | Div={divergence} | ADX M5={adx_m5:.1f} | BB={bb_pct_m5*100:.0f}% | Vol={vol_ratio_m5:.1f}x")

        metrics = {
            "h1_close": round(float(c_h1["close"]), digits),
            "h1_ema21": round(float(c_h1["ema21"]), digits),
            "h1_ema50": round(float(c_h1["ema50"]), digits),
            "h1_adx14": round(adx_h1, 1),
            "m30_close": round(float(c_m30["close"]), digits),
            "m30_ema9": round(float(c_m30["ema9"]), digits),
            "m30_ema21": round(float(c_m30["ema21"]), digits),
            "m30_rsi14": round(rsi_m30, 2),
            "m30_adx14": round(adx_m30, 1),
            "m15_close": round(float(c15["close"]), digits),
            "m15_rsi14": round(float(c15["rsi14"]), 2),
            "m5_close": round(float(c5["close"]), digits),
            "m5_ema9": round(float(c5["ema9"]), digits),
            "m5_ema21": round(float(c5["ema21"]), digits),
            "m5_bb_upper": round(bb_up_m5, digits),
            "m5_bb_mid": round(bb_mid_m5, digits),
            "m5_bb_lower": round(bb_low_m5, digits),
            "m5_bb_pct": round(bb_pct_m5 * 100.0, 1),
            "m5_bb_width_pct": round(bb_width_m5, 3),
            "m5_rsi14": round(rsi_m5, 2),
            "m5_rsi7": round(rsi7_m5, 2),
            "m5_adx14": round(adx_m5, 1),
            "m5_vol_ratio": round(vol_ratio_m5, 2),
            "m5_atr14": round(atr_m5, digits),
            "m5_atr_points": round(atr_m5_points, 1),
            "m5_swing_high": round(swing_high_m5, digits),
            "m5_swing_low": round(swing_low_m5, digits),
            "m1_close": round(float(c1["close"]), digits),
            "m1_ema9": round(float(c1["ema9"]), digits),
            "m1_rsi7": round(float(c1["rsi7"]), 2),
            "fibo_in_golden_zone": fibo_in_zone,
            "fvg_count": len(fvg_zones),
            "divergence": divergence,
        }

        gemini_payload = {
            "system": "ZAMAN_QUANT_AI_V10_0",
            "strategy_mode": mode,
            "market_regime": regime_label,
            "base_pair": base_pair,
            "broker_symbol": broker_symbol,
            "local_candidate": candidate,
            "trend_h1": h1_trend,
            "trend_m30": m30_trend,
            "trend_m15": m15_trend,
            "setup_m5": m5_setup,
            "trigger_m1": m1_trigger,
            "price": {"bid": round(bid, digits), "ask": round(ask, digits)},
            "spread_points": round(spread_points, 1),
            "atr_m5_points": round(atr_m5_points, 1),
            "indicators": {
                "h1_adx": metrics["h1_adx14"],
                "m30_adx": metrics["m30_adx14"],
                "m30_rsi": metrics["m30_rsi14"],
                "m5_adx": metrics["m5_adx14"],
                "m5_rsi7": metrics["m5_rsi7"],
                "m5_bb_pct": metrics["m5_bb_pct"],
                "fibo_valid": fibo_data.get("valid", False),
                "fibo_in_zone": fibo_in_zone,
                "fvg_count": len(fvg_zones),
                "rsi_divergence": divergence,
                "candle_m5": pat_m5,
                "candle_m1": pat_m1,
            },
        }

        c_key = str(c5["time"]) if require_m5_close else str(c1["time"])
        return StrategyEvaluation(
            base_pair=base_pair,
            broker_symbol=broker_symbol,
            digits=digits,
            point=safe_point,
            strategy_used=mode,
            candidate_signal=candidate,
            signal_score=score,
            setup_style=setup_style,
            regime_label=regime_label,
            h1_trend=h1_trend,
            m30_trend=m30_trend,
            m15_trend=m15_trend,
            m5_setup=m5_setup,
            m1_trigger=m1_trigger,
            candle_pattern_m1=pat_m1,
            candle_pattern_m5=pat_m5,
            spread_points=spread_points,
            bid=bid,
            ask=ask,
            metrics=metrics,
            reasons=reasons,
            gemini_payload=gemini_payload,
            fibo_data=fibo_data,
            fvg_zones=fvg_zones,
            asian_range=asian_range,
            divergence=divergence,
            custom_sl_price=round(custom_sl, digits) if custom_sl > 0 else 0.0,
            custom_tp_price=round(custom_tp, digits) if custom_tp > 0 else 0.0,
            candle_time_m1=c_key,
            is_early_trigger=use_forming_m1,
        )
