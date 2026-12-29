function lisqm_run(inputs, output, source)
% LISQM runner for tv2018 of iso532-3 (see validation/README.md). In MATLAB, in this folder:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SOURCE is a checkout of the
% project at the commit named in runner.yaml. The raw values are written to OUTPUT as JSON.
addpath(fullfile(pwd, '..', '..', 'matlab'));
if exist('OCTAVE_VERSION', 'builtin'), pkg('load', 'signal'); end
quantities = {
    'loudness-moore-glasberg-time-varying', 'LTL_t'
    'loudness-moore-glasberg-time-varying', 'STL_t'};
lisqm_samples(inputs, output, quantities, @(varargin) value(source, varargin{:}), {'signal'}, 4);
end

function [v, done] = value(source, ~, quantity, x, fs, s, done)
if ~isfield(done, 'LTL_t')
    % A signal in Pa: an amplitude of 1 is a sinusoid of 1/sqrt(2) Pa, 90.97 dB. The same signal at both ears.
    dBMax = 20 * log10(1 / sqrt(2) / 20e-6);
    ear = 'ff_32000.mat';
    if strcmp(s.field, 'diffuse'), ear = 'df_32000.mat'; end
    here = cd(copy(source));
    back = onCleanup(@() cd(here));
    [~, done.STL_t, done.LTL_t] = tv2018(s.id, dBMax, ear, [x x], fs);
    close('all');
end
v = done.(quantity)(:)';
end

function folder = copy(source)
% A copy of the project for this process, and in it the folder of the model's functions: tv2018 finds them and the
% filters from the current folder, and writes a text file there at every call.
persistent made
if isempty(made)
    made = tempname();
    copyfile(source, made);
    addpath(made);  % tv2018.m itself
end
folder = fullfile(made, 'TVL 2018', 'tv2018');
end
