"""Pulse — запускает игру и показывает поверх неё температуру и загрузку железа.
Made by The_Histi"""
import ctypes
import glob
import json
import os
import re
import subprocess
import sys
import time
import winreg
from ctypes import wintypes

import psutil
import extra
from PySide6.QtCore import Qt, QTimer, QAbstractNativeEventFilter, QPoint
from PySide6.QtGui import QColor, QPainter, QFont, QIcon, QPixmap, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QListWidget, QListWidgetItem, QLineEdit, QFileDialog, QComboBox, QMessageBox, QFrame)

try:
    import pynvml
    pynvml.nvmlInit()
    GPU = pynvml.nvmlDeviceGetHandleByIndex(0)
    GPU_NAME = pynvml.nvmlDeviceGetName(GPU)
    GPU_NAME = GPU_NAME.decode() if isinstance(GPU_NAME, bytes) else GPU_NAME
except Exception:
    GPU, GPU_NAME = None, ""

APP = "Pulse"
DATA = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP)
CFG = os.path.join(DATA, "config.json")
ACCENT, GREEN, AMBER, RED, MUTED = "#ff7a45", "#3ecf8e", "#f5b14c", "#ff5c5c", "#7d8494"
HOTKEY_ID = 0x5150
SKIP = re.compile(r"redistributable|proton|steam linux runtime|steamvr|steamworks|soundtrack|dedicated server|sdk|obs studio|soundpad|wallpaper engine", re.I)

QSS = f"""
* {{ font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 13px; color: #e8e9ee; }}
#root {{ background: #0f0f12; }}
#title {{ font-size: 22px; font-weight: 700; }}
#sub {{ color: {MUTED}; }}
QListWidget {{ background: #15151a; border: 1px solid #22222a; border-radius: 12px; outline: 0; padding: 6px; }}
QListWidget::item {{ padding: 10px 12px; border-radius: 8px; margin: 1px 0; }}
QListWidget::item:hover {{ background: #1c1c23; }}
QListWidget::item:selected {{ background: #2a1d17; color: white; }}
QPushButton {{ background: #1a1a20; border: 1px solid #26262f; border-radius: 9px; padding: 8px 14px; }}
QPushButton:hover {{ background: #22222a; }}
QPushButton#primary {{ background: {ACCENT}; border: none; color: white; font-weight: 600; padding: 9px 22px; }}
QPushButton#primary:hover {{ background: #ff8f61; }}
QPushButton#primary:disabled {{ background: #3a2a24; color: #8a7a74; }}
QComboBox {{ background: #1a1a20; border: 1px solid #26262f; border-radius: 9px; padding: 7px 10px; }}
QComboBox QAbstractItemView {{ background: #1a1a20; border: 1px solid #26262f; selection-background-color: #2a1d17; }}
QLineEdit {{ background: #15151a; border: 1px solid #22222a; border-radius: 10px; padding: 8px 12px; }}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: #2a2a33; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
#card {{ background: #15151a; border: 1px solid #22222a; border-radius: 12px; }}
#hint {{ color: #5a5d68; font-size: 12px; }}
#credit {{ color: #3e4049; font-size: 11px; }}
"""


