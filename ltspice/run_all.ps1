# Runs every test sheet in this folder with LTspice in batch mode and saves the results.
# It only reports what LTspice calculated. It holds no expected values.
[CmdletBinding(PositionalBinding=$false)]
param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Only = @(), [string]$LTspice = "")
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$inv = [Globalization.CultureInfo]::InvariantCulture

$tests = @("tb_inv1","tb_inv4","tb_nand2","tb_nand3","tb_nand4","tb_tg","tb_dff","tb_div8","tb_pfd","tb_chargepump","tb_vco",
           "PLL_top","PLL_temp","PLL_supply","PLL_corner","PLL_rc","PLL_worst1","PLL_worst2","PLL_worst3","PLL_worst4","PLL_start","VCO_noise","PLL_noise")
if ($Only.Count) { $tests = @($tests | Where-Object { $Only -contains $_ }) }
if (-not $tests.Count) { Write-Host "No test has that name."; exit 1 }

# ---- find LTspice
if (-not $LTspice) {
  $c = @()
  foreach ($r in @($env:LOCALAPPDATA, $env:ProgramFiles, ${env:ProgramFiles(x86)})) { if ($r) {
    $c += "$r\Programs\ADI\LTspice\LTspice.exe"; $c += "$r\ADI\LTspice\LTspice.exe"; $c += "$r\LTC\LTspiceXVII\XVIIx64.exe" } }
  $LTspice = $c | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
while (-not $LTspice -or -not (Test-Path -LiteralPath $LTspice)) {
  Write-Host "LTspice was not found. Right-click your LTspice shortcut, choose Open file location,"
  $LTspice = (Read-Host "then paste the full path of LTspice.exe here (or press Enter to stop)").Trim('"',' ')
  if (-not $LTspice) { exit 1 }
}

Add-Type -TypeDefinition @'
using System; using System.IO; using System.Text; using System.Collections.Generic; using System.Globalization;
public class LtRaw {
  public string[] Names; public double[] X; public float[][] Y; public int[] Start;
  static int Find(byte[] b, byte[] p) { int lim = Math.Min(b.Length - p.Length, 200000);
    for (int i = 0; i <= lim; i++) { int j = 0; while (j < p.Length && b[i + j] == p[j]) j++; if (j == p.Length) return i; } return -1; }
  public LtRaw(string path) {
    byte[] b = File.ReadAllBytes(path); Encoding e = b[1] == 0 ? Encoding.Unicode : Encoding.ASCII;
    byte[] key = e.GetBytes("Binary:\n"); int p = Find(b, key); if (p < 0) throw new Exception("not a binary waveform file");
    string[] h = e.GetString(b, 0, p).Split('\n'); int nv = 0; bool dbl = false; List<string> nm = new List<string>(); bool inv = false;
    foreach (string q in h) { string s = q.TrimEnd('\r');
      if (inv) { string[] f = s.Trim().Split('\t'); if (f.Length >= 2) nm.Add(f[1]); }
      if (s.StartsWith("Flags:")) { dbl = s.Contains("double"); if (s.Contains("complex")) throw new Exception("complex data"); }
      if (s.StartsWith("No. Variables:")) nv = int.Parse(s.Substring(14).Trim());
      if (s.StartsWith("Variables:")) inv = true; }
    p += key.Length; int w = 8 + (nv - 1) * (dbl ? 8 : 4); int n = (b.Length - p) / w;
    Names = nm.ToArray(); X = new double[n]; Y = new float[nv][]; for (int k = 1; k < nv; k++) Y[k] = new float[n];
    List<int> st = new List<int>(); st.Add(0);
    for (int i = 0; i < n; i++) { X[i] = Math.Abs(BitConverter.ToDouble(b, p)); p += 8;
      for (int k = 1; k < nv; k++) { if (dbl) { Y[k][i] = (float)BitConverter.ToDouble(b, p); p += 8; } else { Y[k][i] = BitConverter.ToSingle(b, p); p += 4; } }
      if (i > 0 && X[i] < X[i - 1]) st.Add(i); }
    st.Add(n); Start = st.ToArray(); }
  public int Col(string name) { for (int k = 0; k < Names.Length; k++) if (string.Equals(Names[k], name, StringComparison.OrdinalIgnoreCase)) return k; return -1; }
  public double[] XS(int s) { double[] r = new double[Start[s + 1] - Start[s]]; Array.Copy(X, Start[s], r, 0, r.Length); return r; }
  public double[] YS(int k, int s) { double[] r = new double[Start[s + 1] - Start[s]]; for (int i = 0; i < r.Length; i++) r[i] = Y[k][Start[s] + i]; return r; }
}
public static class LtCalc {
  // Frequency averaged over 8 output cycles, from rising edges through th. Returns {times, MHz}.
  public static double[][] Freq(double[] t, double[] v, double th) {
    List<double> e = new List<double>(); for (int i = 1; i < t.Length; i++) if (v[i - 1] < th && v[i] >= th) e.Add(t[i - 1] + (th - v[i - 1]) / (v[i] - v[i - 1]) * (t[i] - t[i - 1]));
    int n = Math.Max(0, e.Count - 8); double[] a = new double[n], f = new double[n];
    for (int i = 0; i < n; i++) { a[i] = e[i + 8]; f[i] = 8e-6 / (e[i + 8] - e[i]); } return new double[][] { a, f }; }
  public static double[] Edges(double[] t, double[] v, double th, double from) { List<double> e = new List<double>();
    for (int i = 1; i < t.Length; i++) if (v[i - 1] < th && v[i] >= th) { double x = t[i - 1] + (th - v[i - 1]) / (v[i] - v[i - 1]) * (t[i] - t[i - 1]); if (x > from) e.Add(x); } return e.ToArray(); }
  // Standard deviation of the time taken by k periods.
  public static double Acc(double[] e, int k) { int n = e.Length - k; double m = 0, s = 0; for (int i = 0; i < n; i++) m += (e[i + k] - e[i]) / n; for (int i = 0; i < n; i++) { double d = e[i + k] - e[i] - m; s += d * d / n; } return Math.Sqrt(s); }
  // Edge positions against a best-fit perfectly regular clock. Returns {times, errors, {rms}}.
  public static double[][] Tie(double[] e) { int n = e.Length; double mi = (n - 1) / 2.0, me = 0, a = 0, b = 0; for (int i = 0; i < n; i++) me += e[i] / n; for (int i = 0; i < n; i++) { a += (i - mi) * (e[i] - me); b += (i - mi) * (i - mi); }
    double[] r = new double[n]; double s = 0; for (int i = 0; i < n; i++) { r[i] = e[i] - me - a / b * (i - mi); s += r[i] * r[i] / n; } return new double[][] { e, r, new double[] { Math.Sqrt(s) } }; }
  public static double Mean(double[] t, double[] f, double from) { double s = 0; int n = 0; for (int i = 0; i < t.Length; i++) if (t[i] >= from) { s += f[i]; n++; } return n > 0 ? s / n : double.NaN; }
  public static double Max(double[] f) { double m = double.MinValue; foreach (double q in f) if (q > m) m = q; return m; }
  // Last time at which f is further than tol from the final frequency.
  public static double Lock(double[] t, double[] f, double fin, double tol) { for (int i = t.Length - 1; i >= 0; i--) if (Math.Abs(f[i] / fin - 1) > tol) return i == t.Length - 1 ? double.NaN : t[i + 1]; return double.NaN; }
  public static double PP(double[] t, double[] v, double from) { double a = 1e99, b = -1e99; for (int i = 0; i < t.Length; i++) if (t[i] >= from) { if (v[i] < a) a = v[i]; if (v[i] > b) b = v[i]; } return b - a; }
}
public static class LtSvg {
  static string F(double v) { return v.ToString("0.##", CultureInfo.InvariantCulture); }
  static string G(double v) { return (Math.Abs(v) < 1e-12 ? 0 : v).ToString("0.#####", CultureInfo.InvariantCulture); }
  static double StepSize(double r, int n) { if (r <= 0) return 1; double s = Math.Pow(10, Math.Floor(Math.Log10(r / n))); double m = r / n / s; return s * (m > 5 ? 10 : m > 2 ? 5 : m > 1 ? 2 : 1); }
  static string[] C = { "#185FA5", "#993C1D", "#0F6E56", "#534AB7", "#854F0B" };
  public static string Draw(string title, string xl, string yl, double[][] xs, double[][] ys, string[] lab, int H, bool dots) {
    double x0 = 1e99, x1 = -1e99, y0 = 1e99, y1 = -1e99;
    for (int s = 0; s < xs.Length; s++) for (int i = 0; i < xs[s].Length; i++) { x0 = Math.Min(x0, xs[s][i]); x1 = Math.Max(x1, xs[s][i]); y0 = Math.Min(y0, ys[s][i]); y1 = Math.Max(y1, ys[s][i]); }
    if (!(x1 > x0)) return ""; double pad = (y1 - y0) * .06; if (pad <= 0) pad = Math.Max(1e-3, Math.Abs(y1) * .1); y0 -= pad; y1 += pad;
    int W = 860, L = 80, R = lab.Length > 1 ? 210 : 20, T = 34, B = 48; double pw = W - L - R, ph = H - T - B; StringBuilder o = new StringBuilder();
    o.Append("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 " + W + " " + H + "' width='" + W + "' height='" + H + "' font-family='Arial,sans-serif' font-size='13' fill='#222'><rect width='100%' height='100%' fill='white'/><text x='" + L + "' y='20' font-weight='bold'>" + title + "</text>");
    double d = StepSize(y1 - y0, H < 200 ? 3 : 6); for (double g = Math.Ceiling(y0 / d) * d; g <= y1 + d * 1e-6; g += d) { double y = T + ph * (y1 - g) / (y1 - y0); o.Append("<line x1='" + L + "' x2='" + F(L + pw) + "' y1='" + F(y) + "' y2='" + F(y) + "' stroke='#ddd'/><text x='" + (L - 8) + "' y='" + F(y + 4) + "' text-anchor='end'>" + G(g) + "</text>"); }
    d = StepSize(x1 - x0, 9); for (double g = Math.Ceiling(x0 / d - 1e-9) * d; g <= x1 + d * 1e-6; g += d) { double x = L + pw * (g - x0) / (x1 - x0); o.Append("<line y1='" + F(T + ph) + "' y2='" + F(T + ph + 5) + "' x1='" + F(x) + "' x2='" + F(x) + "' stroke='#222'/><text x='" + F(x) + "' y='" + F(T + ph + 19) + "' text-anchor='middle'>" + G(g) + "</text>"); }
    o.Append("<text x='" + F(L + pw / 2) + "' y='" + (H - 10) + "' text-anchor='middle'>" + xl + "</text><text transform='translate(18," + F(T + ph / 2) + ") rotate(-90)' text-anchor='middle'>" + yl + "</text>");
    int nb = (int)pw;
    for (int s = 0; s < xs.Length; s++) { StringBuilder q = new StringBuilder(); int bin = -1; double lo = 0, hi = 0, fi = 0, la = 0; int n = xs[s].Length; Action<double, double> add = delegate(double bx, double v) { q.Append(F(L + bx) + "," + F(T + ph * (y1 - v) / (y1 - y0)) + " "); };
      if (n <= 1500) for (int i = 0; i < n; i++) add(pw * (xs[s][i] - x0) / (x1 - x0), ys[s][i]);
      else { for (int i = 0; i <= n; i++) { int nbk = i < n ? (int)(nb * (xs[s][i] - x0) / (x1 - x0)) : -2; if (nbk != bin) { if (bin >= 0) { add(bin, fi); if (hi > lo) { add(bin, lo); add(bin, hi); } add(bin, la); } if (i == n) break; bin = nbk; fi = lo = hi = ys[s][i]; } la = ys[s][i]; if (la < lo) lo = la; if (la > hi) hi = la; } }
      string c = C[s % 5]; string dash = s >= 5 ? " stroke-dasharray='6 3'" : ""; o.Append("<polyline fill='none' stroke='" + c + "' stroke-width='1.4'" + dash + " points='" + q + "'/>");
      if (dots) foreach (string pt in q.ToString().Trim().Split(' ')) { string[] z = pt.Split(','); o.Append("<circle r='3' fill='" + c + "' cx='" + z[0] + "' cy='" + z[1] + "'/>"); }
      if (lab.Length > 1) o.Append("<line x1='" + F(L + pw + 12) + "' x2='" + F(L + pw + 36) + "' y1='" + (T + 10 + 20 * s) + "' y2='" + (T + 10 + 20 * s) + "' stroke='" + c + "' stroke-width='2'" + dash + "/><text x='" + F(L + pw + 42) + "' y='" + (T + 14 + 20 * s) + "'>" + lab[s] + "</text>"); }
    o.Append("<path d='M" + L + " " + T + " V" + F(T + ph) + " H" + F(L + pw) + "' fill='none' stroke='#222'/></svg>"); return o.ToString(); }
}
'@

function Read-Log($p) {
  $b = [IO.File]::ReadAllBytes($p)
  if ($b.Length -gt 1 -and ($b[1] -eq 0 -or ($b[0] -eq 255 -and $b[1] -eq 254))) { $s = [Text.Encoding]::Unicode.GetString($b) } else { $s = [Text.Encoding]::UTF8.GetString($b) }
  return $s -split "\r?\n"
}
$num = '[-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?'
function Parse-Log($lines) {      # returns step names and every .meas result
  $steps = @(); $m = @(); $cur = $null
  foreach ($l in $lines) {
    if ($l -match '^\.step\s+(.+)$') { $steps += ($Matches[1] -replace '[^\x20-\x7E]', '').Trim(); continue }
    if ($l -match '^Measurement:\s*(\S+)') { $cur = $Matches[1]; continue }
    if ($l -match "^Measurement\s+`"?(\w+)`"?.*FAIL") { $m += [pscustomobject]@{Step=1; Name=$Matches[1]; Value='FAILED'}; continue }
    if ($cur) {
      if ($l -match "^\s*(\d+)\s+($num)(\s|$)") { $m += [pscustomobject]@{Step=[int]$Matches[1]; Name=$cur; Value=[double]::Parse($Matches[2],$inv)}; continue }
      if ($l -match '^\s*(\d+)\s+\S*FAIL') { $m += [pscustomobject]@{Step=[int]$Matches[1]; Name=$cur; Value='FAILED'}; continue }
      if ($l.Trim() -eq '') { $cur = $null }
      continue
    }
    if ($l -notmatch '^Options:' -and $l -match "^([A-Za-z]\w*)(?::.*?)?=($num)(\s|$)") { $m += [pscustomobject]@{Step=1; Name=$Matches[1]; Value=[double]::Parse($Matches[2],$inv)} }
  }
  return @{ Steps = $steps; Meas = $m }
}
function Run-LT($a, $sec) {
  $p = Start-Process -FilePath $LTspice -ArgumentList $a -WorkingDirectory $work -PassThru
  if (-not $p.WaitForExit($sec * 1000)) { try { $p.Kill() } catch {}; return $false }
  return $true
}
function Txt($v) { if ($v -is [string]) { return $v }; if ([double]::IsNaN($v)) { return 'not found' }; return ([double]$v).ToString('G9', $inv) }
function Esc($s) { return [Net.WebUtility]::HtmlEncode([string]$s) }

$out  = Join-Path (Join-Path $here "Results") (Get-Date -Format "yyyy-MM-dd_HH-mm-ss")
$work = Join-Path $out "work"; $logs = Join-Path $out "logs"; $wav = Join-Path $out "waveforms"
foreach ($d in $work, $logs, $wav) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
Get-ChildItem -LiteralPath $here -File | Where-Object { '.asc','.asy','.lib','.cir' -contains $_.Extension } | Copy-Item -Destination $work

$rows = New-Object Collections.ArrayList; $stat = New-Object Collections.ArrayList; $plots = @{}; $t0 = Get-Date; $k = 0
Write-Host "LTspice: $LTspice"; Write-Host "Results: $out"; Write-Host ""
foreach ($n in $tests) {
  $k++; Write-Host ("[{0}/{1}] {2} ... " -f $k, $tests.Count, $n) -NoNewline; $t1 = Get-Date; $state = 'done'; $svg = @()
  try {
    $asc = Join-Path $work "$n.asc"; $net = Join-Path $work "$n.net"; $log = Join-Path $work "$n.log"; $raw = Join-Path $work "$n.raw"
    $cir = Join-Path $work "$n.cir"
    if (Test-Path -LiteralPath $cir) { $deck = $cir } else {
      if (-not (Test-Path -LiteralPath $asc)) { throw "sheet $n.asc is missing" }
      [void](Run-LT "-netlist `"$asc`"" 90)
      if (Test-Path -LiteralPath $net) { $deck = $net } else { $deck = $asc }
    }
    if (-not (Run-LT "-b `"$deck`"" 3600)) { throw "stopped after 60 minutes" }
    if (-not (Test-Path -LiteralPath $log)) { throw "LTspice wrote no log" }
    $lines = Read-Log $log
    $bad = $lines | Where-Object { $_ -match 'Fatal Error|Time step too small|Simulation Failed|Run Aborted|Analysis.*aborted|Unknown (subcircuit|parameter)|Could not open' } | Select-Object -First 1
    if ($bad) { throw $bad.Trim() }
    $r = Parse-Log $lines; $sn = $r.Steps
    foreach ($q in $r.Meas) { $c = ''; if ($sn.Count -ge $q.Step) { $c = $sn[$q.Step - 1] }
      [void]$rows.Add([pscustomobject]@{Test=$n; Step=$q.Step; Condition=$c; Quantity=$q.Name; Value=(Txt $q.Value); Source='LTspice .meas'}) }
    if (-not (Test-Path -LiteralPath $raw)) { throw "LTspice wrote no waveform file" }
    $w = New-Object LtRaw $raw; $ns = $w.Start.Length - 1; $lab = @(); for ($i = 0; $i -lt $ns; $i++) { if ($sn.Count -gt $i) { $lab += $sn[$i] } else { $lab += "run $($i+1)" } }
    if ($n -like '*_noise') {
      $co = $w.Col('V(out)'); $isV = $n -eq 'VCO_noise'; $ampl = @(10.0) * $ns; $sum = @{}; $csv = New-Object Text.StringBuilder; [void]$csv.AppendLine("run,edge_time_s")
      if ($isV) { $ampl[0] = 1.0 }
      if ($isV -and $ns -lt 2) { throw 'too few runs in the waveform file' }
      for ($i = 0; $i -lt $ns; $i++) {
        $from = 6e-6; if ($isV) { $from = 2e-7 }
        $ed = [LtCalc]::Edges($w.XS($i), $w.YS($co, $i), 0.9, $from); $per = ($ed[$ed.Length-1] - $ed[0]) / ($ed.Length - 1)
        $c = "noise x$($ampl[$i]), run $i"; if (-not $isV) { $c = "noise x$($ampl[$i]), run $($i+1)" }; if ($isV -and $i -eq 0) { $c = 'noise off' }
        foreach ($x in $ed) { [void]$csv.AppendLine("$($i)," + $x.ToString('R', $inv)) }
        $calc = [ordered]@{ periods_used = $ed.Length - 1; mean_frequency_MHz = 1e-6/$per }
        if ($isV) { foreach ($g in 1,2,5,10,20) { $calc["jitter_over_${g}_periods_ps_rms"] = 1e12*[LtCalc]::Acc($ed, $g)/$ampl[$i] } }
        else { $calc['edge_jitter_ps_rms'] = 1e12*[LtCalc]::Tie($ed)[2][0]/$ampl[$i]; $calc['period_jitter_ps_rms'] = 1e12*[LtCalc]::Acc($ed, 1)/$ampl[$i] }
        foreach ($q in $calc.Keys) { [void]$rows.Add([pscustomobject]@{Test=$n; Step=$i+1; Condition=$c; Quantity=$q; Value=(Txt $calc[$q]); Source='from LTspice waveform, divided by the noise factor'}) }
        if ($c -ne 'noise off') { foreach ($q in $calc.Keys) { if ($q -like '*jitter*') { $sum[$q] += [Math]::Pow($calc[$q], 2) } } }
        if ($i -eq $ns - 1) { $z = [LtCalc]::Tie($ed); $svg += [LtSvg]::Draw("$n : edge position error, divided by the noise factor", "Time (us)", "Error (ps)", [double[][]]@(,[double[]]($z[0] | ForEach-Object { $_*1e6 })), [double[][]]@(,[double[]]($z[1] | ForEach-Object { $_*1e12/$ampl[$i] })), [string[]]@('error'), 300, $false) }
      }
      $nr = $ns; if ($isV) { $nr = $ns - 1 }
      foreach ($q in ($sum.Keys | Sort-Object)) { [void]$rows.Add([pscustomobject]@{Test=$n; Step=0; Condition="rms average of $nr noisy runs"; Quantity=$q; Value=(Txt ([Math]::Sqrt($sum[$q]/$nr))); Source='from LTspice waveform, divided by the noise factor'}) }
      [IO.File]::WriteAllText((Join-Path $logs "${n}_edges.csv"), $csv.ToString())
    } elseif ($n -like 'PLL_*') {
      $cv = $w.Col('V(vctrl)'); $co = $w.Col('V(out)'); $px=@(); $py=@(); $fx=@(); $fy=@()
      for ($i = 0; $i -lt $ns; $i++) {
        $t = $w.XS($i); $v = $w.YS($cv, $i); $f = [LtCalc]::Freq($t, $w.YS($co, $i), 0.9); $fin = [LtCalc]::Mean($f[0], $f[1], 7e-6)
        $c = ''; if ($sn.Count -gt $i) { $c = $sn[$i] }
        $calc = [ordered]@{ final_frequency_MHz = $fin; lock_time_0p2pct_us = 1e6*[LtCalc]::Lock($f[0],$f[1],$fin,0.002); lock_time_1pct_us = 1e6*[LtCalc]::Lock($f[0],$f[1],$fin,0.01)
          peak_frequency_MHz = [LtCalc]::Max($f[1]); vctrl_ripple_pp_mV = 1e3*[LtCalc]::PP($t,$v,6.5e-6) }
        foreach ($q in $calc.Keys) { [void]$rows.Add([pscustomobject]@{Test=$n; Step=$i+1; Condition=$c; Quantity=$q; Value=(Txt $calc[$q]); Source='from LTspice waveform'}) }
        $px += ,([double[]]($t | ForEach-Object { $_*1e6 })); $py += ,$v; $fx += ,([double[]]($f[0] | ForEach-Object { $_*1e6 })); $fy += ,$f[1]
      }
      $svg += [LtSvg]::Draw("$n : control voltage", "Time (us)", "V(vctrl) (V)", [double[][]]$px, [double[][]]$py, [string[]]$lab, 320, $false)
      $svg += [LtSvg]::Draw("$n : output frequency, average of 8 cycles", "Time (us)", "Frequency (MHz)", [double[][]]$fx, [double[][]]$fy, [string[]]$lab, 320, $false)
    } elseif ($n -eq 'tb_vco') {
      $a=@(); $b=@(); foreach ($q in ($r.Meas | Where-Object { $_.Name -eq 'fosc' -and $_.Value -isnot [string] })) { if ($sn[$q.Step-1] -match "=\s*($num)(m?)") { $z=[double]::Parse($Matches[1],$inv); if ($Matches[2] -eq 'm') { $z/=1000 }; $a+=$z; $b+=$q.Value/1e6 } }
      if ($a.Count -gt 1) { $svg += [LtSvg]::Draw("VCO tuning curve", "Control voltage (V)", "Frequency (MHz)", [double[][]]@(,[double[]]$a), [double[][]]@(,[double[]]$b), [string[]]@('fosc'), 340, $true) }
    } elseif ($n -eq 'tb_chargepump') {
      $ci = $w.Col('I(VO)'); $px=@(); $py=@(); for ($i=0; $i -lt $ns; $i++) { $px += ,$w.XS($i); $py += ,([double[]]($w.YS($ci,$i) | ForEach-Object { $_*1e6 })) }
      $svg += [LtSvg]::Draw("Charge pump output current", "Output voltage (V)", "I(VO) (uA)", [double[][]]$px, [double[][]]$py, [string[]]$lab, 340, $false)
    } else {
      foreach ($s in 'V(ck)','V(in)','V(ref)','V(fb)','V(a)','V(b)','V(c)','V(d)','V(upb)','V(dnb)','V(y)','V(q)','V(out)') { $c = $w.Col($s); if ($c -gt 0) {
        $svg += [LtSvg]::Draw("$n : $s", "Time (ns)", "V", [double[][]]@(,[double[]]($w.XS(0) | ForEach-Object { $_*1e9 })), [double[][]]@(,$w.YS($c,0)), [string[]]@($s), 150, $false) } }
    }
    $w = $null
  } catch { $state = "PROBLEM: " + $_.Exception.Message }
  $sec = [int]((Get-Date) - $t1).TotalSeconds; Write-Host "$state ($sec s)"; $plots[$n] = $svg
  [void]$stat.Add([pscustomobject]@{Test=$n; Status=$state; Seconds=$sec})
  foreach ($e in 'log','net') { $f = Join-Path $work "$n.$e"; if (Test-Path -LiteralPath $f) { Move-Item -LiteralPath $f -Destination $logs -Force } }
  $f = Join-Path $work "$n.raw"; if (Test-Path -LiteralPath $f) { Move-Item -LiteralPath $f -Destination $wav -Force }
}
Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue

$rows | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $out "all_results.csv")
$stat | Export-Csv -NoTypeInformation -Encoding UTF8 -Path (Join-Path $out "run_status.csv")
$h = New-Object Text.StringBuilder
[void]$h.Append("<!DOCTYPE html><html><head><meta charset='utf-8'><title>PLL test results</title><style>body{font:15px Arial,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#222}table{border-collapse:collapse;margin:8px 0 20px}td,th{border:1px solid #ccc;padding:4px 10px;text-align:left}svg{max-width:100%;height:auto;display:block;margin:10px 0}</style></head><body><h1>PLL test results from LTspice</h1><p>Run on $(Get-Date -Format 'yyyy-MM-dd HH:mm'). Every number was calculated by LTspice or read from its waveforms.</p><h2>Status</h2><table><tr><th>Test</th><th>Status</th><th>Seconds</th></tr>")
foreach ($q in $stat) { [void]$h.Append("<tr><td>$($q.Test)</td><td>$(Esc $q.Status)</td><td>$($q.Seconds)</td></tr>") }
[void]$h.Append("</table>")
foreach ($n in $tests) { [void]$h.Append("<h2>$n</h2>"); $mine = @($rows | Where-Object { $_.Test -eq $n })
  if ($mine.Count) { [void]$h.Append("<table><tr><th>Condition</th><th>Quantity</th><th>Value</th></tr>"); foreach ($q in $mine) { [void]$h.Append("<tr><td>$(Esc $q.Condition)</td><td>$(Esc $q.Quantity)</td><td>$(Esc $q.Value)</td></tr>") }; [void]$h.Append("</table>") }
  foreach ($g in $plots[$n]) { [void]$h.Append($g) } }
[void]$h.Append("</body></html>")
[IO.File]::WriteAllText((Join-Path $out "report.html"), $h.ToString(), (New-Object Text.UTF8Encoding $false))
$zip = Join-Path $out "UPLOAD_THIS.zip"
Compress-Archive -Force -DestinationPath $zip -Path (Join-Path $out "all_results.csv"), (Join-Path $out "run_status.csv"), (Join-Path $out "report.html"), $logs
$badn = @($stat | Where-Object { $_.Status -ne 'done' }).Count
Write-Host ""; Write-Host ("Finished in {0:N1} minutes. {1} of {2} tests ran, {3} had a problem." -f ((Get-Date)-$t0).TotalMinutes, ($stat.Count-$badn), $stat.Count, $badn)
Write-Host "Open report.html to see the results. UPLOAD_THIS.zip holds everything except the waveforms."
if ($env:OS -eq 'Windows_NT') { Start-Process explorer.exe "`"$out`"" }
