function lisqm_run(inputs, output, source)
% LISQM runner for the Auditory Modeling Toolbox (see validation/README.md). In MATLAB, in this folder:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SOURCE is the unpacked
% archive named in runner.yaml. The raw values are written to OUTPUT as JSON.
addpath(fullfile(pwd, '..', '..', 'matlab'));
addpath(fullfile(source, 'amtoolbox-1.6.0'));
% The last column says how many samples are run at a time: glasberg2002 needs the memory of the whole machine.
quantities = {
    'loudness-moore-glasberg--moore-1997', 'N', 4
    'loudness-moore-glasberg-time-varying--moore-2016', 'LTL_t', 4
    'loudness-moore-glasberg-time-varying--moore-2016', 'STL_t', 4
    'loudness-moore-glasberg-time-varying--glasberg-moore-2002', 'LTL_t', 1
    'loudness-moore-glasberg-time-varying--glasberg-moore-2002', 'STL_t', 1};
lisqm_samples(inputs, output, quantities, @value, {'signal', 'stats'}, 4);
end

function [v, done] = value(entry, quantity, x, fs, s, done)
persistent started  % once in each process
if isempty(started)
    amt_start('silent');
    started = true;
end
if strcmp(entry, 'loudness-moore-glasberg--moore-1997')
    results = moore1997(x, fs);
    v = 2 * results.monauralLoudness;
    return
end
if ~isfield(done, entry_name(entry))
    if strcmp(s.field, 'diffuse'), error('the model has no setting for a diffuse sound field'); end
    if strcmp(entry, 'loudness-moore-glasberg-time-varying--moore-2016')
        [series.STL_t, series.LTL_t] = moore2016(resample(x, 32000, fs));
    else
        % Four arrays of 149 filters by 1025 frequencies for each millisecond.
        needed = 4 * 8 * 149 * 1025 * ceil(1000 * numel(x) / fs) / 1e9;
        if needed > 13
            error(['glasberg2002 needs about %.0f GB of memory for this sound (5 GB for each second), more than the ' ...
                   '16 GB of the machine that it is run on'], needed);
        end
        results = glasberg2002(x, fs);
        series = struct('LTL_t', results.LTL, 'STL_t', results.STL);
    end
    done.(entry_name(entry)) = series;
end
v = done.(entry_name(entry)).(quantity);
v = v(:)';
end

function name = entry_name(entry)
name = strrep(entry, '-', '_');
end
