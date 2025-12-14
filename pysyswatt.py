#!/usr/bin/env python3
"""
System Power Monitor
Monitors CPU/GPU power draw and tracks cumulative kWh usage.
Requires admin privileges to access hardware sensors.
"""

import sys
import os
import json
import time
import signal
import math
from datetime import datetime, timedelta
from pathlib import Path

# Add DLL directory to path before importing clr
script_dir = Path(__file__).parent.resolve()
dll_path = script_dir / "LibreHardwareMonitorLib.dll"

if not dll_path.exists():
    print(f"Error: LibreHardwareMonitorLib.dll not found at {dll_path}")
    print("Please download from: https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases")
    sys.exit(1)

try:
    import clr
    clr.AddReference(str(dll_path))
    from LibreHardwareMonitor.Hardware import Computer, HardwareType, SensorType
except ImportError:
    print("Error: pythonnet not installed. Run: pip install pythonnet")
    sys.exit(1)
except Exception as e:
    print(f"Error loading LibreHardwareMonitor: {e}")
    print("Make sure you're running as Administrator.")
    sys.exit(1)

try:
    from rich.console import Console
    from rich.live import Live
    from rich.table import Table
    from rich.panel import Panel
    from rich.text import Text
except ImportError:
    print("Error: rich not installed. Run: pip install rich")
    sys.exit(1)

# Data file for persistent kWh tracking
DATA_FILE = script_dir / "power_data.json"
BASELINE_POWER = 50.0  # Estimated power for motherboard, RAM, fans, etc.

console = Console()


