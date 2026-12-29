function [y, fs, bits, options] = wavread(file, range, varargin)
% MATLAB's former wavread (removed in R2015b), as far as PsySound3 uses it, by the functions that MathWorks names in
% its place: the size of the file, or the samples of a range, as numbers between -1 and 1 (or beyond, in a file of
% floating-point numbers).
info = audioinfo(file);
fs = info.SampleRate;
bits = info.BitsPerSample;
options = struct();
if nargin > 1 && ischar(range)  % 'size'
    y = [info.TotalSamples, info.NumChannels];
    return
end
if nargin < 2
    range = [1, info.TotalSamples];
elseif isscalar(range)
    range = [1, range];
end
y = double(audioread(file, range));
end
