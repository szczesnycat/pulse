# Pulse

Запускает игру и показывает поверх неё **FPS**, температуру и загрузку процессора и видеокарты.

<p>
<img src="assets/overlay.png" alt="Оверлей Pulse" height="300">
&nbsp;
<img src="assets/launcher.png" alt="Окно Pulse" height="300">
</p>

**Сайт:** https://szczesnycat.github.io/pulse/

## Что показывает

- **FPS** и **1% low** (просадки) — через [PresentMon](https://github.com/GameTechDev/PresentMon) от Intel
- **Процессор:** температура, загрузка, частота, мощность — через [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor)
- **Видеокарта NVIDIA:** температура, загрузка, видеопамять, мощность и частота
- **Память:** сколько занято всего и сколько ест сама игра
- Время в игре

Цвет подсказывает, всё ли в порядке: зелёный — норма, жёлтый — горячо или под завязку, красный — пора разбираться.

## Как пользоваться

1. Запусти `Pulse.exe` (попросит права администратора — без них Windows не отдаёт FPS и датчики процессора).
2. Выбери игру — Pulse сам находит игры из Steam, Epic и Rockstar, можно добавить любой `.exe`.
3. Нажми **Играть**. Панель появится в выбранном углу и закроется вместе с игрой.

- **Ctrl+Shift+O** — скрыть / показать панель
- В игре ставь режим **«Оконный без рамки»**: поверх эксклюзивного полноэкранного режима Windows рисовать не даёт.

## Требования

- Windows 10/11 64-бит
- Для температуры процессора — драйвер [PawnIO](https://pawnio.eu) (ставится отдельно, подписан)
- Температура видеокарты — пока только NVIDIA

## Скачать

Готовая сборка — в [Releases](../../releases). Распакуй архив целиком и запусти `Pulse.exe`.

## Сборка из исходников

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python app.py
.venv\Scripts\pyinstaller --windowed --uac-admin --name Pulse --icon pulse.ico --add-data "lhm;lhm" --add-binary "PresentMon-2.6.1-x64.exe;." --collect-all pythonnet --collect-all clr_loader --hidden-import clr app.py
```

## Сторонние компоненты

| Компонент | Лицензия |
|---|---|
| [PresentMon](https://github.com/GameTechDev/PresentMon) (Intel), `PresentMon-2.6.1-x64.exe` | MIT — [LICENSE-PresentMon.txt](LICENSE-PresentMon.txt) |
| [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) v0.9.6, папка `lhm/` | MPL-2.0 — [lhm/LICENSE-LibreHardwareMonitor.txt](lhm/LICENSE-LibreHardwareMonitor.txt), исходники по ссылке |
| [Qt for Python](https://doc.qt.io/qtforpython/) | LGPL-3.0 |
| [pythonnet](https://github.com/pythonnet/pythonnet), [psutil](https://github.com/giampaolo/psutil), [nvidia-ml-py](https://pypi.org/project/nvidia-ml-py/) | MIT / BSD |

---

Made by The_Histi · MIT License
