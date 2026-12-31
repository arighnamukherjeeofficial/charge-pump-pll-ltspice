CHARGE-PUMP PLL, 12.5 MHz reference, divide by 8, 1.8 V

RUN EVERYTHING
1. Extract the whole zip. Keep all files in one folder.
2. Close LTspice.
3. Double-click RUN_ALL.bat and wait.
4. A new folder opens inside "Results". Its name is the date and time.

IN THE RESULTS FOLDER
report.html        all numbers and plots (opens in a browser)
all_results.csv    all numbers (opens in Excel)
run_status.csv     which tests ran
logs               the LTspice log and netlist of every test
waveforms          .raw files; open one in LTspice to plot any signal
UPLOAD_THIS.zip    everything except the large waveforms

ONLY THE TWO NOISE TESTS (jitter)
Double-click RUN_NOISE.bat instead.

RUN ONE TEST
Open its sheet in LTspice and press Run. Ctrl+L shows the measured numbers.
Or, in a command window in this folder:  RUN_ALL.bat tb_vco

SHEETS
tb_*.asc           one block each
PLL_top.asc        full PLL, nominal
PLL_temp.asc       -40, 0, 27, 85, 125 C
PLL_supply.asc     1.62, 1.8, 1.98 V
PLL_corner.asc     process: 1=TT 2=FF 3=SS 4=FS 5=SF
PLL_rc.asc         all resistors and capacitors -15 % and +15 %
PLL_worst1.asc     SS, 125 C, 1.62 V
PLL_worst2.asc     FF, -40 C, 1.98 V
PLL_worst3.asc     SS, -40 C, 1.98 V, R and C +15 %
PLL_worst4.asc     FF, 125 C, 1.62 V, R and C -15 %
PLL_start.asc      reference starts at 8 different moments, to show how lock time varies
VCO_noise.cir      VCO alone with thermal noise: jitter over 1 to 20 periods
PLL_noise.cir      full PLL with thermal noise: jitter of the locked output
Process limits (50 mV, 15 %) are assumed values, not from a foundry.
Do not press Run inside a pll_*.asc block sheet: it has no supply or inputs.

HOW THE NUMBERS ARE MADE
Names such as fout, vc_avg and idd come from the .meas commands in the sheets.
idd is negative because LTspice counts current into the source.
Lock time is the last time the output frequency (average of 8 cycles) is more
than 0.2 % or 1 % away from its own average after 7 us. Ripple is the
peak-to-peak control voltage after 6.5 us.
Jitter: every noise source is made 10 times larger so that it stands above rounding
errors, and the jitter is divided by 10 afterwards. Only thermal noise is included.
The phase noise spectrum is not covered by these tests.

pll_models.lib and pll_models_corner.lib hold generic LEVEL 1 transistor models,
not a foundry PDK.
