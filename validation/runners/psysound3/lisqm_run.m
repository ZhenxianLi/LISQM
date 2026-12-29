function lisqm_run(inputs, output, source)
% LISQM runner for PsySound3 (see validation/README.md). In MATLAB, in this folder:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SOURCE is a checkout of
% PsySound3 at the commit named in runner.yaml. The raw values are written to OUTPUT as JSON.
addpath(fullfile(pwd, '..', '..', 'matlab'));
if exist('OCTAVE_VERSION', 'builtin'), pkg('load', 'signal'); end
% A copy of the project, as PsySound3 keeps its preferences beside its code. They are those that psysound3.m sets at
% its first start; its paths too, without the folder that is a copy of a part of the project.
folder = tempname();
copyfile(source, folder);
parts = {'AudioAnalysers', 'DataAnalysers', 'Framework', 'Objects'};
parts = cellfun(@(p) genpath(fullfile(folder, p)), parts, 'UniformOutput', false);
addpath(folder, parts{:});
% The functions of MATLAB that PsySound3 uses and that MATLAB no longer has.
addpath(fullfile(pwd, 'matlab'));
prefs = struct('dataDir', fullfile(folder, 'PsySoundData'), 'showWaitBar', 0, 'multiChannelType', 1, ...
               'multiChannelSelect', 1, 'combineChannels', 1, 'calibrationIndex', {{1; 0; 0}}, 'calibrationLvl', '70');
setPsysound3Prefs(prefs);
quantities = {
    'loudness-zwicker--chalupper-fastl-2002', 'N_t'
    'roughness-daniel-weber', 'R_t'
    'loudness-moore-glasberg-time-varying--glasberg-moore-2002', 'LTL_t'
    'loudness-moore-glasberg-time-varying--glasberg-moore-2002', 'STL_t'};
lisqm_samples(inputs, output, quantities, @(varargin) value(inputs, varargin{:}), {'signal'}, 4);
rmpath(folder, parts{:});
rmdir(folder, 's');
end

function [v, done] = value(inputs, entry, quantity, ~, ~, s, done)
% The use from the command line that PsySound3's process.m and RoughnessTest.m show: a handle of the file, its
% calibration, the analyser, and its process method. The files are in Pa, so that the coefficient is 1.
file = readData(fullfile(inputs, s.file));
file.calCoeff = 1;
switch entry
    case 'loudness-zwicker--chalupper-fastl-2002'
        if strcmp(s.field, 'diffuse'), error('LoudnessCF has no setting for a diffuse sound field'); end
        v = series(process(LoudnessCF(file), file, []), 'Loudness');
    case 'roughness-daniel-weber'
        v = series(process(RoughnessDW(file), file, []), 'Roughness');
    case 'loudness-moore-glasberg-time-varying--glasberg-moore-2002'
        if ~isfield(done, 'LTL_t')
            out = process(LoudnessMGB(file), file, []);
            done.LTL_t = series(out, 'Long-term Loudness');
            done.STL_t = series(out, 'Short-term Loudness');
        end
        v = done.(quantity);
end
end

function v = series(analyser, name)
% The data of one of the analyser's outputs, by its name.
output = get(analyser, 'output');
for k = 1:numel(output)
    if strcmp(get(output{k}, 'Name'), name)
        v = get(output{k}, 'Data');
        v = v(:)';
        return
    end
end
error('PsySound3 gave no output "%s"', name);
end
