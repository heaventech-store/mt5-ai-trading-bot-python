from datetime import datetime
from typing import Dict, Any, List


class LocalQuantRegimeEngine:
    """
    Mesin pemilih strategi kuantitatif lokal v10.0.
    Menjadi jalur cadangan otomatis (zero-downtime) apabila server Gemini AI sedang 503/504/429
    atau API key belum diisi. Tetap mematuhi Hard Risk Ceiling.
    """

    @staticmethod
    def recommend_daily_strategy(
        regime_snapshot: Dict[str, Any],
        news_summary_text: str = "",
        has_high_impact_news: bool = False,
        strategy_stats_14d: List[Dict[str, Any]] = None,
        current_pairs: List[str] = None,
    ) -> Dict[str, Any]:
        pair_data = regime_snapshot.get("pairs", {})
        session_name = str(regime_snapshot.get("session_name", "UNKNOWN"))
        focus_pairs = [p for p in (current_pairs or ["XAUUSD", "GBPUSD"]) if p in ("XAUUSD", "GBPUSD")] or ["XAUUSD", "GBPUSD"]

        # Ambil rata-rata indikator pada pair fokus (prioritas XAUUSD & GBPUSD)
        adx_h1_list, adx_m30_list, adx_m5_list, bb_w_list = [], [], [], []
        fibo_hits = 0
        fvg_hits = 0
        div_hits = 0
        aligned_pairs = []

        for bp, info in pair_data.items():
            if bp not in focus_pairs and len(focus_pairs) > 0:
                continue
            adx_h1_list.append(float(info.get("h1_adx", 18.0)))
            adx_m30_list.append(float(info.get("m30_adx", 18.0)))
            adx_m5_list.append(float(info.get("m5_adx", 18.0)))
            bb_w_list.append(float(info.get("m5_bb_width_pct", 0.25)))
            if info.get("fibo_in_golden_zone"):
                fibo_hits += 1
            if int(info.get("fvg_count", 0)) > 0:
                fvg_hits += 1
            if info.get("divergence", "NONE") != "NONE":
                div_hits += 1
            if info.get("h1_trend") in ("BULLISH", "BEARISH") and info.get("h1_trend") == info.get("m30_trend"):
                aligned_pairs.append(bp)

        avg_adx_h1 = sum(adx_h1_list) / len(adx_h1_list) if adx_h1_list else 18.0
        avg_adx_m30 = sum(adx_m30_list) / len(adx_m30_list) if adx_m30_list else 18.0
        avg_adx_m5 = sum(adx_m5_list) / len(adx_m5_list) if adx_m5_list else 18.0

        # Bonus kecil berdasarkan Profit Factor historis SQLite 14 hari (bila sampel >= 5 trade)
        stat_bonus: Dict[str, float] = {}
        for row in (strategy_stats_14d or []):
            if int(row.get("closed", 0)) >= 5:
                pf = float(row.get("profit_factor", 1.0))
                if pf >= 1.35:
                    stat_bonus[row["strategy"]] = 10.0
                elif pf < 0.85:
                    stat_bonus[row["strategy"]] = -10.0

        hour_wib = datetime.now().hour
        scores = {
            "TREND_EMA_PULLBACK": 45.0,
            "FIBONACCI_GOLDEN_OTE": 40.0,
            "LIQUIDITY_SWEEP_SMC": 42.0,
            "ASIAN_RANGE_BREAKOUT": 35.0,
            "MEAN_REVERSION_DIVERGENCE": 40.0,
        }

        if avg_adx_m30 >= 22.0 and aligned_pairs:
            scores["TREND_EMA_PULLBACK"] += 30.0
            scores["FIBONACCI_GOLDEN_OTE"] += 22.0
        if avg_adx_h1 >= 21.0 and fibo_hits > 0:
            scores["FIBONACCI_GOLDEN_OTE"] += 28.0
        if fvg_hits >= 2 and (session_name in ("LONDON_SESSION", "LONDON_NY_OVERLAP") or avg_adx_m5 >= 22.0):
            scores["LIQUIDITY_SWEEP_SMC"] += 26.0
        if 13 <= hour_wib <= 16 and avg_adx_m30 < 24.0:
            scores["ASIAN_RANGE_BREAKOUT"] += 32.0
        if avg_adx_m30 < 20.0 and avg_adx_m5 < 20.0:
            scores["MEAN_REVERSION_DIVERGENCE"] += 30.0
            if div_hits > 0:
                scores["MEAN_REVERSION_DIVERGENCE"] += 15.0

        for k, b in stat_bonus.items():
            if k in scores:
                scores[k] += b

        # Deteksi kondisi berita High-Impact dekat
        if has_high_impact_news:
            daily_regime = "HIGH_IMPACT_NEWS"
            rec_strategy = "LIQUIDITY_SWEEP_SMC"
            req_align = True
            sl_buf = 0.45
            max_pos = 1
            conf = 70
            reason = (
                f"Terdeteksi jadwal berita High-Impact dekat pada sesi {session_name}. "
                f"Direkomendasikan menahan agresi (MaxPos=1, Buffer SL=0.45x ATR) atau gunakan SMC Sweep setelah volatilitas tenang."
            )
        else:
            best_strat = max(scores, key=lambda s: scores[s])
            best_score = scores[best_strat]
            rec_strategy = best_strat
            conf = int(max(58, min(88, best_score)))

            if best_strat == "TREND_EMA_PULLBACK":
                daily_regime = "TRENDING"
                req_align = True
                sl_buf = 0.35
                max_pos = 2 if aligned_pairs else 1
                reason = f"Tren H1/M30 kompak (ADX M30={avg_adx_m30:.1f}, Pair searah: {aligned_pairs or focus_pairs}). Optimal untuk TREND_EMA_PULLBACK."
            elif best_strat == "FIBONACCI_GOLDEN_OTE":
                daily_regime = "PULLBACK_SWING"
                req_align = True
                sl_buf = 0.35
                max_pos = 2
                reason = f"Terdeteksi impulse valid & retracement dekat Golden Zone ({fibo_hits} pair) dengan ADX H1={avg_adx_h1:.1f}."
            elif best_strat == "LIQUIDITY_SWEEP_SMC":
                daily_regime = "VOLATILE_SMC"
                req_align = True
                sl_buf = 0.45
                max_pos = 1
                reason = f"Terdeteksi {fvg_hits} area FVG aktif pada sesi {session_name}. Gunakan buffer lebar (0.45x ATR) untuk menghindari stop hunt."
            elif best_strat == "ASIAN_RANGE_BREAKOUT":
                daily_regime = "BREAKOUT_EXPANSION"
                req_align = False
                sl_buf = 0.40
                max_pos = 1
                reason = f"Transisi pembukaan sesi London ({hour_wib:02d}:00 WIB) dengan ADX awal {avg_adx_m30:.1f}. Cocok berburu breakout kotak Asia."
            else:
                daily_regime = "RANGE_SIDEWAYS"
                req_align = False
                sl_buf = 0.40
                max_pos = 2
                reason = f"Market relatif sideways (ADX M30={avg_adx_m30:.1f}, ADX M5={avg_adx_m5:.1f}, Div={div_hits}). Mean-Reversion Divergence paling selektif."

        rec_pairs = aligned_pairs if (aligned_pairs and daily_regime == "TRENDING") else focus_pairs

        return {
            "ok": True,
            "source": "LOCAL QUANT ENGINE (Instan / Fallback)",
            "latency_ms": 5,
            "daily_regime": daily_regime,
            "recommended_strategy": rec_strategy,
            "recommended_pairs": rec_pairs[:2],
            "require_h1_m30": req_align,
            "sl_sr_buffer_atr": max(0.30, min(0.55, float(sl_buf))),
            "max_open_positions": max(1, min(2, int(max_pos))),
            "confidence": conf,
            "news_summary": news_summary_text[:360] if news_summary_text else "Tidak ada ringkasan berita luar (mode teknikal murni).",
            "reason": reason,
            "fallback_reason": "",
            "all_errors": [],
        }
