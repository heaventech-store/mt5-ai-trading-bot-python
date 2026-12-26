from datetime import datetime, timedelta
import time
from typing import Dict, Any, List, Optional
import MetaTrader5 as mt5

from config import MAGIC_NUMBER


class TradeMonitor:
    """Memantau posisi aktif, sinkronisasi riwayat MT5 -> SQLite, Smart Reversal, dan Trailing Stop."""

    def __init__(self, db_manager, magic: int = MAGIC_NUMBER):
        self.db = db_manager
        self.magic = magic
        self._initial_risk_map: Dict[int, float] = {}
        self._missing_cycles: Dict[int, int] = {}
        self.pending_expiries: Dict[int, float] = {}
        self.reversal_watch: Dict[str, Dict[str, Any]] = {}
        self.whipsaw_until: Dict[str, float] = {}

    def register_pending_order(self, order_ticket: int, expiry_sec: int = 120):
        self.pending_expiries[int(order_ticket)] = time.time() + max(30, int(expiry_sec))

    def cleanup_expired_pending_orders(self, executor, demo_only: bool = True) -> List[str]:
        if not self.pending_expiries:
            return []
        active_orders = {int(o.ticket) for o in (mt5.orders_get() or []) if int(getattr(o, "magic", 0)) == self.magic}
        now_ts = time.time()
        logs: List[str] = []
        for ticket, exp_ts in list(self.pending_expiries.items()):
            if ticket not in active_orders:
                self.pending_expiries.pop(ticket, None)
                continue
            if now_ts >= exp_ts:
                self.pending_expiries.pop(ticket, None)
                ok, msg = executor.cancel_pending_order(ticket, demo_only=demo_only)
                if ok:
                    logs.append(f"[SNIPER LIMIT] {msg}")
        return logs

    def get_reversal_watch(self, base_pair: str) -> Optional[Dict[str, Any]]:
        item = self.reversal_watch.get(base_pair.upper())
        if not item:
            return None
        if time.time() > item["expires_ts"]:
            self.reversal_watch.pop(base_pair.upper(), None)
            return None
        return item

    def clear_reversal_watch(self, base_pair: str):
        self.reversal_watch.pop(base_pair.upper(), None)

    def get_whipsaw_remaining_sec(self, base_pair: str) -> int:
        until_ts = self.whipsaw_until.get(base_pair.upper(), 0.0)
        rem = int(until_ts - time.time())
        if rem <= 0:
            self.whipsaw_until.pop(base_pair.upper(), None)
            return 0
        return rem

    def sync_mt5_history_to_db(self, reverse_map: Optional[dict] = None, days: int = 90) -> int:
        now = datetime.now()
        deals = mt5.history_deals_get(now - timedelta(days=days), now + timedelta(hours=12))
        if not deals:
            return 0

        by_pos: Dict[int, List[Any]] = {}
        for d in deals:
            if int(getattr(d, "magic", 0)) != self.magic:
                continue
            pid = int(getattr(d, "position_id", 0))
            if pid > 0:
                by_pos.setdefault(pid, []).append(d)

        imported = 0
        for pid, pdeals in by_pos.items():
            ins = [d for d in pdeals if d.entry == mt5.DEAL_ENTRY_IN]
            outs = [d for d in pdeals if d.entry in (mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_OUT_BY)]
            if not ins or not outs:
                continue
            first_in = sorted(ins, key=lambda x: x.time)[0]
            last_out = sorted(outs, key=lambda x: x.time)[-1]
            sym = first_in.symbol
            base_pair = (reverse_map or {}).get(sym, sym)
            direction = "BUY" if first_in.type == mt5.DEAL_TYPE_BUY else "SELL"
            total_pnl = sum(float(d.profit) + float(d.swap) + float(d.commission) for d in outs)
            status = "CLOSED_PROFIT" if total_pnl >= 0 else "CLOSED_LOSS"
            inserted = self.db.insert_historical_trade(
                opened_at=datetime.fromtimestamp(first_in.time).strftime("%Y-%m-%d %H:%M:%S"),
                closed_at=datetime.fromtimestamp(last_out.time).strftime("%Y-%m-%d %H:%M:%S"),
                ticket=pid, base_pair=base_pair, symbol=sym, direction=direction,
                lot_size=float(first_in.volume), entry_price=float(first_in.price),
                close_price=float(last_out.price), profit_usd=round(total_pnl, 2),
                status=status, note=str(first_in.comment or "Synced from MT5 History"),
                strategy_used="LEGACY_SYNC",
            )
            if inserted:
                imported += 1
        return imported

    def get_daily_stats(self) -> Dict[str, Any]:
        now = datetime.now()
        start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        deals = mt5.history_deals_get(start_of_day - timedelta(hours=6), now + timedelta(hours=12))
        trades_today = 0
        realized_pnl = 0.0
        if deals:
            for d in deals:
                if int(getattr(d, "magic", 0)) != self.magic:
                    continue
                if datetime.fromtimestamp(d.time).date() != now.date():
                    continue
                if d.entry == mt5.DEAL_ENTRY_IN:
                    trades_today += 1
                elif d.entry in (mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_OUT_BY):
                    realized_pnl += float(d.profit) + float(d.swap) + float(d.commission)

        positions = mt5.positions_get() or []
        bot_positions = [p for p in positions if int(getattr(p, "magic", 0)) == self.magic]
        pending_orders = mt5.orders_get() or []
        bot_pending = [o for o in pending_orders if int(getattr(o, "magic", 0)) == self.magic]
        floating_pnl = sum(float(p.profit) + float(p.swap) for p in bot_positions)
        return {
            "trades_today": trades_today,
            "realized_pnl": round(realized_pnl, 2),
            "floating_pnl": round(floating_pnl, 2),
            "daily_total_pnl": round(realized_pnl + floating_pnl, 2),
            "bot_open_count": len(bot_positions) + len(bot_pending),
            "bot_pending_count": len(bot_pending),
            "all_open_count": len(positions),
            "bot_positions": bot_positions,
            "all_positions": list(positions),
        }

    def sync_closed_trades(self, smart_reversal_enabled: bool = False, reversal_watch_minutes: int = 15, whipsaw_cooldown_minutes: int = 20) -> List[str]:
        open_records = self.db.get_open_trades()
        if not open_records:
            return []
        active_tickets = {int(p.ticket) for p in (mt5.positions_get() or [])}
        active_pending = {int(o.ticket) for o in (mt5.orders_get() or [])}
        now = datetime.now()
        deals = mt5.history_deals_get(now - timedelta(days=3), now + timedelta(hours=12)) or []
        logs: List[str] = []

        for rec in open_records:
            ticket = int(rec["ticket"])
            if ticket in active_tickets or ticket in active_pending:
                continue
            base_pair = str(rec.get("base_pair") or rec.get("symbol") or "").upper()
            direction = str(rec.get("direction") or "").upper()
            was_rev = ("[SMART_REVERSAL]" in str(rec.get("note") or ""))
            closing_deals = [d for d in deals if int(getattr(d, "position_id", 0)) == ticket and d.entry in (mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_OUT_BY)]
            if closing_deals:
                self._missing_cycles.pop(ticket, None)
                last_deal = sorted(closing_deals, key=lambda x: x.time)[-1]
                total_profit = sum(float(d.profit) + float(d.swap) + float(d.commission) for d in closing_deals)
                status = "CLOSED_PROFIT" if total_profit >= 0 else "CLOSED_LOSS"
                self.db.close_trade_record(ticket, float(last_deal.price), round(total_profit, 2), status, last_deal.comment or "Closed by MT5")
                logs.append(f"Trade {rec['symbol']} #{ticket} selesai ({status}): P/L {total_profit:+.2f}")
                if total_profit < 0 and direction in ("BUY", "SELL"):
                    if was_rev:
                        self.reversal_watch.pop(base_pair, None)
                        self.whipsaw_until[base_pair] = time.time() + (whipsaw_cooldown_minutes * 60)
                        logs.append(f"[ANTI-WHIPSAW] Reversal {base_pair} #{ticket} SL. Jeda {whipsaw_cooldown_minutes} menit.")
                    elif smart_reversal_enabled:
                        opp = "SELL" if direction == "BUY" else "BUY"
                        self.reversal_watch[base_pair] = {"target_dir": opp, "expires_ts": time.time() + (reversal_watch_minutes * 60), "from_ticket": ticket}
                        logs.append(f"[SMART REVERSAL WATCH] {base_pair} #{ticket} SL. Pantau {opp} {reversal_watch_minutes} menit.")
                elif total_profit >= 0:
                    self.reversal_watch.pop(base_pair, None)
                self._initial_risk_map.pop(ticket, None)
            else:
                misses = self._missing_cycles.get(ticket, 0) + 1
                self._missing_cycles[ticket] = misses
                if misses >= 3:
                    self._missing_cycles.pop(ticket, None)
                    self.db.close_trade_record(ticket, 0.0, 0.0, "CLOSED", "Tidak lagi aktif di MT5")
                    logs.append(f"Trade {rec['symbol']} #{ticket} ditandai CLOSED (tidak lagi aktif di MT5).")
                    self._initial_risk_map.pop(ticket, None)
        return logs

    def manage_trailing_stop(self, atr_by_symbol: Dict[str, float], executor, demo_only: bool = True, enabled: bool = True, sl_atr_mult: float = 1.45, be_trigger_r: float = 0.80, trail_atr_mult: float = 1.30) -> List[str]:
        if not enabled:
            return []
        bot_positions = [p for p in (mt5.positions_get() or []) if int(getattr(p, "magic", 0)) == self.magic]
        if not bot_positions:
            return []
        logs: List[str] = []
        for pos in bot_positions:
            sym = pos.symbol
            atr_m5 = float(atr_by_symbol.get(sym, 0.0))
            if atr_m5 <= 0:
                continue
            s_info = mt5.symbol_info(sym)
            tick = mt5.symbol_info_tick(sym)
            if s_info is None or tick is None:
                continue
            digits = int(s_info.digits)
            point = float(s_info.point or 0.01)
            stops_level = int(getattr(s_info, "trade_stops_level", 0) or 0)
            min_stop = max((stops_level + 8) * point, 20 * point)
            min_step = max(12 * point, atr_m5 * 0.1)
            ticket = int(pos.ticket)
            entry, curr_sl = float(pos.price_open), float(pos.sl)
            is_buy = (pos.type == mt5.POSITION_TYPE_BUY)
            if ticket not in self._initial_risk_map:
                self._initial_risk_map[ticket] = max(abs(entry - curr_sl), min_stop) if curr_sl > 0 else max(atr_m5 * sl_atr_mult, min_stop)
            init_r = self._initial_risk_map[ticket]
            trail_d = max(atr_m5 * trail_atr_mult, min_stop)

            if is_buy:
                price = float(tick.bid)
                target_sl = None
                be_sl = round(entry + 5 * point, digits)
                if (price - entry) >= (init_r * be_trigger_r) and (curr_sl == 0 or curr_sl < be_sl) and (price - be_sl) >= min_stop:
                    target_sl = be_sl
                trailed = round(price - trail_d, digits)
                if trailed > entry and (price - trailed) >= min_stop and (target_sl is None or trailed > target_sl):
                    target_sl = trailed
                if target_sl is not None and (curr_sl == 0 or target_sl >= curr_sl + min_step):
                    ok, msg = executor.modify_position_sl(pos, target_sl, demo_only=demo_only)
                    if ok:
                        logs.append(f"[TRAILING] {msg}")
            else:
                price = float(tick.ask)
                target_sl = None
                be_sl = round(entry - 5 * point, digits)
                if (entry - price) >= (init_r * be_trigger_r) and (curr_sl == 0 or curr_sl > be_sl) and (be_sl - price) >= min_stop:
                    target_sl = be_sl
                trailed = round(price + trail_d, digits)
                if trailed < entry and (trailed - price) >= min_stop and (target_sl is None or trailed < target_sl):
                    target_sl = trailed
                if target_sl is not None and (curr_sl == 0 or target_sl <= curr_sl - min_step):
                    ok, msg = executor.modify_position_sl(pos, target_sl, demo_only=demo_only)
                    if ok:
                        logs.append(f"[TRAILING] {msg}")
        return logs
