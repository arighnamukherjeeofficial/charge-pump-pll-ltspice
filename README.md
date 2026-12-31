# 100 MHz Charge-Pump PLL in LTspice

**Transistor-level design → block tests → lock → temperature, supply and process variation → jitter**, all in LTspice, with ngspice as a second simulator.

The loop multiplies a **12.5 MHz** reference by 8 to give **100 MHz** from a **1.8 V** supply. Every block is built from transistors, 186 in total.

**[All schematics (PDF)](docs/schematics.pdf)** · **[LTspice results](results/ltspice/all_results.csv)**

![Block diagram](docs/img/block.png)

## Contents

1. [Key results](#key-results)
2. [Circuits](#circuits)
3. [VCO and charge pump](#vco-and-charge-pump)
4. [Loop gain](#loop-gain)
5. [Lock transient](#lock-transient)
6. [Variation](#variation)
7. [Noise and jitter](#noise-and-jitter)
8. [How to run](#how-to-run)
9. [Repository structure](#repository-structure)
10. [Limitations](#limitations)

## Key results

Nominal conditions, 27 °C and 1.8 V.

| Quantity | Value | Source |
|---|---|---|
| Output frequency | 100.000 MHz | LTspice |
| Lock time to 0.2 % | 3.41 to 3.87 µs, depending on when the reference starts | LTspice |
| Control voltage in lock | 0.881 V | LTspice |
| Control ripple, peak to peak | 3.5 mV | LTspice |
| Supply current, power | 0.301 mA, 0.54 mW | LTspice |
| VCO range | 48 to 216 MHz | LTspice |
| VCO gain at lock | 131 MHz/V | ngspice |
| Unity-gain frequency, phase margin | 886 kHz, 58.4° | Calculated, sampled loop model |
| VCO period jitter (rms) | 6.4 ps | LTspice, thermal noise only |
| PLL output jitter (rms) | 22.8 ps | LTspice, thermal noise only |
| Phase noise at 1 MHz offset | −103.6 dBc/Hz | Calculated, thermal noise only |

## Circuits

The main block circuits. The loop filter is R1 = 15 kΩ, C1 = 40 pF and C2 = 2.5 pF. Every sheet, with the gates and testbenches, is in [one PDF](docs/schematics.pdf).

### Phase-frequency detector: `pll_pfd.asc`

<img src="docs/img/pfd.png" alt="Phase-frequency detector" width="780">

NAND latches that respond to falling edges. Four inverters delay the reset, which removes the dead zone.

### Charge pump: `pll_chargepump.asc`

<img src="docs/img/chargepump.png" alt="Charge pump" width="620">

About 22.7 µA. The switches M8 and M10 sit at the sources of the output transistors, away from the output.

### Voltage-controlled oscillator: `pll_vco.asc`

<img src="docs/img/vco.png" alt="Voltage-controlled oscillator">

M1 and RS turn the control voltage into a current. M2 to M4 copy it to a five-stage current-starved ring.

### Divide-by-8 counter: `pll_div8.asc`

<img src="docs/img/div8.png" alt="Divide-by-8 counter" width="780">

### D flip-flop with reset: `pll_dff.asc`

<img src="docs/img/dff.png" alt="D flip-flop" width="780">

### Transistor sizes

W/L in µm.

| Block | Devices | W/L |
|---|---|---|
| Inverter | PMOS, NMOS | 2.5/0.18, 1/0.18 |
| Inverter, 4x | PMOS, NMOS | 10/0.18, 4/0.18 |
| n-input NAND | PMOS, NMOS | 2.5/0.18, n/0.18 |
| Pump current sources | M5, M7 | 16/0.5 |
| | M1, M3, M9 | 4/0.5 |
| Pump switches | M6, M8 | 10/0.18 |
| | M2, M4, M10 | 4/0.18 |
| VCO input | M1 | 20/0.18 |
| VCO current sources | PMOS, NMOS | 12/0.36, 4/0.36 |
| VCO inverters | PMOS, NMOS | 5/0.18, 2/0.18 |
| VCO first stage | M8, M9 | 4/0.18 |
| VCO enable | M10 | 2.5/0.18 |

## VCO and charge pump

The VCO runs from 48 to 216 MHz. At the lock point the pump currents are 23.2 µA up and 22.2 µA down.

| VCO tuning curve (LTspice) | Charge-pump current (ngspice) |
|---|---|
| <img src="docs/img/tuning.png" alt="VCO tuning curve" width="420"> | <img src="docs/img/cpcurrent.png" alt="Charge-pump current" width="420"> |

## Loop gain

<img src="docs/img/bode.png" alt="Loop gain and phase" width="520">

Calculated. The phase detector acts once per reference period, so the loop is treated as a sampled system. The unity-gain frequency is 886 kHz and the phase margin is 58.4°. The simpler averaged model gives 859 kHz and 62.1°.

## Lock transient

<img src="docs/img/lock.png" width="520" alt="Lock transient">

The lock time depends on the phase of the VCO when the reference starts. `PLL_start.asc` moves the start in eight 10 ns steps. The mean lock time is 3.63 µs.

## Variation

The loop locks at 100 MHz in all 17 conditions.

| Condition | Lock (µs) | Control voltage (V) | Ripple (mV) | Supply (mA) |
|---|---|---|---|---|
| 27 °C, 1.8 V | 3.82 | 0.881 | 3.5 | 0.301 |
| −40 °C | 3.81 | 0.929 | 3.2 | 0.289 |
| 0 °C | 3.88 | 0.900 | 3.4 | 0.296 |
| 85 °C | 3.39 | 0.837 | 3.7 | 0.314 |
| 125 °C | 3.39 | 0.805 | 3.9 | 0.324 |
| 1.62 V | 3.96 | 0.825 | 3.1 | 0.254 |
| 1.98 V | 3.73 | 0.942 | 3.8 | 0.352 |
| FF | 3.73 | 0.858 | 3.4 | 0.326 |
| SS | 3.96 | 0.915 | 3.5 | 0.281 |
| FS | 3.56 | 0.846 | 3.9 | 0.302 |
| SF | 3.63 | 0.917 | 3.1 | 0.300 |
| RC +15% | 5.27 | 1.073 | 3.1 | 0.308 |
| RC −15% | 2.43 | 0.702 | 4.2 | 0.296 |
| SS, 125 °C, 1.62 V | 3.59 | 0.793 | 3.6 | 0.258 |
| FF, −40 °C, 1.98 V | 3.73 | 0.977 | 3.4 | 0.370 |
| SS, −40 °C, 1.98 V, RC +15% | 5.50 | 1.223 | 3.3 | 0.325 |
| FF, 125 °C, 1.62 V, RC −15% | 1.96 | 0.549 | 4.3 | 0.295 |

RC means all resistors and capacitors. F and S are fast and slow devices, NMOS first.

![Variation](docs/img/variation.png)

Between LTspice and ngspice, the control voltage differs by at most 0.31 mV and the supply current by at most 2.3 %. The lock time differs by up to 0.47 µs and the ripple by up to 18 %.

## Noise and jitter

LTspice does not add device noise to a transient run. `VCO_noise.cir` therefore places a random current with the thermal-noise density across every transistor and resistor of the VCO core. `PLL_noise.cir` does the same for the VCO core, the charge pump and R1.

| Jitter (rms) | LTspice | ngspice | Calculated |
|---|---|---|---|
| VCO, 1 period | 6.4 ps | 6.2 ps | 6.3 ps |
| VCO, 20 periods | 29.0 ps | 27.9 ps | 28.4 ps |
| PLL output | 22.8 ps | 21.8 ps | 21.9 ps |

| Calculated phase noise | Simulated impulse sensitivity (ngspice) |
|---|---|
| <img src="docs/img/phasenoise.png" alt="Phase noise" width="420"> | <img src="docs/img/isf.png" alt="Impulse sensitivity" width="420"> |

LTspice's `rand()` was not used. In a test run it gave a 20-period jitter of 44.1 ps, about 50 % too high, because its values were not independent enough ([data](results/ltspice/rand_test)). The netlists use a sine-based generator that was checked for independence.

## How to run

You need Windows and LTspice (tested with 26.2.1).

1. Download the repository and close LTspice.
2. Open the `ltspice` folder and double-click `RUN_ALL.bat`.
3. Results open in `ltspice/Results/<date and time>/`. Open `report.html` first.

All 23 tests take about 25 to 45 minutes. To run one test, open its sheet in LTspice and press Run, or type `RUN_ALL.bat tb_vco` in a command window. `RUN_NOISE.bat` runs only the two noise tests.

For ngspice: `cd ngspice`, then `ngspice -b pll_full.cir`.

### Calculated results

The scripts need Python 3.9 or later. Install the packages with `pip install -r requirements.txt`. Scripts marked with * also need ngspice (tested with version 42).

```
cd analysis
python pump.py                    # * pump currents, pump noise and the cause of the static offset
python vco_noise.py               # * impulse sensitivity and VCO phase noise
python loop_noise.py              #   sampled loop gain, phase noise and jitter
python plots.py                   #   loop-gain and phase-noise figures
python noise_tests.py check       #   independence of the random numbers
python noise_tests.py ring        # * test 1: known noise into one ring node
python noise_tests.py control     # * test 2: VCO noise on the control line
python noise_tests.py vco 10 1    # * test 3, VCO alone: scale 10, run 1
python noise_tests.py pll 10 1    # * test 3, complete PLL: scale 10, run 1 (about 10 minutes)
python noise_tests.py pll 3 1     # * the same with scale 3, to test linearity
```

`loop_noise.py` uses the stored results of the first two scripts, so it also runs without ngspice. The random numbers are fixed, so each noise test repeats exactly on the same ngspice version. All noise results are in `results/ngspice/noise_jitter.csv`.

## Repository structure

| Path | Contents |
|---|---|
| `ltspice/` | All schematics, symbols, models, testbenches and the test runner |
| `results/ltspice/` | Final LTspice run: every measurement, report, logs and the lock waveform |
| `results/ngspice/` | ngspice data used for comparison |
| `results/calculated/` | Calculated loop gain, phase noise, jitter and charge-pump offset |
| `analysis/` | Python scripts behind the calculated results |
| `ngspice/` | Netlists of the full PLL and the VCO for ngspice |
| `docs/` | Schematics as PDF, and images |

Folder paths of the author's computer were removed from the logs. No measured value was changed.

## Limitations

- The transistors use generic Level 1 models, not a foundry PDK. The results do not predict a fabricated chip.
- Only thermal noise is included. Flicker noise would raise the noise at low offsets.
- The process limits (±50 mV threshold, ±15 % transconductance, ±15 % R and C) are assumed values.
- There is no layout, device mismatch or measurement.

## Author

Arighna Mukherjee
