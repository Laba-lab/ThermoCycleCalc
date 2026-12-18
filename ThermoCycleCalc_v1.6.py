"""
ThermoCycles - Thermodynamic cycles calculator.

Author: Josip Labetic
Copyright (c) 2026 Josip Labetic
Developed with the assistance of Perplexity AI.

Ideal-gas cycle calculator with PYroMat gas properties.
Layout follows ThermoCalc v2.3 (single process calculator).

Internal calculation units:
    Pressure: kPa, Volume: m3, Temperature: K, Mass: kg, Energy: kJ

GUI input units:
    Pressure: bar, Volume: cm3, Temperature: K
    Flows: kg/s (mass flow), m3/h (volumetric flow at point 1)
"""

import contextlib
import csv
import io
import math
import sys
from datetime import datetime

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np
import pyromat as pm

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import (
    FigureCanvasTkAgg,
    NavigationToolbar2Tk,
)
from matplotlib.patches import FancyArrowPatch


# ---------------------------------------------------------------------------
# Application identity and credits
# ---------------------------------------------------------------------------

APP_NAME = "ThermoCycles"
APP_SUBTITLE = "Thermodynamic cycles calculator"
APP_VERSION = "1.0"
APP_AUTHOR = "Josip Labetic"
APP_YEAR = "2026"
APP_CREDITS = "Developed with the assistance of Perplexity AI"
APP_COPYRIGHT = f"\u00a9 {APP_YEAR} {APP_AUTHOR}"

DIAGRAM_SIGNATURE = (
    f"{APP_NAME} v{APP_VERSION}  |  {APP_COPYRIGHT}  |  {APP_CREDITS}"
)


def set_macos_app_name(name):
    """Replace "Python" in the macOS menu bar with the program name."""

    if sys.platform != "darwin":
        return

    try:
        from Foundation import NSBundle

        bundle = NSBundle.mainBundle()

        if bundle:
            info = (
                bundle.localizedInfoDictionary()
                or bundle.infoDictionary()
            )

            if info and info["CFBundleName"] == "Python":
                info["CFBundleName"] = name

    except Exception:
        pass


# ---------------------------------------------------------------------------
# PYroMat unit configuration
# ---------------------------------------------------------------------------

pm.config["unit_pressure"] = "kPa"
pm.config["unit_energy"] = "kJ"
pm.config["unit_temperature"] = "K"
pm.config["unit_mass"] = "kg"
pm.config["unit_volume"] = "m3"


# ---------------------------------------------------------------------------
# Gas lists (same as ThermoCalc v2.3)
# ---------------------------------------------------------------------------

COMMON_GASES = [
    "ig.air", "ig.N2", "ig.O2", "ig.H2", "ig.He",
    "ig.CO2", "ig.CH4", "ig.C3H8", "ig.H2O",
]

COMMON_GAS_TABLE = [
    ("ig.air", "Air", "Air (mixture)"),
    ("ig.N2", "N2", "Nitrogen"),
    ("ig.O2", "O2", "Oxygen"),
    ("ig.H2", "H2", "Hydrogen"),
    ("ig.He", "He", "Helium"),
    ("ig.Ar", "Ar", "Argon"),
    ("ig.Ne", "Ne", "Neon"),
    ("ig.CO2", "CO2", "Carbon dioxide"),
    ("ig.CO", "CO", "Carbon monoxide"),
    ("ig.CH4", "CH4", "Methane"),
    ("ig.C2H6", "C2H6", "Ethane"),
    ("ig.C3H8", "C3H8", "Propane"),
    ("ig.H2O", "H2O", "Water vapor"),
    ("ig.NH3", "NH3", "Ammonia"),
    ("ig.N2O", "N2O", "Nitrous oxide"),
    ("ig.H2S", "H2S", "Hydrogen sulfide"),
]


# ---------------------------------------------------------------------------
# Cycle definitions
#   processes : (from point, to point, type)
#               type: adi | isoT | isobar | isochor
#   same      : (variable, [points]) values equal at these points,
#               entered only once (at the first point of the list)
#   ratio     : (variable, numerator point, denominator point)
#   regen     : (heated process, cooling process) of the regenerator
#   nominal   : schematic (V, p) of every point, used only for the drawing
# ---------------------------------------------------------------------------

def nominal_otto(k):
    r = 6.0
    V2 = 1 / r
    p2 = r ** k
    p3 = p2 * 2.5
    return {1: (1, 1), 2: (V2, p2), 3: (V2, p3), 4: (1, p3 / r ** k)}


def nominal_diesel(k):
    r = 10.0
    V2 = 1 / r
    p2 = r ** k
    V3 = V2 * 2.2
    return {1: (1, 1), 2: (V2, p2), 3: (V3, p2), 4: (1, p2 * V3 ** k)}


def nominal_sabathe(k):
    r = 10.0
    V2 = 1 / r
    p2 = r ** k
    p3 = p2 * 1.6
    V4 = V2 * 1.8
    return {
        1: (1, 1), 2: (V2, p2), 3: (V2, p3), 4: (V4, p3),
        5: (1, p3 * V4 ** k),
    }


def nominal_brayton(k):
    rp = 5.0
    V2 = rp ** (-1 / k)
    V3 = V2 * 2.2
    return {
        1: (1, 1), 2: (V2, rp), 3: (V3, rp),
        4: (V3 * rp ** (1 / k), 1),
    }


def nominal_carnot(k):
    V2 = 2 ** (-1 / (k - 1))
    V3 = V2 * 2
    V4 = V3 * 2 ** (1 / (k - 1))
    return {
        1: (1, 1), 2: (V2, 2 / V2), 3: (V3, 2 / V3), 4: (V4, 1 / V4),
    }


def nominal_stirling(k):
    return {1: (3, 1 / 3), 2: (1, 1), 3: (1, 2), 4: (3, 2 / 3)}


def nominal_ericsson(k):
    return {1: (1, 1), 2: (1 / 3, 3), 3: (2 / 3, 3), 4: (2, 1)}


CYCLES = {
    "Otto": {
        "points": [1, 2, 3, 4],
        "processes": [
            (1, 2, "adi"), (2, 3, "isochor"),
            (3, 4, "adi"), (4, 1, "isochor"),
        ],
        "same": [("V", [2, 3]), ("V", [1, 4])],
        "ratio": ("V", 1, 2),
        "nominal": nominal_otto,
    },
    "Diesel": {
        "points": [1, 2, 3, 4],
        "processes": [
            (1, 2, "adi"), (2, 3, "isobar"),
            (3, 4, "adi"), (4, 1, "isochor"),
        ],
        "same": [("p", [2, 3]), ("V", [1, 4])],
        "ratio": ("V", 1, 2),
        "nominal": nominal_diesel,
    },
    "Sabathe (dual)": {
        "points": [1, 2, 3, 4, 5],
        "processes": [
            (1, 2, "adi"), (2, 3, "isochor"), (3, 4, "isobar"),
            (4, 5, "adi"), (5, 1, "isochor"),
        ],
        "same": [("V", [2, 3]), ("p", [3, 4]), ("V", [1, 5])],
        "ratio": ("V", 1, 2),
        "nominal": nominal_sabathe,
    },
    "Brayton (Joule)": {
        "points": [1, 2, 3, 4],
        "processes": [
            (1, 2, "adi"), (2, 3, "isobar"),
            (3, 4, "adi"), (4, 1, "isobar"),
        ],
        "same": [("p", [2, 3]), ("p", [1, 4])],
        "ratio": ("p", 2, 1),
        "nominal": nominal_brayton,
    },
    "Carnot": {
        "points": [1, 2, 3, 4],
        "processes": [
            (1, 2, "adi"), (2, 3, "isoT"),
            (3, 4, "adi"), (4, 1, "isoT"),
        ],
        "same": [("T", [2, 3]), ("T", [1, 4])],
        "ratio": ("V", 1, 2),
        "nominal": nominal_carnot,
    },
    "Stirling": {
        "points": [1, 2, 3, 4],
        "processes": [
            (1, 2, "isoT"), (2, 3, "isochor"),
            (3, 4, "isoT"), (4, 1, "isochor"),
        ],
        "same": [
            ("T", [1, 2]), ("V", [2, 3]), ("T", [3, 4]), ("V", [4, 1]),
        ],
        "ratio": ("V", 1, 2),
        "regen": ((2, 3), (4, 1)),
        "nominal": nominal_stirling,
    },
    "Ericsson": {
        "points": [1, 2, 3, 4],
        "processes": [
            (1, 2, "isoT"), (2, 3, "isobar"),
            (3, 4, "isoT"), (4, 1, "isobar"),
        ],
        "same": [
            ("T", [1, 2]), ("p", [2, 3]), ("T", [3, 4]), ("p", [4, 1]),
        ],
        "ratio": ("V", 1, 2),
        "regen": ((2, 3), (4, 1)),
        "nominal": nominal_ericsson,
    },
}

CYCLE_NAMES = list(CYCLES)

PROCESS_NAMES = {
    "adi": "adiabatic",
    "isoT": "isothermal",
    "isobar": "isobaric",
    "isochor": "isochoric",
}

# Light highlight colours for the groups of equal values
GROUP_COLORS = ["#fff2c2", "#d6efff", "#dcf5c6", "#ffd9e8", "#e8dcff"]

# Text colour of calculated values in the input fields (same as the hints)
CALC_COLOR = "gray40"

# Diagram settings
AXIS_KEYS = {"p-V": ("V", "p"), "T-s": ("s", "T")}

SMALL_LABELS = {"p-V": ("V", "p"), "T-s": ("s", "T")}

FULL_LABELS = {
    "p-V": ("Volume (schematic)", "Pressure (schematic)"),
    "T-s": ("Entropy (schematic)", "Temperature (schematic)"),
}

REAL_LABELS = {
    "p-V": ("Volume, cm3", "Pressure, bar"),
    "T-s": ("Entropy relative to state 1, kJ/(kg K)", "Temperature, K"),
}

LINE_COLORS = [
    "tab:blue", "tab:green", "tab:orange", "tab:red", "tab:purple",
]


# ---------------------------------------------------------------------------
# Help texts
# ---------------------------------------------------------------------------

