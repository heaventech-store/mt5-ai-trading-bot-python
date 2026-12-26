import csv
import json
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any

from config import DB_PATH


class DatabaseManager:
    """Manajer SQLite thread-safe (WAL mode) dengan migrasi otomatis kolom strategy_used & analitik 10-kolom."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_tables()

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=15000;")
        return conn

    def _init_tables(self):
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    base_pair TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    trigger_mode TEXT NOT NULL,
                    local_candidate TEXT NOT NULL,
                    m15_trend TEXT,
                    m5_setup TEXT,
                    m1_trigger TEXT,
                    ai_decision TEXT,
                    ai_confidence INTEGER,
                    ai_market_condition TEXT,
                    ai_risk_warning TEXT,
                    ai_reason TEXT,
                    risk_approved INTEGER NOT NULL,
                    lot_size REAL,
                    entry_price REAL,
                    stop_loss REAL,
                    take_profit REAL,
                    spread_points REAL,
                    atr_m5_points REAL,
                    block_reasons TEXT,
                    raw_payload TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    opened_at TEXT NOT NULL,
                    closed_at TEXT,
                    ticket INTEGER,
                    base_pair TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    lot_size REAL NOT NULL,
                    entry_price REAL NOT NULL,
                    stop_loss REAL,
                    take_profit REAL,
                    close_price REAL,
                    profit_usd REAL,
                    status TEXT NOT NULL,
                    note TEXT,
                    strategy_used TEXT DEFAULT 'LEGACY'
                )
                """
            )
            # Migrasi aman database lama tanpa menghapus riwayat transaksi
            cols = [row["name"] for row in conn.execute("PRAGMA table_info(trades)").fetchall()]
            if "strategy_used" not in cols:
                conn.execute("ALTER TABLE trades ADD COLUMN strategy_used TEXT DEFAULT 'LEGACY'")

    def save_signal(self, trigger_mode: str, strategy_eval, gemini_result: Dict[str, Any], risk_plan) -> int:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        tf_summary = (
            f"{getattr(strategy_eval, 'h1_trend', '-')}/"
            f"{getattr(strategy_eval, 'm30_trend', '-')}/"
            f"{strategy_eval.m15_trend}"
        )
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO signals (
                    created_at, base_pair, symbol, trigger_mode, local_candidate,
                    m15_trend, m5_setup, m1_trigger,
                    ai_decision, ai_confidence, ai_market_condition, ai_risk_warning, ai_reason,
                    risk_approved, lot_size, entry_price, stop_loss, take_profit,
                    spread_points, atr_m5_points, block_reasons, raw_payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now_str, strategy_eval.base_pair, strategy_eval.broker_symbol, trigger_mode,
                    strategy_eval.candidate_signal, tf_summary, strategy_eval.m5_setup, strategy_eval.m1_trigger,
                    gemini_result.get("decision", "WAIT"), int(gemini_result.get("confidence", 0)),
                    gemini_result.get("market_condition", "-"), gemini_result.get("risk_warning", "-"),
                    gemini_result.get("reason", ""), 1 if risk_plan.approved else 0,
                    risk_plan.lot_size, risk_plan.entry_price, risk_plan.stop_loss, risk_plan.take_profit,
                    strategy_eval.spread_points, strategy_eval.metrics.get("m5_atr_points", 0.0),
                    " | ".join(risk_plan.blocks), json.dumps(strategy_eval.gemini_payload),
                ),
            )
            return cur.lastrowid

    def record_open_trade(self, order_details: Dict[str, Any], note: str = "", strategy_used: str = "TREND_EMA_PULLBACK") -> int:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO trades (
                    opened_at, ticket, base_pair, symbol, direction, lot_size,
                    entry_price, stop_loss, take_profit, status, note, strategy_used
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now_str, int(order_details["ticket"]), order_details.get("base_pair", order_details["symbol"]),
                    order_details["symbol"], order_details["direction"], float(order_details["lot_size"]),
                    float(order_details["entry_price"]), float(order_details["stop_loss"]),
                    float(order_details["take_profit"]), "OPEN", note, str(strategy_used or "LEGACY"),
                ),
            )
            return cur.lastrowid

    def insert_historical_trade(
        self, opened_at: str, closed_at: str, ticket: int, base_pair: str, symbol: str,
        direction: str, lot_size: float, entry_price: float, close_price: float,
        profit_usd: float, status: str, note: str = "", strategy_used: str = "LEGACY_SYNC",
    ) -> bool:
        with self._lock, self._connect() as conn:
            if conn.execute("SELECT 1 FROM trades WHERE ticket = ? LIMIT 1", (int(ticket),)).fetchone():
                return False
            conn.execute(
                """
                INSERT INTO trades (
                    opened_at, closed_at, ticket, base_pair, symbol, direction,
                    lot_size, entry_price, close_price, profit_usd, status, note, strategy_used
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (opened_at, closed_at, int(ticket), base_pair, symbol, direction, lot_size, entry_price, close_price, profit_usd, status, note, strategy_used),
            )
            return True

    def get_open_trades(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM trades WHERE status = 'OPEN' ORDER BY id DESC").fetchall()]

    def close_trade_record(self, ticket: int, close_price: float, profit_usd: float, status: str = "CLOSED", note: str = ""):
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE trades SET closed_at = ?, close_price = ?, profit_usd = ?, status = ?, note = ? WHERE ticket = ? AND status = 'OPEN'",
                (now_str, close_price, profit_usd, status, note, int(ticket)),
            )

    def get_recent_trades(self, limit: int = 5000) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM trades ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]

    def get_filtered_trades(self, date_from: str = "", date_to: str = "", limit: int = 5000) -> List[Dict[str, Any]]:
        rows = self.get_recent_trades(limit=limit)
        if not date_from or not date_to:
            return rows
        return [r for r in rows if (dt := str(r.get("closed_at") or r.get("opened_at") or "")[:10]) and (date_from <= dt <= date_to)]

    def get_strategy_stats_recent(self, days: int = 14) -> List[Dict[str, Any]]:
        d_from = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        d_to = datetime.now().strftime("%Y-%m-%d")
        return self.compute_portfolio_stats(self.get_filtered_trades(d_from, d_to))["strategy_rows"]

    @staticmethod
    def _build_group_rows(bucket: Dict[str, Dict[str, Any]], key_name: str) -> List[Dict[str, Any]]:
        out = []
        for k in sorted(bucket.keys()):
            st = bucket[k]
            c = st["closed"]
            p_wr = (st["wins"] / c * 100.0) if c > 0 else 0.0
            p_aw = (st["gross_win"] / st["wins"]) if st["wins"] > 0 else 0.0
            p_al = (st["gross_loss"] / st["losses"]) if st["losses"] > 0 else 0.0
            p_pf = (st["gross_win"] / st["gross_loss"]) if st["gross_loss"] > 0 else (99.9 if st["gross_win"] > 0 else 0.0)
            out.append({
                key_name: k, "closed": c, "wins": st["wins"], "losses": st["losses"],
                "winrate": round(p_wr, 1), "avg_win": round(p_aw, 2), "avg_loss": round(p_al, 2),
                "profit_factor": round(p_pf, 2), "net_pnl": round(st["net_pnl"], 2),
            })
        return out

    @classmethod
    def compute_portfolio_stats(cls, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        closed = [r for r in rows if r.get("status") != "OPEN" and r.get("profit_usd") is not None]
        closed_chrono = sorted(closed, key=lambda x: str(x.get("closed_at") or x.get("opened_at") or str(x.get("id", 0))))
        total = len(closed_chrono)
        wins = losses = breakevens = 0
        gross_win = gross_loss = net_pnl = peak = max_dd = cum = 0.0
        equity_curve: List[Dict[str, Any]] = []
        by_pair: Dict[str, Dict[str, Any]] = {}
        by_strat: Dict[str, Dict[str, Any]] = {}

        for r in closed_chrono:
            pnl = float(r["profit_usd"])
            cum += pnl
            net_pnl += pnl
            peak = max(peak, cum)
            max_dd = max(max_dd, peak - cum)

            if pnl > 0:
                wins += 1; gross_win += pnl
            elif pnl < 0:
                losses += 1; gross_loss += abs(pnl)
            else:
                breakevens += 1

            pair = str(r.get("base_pair") or r.get("symbol") or "OTHER").upper()
            strat = str(r.get("strategy_used") or "LEGACY").upper()

            for bucket, key in ((by_pair, pair), (by_strat, strat)):
                st = bucket.setdefault(key, {"closed": 0, "wins": 0, "losses": 0, "gross_win": 0.0, "gross_loss": 0.0, "net_pnl": 0.0})
                st["closed"] += 1
                st["net_pnl"] += pnl
                if pnl > 0:
                    st["wins"] += 1; st["gross_win"] += pnl
                elif pnl < 0:
                    st["losses"] += 1; st["gross_loss"] += abs(pnl)

            equity_curve.append({
                "label": str(r.get("closed_at") or r.get("opened_at") or "")[5:16],
                "pair": pair, "strategy": strat, "pnl": round(pnl, 2), "cum": round(cum, 2),
            })

        win_pct = (wins / total * 100.0) if total > 0 else 0.0
        loss_pct = (losses / total * 100.0) if total > 0 else 0.0
        avg_win = (gross_win / wins) if wins > 0 else 0.0
        avg_loss = (gross_loss / losses) if losses > 0 else 0.0
        pf = (gross_win / gross_loss) if gross_loss > 0 else (99.9 if gross_win > 0 else 0.0)
        payoff = (avg_win / avg_loss) if avg_loss > 0 else (99.9 if avg_win > 0 else 0.0)

        return {
            "total_closed": total, "wins": wins, "losses": losses, "breakevens": breakevens,
            "win_pct": round(win_pct, 1), "loss_pct": round(loss_pct, 1), "winrate": round(win_pct, 1),
            "gross_win": round(gross_win, 2), "gross_loss": round(gross_loss, 2),
            "avg_win": round(avg_win, 2), "avg_loss": round(avg_loss, 2),
            "profit_factor": round(pf, 2), "payoff_ratio": round(payoff, 2),
            "max_drawdown": round(max_dd, 2), "net_pnl": round(net_pnl, 2),
            "pair_rows": cls._build_group_rows(by_pair, "pair"),
            "strategy_rows": cls._build_group_rows(by_strat, "strategy"),
            "equity_curve": equity_curve,
        }

    def export_trades_csv(self, output_path: Path, rows: List[Dict[str, Any]] = None) -> int:
        data = rows if rows is not None else self.get_recent_trades(limit=5000)
        if not data:
            return 0
        fieldnames = list(data[0].keys())
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in data:
                writer.writerow(r)
        return len(data)

    def export_portfolio_stats_csv(self, output_path: Path, group_rows: List[Dict[str, Any]]) -> int:
        if not group_rows:
            return 0
        fieldnames = list(group_rows[0].keys())
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in group_rows:
                writer.writerow(r)
        return len(group_rows)
