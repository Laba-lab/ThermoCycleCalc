import os
import pyromat
import PyInstaller.__main__

pm_dir = os.path.dirname(pyromat.__file__)

PyInstaller.__main__.run([
    "ThermoCycleCalc_v1.6.py",
    "--onefile",
    "--windowed",
    "--name", "ThermoCycleCalc",
    "--add-data", f"{pm_dir}{os.pathsep}pyromat",
    "--hidden-import", "matplotlib.backends.backend_tkagg",
])