HELP_TEXT = """HOW TO USE THE PROGRAM

1. Choose a gas
   Type a PYroMat gas ID (for example ig.air) or pick one from the
   list. The full list is under Gas > Gas names.

2. Choose the cycle.

3. Press "Load cycle"
   The gas properties are loaded, the table of state values for the
   cycle is built and simple p-V and T-s diagrams are drawn.

4. Enter the known values
   Cells with the same colour hold the SAME value at several points.
   Enter such a value once, in the first cell of the group. The other
   cells of the group are filled in automatically and are read-only.
   Units: bar, cm3, K.
   Optional fields:
     Mass (kg)           replaces V1 if p1 and T1 are known.
     Compression ratio   V1/V2 (for Brayton the pressure ratio p2/p1,
                         must be greater than 1). Can replace V2 (p2).
     Regenerator eff. %  Stirling and Ericsson only (empty = 0 %,
                         100 % = ideal regenerator).
     Mass flow (kg/s)    and/or volumetric flow (m3/h, at point 1):
                         the report then shows the power generated
                         (clockwise cycles) or the power used.

5. Press "Calculate state values"
   Enter enough independent values. Examples:
     Otto      : p1, V1, T1, V2 (or ratio), T3 (or p3)
     Diesel    : p1, V1, T1, V2 (or ratio), V3
     Sabathe   : p1, V1, T1, V2 (or ratio), p3 (or T3), V4
     Brayton   : p1, V1, T1, p2 (or ratio), T3
     Carnot    : p1, V1, T1, T2, V3
     Stirling  : p1, V1, T1, V2 (or ratio), T3
     Ericsson  : p1, V1, T1, p2, T3
   If values are missing, the program lists what is still unknown.
   The empty fields are then filled with the calculated values in
   grey text. Values you typed stay black. Type over a grey value to
   use it as an input; the next calculation clears the grey values
   and calculates again.

6. Open the p-V or T-s diagram in a full-size window and save it
   as an image. Export the numerical results with File > Export
   results to CSV.

NOTES
 - Constant cp and cv at 300 K are used (k = cp / cv).
 - Mass is calculated from pV = mRT.
 - Power = mass flow x net work per kg of the cycle.
 - Tools > Unit converter (Ctrl+U) converts pressure, temperature,
   volume, flows, energy, power and more to the units of the inputs.
"""

GAS_HELP_TEXT = """HOW TO ENTER A GAS

A gas is identified by its PYroMat ID: the prefix "ig." followed by
the chemical formula, for example:

   ig.O2    oxygen
   ig.N2    nitrogen
   ig.CO2   carbon dioxide
   ig.air   air

Two ways to select a gas:
 1. Type the ID in the gas field.
 2. Open Gas > Gas names, search for the gas, select it and press
    "Use selected gas" (or double-click it).

The ID is case-sensitive. Use "ig.CO2", not "ig.co2".
"""


# ---------------------------------------------------------------------------
# PYroMat helper functions
# ---------------------------------------------------------------------------

def get_gas_object(gas_id):
    """Load any gas available in PYroMat using its gas ID."""

    try:
        return pm.get(gas_id)
    except Exception as error:
        raise ValueError(
            f"Cannot load PYroMat gas '{gas_id}'.\n"
            f"Check the gas ID and PYroMat installation.\n\n{error}"
        )


def call_pyromat_property(gas, method_name, **kwargs):
    """Call a PYroMat property method and return a float."""

    if not hasattr(gas, method_name):
        raise AttributeError(
            f"The selected PYroMat gas object has no method "
            f"'{method_name}'."
        )

    result = getattr(gas, method_name)(**kwargs)

    return float(np.atleast_1d(result)[0])


def get_reference_properties(gas, temperature=300.0):
    """R, M, cp, cv and gamma of a gas at one temperature."""

    R = call_pyromat_property(gas, "R")
    mw = call_pyromat_property(gas, "mw")
    cp = call_pyromat_property(gas, "cp", T=temperature)
    cv = call_pyromat_property(gas, "cv", T=temperature)

    return {"R": R, "mw": mw, "cp": cp, "cv": cv, "gamma": cp / cv}


_gas_table_cache = None


def load_pyromat_gas_table():
    """Read every ideal-gas species from PYroMat (cached)."""

    global _gas_table_cache

    if _gas_table_cache is not None:
        return _gas_table_cache

    buffer = io.StringIO()

    with contextlib.redirect_stdout(buffer):
        pm.info()

    rows = []

    for line in buffer.getvalue().splitlines():
        parts = [part.strip() for part in line.split(" : ")]

        if len(parts) < 3 or not parts[0].startswith("ig."):
            continue

        if len(parts) >= 5:
            rows.append((parts[0], parts[1], parts[2], parts[3], parts[4]))
        else:
            rows.append(
                (parts[0], parts[1], "", "", parts[2].lstrip(": "))
            )

    _gas_table_cache = rows

    return rows


def parse_optional_float(value):
    """Convert an Entry text value to float, or return None if empty."""

    value = value.strip()

    if value == "":
        return None

    try:
        return float(value)
    except ValueError:
        raise ValueError(f"Invalid numeric value: '{value}'")


# ---------------------------------------------------------------------------
# Cycle solver
# ---------------------------------------------------------------------------

def variable_owners(cycle):
    """(variable, point) -> first point of its group of equal values."""

    owner = {}

    for variable, points in cycle["same"]:
        for point in points:
            owner[(variable, point)] = points[0]

    return owner


def describe_variable(cycle, key):
    """Readable name of a solver variable, for example 'V2 = V3'."""

    variable, point = key

    if variable == "C":
        return "mass m"

    for var, points in cycle["same"]:
        if var == variable and points[0] == point:
            return " = ".join(f"{var}{p}" for p in points)

    return f"{variable}{point}"


def ratio_label(cycle):
    """Name of the ratio of a cycle (compression or pressure ratio)."""

    variable, numerator, denominator = cycle["ratio"]

    if variable == "p":
        return f"Pressure ratio p{numerator}/p{denominator}"

    return f"Compression ratio V{numerator}/V{denominator}"


def ratio_value(cycle, states):
    """Ratio of a cycle calculated from the solved states."""

    variable, numerator, denominator = cycle["ratio"]

    return states[numerator][variable] / states[denominator][variable]


def solve_cycle(cycle, known, k, R, mass=None, ratio=None):
    """
    Solve all state points of a cycle.

    known: {(variable, point): value}  in kPa, m3, K
    All relations are linear in logarithms:
        state:      ln p + ln V - ln T - ln(mR) = 0
        adiabatic:  ln p_i - ln p_j + k (ln V_i - ln V_j) = 0
        ratio:      ln x_a - ln x_b = ln r      (optional)
    Equal values (isobaric, isochoric, isothermal) are merged variables.
    """

    owner = variable_owners(cycle)

    def key(variable, point):
        return (variable, owner.get((variable, point), point))

    keys = []

    for point in cycle["points"]:
        for variable in "pVT":
            item = key(variable, point)
            if item not in keys:
                keys.append(item)

    keys.append(("C", 0))
    index = {item: i for i, item in enumerate(keys)}

    rows = []
    consts = []

    for point in cycle["points"]:
        row = np.zeros(len(keys))
        row[index[key("p", point)]] += 1
        row[index[key("V", point)]] += 1
        row[index[key("T", point)]] -= 1
        row[index[("C", 0)]] -= 1
        rows.append(row)
        consts.append(0.0)

    for start, end, kind in cycle["processes"]:
        if kind == "adi":
            row = np.zeros(len(keys))
            row[index[key("p", start)]] += 1
            row[index[key("p", end)]] -= 1
            row[index[key("V", start)]] += k
            row[index[key("V", end)]] -= k
            rows.append(row)
            consts.append(0.0)

    if ratio is not None:
        variable, numerator, denominator = cycle["ratio"]
        row = np.zeros(len(keys))
        row[index[key(variable, numerator)]] += 1
        row[index[key(variable, denominator)]] -= 1
        rows.append(row)
        consts.append(math.log(ratio))

    A = np.array(rows)
    b = np.array(consts)

    known_logs = {}

    for (variable, point), value in known.items():
        known_logs[key(variable, point)] = math.log(value)

    if mass is not None:
        known_logs[("C", 0)] = math.log(mass * R)

    known_index = [index[item] for item in known_logs]
    unknown_index = [i for i in range(len(keys)) if i not in known_index]

    known_values = np.array([known_logs[keys[i]] for i in known_index])

    rhs = (
        b - (A[:, known_index] @ known_values)
        if known_index else b.copy()
    )

    M = A[:, unknown_index]

    solution, _, _, _ = np.linalg.lstsq(M, rhs, rcond=None)

    if np.linalg.norm(M @ solution - rhs) > 1e-6:
        raise ValueError(
            "The entered values are not consistent with the ideal-gas "
            "law and the processes of this cycle."
        )

    _, singular, vt = np.linalg.svd(M)
    rank = int((singular > 1e-9).sum())
    null_space = vt[rank:].T

    undetermined = []

    for n, i in enumerate(unknown_index):
        if null_space.shape[1] and np.abs(null_space[n]).max() > 1e-7:
            undetermined.append(keys[i])

    if undetermined:
        names = ", ".join(
            describe_variable(cycle, item) for item in undetermined
        )
        raise ValueError(
            f"Not enough known values. At least {null_space.shape[1]} more "
            f"independent value(s) must be entered.\n\n"
            f"Still undetermined: {names}"
        )

    logs = np.zeros(len(keys))

    for i, value in zip(known_index, known_values):
        logs[i] = value

    for n, i in enumerate(unknown_index):
        logs[i] = solution[n]

    values = {item: math.exp(logs[index[item]]) for item in keys}

    states = {
        point: {v: values[key(v, point)] for v in "pVT"}
        for point in cycle["points"]
    }

    return states, values[("C", 0)]


def state_entropies(states, m, k, R, first_point):
    """Specific entropy of every state relative to the first point."""

    cv = R / (k - 1.0)

    def s_of(state):
        return cv * math.log(state["T"]) + R * math.log(state["V"] / m)

    reference = s_of(states[first_point])

    return {point: s_of(state) - reference for point, state in states.items()}


