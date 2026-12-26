from dataclasses import dataclass, field
import math
from typing import List, Optional, Tuple


@dataclass
class RiskPlan:
    approved: bool
    base_pair: str
    broker_symbol: str
    action: str
    lot_size: float
    entry_price: float
    stop_loss: float
    take_profit: float
    sl_distance: float
    tp_distance: float
    risk_reward: float
    planned_risk_usd: float
    actual_risk_usd: float
    actual_risk_pct: float
    sl_mode_label: str = "ATR"
    blocks: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class RiskManager:
    """
    Guard risiko deterministik v10.0:
    - Target Profit Harian & Batas Rugi Harian
    - Red-Folder News Guard
    - Filter Korelasi USD Multi-Pair
    - SL Anti-Stop Hunt (Swing High/Low M5 + Buffer ATR + Spread Guard)
    - Dukungan custom SL/TP dari Fibonacci Golden OTE & Mean Reversion
    """

    @staticmethod
    def get_usd_bias(base_pair: str, direction: str) -> int:
        pair = base_pair.upper()
        d = direction.upper()
        if d not in ("BUY", "SELL"):
            return 0
        if pair in ("XAUUSD", "EURUSD", "GBPUSD", "BTCUSD", "ETHUSD"):
            return -1 if d == "BUY" else 1
        if pair == "USDJPY":
            return 1 if d == "BUY" else -1
        return 0

    def evaluate_trade_plan(
        self,
        base_pair: str,
        broker_symbol: str,
        action: str,
        is_demo_account: bool,
        demo_only: bool,
        demo_trial_unlimited: bool,
        enable_risk_guard: bool,
        enable_correlation_filter: bool,
        enable_daily_profit_target: bool,
        daily_profit_target_pct: float,
        enable_daily_loss_limit: bool,
        equity: float,
        free_margin: float,
        bid: float,
        ask: float,
        spread_points: float,
        max_spread_points: float,
        atr_m5: float,
        atr_m5_points: float,
        min_atr_points: float,
        max_atr_points: float,
        symbol_info,
        open_bot_positions: list,
        max_open_positions: int,
        trades_today: int,
        max_trades_per_day: int,
        daily_pnl_usd: float,
        max_daily_loss_pct: float,
        risk_per_trade_pct: float,
        min_risk_reward: float,
        sl_atr_multiplier: float,
        min_gemini_confidence: int,
        gemini_result: Optional[dict] = None,
        algo_trading_allowed: bool = True,
        session_allowed: bool = True,
        session_reason: str = "",
        reverse_symbol_map: Optional[dict] = None,
        whipsaw_cooldown_sec: int = 0,
        enable_anti_stop_hunt_sl: bool = True,
        sl_sr_buffer_atr: float = 0.40,
        swing_high_m5: float = 0.0,
        swing_low_m5: float = 0.0,
        news_blocked: bool = False,
        news_block_reason: str = "",
        custom_sl_price: float = 0.0,
        custom_tp_price: float = 0.0,
        allow_auto_on_ai_unavailable: bool = False,
    ) -> RiskPlan:
        blocks: List[str] = []
        warnings: List[str] = []

        action = (action or "WAIT").upper()
        if action not in ("BUY", "SELL"):
            blocks.append("Tidak ada sinyal entry (keputusan WAIT).")

        if demo_only and not is_demo_account:
            blocks.append("DEMO_ONLY aktif: akun terdeteksi BUKAN Demo (ubah di Settings jika siap Real).")

        if not algo_trading_allowed:
            blocks.append("Tombol 'Algo Trading' di MT5 belum aktif (masih merah).")

        if not session_allowed:
            blocks.append(session_reason or "Di luar jam sesi trading aktif.")

        if news_blocked:
            blocks.append(news_block_reason or "Red-Folder News Guard sedang menahan entry baru.")

        if equity <= 0:
            blocks.append("Equity akun tidak valid (<= 0).")

        if enable_daily_profit_target and daily_profit_target_pct > 0 and equity > 0:
            target_usd = equity * (daily_profit_target_pct / 100.0)
            if daily_pnl_usd >= target_usd:
                blocks.append(f"Target profit harian tercapai ({daily_pnl_usd:+.2f} >= +{target_usd:.2f}).")

        is_trial_open = (is_demo_account and demo_trial_unlimited)

        if enable_daily_loss_limit and not is_trial_open:
            max_daily_loss_usd = equity * (max_daily_loss_pct / 100.0)
            if daily_pnl_usd <= -max_daily_loss_usd and max_daily_loss_usd > 0:
                blocks.append(f"Batas kerugian harian tercapai ({daily_pnl_usd:+.2f} <= -{max_daily_loss_usd:.2f}).")

        if len(open_bot_positions) >= max_open_positions:
            blocks.append(f"Maksimal posisi aktif tercapai ({len(open_bot_positions)}/{max_open_positions}).")

        if not is_trial_open and max_trades_per_day > 0 and trades_today >= max_trades_per_day:
            blocks.append(f"Maksimal transaksi harian tercapai ({trades_today}/{max_trades_per_day}).")

        new_usd_bias = self.get_usd_bias(base_pair, action)
        for pos in open_bot_positions:
            pos_sym = getattr(pos, "symbol", "")
            pos_base = (reverse_symbol_map or {}).get(pos_sym, pos_sym)
            if pos_base.upper() == base_pair.upper():
                blocks.append(f"Sudah ada posisi aktif pada {base_pair} (No Grid/Averaging/Hedging).")
            elif enable_correlation_filter and action in ("BUY", "SELL") and new_usd_bias != 0:
                pos_dir = "BUY" if getattr(pos, "type", 0) == 0 else "SELL"
                if self.get_usd_bias(pos_base, pos_dir) == new_usd_bias:
                    blocks.append(f"Filter Korelasi USD: posisi {pos_dir} {pos_base} sudah aktif searah USD.")

        if enable_risk_guard:
            if whipsaw_cooldown_sec > 0:
                mins = max(1, math.ceil(whipsaw_cooldown_sec / 60))
                blocks.append(f"Anti-Whipsaw Cooldown aktif pada {base_pair} (~{mins} menit tersisa).")
            if spread_points > max_spread_points:
                blocks.append(f"Spread terlalu lebar ({spread_points:.1f} > maks {max_spread_points:.1f} pts).")
            if atr_m5_points < min_atr_points:
                blocks.append(f"Volatilitas terlalu sepi (ATR M5 {atr_m5_points:.1f} < min {min_atr_points:.1f} pts).")
            elif atr_m5_points > max_atr_points:
                blocks.append(f"Volatilitas ekstrem (ATR M5 {atr_m5_points:.1f} > maks {max_atr_points:.1f} pts).")
        else:
            warnings.append("Risk Guard Filter OFF (Mode Uji Sinyal Bebas).")

        if gemini_result is not None:
            ai_decision = str(gemini_result.get("decision", "WAIT")).upper()
            ai_conf = int(gemini_result.get("confidence", 0))
            ai_warn = str(gemini_result.get("risk_warning", "HIGH_RISK")).upper()
            if not gemini_result.get("ok", False):
                if allow_auto_on_ai_unavailable:
                    warnings.append("Server Gemini sedang 503/timeout; bypass diaktifkan oleh pengguna.")
                else:
                    blocks.append("Gemini AI tidak merespons valid; eksekusi ditahan demi keamanan.")
            else:
                if action in ("BUY", "SELL") and ai_decision != action:
                    blocks.append(f"Gemini AI tidak menyetujui sinyal lokal (AI={ai_decision} vs Lokal={action}).")
                if ai_conf < min_gemini_confidence:
                    blocks.append(f"Confidence Gemini ({ai_conf}%) di bawah ambang minimum ({min_gemini_confidence}%).")
                if ai_warn == "HIGH_RISK":
                    blocks.append("Gemini AI memberikan peringatan HIGH_RISK.")
                elif ai_warn == "CAUTION":
                    warnings.append("Gemini AI memberikan catatan CAUTION.")

        digits = int(getattr(symbol_info, "digits", 2)) if symbol_info else 2
        point = float(getattr(symbol_info, "point", 0.01) or 0.01) if symbol_info else 0.01
        stops_level = int(getattr(symbol_info, "trade_stops_level", 0) or 0) if symbol_info else 0
        min_spread_guard_dist = (spread_points * 2.5) * point
        min_stop_dist = max((stops_level + 5) * point, 25 * point, min_spread_guard_dist)

        entry_price = ask if action == "BUY" else bid
        base_atr_sl_dist = max(atr_m5 * sl_atr_multiplier, min_stop_dist)
        sr_buffer = atr_m5 * max(0.0, sl_sr_buffer_atr)

        sl_mode_label = f"ATR {sl_atr_multiplier:.2f}x"
        sl_distance = base_atr_sl_dist
        if action == "BUY" and custom_sl_price > 0 and custom_sl_price < entry_price:
            sl_distance = max(entry_price - custom_sl_price, min_stop_dist)
            sl_mode_label = "STRUCTURAL_BUY (Custom+Guard)"
        elif action == "SELL" and custom_sl_price > 0 and custom_sl_price > entry_price:
            sl_distance = max(custom_sl_price - entry_price, min_stop_dist)
            sl_mode_label = "STRUCTURAL_SELL (Custom+Guard)"
        elif enable_anti_stop_hunt_sl:
            cap_dist = max(base_atr_sl_dist * 2.1, min_stop_dist * 1.5)
            if action == "BUY" and swing_low_m5 > 0 and swing_low_m5 < entry_price:
                sl_distance = min(max(base_atr_sl_dist, (entry_price - swing_low_m5) + sr_buffer, min_stop_dist), cap_dist)
                sl_mode_label = f"ANTI-STOP HUNT (SwingL+{sl_sr_buffer_atr:.2f}xATR)"
            elif action == "SELL" and swing_high_m5 > 0 and swing_high_m5 > entry_price:
                sl_distance = min(max(base_atr_sl_dist, (swing_high_m5 - entry_price) + sr_buffer, min_stop_dist), cap_dist)
                sl_mode_label = f"ANTI-STOP HUNT (SwingH+{sl_sr_buffer_atr:.2f}xATR)"
            else:
                sl_distance = base_atr_sl_dist + sr_buffer
                sl_mode_label = f"ANTI-STOP HUNT (ATR+{sl_sr_buffer_atr:.2f}xBuf)"

        tp_distance = sl_distance * min_risk_reward
        if action == "BUY" and custom_tp_price > entry_price:
            cand_tp = custom_tp_price - entry_price
            if cand_tp >= sl_distance * max(1.15, min_risk_reward * 0.75):
                tp_distance = cand_tp
        elif action == "SELL" and 0 < custom_tp_price < entry_price:
            cand_tp = entry_price - custom_tp_price
            if cand_tp >= sl_distance * max(1.15, min_risk_reward * 0.75):
                tp_distance = cand_tp

        rr_actual = round(tp_distance / sl_distance, 2) if sl_distance > 0 else min_risk_reward
        if action == "BUY":
            stop_loss = round(entry_price - sl_distance, digits)
            take_profit = round(entry_price + tp_distance, digits)
        elif action == "SELL":
            stop_loss = round(entry_price + sl_distance, digits)
            take_profit = round(entry_price - tp_distance, digits)
        else:
            stop_loss, take_profit = 0.0, 0.0

        planned_risk_usd = max(0.0, equity * (risk_per_trade_pct / 100.0))
        lot_size, actual_risk_usd, lot_block, lot_warn = self._calculate_lot(planned_risk_usd, sl_distance, symbol_info)
        if lot_block:
            blocks.append(lot_block)
        if lot_warn:
            warnings.append(lot_warn)

        actual_risk_pct = (actual_risk_usd / equity * 100.0) if equity > 0 else 0.0
        if free_margin <= 0:
            blocks.append("Free margin tidak mencukupi.")
        elif enable_risk_guard and actual_risk_usd > planned_risk_usd * 1.8 and planned_risk_usd > 0:
            blocks.append(
                f"Lot minimum ({lot_size:.2f}) menghasilkan risiko {actual_risk_usd:.2f} "
                f"({actual_risk_pct:.2f}%), melebihi toleransi target {planned_risk_usd:.2f}."
            )

        approved = len(blocks) == 0 and action in ("BUY", "SELL") and lot_size > 0
        return RiskPlan(
            approved=approved,
            base_pair=base_pair,
            broker_symbol=broker_symbol,
            action=action,
            lot_size=lot_size,
            entry_price=round(entry_price, digits),
            stop_loss=stop_loss,
            take_profit=take_profit,
            sl_distance=round(sl_distance, digits),
            tp_distance=round(tp_distance, digits),
            risk_reward=rr_actual,
            planned_risk_usd=round(planned_risk_usd, 2),
            actual_risk_usd=round(actual_risk_usd, 2),
            actual_risk_pct=round(actual_risk_pct, 3),
            sl_mode_label=sl_mode_label,
            blocks=blocks,
            warnings=warnings,
        )

    @staticmethod
    def _calculate_lot(planned_risk_usd: float, sl_distance: float, symbol_info) -> Tuple[float, float, Optional[str], Optional[str]]:
        if symbol_info is None or sl_distance <= 0:
            return 0.0, 0.0, "Spesifikasi simbol broker tidak tersedia untuk hitung lot.", None
        tick_size = float(getattr(symbol_info, "trade_tick_size", 0.0) or 0.0)
        tick_value = float(getattr(symbol_info, "trade_tick_value", 0.0) or 0.0)
        contract_size = float(getattr(symbol_info, "trade_contract_size", 100.0) or 100.0)
        vol_min = float(getattr(symbol_info, "volume_min", 0.01) or 0.01)
        vol_max = float(getattr(symbol_info, "volume_max", 100.0) or 100.0)
        vol_step = float(getattr(symbol_info, "volume_step", 0.01) or 0.01)

        loss_per_lot = ((sl_distance / tick_size) * tick_value) if (tick_size > 0 and tick_value > 0) else (sl_distance * contract_size)
        if loss_per_lot <= 0:
            return 0.0, 0.0, "Nilai kerugian per lot tidak valid.", None

        raw_lot = planned_risk_usd / loss_per_lot
        lot = round(math.floor(raw_lot / vol_step) * vol_step, 4)
        warn = None
        if lot < vol_min:
            lot = vol_min
            warn = f"Lot disesuaikan ke volume_min broker ({vol_min:.2f})."
        elif lot > vol_max:
            lot = vol_max
            warn = f"Lot dibatasi ke volume_max broker ({vol_max:.2f})."
        return lot, lot * loss_per_lot, None, warn
