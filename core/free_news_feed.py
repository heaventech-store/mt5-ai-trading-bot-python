import json
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional

from config import NEWS_CACHE_PATH

WIB_TZ = timezone(timedelta(hours=7))

FF_CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
GOOGLE_NEWS_RSS_BASE = "https://news.google.com/rss/search"

PAIR_CURRENCY_MAP = {
    "XAUUSD": ("USD",),
    "GBPUSD": ("GBP", "USD"),
    "EURUSD": ("EUR", "USD"),
    "USDJPY": ("USD", "JPY"),
    "BTCUSD": ("USD",),
    "ETHUSD": ("USD",),
}

PAIR_RSS_QUERY = {
    "XAUUSD": "XAUUSD OR gold price Federal Reserve OR inflation",
    "GBPUSD": "GBPUSD OR Bank of England OR UK inflation pound",
    "EURUSD": "EURUSD OR ECB euro dollar forex",
    "USDJPY": "USDJPY OR Bank of Japan yen dollar",
    "BTCUSD": "Bitcoin BTC price ETF crypto macro",
    "ETHUSD": "Ethereum ETH price crypto macro",
    "MACRO": "gold price OR Federal Reserve OR NFP OR CPI forex",
}


class FreeNewsFeed:
    """
    Mesin Berita & Kalender Ekonomi 100% Gratis (tanpa Kartu Kredit & tanpa Google Search Grounding):
    - Forex Factory JSON (ff_calendar_thisweek.json) dikonversi ke WIB, cache memori & disk 30 menit.
    - Google News RSS headline 24 jam terakhir, cache memori 5 menit.
    - Red-Folder News Guard: mendeteksi jadwal berita High-Impact yang akan/baru rilis.
    """

    def __init__(self, cache_path: Path = NEWS_CACHE_PATH):
        self.cache_path = Path(cache_path)
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self._calendar_events: List[Dict[str, Any]] = []
        self._calendar_fetched_ts: float = 0.0
        self._calendar_ttl_sec: float = 1800.0  # 30 menit
        self._rss_cache: Dict[str, Tuple[float, List[Dict[str, str]]]] = {}
        self._rss_ttl_sec: float = 300.0  # 5 menit
        self.last_status: str = "Belum disinkronkan"
        self._load_disk_cache()

    def _load_disk_cache(self):
        try:
            if self.cache_path.exists():
                raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
                self._calendar_events = list(raw.get("events", []))
                self._calendar_fetched_ts = float(raw.get("fetched_ts", 0.0))
                if self._calendar_events:
                    self.last_status = f"Cache lokal ({len(self._calendar_events)} event kalender)"
        except Exception:
            pass

    def _save_disk_cache(self):
        try:
            self.cache_path.write_text(
                json.dumps({"fetched_ts": self._calendar_fetched_ts, "events": self._calendar_events}, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    @staticmethod
    def _http_get_text(url: str, timeout_sec: float = 6.5) -> Optional[str]:
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ZamanQuantAI/10.0",
                    "Accept": "application/json, application/xml, text/xml, */*",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception:
            return None

    def refresh_calendar(self, force: bool = False) -> Tuple[bool, str]:
        now = time.time()
        if not force and self._calendar_events and (now - self._calendar_fetched_ts) < self._calendar_ttl_sec:
            return True, f"Kalender segar ({len(self._calendar_events)} event)"

        text = self._http_get_text(FF_CALENDAR_URL, timeout_sec=7.0)
        if not text:
            if self._calendar_events:
                self.last_status = f"Offline (pakai cache {len(self._calendar_events)} event)"
                return False, self.last_status
            self.last_status = "Gagal memuat Forex Factory JSON (koneksi/rate limit)"
            return False, self.last_status

        try:
            data = json.loads(text)
            parsed_events: List[Dict[str, Any]] = []
            for item in data:
                impact = str(item.get("impact", "")).strip()
                if impact not in ("High", "Medium", "Holiday"):
                    continue
                date_str = str(item.get("date", "")).strip()
                if not date_str:
                    continue
                try:
                    iso_norm = date_str.replace("Z", "+00:00")
                    dt = datetime.fromisoformat(iso_norm)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    dt_wib = dt.astimezone(WIB_TZ)
                    ts_epoch = dt_wib.timestamp()
                    time_wib_str = dt_wib.strftime("%Y-%m-%d %H:%M WIB")
                except Exception:
                    continue

                parsed_events.append({
                    "title": str(item.get("title", "")).strip(),
                    "country": str(item.get("country", "")).strip().upper(),
                    "impact": impact,
                    "forecast": str(item.get("forecast", "")).strip(),
                    "previous": str(item.get("previous", "")).strip(),
                    "ts": ts_epoch,
                    "time_wib": time_wib_str,
                })

            self._calendar_events = sorted(parsed_events, key=lambda x: x["ts"])
            self._calendar_fetched_ts = now
            self._save_disk_cache()
            self.last_status = f"FF Calendar OK ({len(self._calendar_events)} event High/Med)"
            return True, self.last_status
        except Exception as exc:
            self.last_status = f"Parse FF Calendar gagal: {str(exc)[:80]}"
            return False, self.last_status

    def fetch_rss_headlines(self, topic_key: str = "MACRO", force: bool = False, limit: int = 5) -> List[Dict[str, str]]:
        key = topic_key.upper()
        now = time.time()
        cached = self._rss_cache.get(key)
        if not force and cached and (now - cached[0]) < self._rss_ttl_sec:
            return cached[1][:limit]

        query = PAIR_RSS_QUERY.get(key, PAIR_RSS_QUERY["MACRO"])
        url = f"{GOOGLE_NEWS_RSS_BASE}?q={urllib.parse.quote(query + ' when:1d')}&hl=en-US&gl=US&ceid=US:en"
        xml_text = self._http_get_text(url, timeout_sec=6.5)
        if not xml_text:
            return cached[1][:limit] if cached else []

        items_out: List[Dict[str, str]] = []
        try:
            root = ET.fromstring(xml_text)
            for item in root.findall(".//item")[: max(limit, 6)]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                pub = (item.findtext("pubDate") or "").strip()
                if title:
                    items_out.append({"title": title, "url": link, "published": pub[:25]})
            self._rss_cache[key] = (now, items_out)
        except Exception:
            return cached[1][:limit] if cached else []
        return items_out[:limit]

    def refresh_all(self, active_pairs: List[str] = None, force: bool = False) -> Dict[str, Any]:
        ok_cal, cal_msg = self.refresh_calendar(force=force)
        macro_hl = self.fetch_rss_headlines("MACRO", force=force, limit=5)
        pair_hl = {}
        for p in (active_pairs or ["XAUUSD", "GBPUSD"])[:4]:
            pair_hl[p] = self.fetch_rss_headlines(p, force=force, limit=3)
        return {
            "ok_calendar": ok_cal,
            "calendar_status": cal_msg,
            "events_count": len(self._calendar_events),
            "macro_headlines": macro_hl,
            "pair_headlines": pair_hl,
            "fetched_at": datetime.now().strftime("%H:%M:%S"),
        }

    def check_red_folder_guard(
        self,
        base_pair: str,
        enabled: bool = True,
        before_min: int = 30,
        after_min: int = 20,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """Periksa apakah pair sedang berada di jendela rilis berita High-Impact."""
        if not enabled or not self._calendar_events:
            return False, "", None

        currencies = PAIR_CURRENCY_MAP.get(base_pair.upper(), ("USD",))
        now_ts = time.time()

        for ev in self._calendar_events:
            if ev.get("impact") != "High":
                continue
            if ev.get("country") not in currencies:
                continue
            diff_min = (float(ev["ts"]) - now_ts) / 60.0
            if (-float(after_min)) <= diff_min <= float(before_min):
                if diff_min >= 0:
                    msg = f"RED NEWS {ev['country']}: {ev['title']} ({int(round(diff_min))}m lagi @ {ev['time_wib'][-9:]})"
                else:
                    msg = f"PASCA NEWS {ev['country']}: {ev['title']} ({int(round(abs(diff_min)))}m lalu)"
                return True, msg, ev
        return False, "", None

    def get_today_events_text(self, currencies: Tuple[str, ...] = ("USD", "GBP", "EUR", "JPY"), max_items: int = 6) -> str:
        if not self._calendar_events:
            return "Kalender ekonomi kosong / belum termuat."
        today_str = datetime.now(WIB_TZ).strftime("%Y-%m-%d")
        today_evs = [
            e for e in self._calendar_events
            if e.get("time_wib", "").startswith(today_str)
            and e.get("country") in currencies
            and e.get("impact") in ("High", "Medium")
        ]
        if not today_evs:
            return "Tidak ada rilis berita High/Medium utama hari ini (WIB)."
        lines = []
        for e in today_evs[:max_items]:
            lines.append(f"- [{e['impact'].upper()}] {e['time_wib'][-9:]} {e['country']}: {e['title']} (Fcst: {e['forecast'] or '-'}, Prev: {e['previous'] or '-'})")
        return "\n".join(lines)

    def build_context_for_pair(self, base_pair: str) -> Dict[str, Any]:
        currencies = PAIR_CURRENCY_MAP.get(base_pair.upper(), ("USD",))
        blocked, reason, ev = self.check_red_folder_guard(base_pair, enabled=True, before_min=45, after_min=20)
        headlines = self.fetch_rss_headlines(base_pair, force=False, limit=4)
        cal_text = self.get_today_events_text(currencies=currencies, max_items=5)
        return {
            "source_label": "Free News+RSS",
            "red_folder_soon": blocked,
            "red_folder_reason": reason,
            "red_folder_event": ev,
            "calendar_today": cal_text,
            "headlines": headlines,
        }

    def build_daily_macro_summary(self) -> Dict[str, Any]:
        cal_text = self.get_today_events_text(currencies=("USD", "GBP", "EUR"), max_items=8)
        headlines = self.fetch_rss_headlines("MACRO", force=False, limit=5)
        hl_lines = [f"- {h['title']}" for h in headlines]
        combined = f"Jadwal Ekonomi Hari Ini (WIB):\n{cal_text}"
        if hl_lines:
            combined += "\n\nHeadline Pasar Terkini:\n" + "\n".join(hl_lines)
        return {
            "text": combined,
            "calendar_today": cal_text,
            "headlines": headlines,
            "has_high_impact_soon": any(
                self.check_red_folder_guard(p, enabled=True, before_min=45, after_min=20)[0]
                for p in ("XAUUSD", "GBPUSD")
            ),
        }
