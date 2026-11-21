#!/usr/bin/env python3
# Python version: 3.15.2
"""
I/Q python reference model
By Lola Gostin
 
What this is for:
    1. makes test ADC samples x[n] (fake 500 kHz IF signals)
    2. runs the mixer: z[n] = I[n] + jQ[n] (patterns 1,0,-1,0 and 0,-1,0,1)
    3. runs the FIR + decimate:
       y[m] = sum_{k=0}^{N-1}{h[k]*z[4m - k]}
    4. checks the answer against the math:  y[m] -> (A/2) e^{j phi}
    5. writes CSV files of inputs + expected outputs for Daniel's testbench
 
Notation:
    n = input sample index (every 0.5 us, 2 Msps)
    m = output sample index (every 2 us, 500 kS/s), kept outputs are n = 4m
    k = tap index, 0 ... N-1
    N = number of FIR taps
    c = channel / antenna, 0 ... 3
 
Command:
    Run:  python iq_reference_model.py
"""

from pathlib import Path
import numpy as np
from scipy import signal

# ------------------------
# Design values
# ------------------------
fs = 2000000                    # ADC Sample rate 2 MSps
f_IF = 500000                   # The output of the receiver chain IF = 500 kHz, fs/4
fc = 200000                     # FIR cutoff frequency

fourth = 4                      # We want to keep every fourth sample (thats what decimates)
N = 20                          # Number of FIR samples

ADC_bits = 16                   # Every sample is a 16 bit signed integer
ADC_max = 2**(ADC_bits - 1)     # The max integer value of the ADC (2^(16-1) = 2^(15) = 32768)
tap_bits = 16                   # Every tap h[k] (the weight of each sample) is a 16 bit signed number
tap_max = 2**(tap_bits -1)      # The max integer value of a tap h[k] is 32768
output_bits = 32                # The output size is 32 bits

# The LO values are I[n] = x[n]cos(pi*n/2) and Q = -x[n]sin(pi*n/2)
# where x[n] = Acos(pi*n/2 + phi)
I_pattern = np.array([1, 0, -1, 0])     # cos(pi*n / 2) = 1, 0, -1, 0 for n = 0, 1, 2, 3
Q_pattern = np.array([0, -1, 0, 1])     # -sin(pi*n / 2) = 0, -1, 0, 1 for n = 0, 1, 2, 3


# --------------------------------------------------------------
# Step 1: Make the test input x[n] = Acos(2*pi*f_IF*n/fs + phi)
# --------------------------------------------------------------
def make_signal(num_samples, A, phi_deg, f_offset=0.0, pulse_start=None, pulse_length=None, noise=0.0, seed=0):
    # A = a fraction of the biggest signal the ADC can record, which is 4V
    # A = signal's amplitude / ADC's largest value
    # A = signal's amplitude / 4V
    # A <= 1 
    n = np.arange(num_samples)
    x = A * np.cos((2*np.pi*(f_IF+f_offset)*n)/fs + np.radians(phi_deg))

    if pulse_start is not None:
        on = (n >= pulse_start) & (n < pulse_start + pulse_length)
        x = x * on # on is either True of False. When multiplying, True = 1, False = 0

    x = x + noise * np.random.default_rng(seed).standard_normal(num_samples)
    return x

def to_adc_values(x):
    # Turn the fraction of the full value into the ADC's full 16-bit value (-32768, 32767)
    return np.clip(np.round(x * ADC_max), -ADC_max, ADC_max-1).astype(np.int64)


# ---------------------------------------------------------------
# Step 2: Mixer - mixing the test input with the I and Q patterns
# I[n] = x[n] cos(pi n/2),   Q[n] = -x[n] sin(pi n/2)
# ---------------------------------------------------------------
def mixer(x):
    n = np.arange(len(x))
    I = x * (I_pattern[n % 4])
    Q = x * (Q_pattern[n % 4])

    # n      = [0, 1, 2, 3, 4, 5, 6, 7]
    # n % 4  = [0, 1, 2, 3, 0, 1, 2, 3]
    # I_PATTERN[n % 4] = [1, 0, -1, 0, 1, 0, -1, 0]
    # Q_PATTERN[n % 4] = [0, -1, 0, 1, 0, -1, 0, 1]
    
    return I, Q
    # z[n] = I[n] + jQ[n]


