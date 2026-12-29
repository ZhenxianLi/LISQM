function lisqm_run(inputs, output, source)
% LISQM runner for the Auditory Modeling Toolbox (see validation/README.md). In MATLAB, in this folder:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SOURCE is the unpacked
% archive named in runner.yaml. The raw values are written to OUTPUT as JSON.
addpath(fullfile(pwd, '..', '..', 'matlab'));
addpath(fullfile(source, 'amtoolbox-1.6.0'));
quantities = {
    'loudness-moore-glasberg-time-varying--moore-2016', 'LTL_t'
    'loudness-moore-glasberg-time-varying--moore-2016', 'STL_t'};
lisqm_samples(inputs, output, quantities, @value, {'signal', 'stats'}, 4);
end

function [v, done] = value(~, quantity, x, fs, ~, done)
persistent started  % once in each process
if isempty(started)
    amt_start('silent');
    started = true;
end
if ~isfield(done, 'LTL_t')
    [done.STL_t, done.LTL_t] = moore2016(resample(x, 32000, fs));
end
v = done.(quantity);
v = v(:)';
end
