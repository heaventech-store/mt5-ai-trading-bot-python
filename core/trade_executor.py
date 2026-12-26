import math
from typing import Tuple, Optional, Dict, Any, List
import MetaTrader5 as mt5

from config import MAGIC_NUMBER, ORDER_DEVIATION_POINTS, ORDER_COMMENT_PREFIX


class TradeExecutor:
    """Eksekutor order MT5 lengkap: Market Order, Hybrid Sniper Limit, Cancel, Close, dan Modify SL/TP."""

    def __init__(self, magic: int = MAGIC_NUMBER, deviation: int = ORDER_DEVIATION_POINTS):
        self.magic = magic
        self.deviation = deviation
        self._cached_fill_mode: Dict[str, int] = {}

    def _get_filling_modes(self, symbol: str, symbol_info) -> List[int]:
        modes: List[int] = []
        if symbol in self._cached_fill_mode:
            modes.append(self._cached_fill_mode[symbol])
        fm = int(getattr(symbol_info, "filling_mode", 0) or 0)
        if fm & 2:
            modes.append(mt5.ORDER_FILLING_IOC)
        if fm & 1:
            modes.append(mt5.ORDER_FILLING_FOK)
        modes.append(mt5.ORDER_FILLING_RETURN)
        for fallback in (mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_RETURN):
            if fallback not in modes:
                modes.append(fallback)
        return modes

    @staticmethod
    def _normalize_volume(volume: float, symbol_info) -> float:
        vol_min = float(getattr(symbol_info, "volume_min", 0.01) or 0.01)
        vol_max = float(getattr(symbol_info, "volume_max", 100.0) or 100.0)
        vol_step = float(getattr(symbol_info, "volume_step", 0.01) or 0.01)
        norm = round(math.floor(volume / vol_step) * vol_step, 4)
        return max(vol_min, min(vol_max, norm))

    def _preflight_guard(self, demo_only: bool) -> Tuple[bool, str]:
        term = mt5.terminal_info()
        acc = mt5.account_info()
        if term is None or acc is None:
            return False, "MT5 tidak terhubung."
        if demo_only and getattr(acc, "trade_mode", None) != mt5.ACCOUNT_TRADE_MODE_DEMO:
            return False, "BLOCKED: DEMO_ONLY aktif — order ditolak pada akun NON-DEMO!"
        if not getattr(term, "trade_allowed", False):
            return False, "Tombol 'Algo Trading' di terminal MT5 belum aktif (masih merah)."
        if not getattr(acc, "trade_allowed", False):
            return False, "Trading tidak diizinkan pada akun MT5 ini."
        return True, "OK"

    def execute_market_order(self, risk_plan, demo_only: bool = True, comment: str = "") -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        ok_guard, guard_msg = self._preflight_guard(demo_only=demo_only)
        if not ok_guard:
            return False, guard_msg, None
        if not risk_plan or not risk_plan.approved:
            return False, "RiskPlan tidak disetujui; order dibatalkan.", None

        symbol = risk_plan.broker_symbol
        action = risk_plan.action.upper()
        if action not in ("BUY", "SELL"):
            return False, f"Arah order tidak valid: {action}", None

        symbol_info = mt5.symbol_info(symbol)
        tick = mt5.symbol_info_tick(symbol)
        if symbol_info is None or tick is None:
            return False, f"Gagal membaca quote/info simbol {symbol}.", None

        digits = int(symbol_info.digits)
        point = float(symbol_info.point or 0.01)
        stops_level = int(getattr(symbol_info, "trade_stops_level", 0) or 0)
        min_stop_dist = max((stops_level + 5) * point, 25 * point)

        live_price = float(tick.ask if action == "BUY" else tick.bid)
        sl_dist = max(float(risk_plan.sl_distance), min_stop_dist)
        tp_dist = max(float(risk_plan.tp_distance), min_stop_dist)
        order_type = mt5.ORDER_TYPE_BUY if action == "BUY" else mt5.ORDER_TYPE_SELL
        sl = round(live_price - sl_dist, digits) if action == "BUY" else round(live_price + sl_dist, digits)
        tp = round(live_price + tp_dist, digits) if action == "BUY" else round(live_price - tp_dist, digits)
        if sl <= 0 or tp <= 0:
            return False, "Stop Loss atau Take Profit tidak valid (<= 0).", None

        volume = self._normalize_volume(float(risk_plan.lot_size), symbol_info)
        order_tag = (comment or f"{ORDER_COMMENT_PREFIX}_{risk_plan.base_pair}")[:31]
        last_err = "Gagal mengeksekusi order."

        for fill_mode in self._get_filling_modes(symbol, symbol_info):
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": symbol,
                "volume": volume,
                "type": order_type,
                "price": round(live_price, digits),
                "sl": sl,
                "tp": tp,
                "deviation": self.deviation,
                "magic": self.magic,
                "comment": order_tag,
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": fill_mode,
            }
            result = mt5.order_send(request)
            if result is None:
                return False, f"mt5.order_send error: {mt5.last_error()}", None
            if result.retcode == mt5.TRADE_RETCODE_INVALID_FILL:
                last_err = f"Filling mode {fill_mode} tidak didukung, mencoba mode lain..."
                continue
            if result.retcode in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_DONE_PARTIAL):
                self._cached_fill_mode[symbol] = fill_mode
                exec_price = float(result.price) if result.price else round(live_price, digits)
                ticket = int(result.order)
                pos_list = mt5.positions_get(symbol=symbol)
                if pos_list:
                    bot_pos = [p for p in pos_list if int(p.magic) == self.magic]
                    if bot_pos:
                        ticket = int(sorted(bot_pos, key=lambda x: x.time, reverse=True)[0].ticket)
                details = {
                    "ticket": ticket, "order_id": int(result.order), "deal_id": int(result.deal),
                    "base_pair": risk_plan.base_pair, "symbol": symbol, "direction": action,
                    "lot_size": volume, "entry_price": exec_price, "stop_loss": sl, "take_profit": tp,
                }
                return True, f"[ZAMAN QUANT AI v10.0] ORDER BERHASIL: {action} {volume:.2f} lot {symbol} @ {exec_price:.{digits}f} (SL={sl:.{digits}f}, TP={tp:.{digits}f}) | #{ticket}", details
            last_err = f"Order ditolak broker (retcode={result.retcode}): {result.comment}"
            return False, last_err, None
        return False, last_err, None

    def execute_hybrid_sniper_order(
        self,
        risk_plan,
        signal_price: float,
        ema9_m1: float = 0.0,
        demo_only: bool = True,
        comment: str = "",
        hybrid_limit_enabled: bool = False,
        instant_max_ratio: float = 0.50,
        max_chase_ratio: float = 1.20,
        limit_expiry_sec: int = 120,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        ok_guard, guard_msg = self._preflight_guard(demo_only=demo_only)
        if not ok_guard:
            return False, guard_msg, None
        if not risk_plan or not risk_plan.approved:
            return False, "RiskPlan tidak disetujui; eksekusi dibatalkan.", None

        symbol = risk_plan.broker_symbol
        action = risk_plan.action.upper()
        symbol_info = mt5.symbol_info(symbol)
        tick = mt5.symbol_info_tick(symbol)
        if symbol_info is None or tick is None:
            return False, f"Gagal membaca quote/info simbol {symbol}.", None

        digits = int(symbol_info.digits)
        point = float(symbol_info.point or 0.01)
        stops_level = int(getattr(symbol_info, "trade_stops_level", 0) or 0)
        min_stop_dist = max((stops_level + 5) * point, 25 * point)
        live_price = float(tick.ask if action == "BUY" else tick.bid)
        ref_signal = float(signal_price) if signal_price and signal_price > 0 else live_price
        sl_dist = max(float(risk_plan.sl_distance), min_stop_dist)
        tp_dist = max(float(risk_plan.tp_distance), min_stop_dist)

        drift = (live_price - ref_signal) if action == "BUY" else (ref_signal - live_price)
        drift_pts = drift / point
        drift_ratio = drift / sl_dist if sl_dist > 0 else 0.0

        if drift_ratio > max_chase_ratio:
            return False, f"[MAX-CHASE GUARD] Order {action} {symbol} batal: harga lari {drift_pts:+.1f} pts ({drift_ratio*100:.0f}% SL).", None

        if (not hybrid_limit_enabled) or drift_ratio <= instant_max_ratio:
            ok_mkt, mkt_msg, mkt_details = self.execute_market_order(risk_plan=risk_plan, demo_only=demo_only, comment=comment)
            if ok_mkt and mkt_details:
                slip_pts = ((float(mkt_details["entry_price"]) - ref_signal) if action == "BUY" else (ref_signal - float(mkt_details["entry_price"]))) / point
                mkt_details["exec_type"] = "MARKET"
                mkt_details["slippage_pts"] = round(slip_pts, 1)
                step_msg = (
                    f"[TERISI] #{mkt_details['ticket']} {action} {mkt_details['lot_size']:.2f} lot "
                    f"{symbol} @ {float(mkt_details['entry_price']):.{digits}f} (Slip: {slip_pts:+.1f} pts) | "
                    f"SL: {mkt_details['stop_loss']:.{digits}f} | TP: {mkt_details['take_profit']:.{digits}f}"
                )
                return True, step_msg, mkt_details
            return False, mkt_msg, None

        if action == "BUY":
            target_limit = round((ref_signal + live_price) / 2.0, digits)
            if ema9_m1 > 0 and ref_signal <= ema9_m1 < live_price:
                target_limit = round(ema9_m1, digits)
            limit_price = min(target_limit, round(live_price - min_stop_dist, digits))
            if (live_price - limit_price) > sl_dist * 0.75:
                return self.execute_market_order(risk_plan=risk_plan, demo_only=demo_only, comment=comment)
            pend_type, sl, tp = mt5.ORDER_TYPE_BUY_LIMIT, round(limit_price - sl_dist, digits), round(limit_price + tp_dist, digits)
        else:
            target_limit = round((ref_signal + live_price) / 2.0, digits)
            if ema9_m1 > 0 and live_price < ema9_m1 <= ref_signal:
                target_limit = round(ema9_m1, digits)
            limit_price = max(target_limit, round(live_price + min_stop_dist, digits))
            if (limit_price - live_price) > sl_dist * 0.75:
                return self.execute_market_order(risk_plan=risk_plan, demo_only=demo_only, comment=comment)
            pend_type, sl, tp = mt5.ORDER_TYPE_SELL_LIMIT, round(limit_price + sl_dist, digits), round(limit_price - tp_dist, digits)

        volume = self._normalize_volume(float(risk_plan.lot_size), symbol_info)
        res = mt5.order_send({
            "action": mt5.TRADE_ACTION_PENDING, "symbol": symbol, "volume": volume, "type": pend_type,
            "price": limit_price, "sl": sl, "tp": tp, "deviation": self.deviation, "magic": self.magic,
            "comment": (comment or f"{ORDER_COMMENT_PREFIX}_LMT_{risk_plan.base_pair}")[:31],
            "type_time": mt5.ORDER_TIME_GTC,
        })
        if res is None:
            return False, f"Gagal limit order: {mt5.last_error()}", None
        if res.retcode in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED):
            tid = int(res.order)
            details = {
                "ticket": tid, "order_id": tid, "deal_id": 0, "base_pair": risk_plan.base_pair,
                "symbol": symbol, "direction": action, "lot_size": volume, "entry_price": limit_price,
                "stop_loss": sl, "take_profit": tp, "exec_type": "PENDING_LIMIT", "expiry_sec": limit_expiry_sec,
            }
            return True, f"[LIMIT ORDER] #{tid} {action}_LIMIT {volume:.2f} lot {symbol} @ {limit_price:.{digits}f}", details
        return False, f"Pending Limit ditolak (retcode={res.retcode}): {res.comment}", None

    def cancel_pending_order(self, order_ticket: int, demo_only: bool = True) -> Tuple[bool, str]:
        ok_guard, guard_msg = self._preflight_guard(demo_only=demo_only)
        if not ok_guard:
            return False, guard_msg
        res = mt5.order_send({"action": mt5.TRADE_ACTION_REMOVE, "order": int(order_ticket)})
        if res is not None and res.retcode == mt5.TRADE_RETCODE_DONE:
            return True, f"Pending Limit #{order_ticket} dibatalkan (kedaluwarsa)."
        return False, f"Gagal membatalkan Pending #{order_ticket}."

    def close_position(self, position, demo_only: bool = True, reason: str = "CLOSE") -> Tuple[bool, str]:
        ok_guard, guard_msg = self._preflight_guard(demo_only=demo_only)
        if not ok_guard:
            return False, guard_msg
        symbol = position.symbol
        symbol_info = mt5.symbol_info(symbol)
        tick = mt5.symbol_info_tick(symbol)
        if symbol_info is None or tick is None:
            return False, f"Gagal membaca harga live untuk menutup #{position.ticket}."
        digits = int(symbol_info.digits)
        is_buy = (position.type == mt5.POSITION_TYPE_BUY)
        close_type = mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY
        close_price = float(tick.bid if is_buy else tick.ask)
        last_err = f"Gagal menutup posisi #{position.ticket}."

        for fill_mode in self._get_filling_modes(symbol, symbol_info):
            res = mt5.order_send({
                "action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "position": int(position.ticket),
                "volume": float(position.volume), "type": close_type, "price": round(close_price, digits),
                "deviation": self.deviation, "magic": int(position.magic) if position.magic else self.magic,
                "comment": f"{ORDER_COMMENT_PREFIX}_{reason}"[:31],
                "type_time": mt5.ORDER_TIME_GTC, "type_filling": fill_mode,
            })
            if res is None:
                return False, f"Error menutup #{position.ticket}: {mt5.last_error()}"
            if res.retcode == mt5.TRADE_RETCODE_INVALID_FILL:
                continue
            if res.retcode in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_DONE_PARTIAL):
                self._cached_fill_mode[symbol] = fill_mode
                return True, f"Posisi #{position.ticket} ({symbol} {position.volume:.2f} lot) ditutup @ {close_price:.{digits}f} [{reason}]."
            last_err = f"Gagal tutup #{position.ticket} (retcode={res.retcode}): {res.comment}"
            return False, last_err
        return False, last_err

    def close_all_bot_positions(self, demo_only: bool = True, include_manual: bool = False) -> Tuple[int, List[str]]:
        positions = mt5.positions_get()
        if not positions:
            return 0, []
        closed = 0
        messages: List[str] = []
        for pos in positions:
            if not include_manual and int(getattr(pos, "magic", 0)) != self.magic:
                continue
            ok, msg = self.close_position(pos, demo_only=demo_only, reason="EMERGENCY")
            if ok:
                closed += 1
            messages.append(msg)
        return closed, messages

    def modify_position_sl(self, position, new_sl: float, demo_only: bool = True) -> Tuple[bool, str]:
        ok_guard, guard_msg = self._preflight_guard(demo_only=demo_only)
        if not ok_guard:
            return False, guard_msg
        symbol_info = mt5.symbol_info(position.symbol)
        if symbol_info is None:
            return False, "Symbol info tidak ditemukan."
        digits = int(symbol_info.digits)
        res = mt5.order_send({
            "action": mt5.TRADE_ACTION_SLTP, "symbol": position.symbol, "position": int(position.ticket),
            "sl": round(float(new_sl), digits), "tp": round(float(position.tp), digits) if position.tp else 0.0,
            "magic": int(position.magic),
        })
        if res is None:
            return False, f"Gagal geser SL #{position.ticket}: {mt5.last_error()}"
        if res.retcode == mt5.TRADE_RETCODE_DONE:
            return True, f"SL {position.symbol} #{position.ticket} digeser ke {new_sl:.{digits}f}."
        return False, f"Modifikasi SL #{position.ticket} ditolak (code={res.retcode}): {res.comment}"