def cycle_energy(cycle, states, C, k, R, effectiveness=0.0):
    """W, Q, dU, dH, dS of every process and the cycle totals."""

    m = C / R
    cv = R / (k - 1.0)
    cp = k * cv

    processes = []

    for start, end, kind in cycle["processes"]:
        A = states[start]
        B = states[end]

        dU = m * cv * (B["T"] - A["T"])
        dH = m * cp * (B["T"] - A["T"])

        if kind == "isochor":
            W = 0.0
        elif kind == "isobar":
            W = A["p"] * (B["V"] - A["V"])
        elif kind == "isoT":
            W = A["p"] * A["V"] * math.log(B["V"] / A["V"])
        else:
            W = (B["p"] * B["V"] - A["p"] * A["V"]) / (1.0 - k)

        Q = 0.0 if kind == "adi" else dU + W

        dS = m * (
            cv * math.log(B["T"] / A["T"])
            + R * math.log(B["V"] / A["V"])
        )

        processes.append({
            "start": start, "end": end, "kind": kind,
            "W": W, "Q": Q, "dU": dU, "dH": dH, "dS": dS,
        })

    W_net = sum(p["W"] for p in processes)
    Q_in = sum(p["Q"] for p in processes if p["Q"] > 0)
    Q_out = sum(p["Q"] for p in processes if p["Q"] < 0)

    # Regenerator: heat taken from the cooling process is returned to
    # the heating process instead of being exchanged with the surroundings
    regen = cycle.get("regen")
    Q_regen = 0.0

    if regen:
        heating = next(
            p for p in processes if (p["start"], p["end"]) == regen[0]
        )
        cooling = next(
            p for p in processes if (p["start"], p["end"]) == regen[1]
        )

        available = min(heating["Q"], -cooling["Q"])
        Q_regen = effectiveness * max(available, 0.0)

        Q_in -= Q_regen
        Q_out += Q_regen

    volumes = [s["V"] for s in states.values()]
    swept = max(volumes) - min(volumes)

    return {
        "m": m,
        "processes": processes,
        "W_net": W_net,
        "Q_in": Q_in,
        "Q_out": Q_out,
        "has_regen": bool(regen),
        "effectiveness": effectiveness,
        "Q_regen": Q_regen,
        "eta": W_net / Q_in if Q_in > 0 else float("nan"),
        "mep": W_net / swept if swept > 0 else float("nan"),
        "dS_sum": sum(p["dS"] for p in processes),
    }


def cycle_power(cycle, states, energy, R, mass_flow=None, volume_flow=None):
    """
    Power and heat rates from a mass flow (kg/s) and/or a volumetric flow
    at point 1 (m3/h). Returns None if no flow is given.
    """

    if mass_flow is None and volume_flow is None:
        return None

    first = states[cycle["points"][0]]

    # Density at point 1: kPa / (kJ/(kg K) * K) = kg/m3
    rho1 = first["p"] / (R * first["T"])

    if volume_flow is not None:
        mass_from_volume = rho1 * volume_flow / 3600.0

        if mass_flow is None:
            mass_flow = mass_from_volume
        elif abs(mass_flow - mass_from_volume) > 0.005 * mass_from_volume:
            raise ValueError(
                "Mass flow and volumetric flow do not match.\n\n"
                f"Density at point 1 is {rho1:.5g} kg/m3, so "
                f"{volume_flow:.6g} m3/h equals {mass_from_volume:.6g} kg/s, "
                f"not {mass_flow:.6g} kg/s."
            )

    volume_flow = mass_flow / rho1 * 3600.0

    # Cycles per second of the fluid mass m
    rate = mass_flow / energy["m"]

    work_positive = sum(p["W"] for p in energy["processes"] if p["W"] > 0)
    work_negative = sum(p["W"] for p in energy["processes"] if p["W"] < 0)

    return {
        "mass_flow": mass_flow,
        "volume_flow": volume_flow,
        "rho1": rho1,
        "P_net": energy["W_net"] * rate,
        "P_exp": work_positive * rate,
        "P_comp": work_negative * rate,
        "Q_in": energy["Q_in"] * rate,
        "Q_out": energy["Q_out"] * rate,
        "generated": energy["W_net"] >= 0,
    }


# ---------------------------------------------------------------------------
# Diagram data and drawing
# ---------------------------------------------------------------------------

def process_curve(Va, pa, Vb, pb, kind, k, number=60):
    """Points of one process between two states."""

    if kind == "isochor":
        return np.full(number, Va), np.linspace(pa, pb, number)

    V = np.linspace(Va, Vb, number)

    if kind == "isobar":
        p = np.full(number, pa)
    elif kind == "isoT":
        p = pa * Va / V
    else:
        p = pa * (Va / V) ** k

    return V, p


def schematic_cycle_data(cycle, k):
    """
    Curves and points of a cycle in schematic units, for p-V and T-s.

    Ideal gas with R = 1 and cv = 1/(k-1):
        T = p V,   s = cv ln T + R ln V
    """

    nominal = cycle["nominal"](k)
    cv = 1.0 / (k - 1.0)

    def to_T_s(V, p):
        T = p * V
        s = cv * np.log(T) + np.log(V)
        return T, s

    curves = []

    for start, end, kind in cycle["processes"]:
        Va, pa = nominal[start]
        Vb, pb = nominal[end]

        V, p = process_curve(Va, pa, Vb, pb, kind, k)
        T, s = to_T_s(V, p)

        curves.append({
            "start": start, "end": end, "kind": kind,
            "V": V, "p": p, "T": T, "s": s,
        })

    points = {}

    for number, (V, p) in nominal.items():
        T, s = to_T_s(np.array(V), np.array(p))
        points[number] = {
            "V": float(V), "p": float(p), "T": float(T), "s": float(s),
        }

    return curves, points


def result_cycle_data(cycle, result):
    """Curves and points of the calculated cycle (bar, cm3, K, kJ/(kg K))."""

    states = result["states"]
    k = result["k"]
    R = result["R"]
    C = result["C"]
    m = result["energy"]["m"]
    cv = R / (k - 1.0)

    first = cycle["points"][0]
    s_ref = cv * math.log(states[first]["T"]) + R * math.log(
        states[first]["V"] / m
    )

    curves = []

    for start, end, kind in cycle["processes"]:
        A = states[start]
        B = states[end]

        V, p = process_curve(A["V"], A["p"], B["V"], B["p"], kind, k, 120)
        T = p * V / C
        s = cv * np.log(T) + R * np.log(V / m) - s_ref

        curves.append({
            "start": start, "end": end, "kind": kind,
            "V": V * 1.0e6, "p": p / 100.0, "T": T, "s": s,
        })

    points = {
        point: {
            "V": state["V"] * 1.0e6,
            "p": state["p"] / 100.0,
            "T": state["T"],
            "s": result["s"][point],
        }
        for point, state in states.items()
    }

    return curves, points


def style_small_axes(ax, diagram, background):
    """Empty axes for the small diagrams (no ticks, L-shaped frame)."""

    ax.clear()
    ax.set_facecolor(background)

    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    x_label, y_label = SMALL_LABELS[diagram]

    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlabel(x_label, fontsize=8, loc="right", labelpad=5)
    ax.set_ylabel(y_label, fontsize=8, loc="top", rotation=0, labelpad=10)


def draw_cycle_on_axes(ax, curves, points, diagram, full=False):
    """
    Draw one cycle diagram.
    full=False: simple black drawing for the main window.
    full=True : coloured processes, direction arrows, legend and
                the enclosed area, for the full-size window.
    """

    x_key, y_key = AXIS_KEYS[diagram]

    all_x = []
    all_y = []

    for index, curve in enumerate(curves):
        x = curve[x_key]
        y = curve[y_key]

        all_x.extend(x)
        all_y.extend(y)

        if not full:
            ax.plot(x, y, color="black", linewidth=1.3)
            continue

        color = LINE_COLORS[index % len(LINE_COLORS)]

        ax.plot(
            x, y,
            linewidth=2.5,
            color=color,
            label=(
                f"{curve['start']}-{curve['end']} "
                f"{PROCESS_NAMES[curve['kind']]}"
            ),
        )

        middle = len(x) // 2

        ax.add_patch(
            FancyArrowPatch(
                (x[middle - 1], y[middle - 1]),
                (x[middle + 1], y[middle + 1]),
                arrowstyle="-|>",
                mutation_scale=20,
                color=color,
                zorder=5,
            )
        )

    if full:
        # Enclosed area = net work (p-V) or net heat (T-s)
        ax.fill(all_x, all_y, color="tab:blue", alpha=0.12)

    center_x = np.mean([d[x_key] for d in points.values()])
    center_y = np.mean([d[y_key] for d in points.values()])

    for number, data in points.items():
        x = data[x_key]
        y = data[y_key]

        if full:
            ax.scatter([x], [y], color="red", s=60, zorder=6)
        else:
            ax.plot(x, y, "o", color="black", markersize=3)

        ax.annotate(
            str(number),
            (x, y),
            fontsize=12 if full else 9,
            fontweight="bold" if full else "normal",
            xytext=(11 if x >= center_x else -17,
                    8 if y >= center_y else -18),
            textcoords="offset points",
        )

    ax.margins(0.15 if full else 0.20)


# ---------------------------------------------------------------------------
# Report and CSV rows
# ---------------------------------------------------------------------------

