@echo off
:: Run PySysWatt as Administrator
powershell -Command "Start-Process python -ArgumentList '%~dp0pysyswatt.py' -Verb RunAs"
