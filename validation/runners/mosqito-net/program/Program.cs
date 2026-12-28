// LISQM's program for Mosqito.NET (see validation/README.md):
//
//     lisqm-mosqito-net FIELD METRIC/QUANTITY < SIGNAL
//
// FIELD is free or diffuse; SIGNAL is the sound pressure in Pa at 48 kHz, as little-endian 64-bit floats. It calls the
// function that runner.yaml names for the quantity and prints what it returned as JSON.
using System.Globalization;
using System.Runtime.InteropServices;
using Mosqito;
using Mosqito.SqMetrics.Sharpness;
using Mosqito.SqMetrics.Tonality;

const int fs = 48000;
string field = args[0];
using var input = new MemoryStream();
Console.OpenStandardInput().CopyTo(input);
double[] signal = MemoryMarshal.Cast<byte, double>(input.ToArray()).ToArray();

double[] series = [];
double? value = null;
TonalityResult? tones = null;
switch (args[1])
{
    case "loudness-zwicker/N": value = Sq.LoudnessZwst(signal, fs, field).N; break;
    case "loudness-zwicker/N_t": series = Sq.LoudnessZwtv(signal, fs, field).N; break;
    case "sharpness/S": value = Sq.SharpnessDinSt(signal, fs, SharpnessWeighting.Din, field); break;
    case "roughness-daniel-weber/R_t": series = Sq.RoughnessDw(signal, fs).R; break;
    case "loudness-ecma-418-2--ecma-418-2-ed2/N": value = Sq.LoudnessEcma(signal, fs).N; break;
    case "roughness-ecma-418-2--ecma-418-2-ed2/R": value = Sq.RoughnessEcma(signal, fs).R; break;
    case "tone-to-noise-prominence-ratio--ecma-74-ed17/TNR": tones = Sq.TnrEcmaSt(signal, fs, prominentOnly: false); break;
    case "tone-to-noise-prominence-ratio--ecma-74-ed17/PR": tones = Sq.PrEcmaSt(signal, fs, prominentOnly: false); break;
    default: throw new ArgumentException($"{args[1]} is not a quantity of this program");
}

// Every digit of each value; NaN and Infinity as Python's json module reads them.
static string Number(double x) => double.IsNaN(x) ? "NaN" : double.IsPositiveInfinity(x) ? "Infinity"
    : double.IsNegativeInfinity(x) ? "-Infinity" : x.ToString("R", CultureInfo.InvariantCulture);
// Of the tones found in a sound: the largest of their ratios and the frequency of that tone, or null for none.
static string Strongest(TonalityResult tones)
{
    if (tones.Values.Length == 0) return "{\"ratio\": null}";
    int n = Array.IndexOf(tones.Values, tones.Values.Max());
    return $"{{\"ratio\": {Number(tones.Values[n])}, \"frequency\": {Number(tones.ToneFrequencies[n])}}}";
}
string result = tones is not null ? Strongest(tones) : value is double v ? Number(v)
    : "[" + string.Join(", ", series.Select(Number)) + "]";
Console.WriteLine($"{{\"runtime\": \"{RuntimeInformation.FrameworkDescription}\", \"value\": {result}}}");
