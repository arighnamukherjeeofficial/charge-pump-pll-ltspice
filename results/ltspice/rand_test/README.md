# Jitter test with rand()

This is the first LTspice run of the two noise tests, on 29 Dec 2026. The random numbers came from `rand()`.
It gave too much jitter over many periods, so the final tests use a sine-based generator.

| Jitter (rms) | With `rand()` | Final generator | Calculated |
|---|---|---|---|
| VCO, 1 period | 6.7 ps | 6.4 ps | 6.3 ps |
| VCO, 20 periods | 44.1 ps | 29.0 ps | 28.4 ps |
| PLL output | 29.1 ps | 22.8 ps | 21.9 ps |

The `rand()` values come from one run each (`results.csv` and the logs). `VCO_noise_rand.cir` is the VCO test
with `rand()` put back into the current netlist. Open it in LTspice and press Run to repeat the test.