# ------------------------------------------------------------------
# Step 3: FIR taps h[k]  (sinc x Hamming window, scaled to sum to 1)
# ------------------------------------------------------------------
def design_taps():
    h = signal.firwin(N, fc, fs=fs, window="hamming")   # the ideal sinc for a 200 kHz cutoff, cut to N taps, times the Hamming window.
    return h / h.sum()                                  # divides every tap by the total, so the taps sum to exactly 1.
 
 
def integer_taps(h):
    # What Daniel loads into the FPGA: round(h[k] * 32768)
    return np.round(h * tap_max).astype(np.int64)


# ---------------------------------------------------------------
# Step 4: FIR + decimate   y[m] = sum_{k=0}^{N-1} h[k] z[4m - k]
# ---------------------------------------------------------------
def fir_decimate(z, h):
    num_out = ((len(z) - 1) // fourth) + 1                  # eg. if z = 40 then ((40-1)//4)+1 = (39//4) + 1 = 9 + 1 = 10, m = 0 ... 9
    y = np.zeros(num_out, dtype=np.result_type(z, h))       # an array of zeros to fill in, one per output. 
    # result_type(z, h) makes it integers when the inputs are integers (FPGA version) and decimals when they’re decimals.
    
    for m in range(num_out):
        total = 0
        for k in range(N):
            n = (fourth * m) - k                    # sample index 4m - k
            if n >= 0:                              # samples before n = 0 are zero
                total += h[k] * z[n]                # the total plus the product of the design tap h[k] at index k and z[n] = I[n] + jQ[n] at index n
        y[m] = total
    return y
 
 
def run_chain(x, h):
    # feed output of the mixer into the FIR + decimate. 
    # Returns I_out[m], Q_out[m]
    I, Q = mixer(x)
    return fir_decimate(I, h), fir_decimate(Q, h)



# ---------------------------------------------------------------------------
# Step 5: CSV file for Daniel's testbench
#   one row per input sample n:
#   n, adc_ch0..adc_ch3, out_valid, i_ch0, q_ch0, ..., i_ch3, q_ch3
#   I/Q filled in on rows n = 0, 4, 8, ... (out_valid = 1), blank otherwise
# ---------------------------------------------------------------------------
def write_csv(name, adc4, h_int, folder="vectors"):
    Path(folder).mkdir(exist_ok=True)
    outs = [run_chain(adc4[:, c], h_int) for c in range(4)]
    header = ["n"] + [f"adc_ch{c}" for c in range(4)] + ["out_valid"]
    header += [f"{iq}_ch{c}" for c in range(4) for iq in ("i", "q")]
    with open(Path(folder) / f"{name}.csv", "w") as f:
        f.write(",".join(header) + "\n")
        for n in range(adc4.shape[0]):
            row = [str(n)] + [str(v) for v in adc4[n]]
            if n % fourth == 0:
                m = n // fourth
                row.append("1")
                for I_out, Q_out in outs:
                    row += [str(I_out[m]), str(Q_out[m])]
            else:
                row += ["0"] + ["", ""] * 4
            f.write(",".join(row) + "\n")
    np.savetxt(Path(folder) / "taps.csv", h_int, fmt="%d", header="tap", comments="")
 
 
def four_channels(num_samples, phis, **kwargs):
    """Same signal on 4 antennas, each with its own phase phi_c."""
    return np.column_stack([to_adc_values(make_signal(num_samples, phi_deg=p, seed=c, **kwargs))
                            for c, p in enumerate(phis)])
 
 
# ---------------------------------------------------------------------------
# Run everything
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    h = design_taps()
    h_int = integer_taps(h)
 
    # --- Worked example, same as my notes: A = 1, phi = 60 degrees -----------
    print("WORKED EXAMPLE  (A = 1, phi = 60 deg)")
    x = make_signal(40, A=1.0, phi_deg=60)
    I, Q = mixer(x)
    print(" n   x[n]     I[n]     Q[n]")
    for n in range(8):
        print(f"{n:2d} {x[n]:7.3f}  {I[n]:7.3f}  {Q[n]:7.3f}")
    I_out, Q_out = run_chain(x, h)
    print("\n m   I_out[m]  Q_out[m]")
    for m in range(len(I_out)):
        note = "  <- window not full yet" if fourth * m < N - 1 else ""
        print(f"{m:2d}  {I_out[m]:8.4f}  {Q_out[m]:8.4f}{note}")
 
    # --- Check 1: taps -------------------------------------------------------
    print("\nCHECK 1  taps")
    print(f"  sum h[k]          = {h.sum():.6f}   (must be 1)")
    print(f"  sum h[k](-1)^k    = {np.sum(h * (-1) ** np.arange(N)):.1e} (must be 0)")
 
    # --- Check 2: phase sweep, settled output must equal (A/2)e^{j phi} -------
    worst = 0
    for phi in range(0, 360, 15):
        I_out, Q_out = run_chain(make_signal(200, 0.5, phi), h)
        y = (I_out + 1j * Q_out)[N // fourth:]                 # skip startup
        worst = max(worst, np.max(np.abs(y - 0.25 * np.exp(1j * np.radians(phi)))))
    print(f"CHECK 2  phase sweep 0-345 deg: max error = {worst:.1e}  (must be ~0)")
 
    # --- Check 3: integer (FPGA) version matches the float version -----------
    x = make_signal(200, 0.5, 30)
    I_f, Q_f = run_chain(x, h)
    I_i, Q_i = run_chain(to_adc_values(x), h_int)
    scale = ADC_max * tap_max
    diff = np.max(np.abs((I_i + 1j * Q_i) / scale - (I_f + 1j * Q_f)))
    print(f"CHECK 3  integer vs float: max difference = {diff:.1e}  (small = OK)")
 
    # --- Check 4: outputs fit in 32-bit signed --------------------------------
    worst_case = ADC_max * np.abs(h_int).sum()
    print(f"CHECK 4  worst-case output {worst_case:,} < 2^31 = {2**31:,}: "
          f"{worst_case < 2 ** (output_bits - 1)}")
 
    # --- Write test vectors ---------------------------------------------------
    phis = [0, 40, -75, 150]
    impulse = np.zeros((64, 4), dtype=np.int64)
    impulse[0] = [1000, 2000, -1000, 3000]
    cases = {
        "impulse": impulse,
        "tone_ph": four_channels(400, phis, A=0.5),
        "tone_off20k": four_channels(400, phis, A=0.5, f_offset=20e3),
        "pulse10us": four_channels(200, phis, A=0.3, pulse_start=40, pulse_length=20, noise=0.003),
        "pulse20us": four_channels(200, phis, A=0.3, pulse_start=40, pulse_length=40, noise=0.003),
        "neg_fullscale": np.full((64, 4), -ADC_max, dtype=np.int64),
        "fullscale_tone": four_channels(200, phis, A=1.0),
    }
    for name, adc4 in cases.items():
        write_csv(name, adc4, h_int)
    print(f"\nWrote {len(cases)} test cases + taps.csv to ./vectors/")

    # Notation
    # impulse - output = taps × spike; easiest first check
    # tone_ph - steady tone, a different phase per channel
    # tone_off20k - emitter 20 kHz off frequency, so the output rotates
    # pulse10us - realistic 10 µs pulse ($20$ samples starting at $n = 40$) with noise
    # pulse20us - 20 µs pulse ($40$ samples)
    # neg_fullscale - every sample −32768: the 17-bit negation edge case
    # fullscale_tone - $A = 1$, largest signal, checks for overflow
 