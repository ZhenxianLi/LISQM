function lisqm_run(inputs, output, source)
% LISQM runner for AARAE (see validation/README.md). In MATLAB, in this folder:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SOURCE is a checkout of AARAE
% at the commit named in runner.yaml. The raw values are written to OUTPUT as JSON.
addpath(fullfile(pwd, '..', '..', 'matlab'));
if exist('OCTAVE_VERSION', 'builtin'), pkg('load', 'signal'); end
analysers = fullfile(source, 'Analysers', 'Level and Strength');
addpath(analysers, fullfile(analysers, 'LoudnessCFfuncs'), fullfile(source, 'Utilities'));
% AARAE's analysers hand their results to its window. The folder window/ has the two functions that do so, without
% the window: they keep the results for this adapter.
addpath(fullfile(pwd, 'window'));
quantities = {
    'loudness-zwicker', 'N'
    'loudness-zwicker', 'N_t'
    'loudness-zwicker--chalupper-fastl-2002', 'N_t'
    'sharpness--fastl-zwicker-2007', 'S_t'
    'roughness-daniel-weber', 'R_t'
    'loudness-moore-glasberg-time-varying--glasberg-moore-2002', 'LTL_t'
    'loudness-moore-glasberg-time-varying--glasberg-moore-2002', 'STL_t'};
lisqm_samples(inputs, output, quantities, @value, {'signal', 'stats'}, 4);
end

function [v, done] = value(entry, quantity, x, fs, s, done)
% `cal` is the level of a signal with an RMS value of 1, here 1 Pa: 93.98 dB. The settings are those that AARAE's
% dialogs propose.
cal = 20 * log10(1 / 20e-6);
in = struct('audio', x, 'fs', fs, 'cal', cal, 'name', s.id);
switch entry
    case 'loudness-zwicker'
        field = double(strcmp(s.field, 'diffuse'));
        if strcmp(quantity, 'N')
            out = Loudness_ISO532_1(in, field, 0, 0);
            v = out.tables.Data(1);
        else
            Loudness_ISO532_1(in, field, 1, 0);
            v = kept('Time_varying_loudness');
        end
    case {'loudness-zwicker--chalupper-fastl-2002', 'sharpness--fastl-zwicker-2007'}
        if strcmp(s.field, 'diffuse'), error('LoudnessCF has no setting for a diffuse sound field'); end
        if ~isfield(done, 'N_t')
            LoudnessCF(in, zeros(1, 24), 0, fs, cal);
            done.N_t = kept('Time_varying_loudness');
            done.S_t = kept('Time_varying_sharpness');
        end
        v = done.(quantity);
    case 'roughness-daniel-weber'
        RoughnessDW(in, fs, cal, 4096);
        v = kept('Time_varying_roughness');
    case 'loudness-moore-glasberg-time-varying--glasberg-moore-2002'
        if ~isfield(done, 'LTL_t')
            [~, ~, done.STL_t, done.LTL_t] = Loudness_MGB2b(x, fs, 1, cal, 1, 1000, 0);
        end
        v = done.(quantity);
end
close('all');
v = v(:)';
end

function data = kept(name)
% What the analyser filed under this name since the last call.
data = getappdata(0, ['lisqm_' name]);
rmappdata(0, ['lisqm_' name]);
end
