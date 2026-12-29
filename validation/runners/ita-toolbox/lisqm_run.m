function lisqm_run(inputs, output, source)
% LISQM runner for the ITA-Toolbox (see validation/README.md). In MATLAB, in this folder:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SOURCE is a checkout of the
% toolbox at the commit named in runner.yaml. The raw values are written to OUTPUT as JSON.
addpath(fullfile(pwd, '..', '..', 'matlab'));
% The folders that ita_path_handling adds, without its changes to the user's own path and startup files.
folders = regexp(genpath(source), pathsep, 'split');
folders = folders(~cellfun(@isempty, folders));
for name = {'.git', '.svn', 'private', 'tmp', 'prop-base', 'props', 'text-base', 'template', 'doc', 'helpers'}
    folders = folders(cellfun(@(f) isempty(strfind(f(numel(source) + 1:end), name{1})), folders)); %#ok<STREMP>
end
addpath(folders{:});
% As ita_toolbox_setup does, and before the processes start, which read the preferences.
ita_preferences('lastToolboxSetupVerNum', ita_toolbox_version_number());
ita_preferences('verboseMode', 0);
quantities = {
    'loudness-zwicker--din-45631-1991', 'N'
    'loudness-zwicker--din-45631-a1-2010', 'N_t'
    'roughness-daniel-weber', 'R_t'
    'tonality-din-45681', 'dL'
    'tonality-din-45681', 'dL_f'};
lisqm_samples(inputs, output, quantities, @value, {'signal', 'stats'}, 4);
% No tone found: null in JSON, not the NaN of a value that could not be computed.
text = strrep(fileread(output), '"dL": NaN, "dL_f": NaN', '"dL": null');
f = fopen(output, 'w');
fwrite(f, text);
fclose(f);
end

function [v, done] = value(entry, quantity, x, fs, s, done)
switch entry
    case 'loudness-zwicker--din-45631-1991'
        v = double(ita_loudness(signal(x, fs), 'SoundFieldType', s.field).value);
    case 'loudness-zwicker--din-45631-a1-2010'
        N = ita_loudness_timevariant(signal(x, fs), 'SoundFieldType', s.field, 'cutoutput', true);
        v = double(N.timeData(:)');
    case 'roughness-daniel-weber'
        R = ita_roughness_daniel(signal(x, fs));
        v = double(R.value(:)');
    case 'tonality-din-45681'
        if ~isfield(done, 'dL')
            % The function counts on 44.1 kHz: its spectra have 22050 points and its lines are 2 Hz apart.
            [done.dL, done.dL_f] = tone(signal(resample(x, 44100, fs), 44100));
        end
        v = done.(quantity);
end
end

function [dL, dL_f] = tone(a)
try
    [dL, f] = ita_tonality(a);
    dL_f = f(1);
catch err
    % Without a tone ita_tonality stops at its last line, as its table of tones ("info") was never made.
    if isempty(regexp(err.message, '''info''', 'once')), rethrow(err); end
    dL = NaN;
    dL_f = NaN;
end
end

function a = signal(x, fs)
% The signal as the toolbox's own audio object, in Pa, of the type that it gives to signals (not to impulse
% responses). The toolbox takes an even number of samples.
if mod(numel(x), 2), x(end + 1) = 0; end
a = itaAudio();
a.samplingRate = fs;
a.signalType = 'power';
a.time = x;
a.channelUnits = {'Pa'};
end
