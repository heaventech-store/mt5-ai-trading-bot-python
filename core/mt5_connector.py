from typing import Dict, List, Optional
import MetaTrader5 as mt5

from config import (
    MT5_PATH,
    SUPPORTED_BASE_PAIRS,
    CRYPTO_BASE_PAIRS,
    PAIR_ALIAS_MAP,
    SYMBOL_OVERRIDES,
    MAGIC_NUMBER,
)


class MT5Connector:
    """Mengelola koneksi, mapping simbol broker otomatis, DXY, dan informasi akun MT5."""

    def __init__(self):
        self.connected = False
        self.symbol_map: Dict[str, str] = {}
        self.reverse_map: Dict[str, str] = {}
        self.dxy_broker_symbol: Optional[str] = None
        self.last_error: Optional[str] = None

    def connect(self):
        kwargs = {}
        if MT5_PATH:
            kwargs["path"] = MT5_PATH

        if not mt5.initialize(**kwargs):
            self.connected = False
            self.last_error = f"MT5 initialize gagal: {mt5.last_error()}"
            return False, self.last_error

        self.connected = True
        self.last_error = None
        self.map_all_pairs()

        if not self.symbol_map:
            self.last_error = (
                "Terminal MT5 terhubung, tetapi simbol belum tampil. "
                "Buka Market Watch (Ctrl+M) -> klik kanan -> Show All di MT5."
            )
            return True, self.last_error

        acc = self.get_account_info()
        mode_str = self.get_account_mode_label(acc)
        algo_str = "READY" if self.is_algo_trading_allowed() else "OFF"
        mapped_desc = ", ".join([f"{k}->{v}" for k, v in self.symbol_map.items()])
        return True, f"Terhubung ke MT5 ({mode_str}) | Algo: {algo_str} | Simbol Broker: {mapped_desc}"

    def map_all_pairs(self) -> Dict[str, str]:
        self.symbol_map.clear()
        self.reverse_map.clear()
        self.dxy_broker_symbol = None

        all_symbols = mt5.symbols_get() or []
        all_names = [s.name for s in all_symbols]

        for base in SUPPORTED_BASE_PAIRS:
            resolved = self._resolve_single_pair(base, all_names)
            if resolved:
                self.symbol_map[base] = resolved
                self.reverse_map[resolved] = base

        for dxy_cand in ("DXY", "USDX", "DX", "USDINDEX", "DXY.f", "USDX.f"):
            info = mt5.symbol_info(dxy_cand)
            if info:
                if not info.visible:
                    mt5.symbol_select(dxy_cand, True)
                self.dxy_broker_symbol = dxy_cand
                break

        return self.symbol_map

    def _resolve_single_pair(self, base: str, all_names: List[str]) -> Optional[str]:
        if base in SYMBOL_OVERRIDES:
            ov = SYMBOL_OVERRIDES[base]
            info = mt5.symbol_info(ov)
            if info:
                if not info.visible:
                    mt5.symbol_select(ov, True)
                return ov

        for cand in PAIR_ALIAS_MAP.get(base, (base,)):
            info = mt5.symbol_info(cand)
            if info:
                if not info.visible:
                    mt5.symbol_select(cand, True)
                return cand

        keywords = ("XAUUSD", "GOLD") if base == "XAUUSD" else (base,)
        matches = [name for name in all_names if any(kw in name.upper() for kw in keywords)]
        if matches:
            chosen = sorted(matches, key=lambda x: (len(x), x))[0]
            mt5.symbol_select(chosen, True)
            return chosen
        return None

    def get_broker_symbol(self, base_pair: str) -> Optional[str]:
        return self.symbol_map.get(base_pair.upper())

    def get_base_pair(self, broker_symbol: str) -> str:
        if broker_symbol in self.reverse_map:
            return self.reverse_map[broker_symbol]
        upper = broker_symbol.upper()
        if "XAU" in upper or "GOLD" in upper:
            return "XAUUSD"
        if "BTC" in upper:
            return "BTCUSD"
        if "ETH" in upper:
            return "ETHUSD"
        for base in SUPPORTED_BASE_PAIRS:
            if base in upper:
                return base
        return broker_symbol

    @staticmethod
    def is_crypto_pair(base_pair: str) -> bool:
        return base_pair.upper() in CRYPTO_BASE_PAIRS

    def ensure_connected(self) -> bool:
        if mt5.terminal_info() is None:
            self.connected = False
            return False
        self.connected = True
        return True

    def is_algo_trading_allowed(self) -> bool:
        term = mt5.terminal_info()
        acc = mt5.account_info()
        if term is None or acc is None:
            return False
        return bool(getattr(term, "trade_allowed", False)) and bool(getattr(acc, "trade_allowed", False))

    @staticmethod
    def is_cent_account(account_info) -> bool:
        if account_info is None:
            return False
        curr = str(getattr(account_info, "currency", "")).upper().strip()
        return curr in ("USC", "CENT", "EUC", "GBC")

    @classmethod
    def get_account_mode_label(cls, account_info) -> str:
        if account_info is None:
            return "UNKNOWN"
        mode = getattr(account_info, "trade_mode", None)
        is_cent = cls.is_cent_account(account_info)
        if mode == mt5.ACCOUNT_TRADE_MODE_DEMO:
            return "DEMO-CENT" if is_cent else "DEMO"
        if mode == mt5.ACCOUNT_TRADE_MODE_CONTEST:
            return "CONTEST"
        if mode == mt5.ACCOUNT_TRADE_MODE_REAL:
            return "REAL-CENT" if is_cent else "REAL"
        return "UNKNOWN"

    @staticmethod
    def is_demo_account(account_info) -> bool:
        if account_info is None:
            return False
        return getattr(account_info, "trade_mode", None) == mt5.ACCOUNT_TRADE_MODE_DEMO

    def get_tick(self, broker_symbol: str):
        return mt5.symbol_info_tick(broker_symbol) if broker_symbol else None

    def get_symbol_info(self, broker_symbol: str):
        return mt5.symbol_info(broker_symbol) if broker_symbol else None

    def get_account_info(self):
        return mt5.account_info()

    def get_all_open_positions(self, bot_only: bool = False):
        positions = mt5.positions_get()
        if not positions:
            return []
        pos_list = list(positions)
        if bot_only:
            return [p for p in pos_list if int(getattr(p, "magic", 0)) == MAGIC_NUMBER]
        return pos_list

    def shutdown(self):
        if self.connected:
            mt5.shutdown()
        self.connected = False
