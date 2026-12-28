# ThermoCycleCalc

**Thermodynamic cycles calculator** for ideal gases, with a graphical interface (Tkinter) and gas properties from [PYroMat](http://www.pyromat.org/).

Part of the ThermoCalc family of thermodynamic calculators by Josip Labetic: process calculator, ideal-gas cycles, Rankine and refrigeration. A browser version of this calculator is in the ThermoCalc web app: https://thermocalc-lab.streamlit.app


Enter a few known state values, and the program solves every point of the cycle, calculates work, heat, efficiency and power, and draws the p-V and T-s diagrams.

> Companion to ThermoCalc (single thermodynamic process calculator). Same look and feel.

---

## Features

**Cycles**
- Otto
- Diesel
- Sabathe (dual)
- Brayton (Joule)
- Carnot
- Stirling (with regenerator)
- Ericsson (with regenerator)

**Calculation**
- Solves all state points (p, V, T) from any consistent set of known values, not one fixed input order.
- Values that are equal at several points (for example V2 = V3 in Otto) are shown in the same colour and entered only once.
- Optional inputs:
  - mass of the working fluid
  - compression ratio V1/V2 (pressure ratio p2/p1 for Brayton)
  - regenerator effectiveness (Stirling, Ericsson)
  - mass flow (kg/s) and/or volumetric flow at point 1 (m3/h)
- Work, heat, internal energy and entropy change of every process.
- Thermal efficiency and mean effective pressure for clockwise cycles; COP for counter-clockwise cycles.
- Power generated (or power used), expansion and compression power, heat input and output rates.
- Clear messages when values are missing, or contradict each other.
- Calculated values are written back into the empty input fields in grey text, so entered and calculated values are easy to tell apart.

**Gases**
- Any ideal gas available in PYroMat (`ig.air`, `ig.N2`, `ig.He`, `ig.CO2`, ...), with a searchable gas list.

**Diagrams and export**
- Small p-V and T-s diagrams in the main window.
- Full-size p-V and T-s windows with process colours, direction arrows, enclosed area and a navigation toolbar.
- Save diagrams as PNG, JPEG, PDF or SVG at 150, 300 or 600 DPI.
- Export all results to CSV.

**Tools**
- Built-in unit converter with tooltips (Tools > Unit converter, Ctrl+U): pressure, temperature, volume, mass, mass flow, volumetric flow, energy, power, specific energy, specific heat/entropy and density.

---
## Download (Windows)

No Python installation is needed.

1. Open the [Releases page](https://github.com/Laba-lab/ThermoCycleCalc/releases/latest).
2. Download `ThermoCycleCalc.exe` under **Assets**.
3. Run it.

Windows SmartScreen may warn about an unsigned program. This is normal for new, unsigned software. Choose **More info -> Run anyway**.

## Installation Linux and MacOS

Requirements: Python 3.9 or newer.

1. Clone the repository (or download it as a ZIP file):

git clone https://github.com/Laba-lab/ThermoCycleCalc.git

cd ThermoCycleCalc v1.6

2. Install the dependencies:

pip install -r requirements.txt

`requirements.txt`:

numpy
pyromat
matplotlib

3. Tkinter is included with the standard Python installers for Windows and macOS. On Debian/Ubuntu Linux, install it with:

sudo apt install python3-tk

4. Optional, macOS only: to show "ThermoCycles" instead of "Python" in the menu bar:

pip install pyobjc-framework-Cocoa


---

## Run

python ThermoCycleCalc_v1.6.py


---

## How to use

1. Pick a gas (type a PYroMat ID such as `ig.air`, or use **Gas > Gas names**) and a cycle.
2. Press **Load cycle**. The state table and diagrams appear.
3. Enter the known values. Units are **bar**, **cm3** and **K**. Cells with the same colour hold the same value: enter it once, in the first cell of the group.
4. Press **Calculate state values**. The report appears on the right, and the empty input fields are filled with the calculated values (grey text).
5. Open the **p-V diagram** or **T-s diagram** for a full-size view, and save it as an image.
6. Export the results with **Export results to CSV** (or Ctrl+S).

Type over a grey value to use it as an input. The next calculation clears the unchanged grey values and calculates again.

### Minimum inputs per cycle

| Cycle | Example of independent inputs |
|---|---|
| Otto | p1, V1, T1, V2 (or ratio), T3 (or p3) |
| Diesel | p1, V1, T1, V2 (or ratio), V3 |
| Sabathe | p1, V1, T1, V2 (or ratio), p3 (or T3), V4 |
| Brayton | p1, V1, T1, p2 (or ratio), T3 |
| Carnot | p1, V1, T1, T2, V3 |
| Stirling | p1, V1, T1, V2 (or ratio), T3 |
| Ericsson | p1, V1, T1, p2, T3 |

If p1 and T1 are known, the mass can replace V1.

---

## Example: Otto cycle

Air, `ig.air`, cycle Otto:

| Input | Value |
|---|---|
| p1 | 1 bar |
| V1 | 1000 cm3 |
| T1 | 300 K |
| T3 | 1800 K |
| Compression ratio | 8 |

Expected results (k = 1.4, R = 0.287 kJ/(kg K); the last digits depend on the PYroMat values at 300 K):

| Point | p, bar | V, cm3 | T, K |
|---|---|---|---|
| 1 | 1.000 | 1000 | 300.0 |
| 2 | 18.379 | 125 | 689.2 |
| 3 | 48.000 | 125 | 1800.0 |
| 4 | 2.612 | 1000 | 783.5 |

Net work 0.5227 kJ, heat input 0.9257 kJ, thermal efficiency 56.47 % (equal to 1 - 8^-0.4), mean effective pressure 5.97 bar.

---

## Calculation method

- Ideal gas, pV = mRT, with constant cp and cv taken at 300 K (k = cp/cv). The adiabatic relations use the same k.
- All state relations are linear in logarithms, so the program solves them as one linear system. It reports which values are still undetermined, or whether the inputs are contradictory.
- Power = mass flow x net work per kg of the cycle. The volumetric flow is converted at the density of point 1.
- Entropy is shown relative to point 1.
- Regenerator: recovered heat = effectiveness x the smaller of the heating and cooling heat of the regenerative processes 2-3 and 4-1. It is removed from both the external heat input and the heat output.

**Limitations**
- Ideal gas only. There is no real-gas or vapour behaviour, and no cycles with phase change (Rankine, refrigeration).
- Cycles are idealised: reversible processes, no pressure losses, no component efficiencies.
- Brayton is treated as a closed cycle between its four states.

---

## Project structure

ThermoCycleCalc/

|-- ThermoCycleCalc_v1.6.py

|-- build_exe.py

|-- requirements.txt

|-- README.md

|-- LICENSE

|-- .gitignore

|-- docs/

`-- .github/workflows/build.yml

---

## Credits

- **Author:** Josip Labetic
- Developed with the assistance of Perplexity AI.
- Gas properties: [PYroMat](http://www.pyromat.org/)
- Diagrams: [Matplotlib](https://matplotlib.org/)
- Numerics: [NumPy](https://numpy.org/)
- Interface: Tkinter

Copyright (c) 2026 Josip Labetic

---

## License

All rights reserved. To allow reuse, add a `LICENSE` file (for example MIT) and update this section and the About box in the program.