def format_report(result):
    """Text report for the results box and the full-size windows."""

    e = result["energy"]

    lines = [
        f"Gas ID: {result['gas_id']}",
        f"Cycle: {result['cycle_name']}",
        f"k = {result['k']:.5f}   R = {result['R']:.5f} kJ/(kg K)",
        f"m = {e['m']:.6g} kg",
        f"{result['ratio_label']} = {result['ratio']:.4f}",
        "",
        "State values:",
        f"{'Point':>5}{'p, bar':>11}{'V, cm3':>12}{'T, K':>10}"
        f"{'s, kJ/kgK':>12}",
    ]

    for point, state in result["states"].items():
        lines.append(
            f"{point:>5}{state['p'] / 100.0:>11.5g}"
            f"{state['V'] * 1.0e6:>12.5g}{state['T']:>10.5g}"
            f"{result['s'][point]:>12.5g}"
        )

    lines.append("  (s relative to point 1)")

    lines.extend([
        "",
        "Processes:",
        f"{'Proc.':<7}{'Type':<9}{'W, kJ':>9}{'Q, kJ':>9}"
        f"{'dU, kJ':>9}{'dS, kJ/K':>10}",
    ])

    for p in e["processes"]:
        lines.append(
            f"{str(p['start']) + '-' + str(p['end']):<7}"
            f"{PROCESS_NAMES[p['kind']][:8]:<9}"
            f"{p['W']:>9.4g}{p['Q']:>9.4g}{p['dU']:>9.4g}{p['dS']:>10.3g}"
        )

    lines.extend([
        "",
        "Cycle:",
        f"  Q_in  = {e['Q_in']:.6g} kJ",
        f"  Q_out = {e['Q_out']:.6g} kJ",
        f"  W_net = {e['W_net']:.6g} kJ",
    ])

    if e["has_regen"]:
        lines.extend([
            f"  (external heat, regenerator eff. = "
            f"{e['effectiveness'] * 100.0:.1f} %)",
            f"  Q_regen = {e['Q_regen']:.6g} kJ",
        ])

    if e["W_net"] >= 0:
        lines.append(f"  eta   = {e['eta'] * 100.0:.4f} %")
        lines.append(f"  MEP   = {e['mep'] / 100.0:.6g} bar")
    else:
        w = abs(e["W_net"])
        lines.append("  Counter-clockwise cycle (refrigerator / heat pump)")
        lines.append(f"  COP cooling = {e['Q_in'] / w:.4f}")
        lines.append(f"  COP heating = {abs(e['Q_out']) / w:.4f}")

    power = result.get("power")

    if power:
        lines.extend([
            "",
            "Flow and power:",
            f"  m_dot  = {power['mass_flow']:.6g} kg/s",
            f"  V_dot1 = {power['volume_flow']:.6g} m3/h (at point 1)",
            f"  Expansion power   = {power['P_exp']:.6g} kW",
            f"  Compression power = {abs(power['P_comp']):.6g} kW",
        ])

        if power["generated"]:
            lines.extend([
                f"  Power generated   = {power['P_net']:.6g} kW",
                f"  Heat input rate   = {power['Q_in']:.6g} kW",
                f"  Heat output rate  = {abs(power['Q_out']):.6g} kW",
            ])
        else:
            lines.extend([
                f"  Power used        = {abs(power['P_net']):.6g} kW",
                f"  Cooling capacity  = {power['Q_in']:.6g} kW",
                f"  Heating capacity  = {abs(power['Q_out']):.6g} kW",
            ])

    lines.extend([
        "",
        f"  Sum dS = {e['dS_sum']:.3g} kJ/K (should be 0)",
        "",
        "Constant cp and cv at 300 K are used.",
    ])

    return "\n".join(lines)


def build_csv_rows(result):
    """Rows (section, quantity, unit, value) for the CSV export."""

    e = result["energy"]

    rows = [
        ("Program", "Name", "", f"{APP_NAME} - {APP_SUBTITLE}"),
        ("Program", "Version", "", APP_VERSION),
        ("Program", "Author", "", APP_AUTHOR),
        ("Program", "Copyright", "", APP_COPYRIGHT),
        ("Program", "Credits", "", APP_CREDITS),
        ("Program", "Exported", "", f"{datetime.now():%Y-%m-%d %H:%M:%S}"),
        ("General", "Gas ID", "", result["gas_id"]),
        ("General", "Cycle", "", result["cycle_name"]),
        ("General", "k", "-", result["k"]),
        ("General", "R", "kJ/(kg K)", result["R"]),
        ("General", "Mass m", "kg", e["m"]),
        ("General", result["ratio_label"], "-", result["ratio"]),
    ]

    for point, state in result["states"].items():
        section = f"State {point}"
        rows.extend([
            (section, "Pressure", "bar", state["p"] / 100.0),
            (section, "Volume", "cm3", state["V"] * 1.0e6),
            (section, "Temperature", "K", state["T"]),
            (section, "Entropy rel. to state 1", "kJ/(kg K)",
             result["s"][point]),
        ])

    for p in e["processes"]:
        section = f"Process {p['start']}-{p['end']}"
        rows.extend([
            (section, "Type", "", PROCESS_NAMES[p["kind"]]),
            (section, "Work W", "kJ", p["W"]),
            (section, "Heat Q", "kJ", p["Q"]),
            (section, "dU", "kJ", p["dU"]),
            (section, "dH", "kJ", p["dH"]),
            (section, "dS", "kJ/K", p["dS"]),
        ])

    if e["has_regen"]:
        rows.extend([
            ("Regenerator", "Effectiveness", "%", e["effectiveness"] * 100.0),
            ("Regenerator", "Q_regen", "kJ", e["Q_regen"]),
        ])

    power = result.get("power")

    if power:
        label = "Power generated" if power["generated"] else "Power used"

        rows.extend([
            ("Flow", "Mass flow", "kg/s", power["mass_flow"]),
            ("Flow", "Volumetric flow at point 1", "m3/h",
             power["volume_flow"]),
            ("Flow", "Density at point 1", "kg/m3", power["rho1"]),
            ("Power", "Expansion power", "kW", power["P_exp"]),
            ("Power", "Compression power", "kW", abs(power["P_comp"])),
            ("Power", label, "kW", abs(power["P_net"])),
            ("Power", "Heat input rate", "kW", power["Q_in"]),
            ("Power", "Heat output rate", "kW", abs(power["Q_out"])),
        ])

    rows.extend([
        ("Cycle", "Q_in", "kJ", e["Q_in"]),
        ("Cycle", "Q_out", "kJ", e["Q_out"]),
        ("Cycle", "W_net", "kJ", e["W_net"]),
        ("Cycle", "Thermal efficiency", "-", e["eta"]),
        ("Cycle", "Mean effective pressure", "bar", e["mep"] / 100.0),
    ])

    return rows


# ---------------------------------------------------------------------------
# Gas names window (same as ThermoCalc v2.3)
# ---------------------------------------------------------------------------

class GasNamesWindow(tk.Toplevel):
    """Searchable list of all ideal gases available in PYroMat."""

    def __init__(self, parent, on_select):
        super().__init__(parent)

        self.title("Gas names")
        self.geometry("900x560")
        self.minsize(700, 400)

        self.on_select = on_select

        self.common_only_var = tk.BooleanVar(value=True)
        self.search_var = tk.StringVar()

        self.create_widgets()
        self.load_rows()
        self.refresh_table()

        self.search_var.trace_add("write", lambda *a: self.refresh_table())
        self.common_only_var.trace_add(
            "write", lambda *a: self.refresh_table()
        )

    def create_widgets(self):

        top = ttk.Frame(self, padding=10)
        top.pack(fill=tk.X)

        ttk.Label(top, text="Search (ID, formula or name):").pack(
            side=tk.LEFT
        )
        ttk.Entry(top, textvariable=self.search_var, width=30).pack(
            side=tk.LEFT, padx=8
        )
        ttk.Checkbutton(
            top, text="Common gases only", variable=self.common_only_var
        ).pack(side=tk.LEFT, padx=10)

        self.count_var = tk.StringVar()
        ttk.Label(top, textvariable=self.count_var).pack(side=tk.RIGHT)

        columns = ("id", "formula", "name", "mw", "cas", "model")

        frame = ttk.Frame(self, padding=(10, 0))
        frame.pack(fill=tk.BOTH, expand=True)

        self.tree = ttk.Treeview(
            frame, columns=columns, show="headings", height=18
        )

        headings = {
            "id": ("PYroMat ID", 120),
            "formula": ("Formula", 100),
            "name": ("Name", 280),
            "mw": ("Molar mass, kg/kmol", 140),
            "cas": ("CAS number", 110),
            "model": ("Model", 70),
        }

        for key, (text, width) in headings.items():
            self.tree.heading(key, text=text)
            self.tree.column(key, width=width, anchor=tk.W)

        scrollbar = ttk.Scrollbar(
            frame, orient=tk.VERTICAL, command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.tree.bind("<Double-1>", lambda event: self.use_selected())

        bottom = ttk.Frame(self, padding=10)
        bottom.pack(fill=tk.X)

        ttk.Button(
            bottom, text="Use selected gas", command=self.use_selected
        ).pack(side=tk.LEFT)
        ttk.Button(bottom, text="Close", command=self.destroy).pack(
            side=tk.RIGHT
        )

    def load_rows(self):

        self.common_ids = {item[0] for item in COMMON_GAS_TABLE}
        common_names = {item[0]: item[2] for item in COMMON_GAS_TABLE}

        self.all_rows = []

        try:
            for gas_id, model, mw, cas, name in load_pyromat_gas_table():
                formula = gas_id.split(".", 1)[1]
                self.all_rows.append(
                    (gas_id, formula, name or common_names.get(gas_id, ""),
                     mw, cas, model)
                )
        except Exception:
            self.all_rows = []

        known = {row[0] for row in self.all_rows}

        for gas_id, formula, name in COMMON_GAS_TABLE:
            if gas_id not in known:
                self.all_rows.append((gas_id, formula, name, "", "", ""))

    def refresh_table(self):

        text = self.search_var.get().strip().lower()
        common_only = self.common_only_var.get()

        self.tree.delete(*self.tree.get_children())

        shown = 0

        for row in self.all_rows:
            if common_only and row[0] not in self.common_ids:
                continue

            if text and text not in " ".join(row).lower():
                continue

            self.tree.insert("", tk.END, values=row)
            shown += 1

        self.count_var.set(f"{shown} of {len(self.all_rows)} gases")

    def use_selected(self):

        selection = self.tree.selection()

        if not selection:
            messagebox.showinfo(
                "No gas selected", "Select a gas from the list first."
            )
            return

        self.on_select(str(self.tree.item(selection[0])["values"][0]))
        self.destroy()


# ---------------------------------------------------------------------------
# Full-size cycle diagram window
# ---------------------------------------------------------------------------

class CyclePlotWindow(tk.Toplevel):
    """Full-size cycle diagram with save-as-image (as in ThermoCalc v2.3)."""

    def __init__(self, parent, title, cycle_name, gas_id, curves, points,
                 diagram, info_text, real):
        super().__init__(parent)

        self.title(title)
        self.geometry("1350x900")
        self.minsize(1200, 750)

        self.cycle_name = cycle_name
        self.gas_id = gas_id
        self.curves = curves
        self.points = points
        self.diagram = diagram
        self.info_text = info_text
        self.real = real

        self.create_widgets()
        self.draw_plot()

    def create_widgets(self):

        main = ttk.Frame(self, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        plot_frame = ttk.LabelFrame(
            main, text=f"{self.diagram} diagram", padding=10
        )
        plot_frame.pack(
            fill=tk.BOTH, expand=True, side=tk.LEFT, padx=(0, 10)
        )

        self.figure = Figure(figsize=(8, 6), dpi=100)
        self.axes = self.figure.add_subplot(111)

        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        toolbar = NavigationToolbar2Tk(self.canvas, plot_frame)
        toolbar.update()
        toolbar.pack(side=tk.BOTTOM, fill=tk.X)

        save_row = ttk.Frame(plot_frame)
        save_row.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))

        ttk.Button(
            save_row,
            text="Save diagram as image...",
            command=self.save_figure,
        ).pack(side=tk.LEFT)

        ttk.Label(save_row, text="Resolution (DPI):").pack(
            side=tk.LEFT, padx=(15, 5)
        )

        self.dpi_var = tk.StringVar(value="300")

        ttk.Combobox(
            save_row,
            textvariable=self.dpi_var,
            values=["150", "300", "600"],
            width=6,
            state="readonly",
        ).pack(side=tk.LEFT)

        self.bind("<Control-s>", self.save_figure)

        results_frame = ttk.LabelFrame(
            main, text="Calculation and cycle information", padding=10
        )
        results_frame.pack(
            fill=tk.BOTH, expand=True, side=tk.LEFT, anchor=tk.N
        )

        self.results_text = tk.Text(
            results_frame, width=58, height=38, wrap=tk.NONE
        )
        self.results_text.pack(fill=tk.BOTH, expand=True)

        self.show_results()

    def show_results(self):

        self.results_text.delete("1.0", tk.END)
        self.results_text.insert("1.0", self.info_text)

    def save_figure(self, event=None):
        """Save the current diagram as PNG, JPEG, PDF or SVG."""

        default_name = (
            f"{self.diagram}_{self.gas_id}_{self.cycle_name}_"
            f"{datetime.now():%Y%m%d_%H%M%S}.png"
        )

        file_path = filedialog.asksaveasfilename(
            parent=self,
            title="Save diagram as image",
            defaultextension=".png",
            initialfile=default_name,
            filetypes=[
                ("PNG image", "*.png"),
                ("JPEG image", "*.jpg"),
                ("PDF document", "*.pdf"),
                ("SVG vector image", "*.svg"),
            ],
        )

        if not file_path:
            return

        try:
            self.figure.savefig(
                file_path,
                dpi=int(self.dpi_var.get()),
                bbox_inches="tight",
                facecolor="white",
            )

            messagebox.showinfo(
                "Image saved",
                f"Diagram saved to:\n{file_path}",
                parent=self,
            )

        except Exception as error:
            messagebox.showerror("Save error", str(error), parent=self)

    def draw_plot(self):

        self.axes.clear()

        draw_cycle_on_axes(
            self.axes, self.curves, self.points, self.diagram, full=True
        )

        if self.real:
            x_label, y_label = REAL_LABELS[self.diagram]
            self.axes.grid(True)
        else:
            x_label, y_label = FULL_LABELS[self.diagram]
            self.axes.set_xticks([])
            self.axes.set_yticks([])

        self.axes.set_xlabel(x_label)
        self.axes.set_ylabel(y_label)
        self.axes.set_title(
            f"{self.cycle_name} cycle: {self.diagram} diagram"
        )
        self.axes.legend(fontsize=10)

        self.figure.tight_layout(rect=[0, 0.03, 1, 1])

        self.figure.text(
            0.99, 0.008, DIAGRAM_SIGNATURE,
            ha="right", va="bottom", fontsize=8, color="gray",
        )

        self.canvas.draw()


