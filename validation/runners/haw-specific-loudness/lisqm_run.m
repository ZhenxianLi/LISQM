function lisqm_run(inputs, output, source)
% LISQM runner for the loudness tool of HAW Hamburg (see validation/README.md). In MATLAB, in this folder:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SOURCE is the unpacked
% archive named in runner.yaml. The raw values are written to OUTPUT as JSON.
addpath(fullfile(pwd, '..', '..', 'matlab'));
if exist('OCTAVE_VERSION', 'builtin'), pkg('load', 'signal'); end
addpath(fullfile(source, 'Lautheit_Sabr'));
quantities = {'loudness-moore-glasberg-time-varying--glasberg-moore-2002', 'LTL_t'};
lisqm_samples(inputs, output, quantities, @value, {'signal'}, 4);
end

function [v, done] = value(~, ~, x, fs, s, done)
% The steps of the tool's program (matlab_loud.m and loud.m, which ask for the settings at the keyboard) for a new
% sound, with its default spectral analysis (h: FFT with Hann windows) and the temporal processing l, "long-time
% loudness (Glasberg & Moore)".
sig = resample(x, 32000, fs)';           % the tool takes only 32 kHz
sig = [0, sig, zeros(1, 32 * 250 - 1)];  % as the program does: one zero before the sound, and 250 ms after it
sig = scale_sig(sig, 20 * log10(1 / sqrt(2) / 20e-6));  % the level of a full-scale sinusoid, here in Pa
condition = 'f';
if strcmp(s.field, 'diffuse'), condition = 'd'; end
spec_loud = expatloudh(pspec(transmOutMidEar(sig, condition)), struct('Value', 0, 'Message', ''));
for m = 1:size(spec_loud, 1)
    spec_loud(m, :) = lt_moore(st_moore(spec_loud(m, :)));
end
v = sum(spec_loud .* 2) .* 0.25;         % both ears, over bands 0.25 ERB apart
end
