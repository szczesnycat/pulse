"""FPS (PresentMon) and CPU sensors (LibreHardwareMonitor + PawnIO). Both need admin rights.
Made by The_Histi"""
import csv
import ctypes
import glob
import io
import os
import subprocess
import sys
import threading
import time
from collections import deque

BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


# --------------------------------------------------------------------------- FPS
def find_presentmon():
    """Official Intel PresentMon shipped next to Pulse (the NVIDIA FrameView copy stays silent standalone)."""
    hits = sorted(glob.glob(os.path.join(BASE, "PresentMon*.exe")))
    return hits[-1] if hits else None


class FpsMeter:
    """Runs PresentMon for one process and keeps recent frame times."""
    def __init__(self):
        self.exe = find_presentmon()
        self.proc = None
        self.pid = None
        self.frames = deque()      # (wall_time, ms)
        self.lock = threading.Lock()
        self.error = "" if self.exe else "PresentMon не найден"

    def start(self, pid):
        if self.pid == pid and self.proc and self.proc.poll() is None:
            return
        self.stop()
        if not self.exe:
            return
        self.pid = pid
        self.frames.clear()
        try:
            self.proc = subprocess.Popen(
                [self.exe, "--process_id", str(pid), "--output_stdout", "--no_console_stats",
                 "--stop_existing_session", "--session_name", "PulseFPS", "--terminate_on_proc_exit"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1,
                creationflags=0x08000000)  # CREATE_NO_WINDOW
        except OSError as e:
            self.error = str(e)
            return
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        p = self.proc
        col = chain = None
        counts = {}
        for line in p.stdout:
            if col is None:
                head = [h.strip() for h in line.split(",")]
                low = [h.lower() for h in head]
                for name in ("msbetweenpresents", "msbetweenappstart", "frametime"):
                    if name in low:
                        col = low.index(name)
                        break
                chain = low.index("swapchainaddress") if "swapchainaddress" in low else None
                if col is None:
                    self.error = "Непонятный вывод PresentMon"
                    return
                continue
            parts = line.rstrip("\n").split(",")
            if len(parts) <= col:
                continue
            try:
                ms = float(parts[col])
            except ValueError:
                continue
            if chain is not None:          # games may have extra swap chains (launcher, overlay): keep the busiest
                c = parts[chain]
                counts[c] = counts.get(c, 0) + 1
                if c != max(counts, key=counts.get):
                    continue
            if 0 < ms < 2000:
                with self.lock:
                    self.frames.append((time.time(), ms))
                    cut = time.time() - 10
                    while self.frames and self.frames[0][0] < cut:
                        self.frames.popleft()

    def read(self):
        """(fps over last second, 1% low over last 10 s) or (None, None)."""
        now = time.time()
        with self.lock:
            fr = list(self.frames)
        last = [ms for t, ms in fr if t > now - 1.0]
        if not last:
            return None, None
        fps = 1000.0 / (sum(last) / len(last))
        allms = sorted((ms for _, ms in fr), reverse=True)
        k = max(1, len(allms) // 100)
        low = 1000.0 / (sum(allms[:k]) / k)
        return fps, low

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc, self.pid = None, None


# --------------------------------------------------------------------------- CPU sensors
class CpuSensors:
    """CPU temperature, clock and power via LibreHardwareMonitor (needs PawnIO + admin)."""
    def __init__(self):
        self.data = {}
        self.error = ""
        self.ok = False
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            import pythonnet
            pythonnet.load("netfx")
            import clr
            lhm = os.path.join(BASE, "lhm")
            sys.path.append(lhm)
            clr.AddReference(os.path.join(lhm, "LibreHardwareMonitorLib.dll"))
            from LibreHardwareMonitor.Hardware import Computer, HardwareType, SensorType
            pc = Computer()
            pc.IsCpuEnabled = True
            pc.Open()
            cpus = [h for h in pc.Hardware if h.HardwareType == HardwareType.Cpu]
            if not cpus:
                self.error = "Процессор не найден"
                return
            cpu = cpus[0]
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"[:200]
            return
        while True:
            try:
                cpu.Update()
                temp = clocks = power = None
                tprio = 99
                cl = []
                for s in cpu.Sensors:
                    if s.Value is None:
                        continue
                    v, n = float(s.Value), str(s.Name)
                    if s.SensorType == SensorType.Temperature:
                        order = ("Core (Tctl/Tdie)", "CPU Package", "Core (Tctl)", "Package", "Core Max", "Core Average")
                        pr = next((i for i, k in enumerate(order) if k in n), 50)
                        if pr < tprio and v > 0:
                            temp, tprio = v, pr
                    elif s.SensorType == SensorType.Clock and n.startswith("Core #"):
                        if v > 0:
                            cl.append(v)
                    elif s.SensorType == SensorType.Power and ("Package" in n or n == "CPU Cores"):
                        if power is None or "Package" in n:
                            power = v
                if cl:
                    clocks = max(cl)
                self.data = {"cpu_t": temp, "cpu_mhz": clocks, "cpu_w": power}
                self.ok = temp is not None
                if not self.ok:
                    self.error = "Нет датчика температуры (PawnIO установлен?)"
            except Exception as e:
                self.error = str(e)[:200]
            time.sleep(1)

    def read(self):
        return dict(self.data)