class PowerMonitor:
    def __init__(self):
        self.computer = Computer()
        self.computer.IsCpuEnabled = True
        self.computer.IsGpuEnabled = True
        self.computer.IsMotherboardEnabled = True
        self.computer.Open()

        self.session_start = datetime.now()
        self.session_kwh = 0.0
        self.total_kwh = 0.0
        self.last_update = time.time()
        self.running = True

        self.load_data()

        # Handle graceful shutdown
        signal.signal(signal.SIGINT, self.shutdown)
        signal.signal(signal.SIGTERM, self.shutdown)

    def load_data(self):
        """Load previous kWh data from file."""
        if DATA_FILE.exists():
            try:
                with open(DATA_FILE, 'r') as f:
                    data = json.load(f)
                    self.total_kwh = data.get('total_kwh', 0.0)
            except (json.JSONDecodeError, IOError):
                self.total_kwh = 0.0

    def save_data(self):
        """Save cumulative kWh data to file."""
        try:
            with open(DATA_FILE, 'w') as f:
                json.dump({
                    'total_kwh': self.total_kwh,
                    'last_updated': datetime.now().isoformat()
                }, f, indent=2)
        except IOError as e:
            console.print(f"[red]Warning: Could not save data: {e}[/red]")

    def shutdown(self, signum=None, frame=None):
        """Handle shutdown gracefully."""
        self.running = False
        self.save_data()
        self.computer.Close()
        console.print("\n[yellow]Power data saved. Goodbye![/yellow]")
        sys.exit(0)

    def is_valid_power(self, value, max_watts=1000):
        """Check if a power value is valid (not inf, nan, negative, or unreasonably high)."""
        if value is None:
            return False
        if math.isinf(value) or math.isnan(value):
            return False
        if value < 0 or value > max_watts:
            return False
        return True

    def get_sensor_value(self, hardware, sensor_type, name_contains=None, max_valid=1000):
        """Get a sensor value from hardware."""
        hardware.Update()
        for sensor in hardware.Sensors:
            if sensor.SensorType == sensor_type:
                if name_contains is None or name_contains.lower() in sensor.Name.lower():
                    if sensor.Value is not None:
                        val = float(sensor.Value)
                        if self.is_valid_power(val, max_valid):
                            return val

        # Check sub-hardware (like individual CPU cores)
        for sub in hardware.SubHardware:
            sub.Update()
            for sensor in sub.Sensors:
                if sensor.SensorType == sensor_type:
                    if name_contains is None or name_contains.lower() in sensor.Name.lower():
                        if sensor.Value is not None:
                            val = float(sensor.Value)
                            if self.is_valid_power(val, max_valid):
                                return val
        return None

    def get_load_value(self, hardware, name_contains=None):
        """Get a load (usage %) value from hardware."""
        hardware.Update()
        for sensor in hardware.Sensors:
            if sensor.SensorType == SensorType.Load:
                if name_contains is None or name_contains.lower() in sensor.Name.lower():
                    if sensor.Value is not None:
                        val = float(sensor.Value)
                        if 0 <= val <= 100:
                            return val

        for sub in hardware.SubHardware:
            sub.Update()
            for sensor in sub.Sensors:
                if sensor.SensorType == SensorType.Load:
                    if name_contains is None or name_contains.lower() in sensor.Name.lower():
                        if sensor.Value is not None:
                            val = float(sensor.Value)
                            if 0 <= val <= 100:
                                return val
        return None

    def get_temp_value(self, hardware, name_contains=None):
        """Get a temperature value from hardware."""
        hardware.Update()
        for sensor in hardware.Sensors:
            if sensor.SensorType == SensorType.Temperature:
                if name_contains is None or name_contains.lower() in sensor.Name.lower():
                    if sensor.Value is not None:
                        val = float(sensor.Value)
                        if 0 <= val <= 150:  # Reasonable temp range
                            return val

        for sub in hardware.SubHardware:
            sub.Update()
            for sensor in sub.Sensors:
                if sensor.SensorType == SensorType.Temperature:
                    if name_contains is None or name_contains.lower() in sensor.Name.lower():
                        if sensor.Value is not None:
                            val = float(sensor.Value)
                            if 0 <= val <= 150:
                                return val
        return None

    def get_readings(self):
        """Get current power, usage, and temperature readings from all hardware."""
        cpu_power = None
        gpu_power = None
        cpu_load = None
        gpu_load = None
        cpu_temp = None
        gpu_temp = None

        for hardware in self.computer.Hardware:
            hardware.Update()

            # CPU
            if hardware.HardwareType in [HardwareType.Cpu]:
                # Power: Try "package" power first (max 500W for desktop CPUs)
                power = self.get_sensor_value(hardware, SensorType.Power, "package", max_valid=500)
                if power is None:
                    power = self.get_sensor_value(hardware, SensorType.Power, "cores", max_valid=500)
                if power is None:
                    power = self.get_sensor_value(hardware, SensorType.Power, None, max_valid=500)
                if power is not None:
                    cpu_power = power

                # Load: Try "total" first
                load = self.get_load_value(hardware, "total")
                if load is None:
                    load = self.get_load_value(hardware, None)
                if load is not None:
                    cpu_load = load

                # Temp: Try "package" or "core" first
                temp = self.get_temp_value(hardware, "package")
                if temp is None:
                    temp = self.get_temp_value(hardware, "core")
                if temp is None:
                    temp = self.get_temp_value(hardware, None)
                if temp is not None:
                    cpu_temp = temp

            # GPU
            elif hardware.HardwareType in [HardwareType.GpuNvidia, HardwareType.GpuAmd, HardwareType.GpuIntel]:
                # Power (max 800W for high-end GPUs)
                power = self.get_sensor_value(hardware, SensorType.Power, None, max_valid=800)
                if power is not None:
                    gpu_power = power

                # Load: Try "core" first (GPU core utilization)
                load = self.get_load_value(hardware, "core")
                if load is None:
                    load = self.get_load_value(hardware, None)
                if load is not None:
                    gpu_load = load

                # Temp: Try "core" first
                temp = self.get_temp_value(hardware, "core")
                if temp is None:
                    temp = self.get_temp_value(hardware, None)
                if temp is not None:
                    gpu_temp = temp

        return cpu_power, gpu_power, cpu_load, gpu_load, cpu_temp, gpu_temp

    def update_kwh(self, total_power):
        """Update kWh counters based on elapsed time."""
        now = time.time()
        elapsed_hours = (now - self.last_update) / 3600.0
        self.last_update = now

        if total_power is not None and total_power > 0:
            kwh_increment = (total_power / 1000.0) * elapsed_hours
            self.session_kwh += kwh_increment
            self.total_kwh += kwh_increment

    def format_duration(self, start_time):
        """Format duration since start time."""
        delta = datetime.now() - start_time
        hours, remainder = divmod(int(delta.total_seconds()), 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours}h {minutes}m"
        elif minutes > 0:
            return f"{minutes}m {seconds}s"
        else:
            return f"{seconds}s"

    def create_display(self, cpu_power, gpu_power, cpu_load, gpu_load, cpu_temp, gpu_temp):
        """Create the display table."""
        table = Table(show_header=False, box=None, padding=(0, 1))
        table.add_column("Label", style="cyan", width=10)
        table.add_column("Value", style="white", width=14, justify="right")

        # CPU readings
        cpu_pwr_str = f"{cpu_power:.1f} W" if cpu_power else "N/A"
        cpu_temp_str = f"{cpu_temp:.0f}C" if cpu_temp is not None else "N/A"
        cpu_load_str = f"{cpu_load:.0f}%" if cpu_load is not None else "N/A"
        table.add_row("CPU Power:", cpu_pwr_str)
        table.add_row("CPU Usage:", f"{cpu_load_str} {cpu_temp_str}")

        table.add_row("", "")

        # GPU readings
        gpu_pwr_str = f"{gpu_power:.1f} W" if gpu_power else "N/A"
        gpu_temp_str = f"{gpu_temp:.0f}C" if gpu_temp is not None else "N/A"
        gpu_load_str = f"{gpu_load:.0f}%" if gpu_load is not None else "N/A"
        table.add_row("GPU Power:", gpu_pwr_str)
        table.add_row("GPU Usage:", f"{gpu_load_str} {gpu_temp_str}")

        table.add_row("", "")

        # Total power
        table.add_row("Other:", f"~{BASELINE_POWER:.0f} W")
        measured = (cpu_power or 0) + (gpu_power or 0)
        total = measured + BASELINE_POWER
        table.add_row(Text("─" * 12, style="dim"), Text("─" * 10, style="dim"))
        table.add_row(Text("TOTAL:", style="bold green"), Text(f"{total:.1f} W", style="bold green"))

        table.add_row("", "")

        # kWh tracking
        session_duration = self.format_duration(self.session_start)
        table.add_row("Session:", f"{self.session_kwh:.4f} kWh")
        table.add_row("Duration:", session_duration)
        table.add_row(Text("All-time:", style="bold yellow"), Text(f"{self.total_kwh:.2f} kWh", style="bold yellow"))

        panel = Panel(
            table,
            title="[bold blue]POWER MONITOR[/bold blue]",
            subtitle="[dim]Ctrl+C to save & exit[/dim]",
            border_style="blue",
            width=40
        )
        return panel

    def run(self):
        """Main monitoring loop."""
        console.print("[green]Starting power monitor...[/green]")
        console.print("[dim]Note: Run as Administrator for best results[/dim]\n")

        # Initial reading
        cpu_power, gpu_power, cpu_load, gpu_load, cpu_temp, gpu_temp = self.get_readings()

        if cpu_power is None and gpu_power is None:
            console.print("[yellow]Warning: No power sensors detected.[/yellow]")
            console.print("[yellow]This may be because:[/yellow]")
            console.print("[yellow]  - Not running as Administrator[/yellow]")
            console.print("[yellow]  - Your hardware doesn't support power reporting[/yellow]")
            console.print("[yellow]  - Sensors are not available on this system[/yellow]\n")

        try:
            with Live(self.create_display(cpu_power, gpu_power, cpu_load, gpu_load, cpu_temp, gpu_temp),
                     console=console,
                     refresh_per_second=1,
                     screen=False) as live:
                while self.running:
                    cpu_power, gpu_power, cpu_load, gpu_load, cpu_temp, gpu_temp = self.get_readings()

                    # Calculate total for kWh tracking
                    measured = (cpu_power or 0) + (gpu_power or 0)
                    total = measured + BASELINE_POWER
                    self.update_kwh(total)

                    live.update(self.create_display(cpu_power, gpu_power, cpu_load, gpu_load, cpu_temp, gpu_temp))
                    time.sleep(1)
        except KeyboardInterrupt:
            self.shutdown()


def main():
    # Check for admin on Windows
    if sys.platform == 'win32':
        try:
            import ctypes
            if not ctypes.windll.shell32.IsUserAnAdmin():
                console.print("[yellow]Warning: Not running as Administrator.[/yellow]")
                console.print("[yellow]Some sensors may not be available.[/yellow]\n")
        except:
            pass

    monitor = PowerMonitor()
    monitor.run()


if __name__ == "__main__":
    main()
