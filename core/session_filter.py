from datetime import datetime
from typing import Tuple


class TradingSessionFilter:
    """Filter jam sesi trading WIB untuk Forex/Gold (Crypto aktif 24/7)."""

    def check_session(
        self,
        enabled: bool = True,
        start_hour_wib: int = 8,
        end_hour_wib: int = 23,
        is_crypto: bool = False,
        now_dt: datetime = None,
    ) -> Tuple[bool, str, str]:
        if is_crypto:
            return True, "CRYPTO_24_7", "Market Crypto aktif 24/7 nonstop."

        now = now_dt or datetime.now()
        weekday = now.weekday()
        hour = now.hour

        if weekday == 5 and hour >= 5:
            return False, "WEEKEND_CLOSED", "Market Forex/Gold libur akhir pekan (Sabtu)."
        if weekday == 6:
            return False, "WEEKEND_CLOSED", "Market Forex/Gold libur akhir pekan (Minggu)."
        if weekday == 0 and hour < 5:
            return False, "PRE_OPEN", "Menunggu pembukaan sesi Asia Senin pagi."

        if 7 <= hour < 14:
            session_name = "ASIA_SESSION"
        elif 14 <= hour < 19:
            session_name = "LONDON_SESSION"
        elif 19 <= hour <= 23:
            session_name = "LONDON_NY_OVERLAP"
        else:
            session_name = "ROLLOVER_OFF_HOURS"

        if not enabled:
            return True, session_name, f"Filter jam sesi dimatikan (aktif 24 jam, kini {session_name})."

        if start_hour_wib <= end_hour_wib:
            in_window = (start_hour_wib <= hour <= end_hour_wib)
        else:
            in_window = (hour >= start_hour_wib) or (hour <= end_hour_wib)

        if not in_window:
            return (
                False,
                session_name,
                f"Di luar jam sesi trading aktif ({start_hour_wib:02d}:00 - {end_hour_wib:02d}:59 WIB) untuk menghindari spread rollover.",
            )

        return True, session_name, f"Sesi aktif ({session_name}, {hour:02d}:{now.minute:02d} WIB)."
