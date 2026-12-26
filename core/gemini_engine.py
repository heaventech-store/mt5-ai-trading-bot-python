import json
import re
import time
from typing import Dict, Any, List, Optional

from config import (
    GEMINI_API_KEY,
    GEMINI_MODEL,
    GEMINI_TIMEOUT_SEC,
    GEMINI_FALLBACK_MODELS,
    GEMINI_NEWS_CACHE_SEC,
    ENABLE_GEMINI_NEWS_SEARCH,
    ENABLE_FREE_NEWS_FEED,
    STRATEGY_MODES,
)
from core.free_news_feed import FreeNewsFeed

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    genai = None
    types = None
    GENAI_AVAILABLE = False


ANALYST_SYSTEM_INSTRUCTION = """Kamu adalah mesin AI Market Analyst untuk ZAMAN QUANT AI v10.0.
Gunakan data teknikal MT5 dan data berita/kalender ekonomi yang diberikan.
Jawab HANYA dalam format JSON valid dengan tepat 5 kunci berikut:
{
  "decision": "BUY" atau "SELL" atau "WAIT",
  "confidence": integer 0-100,
  "market_condition": "TRENDING" atau "REVERSAL" atau "RANGING" atau "CHOPPY" atau "HIGH_VOLATILITY",
  "reason": "penjelasan singkat padat maks 3 kalimat dalam Bahasa Indonesia",
  "risk_warning": "NORMAL" atau "CAUTION" atau "HIGH_RISK"
}
"""

SELECTOR_SYSTEM_INSTRUCTION = """Kamu adalah Kepala Strategi Kuantitatif untuk ZAMAN QUANT AI v10.0.
Pilih SATU strategi terbaik dari 5 pilihan berikut (atau gunakan strategi paling aman jika market choppy/news berat):
- "TREND_EMA_PULLBACK" (Tren H1+M30 searah & ADX >= 20)
- "FIBONACCI_GOLDEN_OTE" (Trend pullback dalam, Auto-Fibonacci 0.500-0.705)
- "LIQUIDITY_SWEEP_SMC" (Market volatile/stop-hunt/pra-news dengan FVG)
- "ASIAN_RANGE_BREAKOUT" (Transisi pembukaan London/NY dengan potensi ekspansi)
- "MEAN_REVERSION_DIVERGENCE" (Market sideways ADX < 20)

Jawab HANYA dalam format JSON valid dengan kunci:
{
  "daily_regime": "TRENDING | PULLBACK_SWING | VOLATILE_SMC | BREAKOUT_EXPANSION | RANGE_SIDEWAYS | HIGH_IMPACT_NEWS | CHOPPY_NO_TRADE",
  "recommended_strategy": salah satu dari 5 kode di atas (atau "STANDBY_NO_TRADE" bila sangat berbahaya),
  "recommended_pairs": ["XAUUSD", "GBPUSD"] (pilih maks 2 dari pair fokus yang diberikan),
  "require_h1_m30": true atau false,
  "sl_sr_buffer_atr": angka float antara 0.30 sampai 0.55,
  "max_open_positions": integer 1 atau 2,
  "confidence": integer 0-100,
  "news_summary": "ringkasan berita/kalender ekonomi hari ini maks 2 kalimat Bahasa Indonesia",
  "reason": "alasan teknikal & berita kenapa strategi ini paling cocok sekarang (maks 3 kalimat)"
}
"""


