function lisqm_run(inputs, output, source)
% LISQM runner for refmap-psychoacoustics (see validation/README.md). In MATLAB, in this folder:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SOURCE is a checkout of the
% project at the commit named in runner.yaml. The raw values are written to OUTPUT as JSON.
addpath(fullfile(pwd, '..', '..', 'matlab'));
addpath(genpath(fullfile(source, 'src', 'mlab')));
quantities = {
    'loudness-ecma-418-2', 'N'
    'roughness-ecma-418-2', 'R'
    'tonality-ecma-418-2', 'T'
    'sharpness', 'S'
    'psychoacoustic-annoyance--widmann-1992', 'PA'};
% The functions for ECMA-418-2 need several gigabytes for a long sound: those of more than 5 s are run one by one.
lisqm_samples(inputs, output, quantities, @value, {'signal', 'audio', 'dsp', 'stats'}, 4, 5);
end

function [v, done] = value(entry, ~, x, fs, s, done)
field = 'freeFrontal';
if strcmp(s.field, 'diffuse'), field = 'diffuse'; end
switch entry
    case 'loudness-ecma-418-2'
        out = acousticSHMLoudness(x, fs, 1, field, false, false, false);
        v = out.loudnessPowAvg;
    case 'roughness-ecma-418-2'
        out = acousticSHMRoughness(x, fs, 1, field, false, false, false);
        v = out.roughness90Pc;
    case 'tonality-ecma-418-2'
        out = acousticSHMTonality(x, fs, 1, field, false, false);
        v = out.tonalityAvg;
    case 'sharpness'
        out = acousticSharpnessSHM(x, fs, 1, field, 'widmann', false, false, false);
        v = out.sharpnessPowAvg;
    case 'psychoacoustic-annoyance--widmann-1992'
        out = acousticPsychAnnoy(x, fs, 1, 2, field);
        v = out.psychAnnoyFrom5Pc;
end
end
