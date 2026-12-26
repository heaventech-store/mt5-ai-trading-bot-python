ZAMAN QUANT AI — Algorithmic Multi-Pair MT5 Trading Engine
![Dashboard Zaman Quant AI](dasbor.png)
Desktop application untuk analisa teknikal multi-timeframe, manajemen risiko otomatis, dan eksekusi order berbasis Python, MetaTrader 5, PySide6, dan Google Gemini AI.

Fitur Utama

5 Strategi Spesialis: TREND_EMA_PULLBACK, FIBONACCI_GOLDEN_OTE, LIQUIDITY_SWEEP_SMC (FVG), ASIAN_RANGE_BREAKOUT, dan MEAN_REVERSION_DIVERGENCE.

Manajemen Risiko Deterministik: Position sizing otomatis berbasis % equity, Daily Profit Target, Daily Loss Limit, USD Correlation Filter, Anti-Whipsaw Cooldown, dan SL Anti-Stop Hunt berbasis Swing S/R + buffer ATR.

News & Regime Intelligence: Integrasi kalender ekonomi Forex Factory JSON, Google News RSS, Red-Folder News Guard, dan Local Quant Regime Fallback (tahan terhadap downtime API).

Dashboard Pro & Audit Portofolio: Live candlestick chart (EMA, BB, Fibo, FVG, S/R overlay), grafik kurva ekuitas kumulatif, SQLite WAL journaling, dan analitik performa per pair & per strategi.

Tech Stack

Language: Python 3.10+

GUI: PySide6 (Qt6)

Trading API: MetaTrader5

Data Analysis: pandas, numpy

AI Integration: Google GenAI (google-genai)

Database: SQLite (WAL mode)

Packaging: PyInstaller (--onedir)

Cara Menjalankan

Clone repository ini:

git clone https://github.com/heaventech-store/mt5-ai-trading-bot-python.git


Salin .env.example menjadi .env, lalu isi konfigurasi (opsional: GEMINI_API_KEY).

Jalankan run.bat (Windows) — environment .venv akan dibuat otomatis.

Untuk build .exe mandiri yang cepat dibuka, jalankan build_exe_fast.bat.

Disclaimer: Proyek ini dibuat untuk tujuan edukasi, riset kuantitatif, dan portofolio rekayasa perangkat lunak. Selalu uji strategi pada akun DEMO terlebih dahulu.
