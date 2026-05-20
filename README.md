# PySysWatt

PySysWatt is a lightweight Windows terminal dashboard for monitoring system power usage. It reads CPU and GPU sensors through LibreHardwareMonitor, displays live wattage, temperature, and utilization, and tracks session plus all-time energy usage in kWh.

## Features

- Live CPU and GPU power readings
- CPU/GPU usage and temperature display
- Estimated total system power with a baseline for motherboard, RAM, fans, and other components
- Session energy tracking in kWh
- Persistent all-time kWh tracking via `power_data.json`
- Rich terminal UI with automatic refresh

## Requirements

- Windows
- Python 3
- Administrator access for best sensor support
- `LibreHardwareMonitorLib.dll` in the project folder

Install Python dependencies:

```bash
pip install -r requirements.txt
```

## Usage

Run the monitor directly:

```bash
python pysyswatt.py
```

Or use the included batch file to launch it with administrator privileges:

```bash
run_monitor.bat
```

Press `Ctrl+C` to stop the monitor and save cumulative power data.

## Notes

Some hardware may not expose power sensors, and readings can vary depending on device support, drivers, and administrator permissions. PySysWatt adds a default baseline estimate of `50 W` for non-CPU/GPU components when calculating total power usage.