# ---------------------------------------------------------------------------
# Unit converter data
# ---------------------------------------------------------------------------

# Factors convert a value TO the base unit of the category
# (Pa, m3, kg, kg/s, m3/s, J, W, J/kg, J/(kg K), kg/m3)
UNIT_CATEGORIES = {
    "Pressure": {
        "Pa": 1.0, "kPa": 1.0e3, "MPa": 1.0e6, "bar": 1.0e5,
        "mbar": 100.0, "atm": 101325.0, "at (kgf/cm2)": 98066.5,
        "psi": 6894.757293168, "mmHg": 133.322387415,
    },
    "Temperature": None,
    "Volume": {
        "m3": 1.0, "L": 1.0e-3, "cm3": 1.0e-6, "mm3": 1.0e-9,
        "ft3": 0.028316846592, "in3": 1.6387064e-5,
        "gal (US)": 3.785411784e-3,
    },
    "Mass": {
        "kg": 1.0, "g": 1.0e-3, "t": 1000.0,
        "lb": 0.45359237, "oz": 0.028349523125,
    },
    "Mass flow": {
        "kg/s": 1.0, "kg/min": 1 / 60, "kg/h": 1 / 3600, "g/s": 1.0e-3,
        "t/h": 1000 / 3600, "lb/s": 0.45359237,
        "lb/h": 0.45359237 / 3600,
    },
    "Volumetric flow": {
        "m3/s": 1.0, "m3/min": 1 / 60, "m3/h": 1 / 3600, "L/s": 1.0e-3,
        "L/min": 1.0e-3 / 60, "cm3/s": 1.0e-6,
        "ft3/min (cfm)": 0.028316846592 / 60,
        "gal/min (US)": 3.785411784e-3 / 60,
    },
    "Energy": {
        "J": 1.0, "kJ": 1.0e3, "MJ": 1.0e6, "Wh": 3600.0,
        "kWh": 3.6e6, "cal": 4.184, "kcal": 4184.0, "BTU": 1055.05585262,
    },
    "Power": {
        "W": 1.0, "kW": 1.0e3, "MW": 1.0e6,
        "hp (mech.)": 745.69987158227, "PS (metric hp)": 735.49875,
        "kcal/h": 4184.0 / 3600, "BTU/h": 1055.05585262 / 3600,
    },
    "Specific energy": {
        "J/kg": 1.0, "kJ/kg": 1.0e3, "MJ/kg": 1.0e6,
        "kcal/kg": 4184.0, "BTU/lb": 2326.0,
    },
    "Specific heat / entropy": {
        "J/(kg K)": 1.0, "kJ/(kg K)": 1.0e3, "kcal/(kg K)": 4184.0,
        "BTU/(lb R)": 4186.8,
    },
    "Density": {
        "kg/m3": 1.0, "g/L": 1.0, "g/cm3": 1000.0, "lb/ft3": 16.01846337396,
    },
}

# Temperature units: (to kelvin, from kelvin)
TEMPERATURE_UNITS = {
    "K": (lambda x: x, lambda k: k),
    "\u00b0C": (lambda x: x + 273.15, lambda k: k - 273.15),
    "\u00b0F": (lambda x: (x - 32.0) * 5.0 / 9.0 + 273.15,
                lambda k: (k - 273.15) * 9.0 / 5.0 + 32.0),
    "\u00b0R": (lambda x: x * 5.0 / 9.0, lambda k: k * 9.0 / 5.0),
}

# Units used by the main program for each quantity
PROGRAM_UNITS = {
    "Pressure": "bar",
    "Temperature": "K",
    "Volume": "cm3",
    "Mass": "kg",
    "Mass flow": "kg/s",
    "Volumetric flow": "m3/h",
    "Energy": "kJ",
    "Power": "kW",
    "Specific energy": "kJ/kg",
    "Specific heat / entropy": "kJ/(kg K)",
    "Density": "kg/m3",
}


def unit_names(category):
    """Names of the units of one category."""

    if category == "Temperature":
        return list(TEMPERATURE_UNITS)

    return list(UNIT_CATEGORIES[category])


def convert_units(category, value, from_unit, to_unit):
    """Convert a value between two units of the same category."""

    if category == "Temperature":
        kelvin = TEMPERATURE_UNITS[from_unit][0](value)
        return TEMPERATURE_UNITS[to_unit][1](kelvin)

    units = UNIT_CATEGORIES[category]

    return value * units[from_unit] / units[to_unit]


# ---------------------------------------------------------------------------
# Tooltips
# ---------------------------------------------------------------------------

class ToolTip:
    """Small tooltip that appears when the mouse rests on a widget."""

    def __init__(self, widget, text, delay=500):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.window = None
        self.after_id = None

        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def schedule(self, event=None):
        self.hide()
        self.after_id = self.widget.after(self.delay, self.show)

    def show(self):
        if self.window is not None:
            return

        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4

        self.window = tk.Toplevel(self.widget)
        self.window.wm_overrideredirect(True)
        self.window.wm_geometry(f"+{x}+{y}")

        tk.Label(
            self.window,
            text=self.text,
            justify=tk.LEFT,
            background="#ffffe0",
            foreground="black",
            relief=tk.SOLID,
            borderwidth=1,
            wraplength=300,
            padx=6,
            pady=3,
        ).pack()

    def hide(self, event=None):
        if self.after_id is not None:
            self.widget.after_cancel(self.after_id)
            self.after_id = None

        if self.window is not None:
            self.window.destroy()
            self.window = None


# ---------------------------------------------------------------------------
# Unit converter window
# ---------------------------------------------------------------------------

