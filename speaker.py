"""Windows tray application. A VB-CABLE dedicated to one player is required."""
import asyncio
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import winreg

import comtypes
import pyatv
from pyatv.const import Protocol
from pycaw.utils import AudioSession, AudioUtilities, IAudioSessionControl2
import sounddevice as sd
from PIL import Image, ImageDraw
from pystray import Icon, Menu, MenuItem as Item

from bridge import LiveWave, allowed

HOME = Path(os.environ["LOCALAPPDATA"]) / "AppSpeaker"
HOME.mkdir(exist_ok=True)
CONFIG = HOME / "settings.json"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
SCRIPT = Path(__file__).resolve()
PLAYER = "Folia.exe"
selected = ""
devices = {}
paused = False
refresh = threading.Event()
stop = threading.Event()
status = "正在启动"


def startup(enable):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if enable:
            command = subprocess.list2cmdline([str(Path(sys.executable).with_name("pythonw.exe")), str(SCRIPT)])
            winreg.SetValueEx(key, "AppSpeaker", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "AppSpeaker")
            except FileNotFoundError:
                pass


def autorun(item):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return str(SCRIPT) in winreg.QueryValueEx(key, "AppSpeaker")[0]
    except FileNotFoundError:
        return False


def show(msg):
    global status
    if status != msg and not stop.is_set():
        status = msg
        icon.title = "AppSpeaker · " + msg[:44]
        icon.update_menu()


def choose(key):
    def save():
        global selected
        selected = key
        CONFIG.write_text(json.dumps({"speaker": key, "player": PLAYER}), encoding="utf8")
        refresh.set()
    return save


def toggle():
    global paused
    paused = not paused
    refresh.set()


def quit_app():
    stop.set()
    icon.stop()


def menu():
    yield Item(status, None, enabled=False)
    yield Item("重新搜索音箱", lambda: refresh.set(), default=True)
    for key, cfg in devices.items():
        yield Item(("✓ " if key == selected else "") + cfg.name.replace("&", "&&") +
                   " · " + key[:5], choose(key))
    yield Menu.SEPARATOR
    yield Item("恢复转发" if paused else "暂停转发", toggle)
    yield Item("登录时启动", lambda: startup(not autorun(None)), checked=autorun)
    yield Item("打开音量合成器", lambda: os.startfile("ms-settings:apps-volume"))
    yield Item("使用说明", lambda: os.startfile(str(SCRIPT.with_name("Guide.txt"))))
    yield Item("退出", quit_app)


class Cable:
    def __init__(self):
        outputs = [d for d in AudioUtilities.GetAllDevices(0, 1)
                   if (d.FriendlyName or "").upper().startswith("CABLE INPUT (VB-AUDIO")]
        indexes = [i for i, d in enumerate(sd.query_devices())
                   if d["name"].upper().startswith("CABLE OUTPUT (VB-AUDIO")
                   and d["max_input_channels"] >= 2
                   and sd.query_hostapis(d["hostapi"])["name"] == "Windows WASAPI"]
        if len(outputs) != 1 or len(indexes) != 1:
            raise RuntimeError("需要唯一的 VB-CABLE，安装后请重启")
        self.output = outputs[0]
        self.index = indexes[0]
        self.rate = int(sd.query_devices(self.index)["default_samplerate"])

    def check(self):
        enum = AudioUtilities.GetDeviceEnumerator()
        if any(enum.GetDefaultAudioEndpoint(0, role).GetId() == self.output.id
               for role in (0, 1, 2)):
            return "请将默认及通信输出改回电视"
        sessions = self.output.AudioSessionManager.GetSessionEnumerator()
        names = []
        for n in range(sessions.GetCount()):
            ctl = sessions.GetSession(n).QueryInterface(IAudioSessionControl2)
            session = AudioSession(ctl)
            if session.State == 1:
                proc = session.Process
                names.append(proc.name() if proc else "")
        if not names:
            return "等待 " + PLAYER + " 播放到 CABLE Input"
        if not allowed(names, PLAYER, False):
            return "已暂停 · 有其他程序使用虚拟音频线"
        return ""