# --------------------------------------------------------------------------- config
def load_cfg():
    cfg = {"corner": "Слева сверху", "custom": [], "last": ""}
    try:
        cfg.update(json.load(open(CFG, encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def save_cfg(cfg):
    os.makedirs(DATA, exist_ok=True)
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)


# --------------------------------------------------------------------------- game discovery
def steam_games():
    games = []
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam")
        root = winreg.QueryValueEx(k, "SteamPath")[0]
    except OSError:
        return games
    libs = {os.path.normpath(root)}
    try:
        txt = open(os.path.join(root, "steamapps", "libraryfolders.vdf"), encoding="utf-8").read()
        libs |= {os.path.normpath(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', txt)}
    except OSError:
        pass
    for lib in libs:
        for acf in glob.glob(os.path.join(lib, "steamapps", "appmanifest_*.acf")):
            try:
                t = open(acf, encoding="utf-8", errors="ignore").read()
                name = re.search(r'"name"\s+"([^"]+)"', t).group(1)
                appid = re.search(r'"appid"\s+"(\d+)"', t).group(1)
                inst = re.search(r'"installdir"\s+"([^"]+)"', t).group(1)
            except (OSError, AttributeError):
                continue
            if SKIP.search(name):
                continue
            folder = os.path.join(lib, "steamapps", "common", inst)
            if os.path.isdir(folder):
                games.append({"name": name, "folder": folder, "launch": f"steam://rungameid/{appid}", "src": "Steam"})
    return games


def rockstar_games():
    games = []
    for hive in (r"SOFTWARE\WOW6432Node\Rockstar Games", r"SOFTWARE\Rockstar Games"):
        try:
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, hive)
        except OSError:
            continue
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(k, i)
            except OSError:
                break
            i += 1
            if sub in ("Launcher", "Rockstar Games Social Club", "Social Club"):
                continue
            try:
                folder = winreg.QueryValueEx(winreg.OpenKey(k, sub), "InstallFolder")[0]
            except OSError:
                continue
            if not os.path.isdir(folder):
                continue
            exe = next((p for p in glob.glob(os.path.join(folder, "Play*.exe"))), None) or \
                next((p for p in glob.glob(os.path.join(folder, "*.exe")) if "uninstall" not in p.lower()), None)
            if exe:
                games.append({"name": sub, "folder": folder, "launch": exe, "src": "Rockstar"})
    return games


def epic_games():
    games = []
    for m in glob.glob(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests\*.item"):
        try:
            d = json.load(open(m, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        folder, exe = d.get("InstallLocation", ""), d.get("LaunchExecutable", "")
        if folder and os.path.isdir(folder) and exe:
            games.append({"name": d.get("DisplayName", exe), "folder": folder,
                          "launch": f"com.epicgames.launcher://apps/{d.get('AppName')}?action=launch&silent=true",
                          "src": "Epic"})
    return games


def all_games(cfg):
    seen, out = set(), []
    for g in rockstar_games() + steam_games() + epic_games() + cfg["custom"]:
        key = os.path.normcase(g["folder"])
        if key not in seen:
            seen.add(key)
            out.append(g)
    return sorted(out, key=lambda g: g["name"].lower())


def find_game_process(folder):
    """The game's own process: the biggest one (by RAM) whose exe lives inside its folder."""
    folder = os.path.normcase(os.path.abspath(folder)) + os.sep
    best = None
    for p in psutil.process_iter(["exe", "memory_info", "name"]):
        exe = p.info.get("exe")
        if not exe or not os.path.normcase(exe).startswith(folder):
            continue
        n = (p.info.get("name") or "").lower()
        if n.startswith(("play", "launcher", "unins", "crash", "setup")):
            continue
        mem = p.info["memory_info"].rss if p.info.get("memory_info") else 0
        if best is None or mem > best[1]:
            best = (p, mem)
    return best[0] if best else None


# --------------------------------------------------------------------------- sensors
class Sensors:
    def __init__(self):
        psutil.cpu_percent(None)

    def read(self, proc=None):
        s = {"cpu": psutil.cpu_percent(None), "ram": psutil.virtual_memory()}
        if GPU is not None:
            try:
                s["gpu_t"] = pynvml.nvmlDeviceGetTemperature(GPU, pynvml.NVML_TEMPERATURE_GPU)
                s["gpu_u"] = pynvml.nvmlDeviceGetUtilizationRates(GPU).gpu
                mem = pynvml.nvmlDeviceGetMemoryInfo(GPU)
                s["vram"] = (mem.used, mem.total)
                s["gpu_w"] = pynvml.nvmlDeviceGetPowerUsage(GPU) / 1000
                s["gpu_mhz"] = pynvml.nvmlDeviceGetClockInfo(GPU, pynvml.NVML_CLOCK_GRAPHICS)
            except Exception:
                pass
        if proc is not None:
            try:
                s["game_ram"] = proc.memory_info().rss
            except (psutil.Error, OSError):
                pass
        return s


def temp_color(t):
    return GREEN if t < 70 else AMBER if t < 82 else RED


def load_color(u):
    return "#e8e9ee" if u < 90 else AMBER


# --------------------------------------------------------------------------- overlay
class Overlay(QWidget):
    def __init__(self, corner):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.corner = corner
        self.rows = []
        self.title = ""
        self.started = time.time()
        self.setFixedSize(260, 10)

    def set_rows(self, title, rows):
        self.title, self.rows = title, rows
        h = 38 + 22 * len(rows)
        if self.height() != h:
            self.setFixedSize(260, h)
            self.place()
        self.update()

    def place(self):
        scr = QApplication.primaryScreen().geometry()
        m = 14
        x = scr.left() + m if "Слева" in self.corner else scr.right() - self.width() - m
        y = scr.top() + m if "сверху" in self.corner else scr.bottom() - self.height() - m
        self.move(x, y)

    def keep_on_top(self):
        hwnd = int(self.winId())
        ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # TOPMOST, no move/size/activate

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(12, 12, 16, 190))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 12, 12)
        p.setBrush(QColor(ACCENT))
        p.drawRoundedRect(12, 14, 4, 12, 2, 2)
        f = QFont("Segoe UI", 9); f.setBold(True); p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(24, 12, 150, 16, Qt.AlignLeft | Qt.AlignVCenter, self.title[:22])
        f.setBold(False); f.setPointSizeF(8.5); p.setFont(f)
        p.setPen(QColor(MUTED))
        el = int(time.time() - self.started)
        p.drawText(0, 12, self.width() - 12, 16, Qt.AlignRight | Qt.AlignVCenter,
                   f"{el // 3600}:{el % 3600 // 60:02d}:{el % 60:02d}")
        y = 36
        for label, value, color in self.rows:
            f.setBold(False); f.setPointSizeF(9); p.setFont(f)
            p.setPen(QColor(MUTED))
            p.drawText(14, y, 90, 20, Qt.AlignLeft | Qt.AlignVCenter, label)
            f.setBold(True); p.setFont(f)
            p.setPen(QColor(color))
            p.drawText(90, y, self.width() - 104, 20, Qt.AlignRight | Qt.AlignVCenter, value)
            y += 22


# --------------------------------------------------------------------------- global hotkey
class HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.cb = callback

    def nativeEventFilter(self, etype, msg):
        if etype == b"windows_generic_MSG":
            m = wintypes.MSG.from_address(int(msg))
            if m.message == 0x0312 and m.wParam == HOTKEY_ID:  # WM_HOTKEY
                self.cb()
                return True, 0
        return False, 0


# --------------------------------------------------------------------------- launcher window
def app_icon():
    pm = QPixmap(64, 64); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(ACCENT)); p.setPen(Qt.NoPen); p.drawRoundedRect(4, 4, 56, 56, 16, 16)
    pen = QPen(QColor("white"), 5); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen); p.setBrush(Qt.NoBrush)
    path = QPainterPath(); path.moveTo(13, 34); path.lineTo(23, 34); path.lineTo(28, 22)
    path.lineTo(35, 44); path.lineTo(41, 30); path.lineTo(51, 30)
    p.drawPath(path); p.end()
    return QIcon(pm)


class Launcher(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = load_cfg()
        self.setObjectName("root")
        self.setWindowTitle(APP)
        self.setWindowIcon(app_icon())
        self.resize(540, 760)
        self.sensors = Sensors()
        self.admin = extra.is_admin()
        self.fps = extra.FpsMeter()
        self.cpu = extra.CpuSensors() if self.admin else None
        self.overlay = None
        self.game = None        # dict of the game being watched
        self.proc = None        # its psutil.Process once found
        self.wait_until = 0

        v = QVBoxLayout(self); v.setContentsMargins(22, 20, 22, 16); v.setSpacing(12)
        t = QLabel(f"<span style='color:{ACCENT}'>●</span> {APP}"); t.setObjectName("title")
        v.addWidget(t)
        sub = QLabel("Выбери игру — во время игры в углу экрана будут температура и загрузка железа")
        sub.setObjectName("sub"); sub.setWordWrap(True)
        v.addWidget(sub)

        self.search = QLineEdit(); self.search.setPlaceholderText("Поиск игры")
        self.search.textChanged.connect(self.filter)
        v.addWidget(self.search)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _: self.start())
        v.addWidget(self.list, 1)

        row = QHBoxLayout()
        add = QPushButton("＋ Добавить игру"); add.clicked.connect(self.add_custom)
        row.addWidget(add); row.addStretch()
        row.addWidget(QLabel("Угол:"))
        self.corner = QComboBox(); self.corner.addItems(["Слева сверху", "Справа сверху", "Слева снизу", "Справа снизу"])
        self.corner.setCurrentText(self.cfg["corner"])
        self.corner.currentTextChanged.connect(self.corner_changed)
        row.addWidget(self.corner)
        v.addLayout(row)

        card = QFrame(); card.setObjectName("card")
        cv = QVBoxLayout(card); cv.setContentsMargins(16, 12, 16, 12)
        self.live = QLabel("…"); self.live.setTextFormat(Qt.RichText)
        cv.addWidget(self.live)
        v.addWidget(card)

        self.go = QPushButton("Играть"); self.go.setObjectName("primary"); self.go.clicked.connect(self.start)
        v.addWidget(self.go)
        hint = QLabel("Ctrl+Shift+O — скрыть/показать оверлей. В игре ставь «Оконный без рамки»,\n"
                      "поверх «Полноэкранного» режима Windows рисовать не даёт.")
        hint.setObjectName("hint")
        v.addWidget(hint)
        cr = QLabel("Made by The_Histi"); cr.setObjectName("credit"); cr.setAlignment(Qt.AlignRight)
        v.addWidget(cr)

        self.fill()
        self.list.currentRowChanged.connect(lambda _: self.update_button())
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(1000)
        QTimer.singleShot(100, self.tick)

        ok = ctypes.windll.user32.RegisterHotKey(None, HOTKEY_ID, 0x0002 | 0x0004 | 0x4000, ord("O"))  # Ctrl+Shift, no repeat
        self.hk = HotkeyFilter(self.toggle_overlay)
        QApplication.instance().installNativeEventFilter(self.hk)
        self.hotkey_ok = bool(ok)

    # ------------------------------------------------------------- list
    def fill(self):
        self.games = all_games(self.cfg)
        self.list.clear()
        sel = 0
        for i, g in enumerate(self.games):
            it = QListWidgetItem(f"{g['name']}")
            it.setToolTip(g["folder"])
            it.setData(Qt.UserRole, g)
            self.list.addItem(it)
            if g["folder"] == self.cfg.get("last"):
                sel = i
        if self.games:
            self.list.setCurrentRow(sel)
        else:
            self.list.addItem(QListWidgetItem("Игры не найдены — добавь вручную"))

    def filter(self, text):
        text = text.lower().strip()
        first = None
        for i in range(self.list.count()):
            it = self.list.item(i)
            hide = bool(text) and text not in it.text().lower()
            it.setHidden(hide)
            if not hide and first is None:
                first = i
        cur = self.list.currentItem()
        if first is not None and (cur is None or cur.isHidden()):
            self.list.setCurrentRow(first)

    def selected(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def add_custom(self):
        exe, _ = QFileDialog.getOpenFileName(self, "Выбери .exe игры", "C:/", "Программы (*.exe)")
        if not exe:
            return
        name = os.path.splitext(os.path.basename(exe))[0]
        g = {"name": name, "folder": os.path.dirname(exe), "launch": exe, "src": "Своя"}
        self.cfg["custom"].append(g)
        save_cfg(self.cfg)
        self.fill()

    def corner_changed(self, c):
        self.cfg["corner"] = c
        save_cfg(self.cfg)
        if self.overlay:
            self.overlay.corner = c
            self.overlay.place()

    def update_button(self):
        g = self.selected()
        if self.game:
            self.go.setText(f"Остановить оверлей · {self.game['name'][:28]}")
        elif g and find_game_process(g["folder"]):
            self.go.setText("Игра уже запущена — показать оверлей")
        else:
            self.go.setText("Играть")
        self.go.setEnabled(bool(g) or bool(self.game))

    # ------------------------------------------------------------- run
    def start(self):
        if self.game:
            self.stop()
            return
        g = self.selected()
        if not g:
            return
        self.cfg["last"] = g["folder"]
        save_cfg(self.cfg)
        self.game, self.proc = g, find_game_process(g["folder"])
        if self.proc is None:
            try:
                os.startfile(g["launch"])
            except OSError as e:
                QMessageBox.warning(self, APP, f"Не получилось запустить:\n{e}")
                self.game = None
                return
            self.wait_until = time.time() + 180   # launchers can take a while
        self.overlay = Overlay(self.cfg["corner"])
        self.overlay.started = time.time()
        self.overlay.set_rows(g["name"], [("Запуск…", "", MUTED)])
        self.overlay.show()
        self.overlay.keep_on_top()
        self.showMinimized()
        self.update_button()

    def stop(self):
        if self.overlay:
            self.overlay.close()
        self.overlay, self.game, self.proc = None, None, None
        self.fps.stop()
        self.update_button()

    def toggle_overlay(self):
        if self.overlay:
            self.overlay.setVisible(not self.overlay.isVisible())
            if self.overlay.isVisible():
                self.overlay.keep_on_top()

    def tick(self):
        if self.game and (self.proc is None or not self.proc.is_running()):
            found = find_game_process(self.game["folder"])
            if found:
                if self.proc is None and self.overlay:
                    self.overlay.started = time.time()
                self.proc = found
            elif self.proc is not None or time.time() > self.wait_until:
                self.stop()          # game closed (or never started)
                self.showNormal(); self.activateWindow()
        s = self.sensors.read(self.proc)
        rows = []
        if "gpu_t" in s:
            rows += [("GPU", f"{s['gpu_t']}°C", temp_color(s["gpu_t"])),
                     ("GPU загрузка", f"{s['gpu_u']}%", load_color(s["gpu_u"])),
                     ("Видеопамять", f"{s['vram'][0] / 2**30:.1f} / {s['vram'][1] / 2**30:.0f} ГБ", "#e8e9ee"),
                     ("GPU мощность", f"{s['gpu_w']:.0f} Вт · {s['gpu_mhz']} МГц", "#e8e9ee")]
        c = self.cpu.read() if self.cpu else {}
        if c.get("cpu_t") is not None:
            rows.append(("CPU", f"{c['cpu_t']:.0f}°C", temp_color(c["cpu_t"] - 10)))  # Ryzen runs hotter by design
        extra_cpu = ""
        if c.get("cpu_mhz"):
            extra_cpu += f" · {c['cpu_mhz'] / 1000:.1f} ГГц"
        if c.get("cpu_w"):
            extra_cpu += f" · {c['cpu_w']:.0f} Вт"
        rows += [("CPU загрузка", f"{s['cpu']:.0f}%{extra_cpu}", load_color(s["cpu"])),
                 ("ОЗУ", f"{s['ram'].used / 2**30:.1f} / {s['ram'].total / 2**30:.0f} ГБ",
                  AMBER if s["ram"].percent > 90 else "#e8e9ee")]
        if "game_ram" in s:
            rows.append(("Игра ест", f"{s['game_ram'] / 2**30:.1f} ГБ ОЗУ", "#e8e9ee"))
        if self.proc is not None and self.admin:
            self.fps.start(self.proc.pid)
            fps, low = self.fps.read()
            if fps:
                col = GREEN if fps >= 60 else AMBER if fps >= 30 else RED
                rows.insert(0, ("FPS", f"{fps:.0f}  ·  1% low {low:.0f}", col))
            else:
                rows.insert(0, ("FPS", "…", MUTED))
        if not self.admin:
            rows.append(("FPS / CPU °C", "нужен запуск от админа", MUTED))
        elif self.cpu and not self.cpu.ok and self.cpu.error:
            rows.append(("CPU °C", self.cpu.error[:28], MUTED))
        if self.overlay:
            if self.proc is None:
                rows.insert(0, ("Ждём игру…", "", MUTED))
            self.overlay.set_rows(self.game["name"], rows)
            if int(time.time()) % 3 == 0 and self.overlay.isVisible():
                self.overlay.keep_on_top()
        html = "<table width='100%' cellspacing='0' cellpadding='3'>" + "".join(
            f"<tr><td style='color:{MUTED}'>{a}</td><td align='right' style='color:{c};font-weight:600'>{b}</td></tr>"
            for a, b, c in rows) + "</table>"
        if GPU_NAME:
            html = f"<div style='color:{MUTED};font-size:12px'>{GPU_NAME}</div>" + html
        self.live.setText(html)
        if not self.game and int(time.time()) % 5 == 0:
            self.update_button()

    def closeEvent(self, e):
        ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
        self.fps.stop()
        if self.overlay:
            self.overlay.close()
        e.accept()


def selftest(out):
    """Pulse.exe --selftest file.json : checks sensors in the built app, then exits."""
    res = {"admin": extra.is_admin()}
    cpu, fps = extra.CpuSensors(), extra.FpsMeter()
    pid = next((p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "rdr2.exe"), None)
    if pid:
        fps.start(pid)
    time.sleep(8)
    res.update(cpu=cpu.read(), cpu_err=cpu.error, fps=fps.read(), pm=fps.exe, gpu=Sensors().read().get("gpu_t"))
    fps.stop()
    json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, default=str)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2])
        return
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TheHisti.Pulse")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    w = Launcher()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