class UnitConverterWindow(tk.Toplevel):
    """Small unit conversion calculator."""

    def __init__(self, parent):
        super().__init__(parent)

        self.title("Unit converter")
        self.resizable(False, False)

        self.category_var = tk.StringVar(value="Pressure")
        self.value_var = tk.StringVar(value="1")
        self.from_var = tk.StringVar()
        self.to_var = tk.StringVar()
        self.result_var = tk.StringVar()

        self.create_widgets()
        self.set_category("Pressure")

        self.value_var.trace_add("write", lambda *a: self.update_result())
        self.from_var.trace_add("write", lambda *a: self.update_result())
        self.to_var.trace_add("write", lambda *a: self.update_result())

        self.update_result()

    def create_widgets(self):

        frame = ttk.Frame(self, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frame, text="Quantity:").grid(
            row=0, column=0, sticky=tk.E, pady=4
        )
        self.category_combo = ttk.Combobox(
            frame,
            textvariable=self.category_var,
            values=list(UNIT_CATEGORIES),
            state="readonly",
            width=24,
        )
        self.category_combo.grid(row=0, column=1, columnspan=2, sticky=tk.W,
                                 padx=5)
        self.category_combo.bind(
            "<<ComboboxSelected>>",
            lambda event: self.set_category(self.category_var.get()),
        )
        ToolTip(
            self.category_combo,
            "Type of quantity to convert, for example pressure or power.",
        )

        ttk.Label(frame, text="Value:").grid(
            row=1, column=0, sticky=tk.E, pady=4
        )
        self.value_entry = ttk.Entry(
            frame, textvariable=self.value_var, width=26
        )
        self.value_entry.grid(row=1, column=1, columnspan=2, sticky=tk.W,
                              padx=5)
        ToolTip(
            self.value_entry,
            "Number to convert. A decimal point or comma can be used. "
            "Negative values are allowed (for example temperatures).",
        )

        ttk.Label(frame, text="From:").grid(
            row=2, column=0, sticky=tk.E, pady=4
        )
        self.from_combo = ttk.Combobox(
            frame, textvariable=self.from_var, state="readonly", width=24
        )
        self.from_combo.grid(row=2, column=1, columnspan=2, sticky=tk.W,
                             padx=5)
        ToolTip(self.from_combo, "Unit of the entered value.")

        ttk.Label(frame, text="To:").grid(
            row=3, column=0, sticky=tk.E, pady=4
        )
        self.to_combo = ttk.Combobox(
            frame, textvariable=self.to_var, state="readonly", width=24
        )
        self.to_combo.grid(row=3, column=1, columnspan=2, sticky=tk.W,
                           padx=5)
        ToolTip(self.to_combo, "Unit of the result.")

        swap_button = ttk.Button(frame, text="Swap", command=self.swap_units)
        swap_button.grid(row=4, column=1, sticky=tk.EW, padx=5, pady=6)
        ToolTip(swap_button, "Swap the 'From' and 'To' units.")

        program_button = ttk.Button(
            frame, text="To program unit", command=self.to_program_unit
        )
        program_button.grid(row=4, column=2, sticky=tk.EW, pady=6)
        ToolTip(
            program_button,
            "Set 'To' to the unit used by ThermoCycles for this quantity "
            "(bar, cm3, K, kg/s, m3/h, kJ, kW ...).",
        )

        ttk.Label(frame, text="Result:").grid(
            row=5, column=0, sticky=tk.E, pady=4
        )
        result_entry = ttk.Entry(
            frame, textvariable=self.result_var, state="readonly", width=26
        )
        result_entry.grid(row=5, column=1, sticky=tk.W, padx=5)
        ToolTip(
            result_entry,
            "Converted value with up to 8 significant digits.",
        )

        copy_button = ttk.Button(frame, text="Copy", command=self.copy_result)
        copy_button.grid(row=5, column=2, sticky=tk.EW)
        ToolTip(
            copy_button,
            "Copy the result to the clipboard (number only), "
            "ready to paste into an input field.",
        )

        self.info_var = tk.StringVar()
        ttk.Label(
            frame, textvariable=self.info_var, foreground="gray40"
        ).grid(row=6, column=0, columnspan=3, sticky=tk.W, pady=(8, 0))

    def set_category(self, category):

        names = unit_names(category)
        program_unit = PROGRAM_UNITS.get(category, names[0])

        self.from_combo["values"] = names
        self.to_combo["values"] = names

        other = next((n for n in names if n != program_unit), names[0])

        self.from_var.set(program_unit)
        self.to_var.set(other)

        self.info_var.set(f"Unit used in ThermoCycles: {program_unit}")

        self.update_result()

    def swap_units(self):

        first = self.from_var.get()
        self.from_var.set(self.to_var.get())
        self.to_var.set(first)

    def to_program_unit(self):

        self.to_var.set(PROGRAM_UNITS[self.category_var.get()])

    def copy_result(self):

        self.clipboard_clear()
        self.clipboard_append(self.result_var.get())

    def update_result(self):

        text = self.value_var.get().strip().replace(",", ".")

        if text == "":
            self.result_var.set("")
            return

        try:
            value = float(text)
            result = convert_units(
                self.category_var.get(),
                value,
                self.from_var.get(),
                self.to_var.get(),
            )
            self.result_var.set(f"{result:.8g}")
        except (ValueError, KeyError):
            self.result_var.set("invalid input")


# ---------------------------------------------------------------------------
# Main GUI application
# ---------------------------------------------------------------------------