class GeminiAIEngine:
    """Mesin Gemini AI v10.0 terintegrasi Free News Feed (tanpa CC), optional Grounding, dan full error reporting."""

    def __init__(self, api_key: str = None, model: str = None, enable_news_search: bool = None, news_feed: FreeNewsFeed = None):
        raw_key = api_key if api_key is not None else GEMINI_API_KEY
        self.api_key = (raw_key or "").strip().strip('"').strip("'")
        self.model = (model if model is not None else GEMINI_MODEL).strip() or "gemini-3.5-flash-lite"
        self.timeout_sec = GEMINI_TIMEOUT_SEC
        self.enable_news_search = ENABLE_GEMINI_NEWS_SEARCH if enable_news_search is None else bool(enable_news_search)
        self.enable_free_news = ENABLE_FREE_NEWS_FEED
        self.cache_ttl_sec = GEMINI_NEWS_CACHE_SEC
        self.news_feed = news_feed or FreeNewsFeed()
        self._client = None
        self._cache: Dict[str, Dict[str, Any]] = {}

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key) and GENAI_AVAILABLE

    def set_api_key(self, new_key: str):
        self.api_key = (new_key or "").strip().strip('"').strip("'")
        self._client = None

    def set_model(self, new_model: str):
        cleaned = (new_model or "").strip()
        if cleaned:
            self.model = cleaned

    def set_news_search(self, enabled: bool):
        self.enable_news_search = bool(enabled)

    def set_free_news(self, enabled: bool):
        self.enable_free_news = bool(enabled)

    def get_status_message(self) -> str:
        if not GENAI_AVAILABLE:
            return "PERINGATAN: Library google-genai belum terpasang (Local Quant Fallback tetap jalan)."
        if not self.api_key:
            return "INFO: GEMINI_API_KEY belum diisi. Fitur AI memakai Local Quant Fallback sampai API Key diisi."
        masked = f"{self.api_key[:6]}...{self.api_key[-4:]}" if len(self.api_key) > 12 else "***"
        n_tag = "FreeNews+RSS" if self.enable_free_news else ("Grounding" if self.enable_news_search else "Teknikal")
        return f"Zaman Quant AI Engine v10.0 siap ({n_tag} | Model: {self.model} | Key: {masked})."

    def _get_client(self):
        if self._client is None:
            try:
                http_opts = types.HttpOptions(timeout=int(self.timeout_sec * 1000))
                self._client = genai.Client(api_key=self.api_key, http_options=http_opts)
            except Exception:
                self._client = genai.Client(api_key=self.api_key)
        return self._client

    def _build_candidate_models(self) -> List[str]:
        models: List[str] = [self.model]
        for fb in GEMINI_FALLBACK_MODELS:
            if fb not in models:
                models.append(fb)
        return models

    def _call_with_fallback(self, system_instruction: str, prompt: str, use_grounding: bool) -> Dict[str, Any]:
        """Panggil Gemini dengan rotasi model dan pelaporan lengkap seluruh error (tidak dipotong)."""
        if not GENAI_AVAILABLE:
            return {"ok": False, "error": "Library google-genai belum terpasang.", "all_errors": ["google-genai missing"], "latency_ms": 0}
        if not self.api_key:
            return {"ok": False, "error": "GEMINI_API_KEY belum diisi.", "all_errors": ["API key kosong"], "latency_ms": 0}

        client = self._get_client()
        candidate_models = self._build_candidate_models()
        attempt_errors: List[str] = []
        fallback_notes: List[str] = []
        t0 = time.perf_counter()

        for idx, model_name in enumerate(candidate_models):
            search_modes = [True, False] if use_grounding else [False]
            for try_search in search_modes:
                try:
                    if try_search:
                        grounding_tool = types.Tool(google_search=types.GoogleSearch())
                        cfg = types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            temperature=0.1,
                            tools=[grounding_tool],
                        )
                    else:
                        cfg = types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            response_mime_type="application/json",
                            temperature=0.1,
                        )
                    response = client.models.generate_content(model=model_name, contents=prompt, config=cfg)
                    latency_ms = int((time.perf_counter() - t0) * 1000)
                    raw_text = (getattr(response, "text", None) or "").strip()
                    if not raw_text:
                        attempt_errors.append(f"{model_name}({'search' if try_search else 'json'}): respons kosong")
                        continue
                    return {
                        "ok": True,
                        "raw_text": raw_text,
                        "model_used": model_name,
                        "used_grounding": try_search,
                        "grounding_sources": self._extract_grounding_sources(response) if try_search else [],
                        "latency_ms": latency_ms,
                        "fallback_reason": " ; ".join(fallback_notes),
                        "all_errors": attempt_errors,
                    }
                except Exception as exc:
                    err_str = str(exc)
                    upper = err_str.upper()
                    tag = f"{model_name}({'search' if try_search else 'json'})"
                    attempt_errors.append(f"{tag}: {err_str[:220]}")
                    if try_search:
                        fallback_notes.append(f"Grounding {model_name} dilewati ({err_str[:120]})")
                        continue
                    if any(tok in upper for tok in ("401", "UNAUTHENTICATED", "API_KEY_INVALID", "PERMISSION_DENIED")):
                        latency_ms = int((time.perf_counter() - t0) * 1000)
                        return {"ok": False, "error": f"API Key ditolak: {err_str[:220]}", "all_errors": attempt_errors, "latency_ms": latency_ms}
                    if idx < len(candidate_models) - 1:
                        time.sleep(0.25)
                    break

        latency_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": False,
            "error": f"Seluruh percobaan Gemini gagal ({len(attempt_errors)}): " + " | ".join(attempt_errors),
            "all_errors": attempt_errors,
            "latency_ms": latency_ms,
            "fallback_reason": " ; ".join(attempt_errors),
        }

    def analyze_market(
        self,
        payload: Dict[str, Any],
        use_news_search: Optional[bool] = None,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        pair_name = str(payload.get("base_pair", payload.get("broker_symbol", "PAIR"))).upper()
        do_grounding = self.enable_news_search if use_news_search is None else bool(use_news_search)

        if not force_refresh:
            cached = self._cache.get(pair_name)
            if cached and (time.time() - cached.get("_ts", 0.0)) < self.cache_ttl_sec:
                out = dict(cached["result"])
                out["cached"] = True
                return out

        free_ctx = {}
        rss_sources: List[Dict[str, str]] = []
        news_block = ""
        if self.enable_free_news:
            free_ctx = self.news_feed.build_context_for_pair(pair_name)
            rss_sources = free_ctx.get("headlines", [])
            hl_txt = "\n".join([f"- {h['title']}" for h in rss_sources[:4]])
            news_block = (
                f"\nData Kalender Ekonomi Gratis Hari Ini (WIB):\n{free_ctx.get('calendar_today', '-')}\n"
                f"Headline Berita Terbaru:\n{hl_txt or '- Tidak ada headline baru.'}\n"
            )

        prompt = (
            f"Evaluasi data teknikal {pair_name} berikut beserta konteks berita ekonomi terkini, "
            f"lalu kembalikan JSON keputusan terstruktur:\n{json.dumps(payload, indent=2)}\n{news_block}"
        )

        call_res = self._call_with_fallback(ANALYST_SYSTEM_INSTRUCTION, prompt, use_grounding=do_grounding)
        if not call_res.get("ok"):
            return self._error_response(call_res.get("error", "Gagal menghubungi Gemini"), call_res.get("latency_ms", 0), call_res.get("all_errors", []))

        parsed = self._parse_json_object(call_res["raw_text"])
        decision = str(parsed.get("decision", "WAIT")).upper().strip()
        if decision not in ("BUY", "SELL", "WAIT"):
            decision = "WAIT"
        try:
            confidence = max(0, min(100, int(round(float(parsed.get("confidence", 0))))))
        except (TypeError, ValueError):
            confidence = 0
        cond = str(parsed.get("market_condition", "RANGING")).upper().strip()
        if cond not in ("TRENDING", "REVERSAL", "RANGING", "CHOPPY", "HIGH_VOLATILITY"):
            cond = "RANGING"
        warn = str(parsed.get("risk_warning", "CAUTION")).upper().strip()
        if warn not in ("NORMAL", "CAUTION", "HIGH_RISK"):
            warn = "CAUTION"
        reason = str(parsed.get("reason", "Tidak ada penjelasan dari AI.")).strip()

        if call_res["used_grounding"]:
            src_mode = "News Search"
            news_sources = call_res["grounding_sources"] or rss_sources
        elif self.enable_free_news:
            src_mode = "Free News+RSS"
            news_sources = rss_sources
        else:
            src_mode = "Teknikal"
            news_sources = []

        result = {
            "ok": True,
            "source": f"GEMINI ({call_res['model_used']} • {src_mode})",
            "latency_ms": call_res["latency_ms"],
            "decision": decision,
            "confidence": confidence,
            "market_condition": cond,
            "reason": reason,
            "risk_warning": warn,
            "news_sources": news_sources[:4],
            "fallback_reason": call_res.get("fallback_reason", ""),
            "all_errors": call_res.get("all_errors", []),
            "cached": False,
        }
        self._cache[pair_name] = {"_ts": time.time(), "result": dict(result)}
        return result

    def recommend_daily_strategy(
        self,
        regime_snapshot: Dict[str, Any],
        strategy_stats_14d: List[Dict[str, Any]],
        news_summary_data: Dict[str, Any] = None,
        use_news_search: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Minta rekomendasi 1 dari 5 strategi spesialis ke Gemini (Hard Risk Ceiling diterapkan otomatis)."""
        do_grounding = self.enable_news_search if use_news_search is None else bool(use_news_search)
        news_txt = (news_summary_data or {}).get("text", "Data berita eksternal tidak tersedia.")

        prompt = (
            "Pilih strategi terbaik untuk kondisi pasar saat ini berdasarkan data MT5, rapor SQLite 14 hari, dan berita:\n"
            f"=== RINGKASAN REZIM MT5 ===\n{json.dumps(regime_snapshot, indent=2)}\n\n"
            f"=== RAPOR PER STRATEGI 14 HARI (SQLite) ===\n{json.dumps(strategy_stats_14d, indent=2)}\n\n"
            f"=== BERITA & KALENDER EKONOMI (WIB) ===\n{news_txt}\n"
        )

        call_res = self._call_with_fallback(SELECTOR_SYSTEM_INSTRUCTION, prompt, use_grounding=do_grounding)
        if not call_res.get("ok"):
            return {
                "ok": False,
                "error": call_res.get("error", "Gemini tidak merespons"),
                "all_errors": call_res.get("all_errors", []),
                "latency_ms": call_res.get("latency_ms", 0),
            }

        data = self._parse_json_object(call_res["raw_text"])
        rec_strat = str(data.get("recommended_strategy", "TREND_EMA_PULLBACK")).upper().strip()
        if rec_strat not in STRATEGY_MODES and rec_strat != "STANDBY_NO_TRADE":
            rec_strat = "TREND_EMA_PULLBACK"

        raw_pairs = data.get("recommended_pairs") or ["XAUUSD", "GBPUSD"]
        clean_pairs = [str(p).upper().strip() for p in raw_pairs if str(p).upper().strip() in ("XAUUSD", "GBPUSD", "EURUSD", "USDJPY")][:2]
        if not clean_pairs:
            clean_pairs = ["XAUUSD", "GBPUSD"]

        try:
            sl_buf = max(0.30, min(0.55, float(data.get("sl_sr_buffer_atr", 0.40))))
        except (TypeError, ValueError):
            sl_buf = 0.40
        try:
            max_pos = max(1, min(2, int(round(float(data.get("max_open_positions", 2))))))
        except (TypeError, ValueError):
            max_pos = 2
        try:
            conf = max(0, min(100, int(round(float(data.get("confidence", 70))))))
        except (TypeError, ValueError):
            conf = 70

        src_mode = "News Search" if call_res["used_grounding"] else ("Free News+RSS" if self.enable_free_news else "Teknikal")
        return {
            "ok": True,
            "source": f"GEMINI ({call_res['model_used']} • {src_mode})",
            "latency_ms": call_res["latency_ms"],
            "daily_regime": str(data.get("daily_regime", "RANGING")).upper().strip(),
            "recommended_strategy": rec_strat,
            "recommended_pairs": clean_pairs,
            "require_h1_m30": bool(data.get("require_h1_m30", True)),
            "sl_sr_buffer_atr": round(sl_buf, 2),
            "max_open_positions": max_pos,
            "confidence": conf,
            "news_summary": str(data.get("news_summary", news_txt[:220])).strip(),
            "reason": str(data.get("reason", "-")).strip(),
            "fallback_reason": call_res.get("fallback_reason", ""),
            "all_errors": call_res.get("all_errors", []),
        }

    @staticmethod
    def _extract_grounding_sources(response) -> List[Dict[str, str]]:
        sources: List[Dict[str, str]] = []
        seen = set()
        try:
            for cand in (getattr(response, "candidates", None) or []):
                gm = getattr(cand, "grounding_metadata", None)
                if not gm:
                    continue
                for ch in (getattr(gm, "grounding_chunks", None) or []):
                    web = getattr(ch, "web", None)
                    if not web:
                        continue
                    title = str(getattr(web, "title", "") or "").strip()
                    uri = str(getattr(web, "uri", "") or "").strip()
                    key = uri or title
                    if key and key not in seen:
                        seen.add(key)
                        sources.append({"title": title or uri, "url": uri})
                        if len(sources) >= 4:
                            return sources
        except Exception:
            pass
        return sources

    @staticmethod
    def _parse_json_object(raw_text: str) -> Dict[str, Any]:
        cleaned = raw_text.strip()
        m = re.search(r"\{[\s\S]*\}", cleaned)
        if m:
            cleaned = m.group(0)
        else:
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE)
        try:
            return json.loads(cleaned)
        except Exception:
            dec_m = re.search(r'"decision"\s*:\s*"(BUY|SELL|WAIT)"', raw_text, re.IGNORECASE)
            conf_m = re.search(r'"confidence"\s*:\s*(\d+)', raw_text, re.IGNORECASE)
            return {
                "decision": dec_m.group(1).upper() if dec_m else "WAIT",
                "confidence": int(conf_m.group(1)) if conf_m else 50,
                "market_condition": "RANGING",
                "reason": raw_text[:280],
                "risk_warning": "CAUTION",
            }

    @staticmethod
    def _error_response(message: str, latency_ms: int = 0, all_errors: List[str] = None) -> Dict[str, Any]:
        return {
            "ok": False,
            "source": "FALLBACK",
            "latency_ms": latency_ms,
            "decision": "WAIT",
            "confidence": 0,
            "market_condition": "UNKNOWN",
            "reason": message,
            "risk_warning": "HIGH_RISK",
            "news_sources": [],
            "fallback_reason": message,
            "all_errors": all_errors or [],
            "cached": False,
        }