async def transmit(cable, cfg):
    receiver = None
    wave = LiveWave(cable.rate)
    task = None
    last_signal = 0.0

    def capture(data, frames, timing, flags):
        nonlocal last_signal
        block = bytes(data)
        if block.count(0) != len(block):
            last_signal = time.monotonic()
        wave.push(block)

    try:
        with sd.RawInputStream(device=cable.index, channels=2, dtype="int16",
                               samplerate=cable.rate, blocksize=cable.rate // 50,
                               callback=capture) as stream:
            show("等待音乐信号")
            while not last_signal:
                if refresh.is_set() or stop.is_set() or cable.check():
                    return
                if not stream.active:
                    raise OSError()
                await asyncio.sleep(0.15)
            show("正在连接音箱")
            receiver = await asyncio.wait_for(pyatv.connect(cfg, asyncio.get_running_loop(),
                                                       protocol=Protocol.RAOP), 10)
            if refresh.is_set() or stop.is_set() or cable.check():
                return
            await receiver.audio.set_volume(25)
            task = asyncio.create_task(receiver.stream.stream_file(wave))
            show("正在发送 · " + PLAYER)
            while not refresh.is_set() and not stop.is_set():
                if task.done():
                    await task
                    raise ConnectionError()
                if not stream.active:
                    raise OSError()
                if cable.check():
                    return
                if time.monotonic() - last_signal > 45:
                    return
                await asyncio.sleep(0.2)
    finally:
        wave.done.set()
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if receiver:
            receiver.close()


async def run():
    global devices
    cable = None
    next_scan = 0
    notified = False
    while not stop.is_set():
        try:
            if refresh.is_set():
                refresh.clear()
                next_scan = 0
                cable = None
            if paused:
                show("已暂停")
            elif time.monotonic() >= next_scan:
                show("正在搜索 AirPlay 音箱")
                found = await pyatv.scan(asyncio.get_running_loop(), timeout=4, protocol=Protocol.RAOP)
                devices = {hashlib.sha256(d.get_service(Protocol.RAOP).identifier.encode()).hexdigest(): d
                           for d in found if d.get_service(Protocol.RAOP) and d.get_service(Protocol.RAOP).identifier}
                next_scan = time.monotonic() + (60 if selected in devices else 10)
                icon.update_menu()
                if not selected and devices and not notified:
                    notified = True
                    icon.notify("右键点击托盘图标，选择要使用的音箱。", "AppSpeaker")
                continue
            elif selected not in devices:
                show("请选择音箱" if devices and not selected else "未找到目标音箱 · 自动重试中")
            else:
                cable = cable or Cable()
                reason = cable.check()
                if reason:
                    show(reason)
                else:
                    await transmit(cable, devices[selected])
                    show("等待播放器")
            await asyncio.sleep(0.6)
        except Exception as exc:
            cable = None
            next_scan = 0
            show(str(exc) if str(exc).startswith("需要唯一") else "重试中 · " + type(exc).__name__)
            for _ in range(20):
                if refresh.is_set() or stop.is_set():
                    break
                await asyncio.sleep(0.4)


def worker(tray):
    comtypes.CoInitialize()
    try:
        tray.visible = True
        asyncio.run(run())
    finally:
        comtypes.CoUninitialize()


if __name__ == "__main__":
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\AppSpeaker.Tray")
    if ctypes.windll.kernel32.GetLastError() == 183:
        ctypes.windll.user32.MessageBoxW(0, "请右键点击系统托盘中的蓝色图标。", "AppSpeaker", 0)
        sys.exit()
    if CONFIG.exists():
        config = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
        selected = config.get("speaker", "")
        PLAYER = config.get("player", PLAYER)
    if "--install" in sys.argv:
        startup(True)
    image = Image.new("RGB", (64, 64), "#0757bb")
    draw = ImageDraw.Draw(image)
    draw.polygon([(8,24),(18,24),(33,11),(33,53),(18,40),(8,40)], fill="white")
    for r in (16, 26):
        draw.arc((31-r,32-r,31+r,32+r), -52,52,fill="white",width=5)
    icon = Icon("AppSpeaker", image, "AppSpeaker", Menu(menu))
    icon.run(worker)