class ThermoApp(tk.Tk):

    def __init__(self):
        super().__init__()

        self.title(f"{APP_NAME} - {APP_SUBTITLE}")
        self.geometry("1100x920")
        self.minsize(1100, 820)

        self.gas = None
        self.result = None
        self.gamma = 1.4
        self.R_gas = 0.287
        self.loaded_cycle = None
        self.loaded_gas_id = ""
        self.unit_window = None

        # Variables of the state table: key = (variable, owner point)
        self.state_vars = {}
        self.mass_var = tk.StringVar()
        self.ratio_var = tk.StringVar()
        self.ratio_label_var = tk.StringVar(value="Compression ratio:")
        self.regen_var = tk.StringVar()
        self.flow_mass_var = tk.StringVar()
        self.flow_volume_var = tk.StringVar()

        # Fields filled with calculated values (grey text)
        self.field_vars = {}
        self.field_entries = {}
        self.calc_text = {}
        self.entry_color = "black"

        self.create_styles()
        self.create_menu()
        self.create_widgets()

    # -----------------------------------------------------------------
    # Styles
    # -----------------------------------------------------------------

    def create_styles(self):

        style = ttk.Style(self)

        for index, color in enumerate(GROUP_COLORS):
            name = f"G{index}.TEntry"
            style.configure(name, fieldbackground=color)
            style.map(name, fieldbackground=[("readonly", color)])

        self.entry_color = style.lookup("TEntry", "foreground") or "black"

    def background_rgb(self):
        """Background colour of the main window as a matplotlib RGB."""

        style = ttk.Style(self)
        color = (
            style.lookup("TLabelframe", "background")
            or style.lookup("TFrame", "background")
            or self.cget("bg")
        )

        return tuple(c / 65535 for c in self.winfo_rgb(color))

    @staticmethod
    def rgb_to_hex(rgb):
        r, g, b = (int(round(c * 255)) for c in rgb)
        return f"#{r:02x}{g:02x}{b:02x}"

    # -----------------------------------------------------------------
    # Menu bar
    # -----------------------------------------------------------------

    def create_menu(self):

        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(
            label="Export results to CSV...",
            accelerator="Ctrl+S",
            command=self.export_results_csv,
        )
        file_menu.add_command(label="Clear inputs", command=self.clear_inputs)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.destroy)
        menubar.add_cascade(label="File", menu=file_menu)

        gas_menu = tk.Menu(menubar, tearoff=False)
        gas_menu.add_command(label="Gas names...", command=self.open_gas_names)
        gas_menu.add_command(
            label="How to enter a gas",
            command=lambda: self.show_text_window(
                "How to enter a gas", GAS_HELP_TEXT
            ),
        )
        menubar.add_cascade(label="Gas", menu=gas_menu)

        tools_menu = tk.Menu(menubar, tearoff=False)
        tools_menu.add_command(
            label="Unit converter...",
            accelerator="Ctrl+U",
            command=self.open_unit_converter,
        )
        menubar.add_cascade(label="Tools", menu=tools_menu)

        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(
            label="How to use the program",
            command=lambda: self.show_text_window(
                "How to use the program", HELP_TEXT
            ),
        )
        help_menu.add_separator()
        help_menu.add_command(label="About", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.config(menu=menubar)

        self.bind("<Control-s>", lambda event: self.export_results_csv())
        self.bind("<Control-u>", lambda event: self.open_unit_converter())

    def open_gas_names(self):
        GasNamesWindow(self, on_select=self.select_gas_from_list)

    def open_unit_converter(self):
        """Open the unit converter (only one window at a time)."""

        if self.unit_window is not None and self.unit_window.winfo_exists():
            self.unit_window.deiconify()
            self.unit_window.lift()
            self.unit_window.focus_set()
            return

        self.unit_window = UnitConverterWindow(self)

    def select_gas_from_list(self, gas_id):
        self.gas_var.set(gas_id)

    def show_text_window(self, title, text):

        window = tk.Toplevel(self)
        window.title(title)
        window.geometry("640x680")

        frame = ttk.Frame(window, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)

        text_widget = tk.Text(frame, wrap=tk.WORD, font=("Consolas", 10))
        scrollbar = ttk.Scrollbar(
            frame, orient=tk.VERTICAL, command=text_widget.yview
        )
        text_widget.configure(yscrollcommand=scrollbar.set)

        text_widget.insert("1.0", text)
        text_widget.config(state="disabled")

        text_widget.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def show_about(self):
        messagebox.showinfo(
            "About",
            f"{APP_NAME}\n"
            f"{APP_SUBTITLE}\n"
            f"Version {APP_VERSION}\n\n"
            "Ideal-gas cycles: Otto, Diesel, Sabathe, Brayton,\n"
            "Carnot, Stirling and Ericsson.\n\n"
            "Credits\n"
            f"Author: {APP_AUTHOR}\n"
            f"{APP_CREDITS}\n"
            f"{APP_COPYRIGHT}. All rights reserved.\n\n"
            "Built with\n"
            f"PYroMat {getattr(pm, '__version__', 'unknown')} "
            "(gas properties)\n"
            "Matplotlib (diagrams)\n"
            "Tkinter (interface)",
        )

    # -----------------------------------------------------------------
    # GUI construction
    # -----------------------------------------------------------------

    def create_widgets(self):

        main = ttk.Frame(self, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        # Bottom items are packed FIRST so they are never cut off when the
        # window is short: the copyright line and the diagrams with buttons
        ttk.Label(
            main,
            text=f"{APP_COPYRIGHT}  |  {APP_CREDITS}",
            foreground="gray40",
        ).pack(side=tk.BOTTOM, anchor=tk.E, pady=(8, 0))

        frame_plot = ttk.LabelFrame(
            main, text="4. Cycle visualization", padding=10
        )
        frame_plot.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))

        # ---- 1. Ideal gas and cycle ---------------------------------

        frame_gas = ttk.LabelFrame(
            main, text="1. Ideal gas and cycle", padding=10
        )
        frame_gas.pack(side=tk.TOP, fill=tk.X, pady=(0, 10))

        ttk.Label(frame_gas, text="PYroMat gas ID:").grid(
            row=0, column=0, sticky=tk.E
        )

        # Blank at start: nothing is selected or loaded
        self.gas_var = tk.StringVar()

        self.gas_combo = ttk.Combobox(
            frame_gas,
            textvariable=self.gas_var,
            values=COMMON_GASES,
            width=20,
        )
        self.gas_combo.grid(row=0, column=1, sticky=tk.W)

        ttk.Label(frame_gas, text="Select cycle:").grid(
            row=1, column=0, sticky=tk.E
        )

        self.cycle_var = tk.StringVar()

        self.cycle_combo = ttk.Combobox(
            frame_gas,
            textvariable=self.cycle_var,
            values=CYCLE_NAMES,
            state="readonly",
            width=20,
        )
        self.cycle_combo.grid(row=1, column=1, sticky=tk.W)

        ttk.Button(
            frame_gas,
            text="Load cycle",
            command=self.load_cycle,
        ).grid(row=2, column=0, columnspan=2, pady=5, sticky=tk.W)

        self.R_var = tk.StringVar(value="R = --- kJ/(kg K)")
        self.mw_var = tk.StringVar(value="M = --- kg/kmol")
        self.gamma_var = tk.StringVar(value="gamma = ---")
        self.cycle_info_var = tk.StringVar(value="")

        ttk.Label(frame_gas, textvariable=self.R_var).grid(
            row=0, column=2, sticky=tk.W, padx=20
        )
        ttk.Label(frame_gas, textvariable=self.mw_var).grid(
            row=0, column=3, sticky=tk.W, padx=20
        )
        ttk.Label(frame_gas, textvariable=self.gamma_var).grid(
            row=1, column=3, sticky=tk.W, padx=20
        )
        ttk.Label(
            frame_gas,
            textvariable=self.cycle_info_var,
            foreground="gray40",
        ).grid(row=2, column=2, columnspan=3, sticky=tk.W, padx=20)

        # ---- 2 and 3. Input and results -----------------------------

        input_results_frame = ttk.Frame(main)
        input_results_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.frame_input = ttk.LabelFrame(
            input_results_frame,
            text="2. Enter known state values",
            padding=10,
        )
        self.frame_input.pack(
            fill=tk.BOTH, expand=True, side=tk.LEFT,
            anchor=tk.N, padx=(0, 10),
        )

        frame_results = ttk.LabelFrame(
            input_results_frame,
            text="3. Calculated state and gas properties",
            padding=10,
        )
        frame_results.pack(
            fill=tk.BOTH, expand=True, side=tk.LEFT, anchor=tk.N
        )

        # Buttons are packed FIRST (bottom) so they are never cut off
        button_frame = ttk.Frame(self.frame_input)
        button_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))

        button_frame.columnconfigure(0, weight=1)
        button_frame.columnconfigure(1, weight=1)

        ttk.Button(
            button_frame,
            text="Calculate state values",
            command=self.calculate,
        ).grid(row=0, column=0, columnspan=2, sticky=tk.EW)

        ttk.Button(
            button_frame,
            text="Clear inputs",
            command=self.clear_inputs,
        ).grid(row=1, column=0, sticky=tk.EW, pady=(5, 0))

        ttk.Button(
            button_frame,
            text="Export results to CSV",
            command=self.export_results_csv,
        ).grid(row=1, column=1, sticky=tk.EW, padx=(5, 0), pady=(5, 0))

        # The state table is rebuilt every time a cycle is loaded
        self.table_frame = ttk.Frame(self.frame_input)
        self.table_frame.pack(side=tk.TOP, fill=tk.X)

        # Optional inputs: mass, ratio, regenerator, flows
        optional_frame = ttk.Frame(self.frame_input)
        optional_frame.pack(side=tk.TOP, fill=tk.X, pady=(10, 0))

        ttk.Label(optional_frame, text="Mass m, kg:").grid(
            row=0, column=0, sticky=tk.E
        )
        mass_entry = ttk.Entry(
            optional_frame, textvariable=self.mass_var, width=12
        )
        mass_entry.grid(row=0, column=1, padx=5, pady=2)
        self.register_field(("mass",), self.mass_var, mass_entry)
        ttk.Label(
            optional_frame, text="optional, replaces V1",
            foreground="gray40",
        ).grid(row=0, column=2, sticky=tk.W)

        ttk.Label(
            optional_frame, textvariable=self.ratio_label_var
        ).grid(row=1, column=0, sticky=tk.E)
        self.ratio_entry = ttk.Entry(
            optional_frame, textvariable=self.ratio_var, width=12,
            state="disabled",
        )
        self.ratio_entry.grid(row=1, column=1, padx=5, pady=2)
        self.register_field(("ratio",), self.ratio_var, self.ratio_entry)
        ttk.Label(
            optional_frame, text="optional, > 1, replaces V2 (p2)",
            foreground="gray40",
        ).grid(row=1, column=2, sticky=tk.W)

        ttk.Label(optional_frame, text="Regenerator eff., %:").grid(
            row=2, column=0, sticky=tk.E
        )
        self.regen_entry = ttk.Entry(
            optional_frame, textvariable=self.regen_var, width=12,
            state="disabled",
        )
        self.regen_entry.grid(row=2, column=1, padx=5, pady=2)
        ttk.Label(
            optional_frame, text="Stirling, Ericsson; empty = 0 %",
            foreground="gray40",
        ).grid(row=2, column=2, sticky=tk.W)

        ttk.Label(optional_frame, text="Mass flow, kg/s:").grid(
            row=3, column=0, sticky=tk.E
        )
        flow_mass_entry = ttk.Entry(
            optional_frame, textvariable=self.flow_mass_var, width=12
        )
        flow_mass_entry.grid(row=3, column=1, padx=5, pady=2)
        self.register_field(
            ("flow_mass",), self.flow_mass_var, flow_mass_entry
        )
        ttk.Label(
            optional_frame, text="optional, for power",
            foreground="gray40",
        ).grid(row=3, column=2, sticky=tk.W)

        ttk.Label(optional_frame, text="Vol. flow at 1, m3/h:").grid(
            row=4, column=0, sticky=tk.E
        )
        flow_volume_entry = ttk.Entry(
            optional_frame, textvariable=self.flow_volume_var, width=12
        )
        flow_volume_entry.grid(row=4, column=1, padx=5, pady=2)
        self.register_field(
            ("flow_volume",), self.flow_volume_var, flow_volume_entry
        )
        ttk.Label(
            optional_frame, text="optional, or mass flow",
            foreground="gray40",
        ).grid(row=4, column=2, sticky=tk.W)

        self.result_text = tk.Text(
            frame_results, width=58, height=18, wrap=tk.NONE
        )
        self.result_text.pack(fill=tk.BOTH, expand=True)

        # ---- 4. Cycle visualization (filled here, packed above) -----

        bg = self.background_rgb()

        plot_inner = ttk.Frame(frame_plot)
        plot_inner.pack()

        # One small figure with two simple diagrams side by side
        self.figure = Figure(figsize=(7.0, 1.6), dpi=100, facecolor=bg)
        self.axes_pv = self.figure.add_axes([0.07, 0.20, 0.37, 0.70])
        self.axes_ts = self.figure.add_axes([0.57, 0.20, 0.37, 0.70])
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_inner)

        widget = self.canvas.get_tk_widget()
        widget.config(bg=self.rgb_to_hex(bg), highlightthickness=0)
        widget.pack(side=tk.LEFT)

        self.draw_blank_diagrams()

        # Buttons for the full-size diagrams, to the right of the diagrams
        button_col = ttk.Frame(plot_inner)
        button_col.pack(side=tk.LEFT, padx=(20, 0))

        ttk.Button(
            button_col,
            text="p-V diagram",
            width=18,
            command=lambda: self.open_plot_window("p-V"),
        ).pack(pady=(0, 8))

        ttk.Button(
            button_col,
            text="T-s diagram",
            width=18,
            command=lambda: self.open_plot_window("T-s"),
        ).pack()

    # -----------------------------------------------------------------
    # Calculated values written into the input fields
    # -----------------------------------------------------------------

    def register_field(self, name, var, entry):
        """Remember an input field so it can show calculated values."""

        if name not in self.field_vars:
            self.field_vars[name] = var
            var.trace_add(
                "write", lambda *args, n=name: self.on_field_edit(n)
            )

        self.field_entries.setdefault(name, []).append(entry)

    def set_field_color(self, name, color):

        for entry in self.field_entries.get(name, []):
            try:
                entry.configure(foreground=color)
            except tk.TclError:
                pass

    def on_field_edit(self, name):
        """The user typed over a calculated value: it is an input now."""

        if (
            name in self.calc_text
            and self.field_vars[name].get() != self.calc_text[name]
        ):
            del self.calc_text[name]
            self.set_field_color(name, self.entry_color)

    def set_calculated(self, name, value):

        text = f"{value:.6g}"

        self.calc_text[name] = text
        self.field_vars[name].set(text)
        self.set_field_color(name, CALC_COLOR)

    def clear_calculated(self):
        """Remove calculated values that the user did not change."""

        for name in list(self.calc_text):
            text = self.calc_text.pop(name)
            var = self.field_vars.get(name)

            if var is not None and var.get() == text:
                var.set("")

            self.set_field_color(name, self.entry_color)

    def fill_calculated_values(self, result):
        """Write the calculated values into all empty input fields."""

        for (variable, owner), var in self.state_vars.items():

            if var.get().strip() != "":
                continue

            value = result["states"][owner][variable]

            if variable == "p":
                value /= 100.0
            elif variable == "V":
                value *= 1.0e6

            self.set_calculated(("state", variable, owner), value)

        if self.mass_var.get().strip() == "":
            self.set_calculated(("mass",), result["energy"]["m"])

        if self.ratio_var.get().strip() == "":
            self.set_calculated(("ratio",), result["ratio"])

        power = result.get("power")

        if power:
            if self.flow_mass_var.get().strip() == "":
                self.set_calculated(("flow_mass",), power["mass_flow"])

            if self.flow_volume_var.get().strip() == "":
                self.set_calculated(("flow_volume",), power["volume_flow"])

    # -----------------------------------------------------------------
    # State value table
    # -----------------------------------------------------------------

    def build_state_table(self, cycle):
        """
        Build the input table: one row per cycle point, columns p, V, T.

        Cells that hold the same value (for example V2 = V3) share one
        StringVar, have the same highlight colour, and only the first
        cell of the group can be edited.
        """

        # Forget the state fields of the previous cycle
        for name in [n for n in self.field_vars if n[0] == "state"]:
            self.field_vars.pop(name)
            self.field_entries.pop(name, None)
            self.calc_text.pop(name, None)

        for child in self.table_frame.winfo_children():
            child.destroy()

        self.state_vars.clear()

        master = {}
        group_index = {}
        notes = []

        for index, (variable, points) in enumerate(cycle["same"]):
            for point in points:
                master[(variable, point)] = points[0]
                group_index[(variable, point)] = index % len(GROUP_COLORS)

            notes.append(" = ".join(f"{variable}{p}" for p in points))

        headers = {"p": "p, bar", "V": "V, cm3", "T": "T, K"}

        for column, variable in enumerate(("p", "V", "T"), start=1):
            ttk.Label(
                self.table_frame,
                text=headers[variable],
                font=("TkDefaultFont", 9, "bold"),
            ).grid(row=0, column=column, pady=(0, 3))

        for row, point in enumerate(cycle["points"], start=1):

            ttk.Label(self.table_frame, text=f"Point {point}:").grid(
                row=row, column=0, sticky=tk.E, pady=3
            )

            for column, variable in enumerate(("p", "V", "T"), start=1):

                key = (variable, point)
                owner = master.get(key, point)
                var_key = (variable, owner)

                if var_key not in self.state_vars:
                    self.state_vars[var_key] = tk.StringVar()

                entry = ttk.Entry(
                    self.table_frame,
                    textvariable=self.state_vars[var_key],
                    width=14,
                )

                self.register_field(
                    ("state", variable, owner),
                    self.state_vars[var_key],
                    entry,
                )

                if key in group_index:
                    entry.configure(style=f"G{group_index[key]}.TEntry")

                    # Only the first cell of a group is editable
                    if owner != point:
                        entry.configure(state="readonly")

                entry.grid(row=row, column=column, padx=5, pady=3)

        ttk.Label(
            self.table_frame,
            text="Same colour = same value, enter once:  "
            + ",  ".join(notes),
            foreground="gray40",
            wraplength=330,
            justify=tk.LEFT,
        ).grid(
            row=len(cycle["points"]) + 1,
            column=0,
            columnspan=4,
            sticky=tk.W,
            pady=(8, 0),
        )

    # -----------------------------------------------------------------
    # Small diagrams
    # -----------------------------------------------------------------

    def draw_blank_diagrams(self):

        bg = self.background_rgb()

        style_small_axes(self.axes_pv, "p-V", bg)
        style_small_axes(self.axes_ts, "T-s", bg)

        self.canvas.draw()

    def draw_cycle_diagram(self, curves, points):
        """Small p-V and T-s diagrams (schematic or calculated)."""

        bg = self.background_rgb()

        for ax, diagram in ((self.axes_pv, "p-V"), (self.axes_ts, "T-s")):
            style_small_axes(ax, diagram, bg)
            draw_cycle_on_axes(ax, curves, points, diagram, full=False)

        self.canvas.draw()

    # -----------------------------------------------------------------
    # GUI actions
    # -----------------------------------------------------------------

    def load_cycle(self):
        """Load gas properties, build the state table and draw the cycle."""

        try:
            gas_id = self.gas_var.get().strip()
            cycle_name = self.cycle_var.get()

            if gas_id == "":
                raise ValueError("Select or type a PYroMat gas ID first.")

            if cycle_name == "":
                raise ValueError("Select a cycle first.")

            self.gas = get_gas_object(gas_id)
            properties = get_reference_properties(self.gas, 300.0)

            self.gamma = properties["gamma"]
            self.R_gas = properties["R"]
            self.result = None

            self.R_var.set(f"R = {properties['R']:.5f} kJ/(kg K)")
            self.mw_var.set(f"M = {properties['mw']:.5f} kg/kmol")
            self.gamma_var.set(f"gamma = {properties['gamma']:.5f} @ 300 K")

            cycle = CYCLES[cycle_name]

            steps = ", ".join(
                f"{a}-{b} {PROCESS_NAMES[kind]}"
                for a, b, kind in cycle["processes"]
            )
            self.cycle_info_var.set(steps)

            # Optional inputs
            self.mass_var.set("")
            self.ratio_var.set("")
            self.regen_var.set("")
            self.flow_mass_var.set("")
            self.flow_volume_var.set("")

            self.ratio_label_var.set(ratio_label(cycle) + ":")
            self.ratio_entry.config(state="normal")
            self.regen_entry.config(
                state="normal" if cycle.get("regen") else "disabled"
            )

            self.calc_text.clear()
            self.build_state_table(cycle)

            self.loaded_cycle = cycle_name
            self.loaded_gas_id = gas_id

            curves, points = schematic_cycle_data(cycle, self.gamma)
            self.draw_cycle_diagram(curves, points)

            self.result_text.delete("1.0", tk.END)
            self.result_text.insert(
                "1.0",
                f"Gas ID: {gas_id}\nCycle: {cycle_name}\n\n"
                "Enter the known state values and press\n"
                "\"Calculate state values\".",
            )

        except Exception as error:
            messagebox.showerror("Load cycle error", str(error))

    def clear_inputs(self):

        for variable in self.state_vars.values():
            variable.set("")

        self.mass_var.set("")
        self.ratio_var.set("")
        self.regen_var.set("")
        self.flow_mass_var.set("")
        self.flow_volume_var.set("")
        self.result = None
        self.result_text.delete("1.0", tk.END)

        if self.loaded_cycle is not None:
            cycle = CYCLES[self.loaded_cycle]
            curves, points = schematic_cycle_data(cycle, self.gamma)
            self.draw_cycle_diagram(curves, points)

    def calculate(self):

        try:
            # Remove the grey values of the previous calculation first
            self.clear_calculated()

            if self.gas is None or self.loaded_cycle is None:
                raise ValueError("Load a cycle before calculating.")

            cycle = CYCLES[self.loaded_cycle]

            # GUI units (bar, cm3, K) -> internal units (kPa, m3, K)
            known = {}

            for (variable, point), text_var in self.state_vars.items():
                value = parse_optional_float(text_var.get())

                if value is None:
                    continue

                if value <= 0:
                    raise ValueError(
                        f"{variable}{point} must be greater than zero."
                    )

                if variable == "p":
                    value *= 100.0
                elif variable == "V":
                    value *= 1.0e-6

                known[(variable, point)] = value

            mass = parse_optional_float(self.mass_var.get())

            if mass is not None and mass <= 0:
                raise ValueError("Mass must be greater than zero.")

            ratio = parse_optional_float(self.ratio_var.get())

            if ratio is not None and ratio <= 1.0:
                raise ValueError(
                    f"{ratio_label(cycle)} must be greater than 1."
                )

            effectiveness = 0.0

            if cycle.get("regen"):
                percent = parse_optional_float(self.regen_var.get())

                if percent is not None:
                    if not 0.0 <= percent <= 100.0:
                        raise ValueError(
                            "Regenerator effectiveness must be between "
                            "0 and 100 %."
                        )
                    effectiveness = percent / 100.0

            mass_flow = parse_optional_float(self.flow_mass_var.get())
            volume_flow = parse_optional_float(self.flow_volume_var.get())

            if mass_flow is not None and mass_flow <= 0:
                raise ValueError("Mass flow must be greater than zero.")

            if volume_flow is not None and volume_flow <= 0:
                raise ValueError("Volumetric flow must be greater than zero.")

            if not known and mass is None and ratio is None:
                raise ValueError("Enter the known state values first.")

            k = self.gamma
            R = self.R_gas

            states, C = solve_cycle(cycle, known, k, R, mass, ratio)

            energy = cycle_energy(cycle, states, C, k, R, effectiveness)

            result = {
                "gas_id": self.loaded_gas_id,
                "cycle_name": self.loaded_cycle,
                "k": k,
                "R": R,
                "C": C,
                "states": states,
                "energy": energy,
                "ratio_label": ratio_label(cycle),
                "ratio": ratio_value(cycle, states),
            }

            result["s"] = state_entropies(
                states, energy["m"], k, R, cycle["points"][0]
            )

            result["power"] = cycle_power(
                cycle, states, energy, R, mass_flow, volume_flow
            )

            self.result = result

            # Calculated values go into the empty input fields (grey text)
            self.fill_calculated_values(result)

            self.result_text.delete("1.0", tk.END)
            self.result_text.insert("1.0", format_report(result))

            curves, points = result_cycle_data(cycle, result)
            self.draw_cycle_diagram(curves, points)

        except Exception as error:
            messagebox.showerror("Calculation error", str(error))

    def open_plot_window(self, diagram):

        if self.loaded_cycle is None:
            messagebox.showwarning(
                "No cycle", "Load a cycle before opening a diagram."
            )
            return

        try:
            cycle = CYCLES[self.loaded_cycle]

            if self.result is not None:
                curves, points = result_cycle_data(cycle, self.result)
                info_text = format_report(self.result)
                real = True
            else:
                curves, points = schematic_cycle_data(cycle, self.gamma)
                info_text = (
                    f"Gas ID: {self.loaded_gas_id}\n"
                    f"Cycle: {self.loaded_cycle}\n\n"
                    "Schematic diagram.\n"
                    "Calculate state values to see real values."
                )
                real = False

            CyclePlotWindow(
                parent=self,
                title=(
                    f"{diagram} diagram - {self.loaded_gas_id} - "
                    f"{self.loaded_cycle}"
                ),
                cycle_name=self.loaded_cycle,
                gas_id=self.loaded_gas_id,
                curves=curves,
                points=points,
                diagram=diagram,
                info_text=info_text,
                real=real,
            )

        except Exception as error:
            messagebox.showerror("Plot error", str(error))

    def export_results_csv(self):
        """Save the latest calculation result to a CSV file."""

        if self.result is None:
            messagebox.showwarning(
                "No calculation",
                "Calculate state values before exporting.",
            )
            return

        default_name = (
            f"{self.result['gas_id']}_{self.result['cycle_name']}_"
            f"{datetime.now():%Y%m%d_%H%M%S}.csv"
        )

        file_path = filedialog.asksaveasfilename(
            title="Export results to CSV",
            defaultextension=".csv",
            initialfile=default_name,
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )

        if not file_path:
            return

        try:
            with open(
                file_path, "w", newline="", encoding="utf-8-sig"
            ) as file:
                writer = csv.writer(file)
                writer.writerow(["Section", "Quantity", "Unit", "Value"])
                writer.writerows(build_csv_rows(self.result))

            messagebox.showinfo(
                "Export complete", f"Results saved to:\n{file_path}"
            )

        except Exception as error:
            messagebox.showerror("Export error", str(error))


# ---------------------------------------------------------------------------
# Run application
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    set_macos_app_name(APP_NAME)

    app = ThermoApp()
    app.mainloop()
