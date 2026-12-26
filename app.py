import sys
import traceback
import faulthandler
from datetime import datetime

import numpy  # noqa: F401
import MetaTrader5  # noqa: F401

from PySide6.QtWidgets import QApplication, QMessageBox
from config import ROOT_DIR
from dashboard.components import STYLE, build_brand_icon
from dashboard.main_window import MainWindow

CRASH_LOG_PATH = ROOT_DIR / "crash_log.txt"


def _install_crash_guards():
    """Pasang penangkap crash global agar setiap error tercatat rapi ke crash_log.txt."""
    try:
        fh = open(CRASH_LOG_PATH, "a", encoding="utf-8")
        faulthandler.enable(file=fh, all_threads=True)
    except Exception:
        pass

    def _excepthook(exc_type, exc_value, exc_tb):
        err_txt = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            with open(CRASH_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(f"\n=== CRASH {datetime.now():%Y-%m-%d %H:%M:%S} ===\n{err_txt}")
        except Exception:
            pass
        try:
            if QApplication.instance() is not None:
                QMessageBox.critical(
                    None,
                    "ZAMAN QUANT AI v10.0 — Error",
                    f"Terjadi kesalahan tak terduga:\n{exc_value}\n\nDetail tersimpan di:\n{CRASH_LOG_PATH}",
                )
        except Exception:
            pass
        sys.__excepthook__(exc_type, exc_value, exc_tb)

    sys.excepthook = _excepthook


def main():
    _install_crash_guards()
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    app.setWindowIcon(build_brand_icon(64))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
