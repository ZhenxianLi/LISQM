function lisqm_run(inputs, output, sqat)
% LISQM runner for SQAT (see validation/README.md). In MATLAB:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SQAT')"
% and in GNU Octave:
%   octave --no-gui --eval "lisqm_run('INPUTS', 'OUTPUT', 'SQAT')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SQAT is a checkout of SQAT
% at the commit named in runner.yaml. The raw values are written to OUTPUT as JSON.

octave = exist('OCTAVE_VERSION', 'builtin') ~= 0;
if octave
    % Octave's signal package has the functions of MATLAB's Signal Processing Toolbox that SQAT uses. The folder
    % octave/ has three functions of MATLAB that Octave lacks or does otherwise; the code of SQAT is not changed.
    pkg('load', 'signal');
    own = @interp1;
    warning('off', 'Octave:shadowed-function');
    addpath(fullfile(pwd, 'octave'));
    interp1(own);
end
addpath(sqat);
evalc('startup_SQAT([sqat filesep])');  % SQAT's own set-up of its folders, as its README asks
manifest = jsondecode(fileread(fullfile(inputs, 'manifest.json')));
samples = manifest.samples;
if isstruct(samples), samples = num2cell(samples); end

quantities = {
    'loudness-zwicker', 'N'
    'loudness-zwicker', 'N_t'
    'sharpness', 'S'
    'roughness-daniel-weber', 'R_t'
    'fluctuation-strength-osses', 'FS_t'
    'tonality-aures', 'K_t'
    'psychoacoustic-annoyance', 'PA'
    'psychoacoustic-annoyance--more-2010', 'PA'
    'psychoacoustic-annoyance--di-2016', 'PA'
    'epnl', 'EPNL'};
if ~octave  % Octave cannot read the "arguments" blocks of SQAT's functions for ECMA-418-2
    quantities = [quantities; {
        'loudness-ecma-418-2', 'N'
        'roughness-ecma-418-2', 'R'
        'tonality-ecma-418-2', 'T'}];
end
values = cell(size(quantities, 1), numel(samples));
errors = cell(size(quantities, 1), numel(samples));
for k = 1:numel(samples)
    s = samples{k};
    [x, fs] = audioread(fullfile(inputs, s.file));
    x = double(x(:));
    diffuse = isfield(s, 'field') && strcmp(s.field, 'diffuse');
    done = struct();  % what SQAT returned for this sample, for the quantities that share it
    for q = 1:size(quantities, 1)
        % The manifest limits the metrics that some samples are run for (a JSON list of texts, read as a cell array).
        if isfield(s, 'metrics') && ~any(strcmp(s.metrics, quantities{q, 1})), continue; end
        try
            [v, done] = value([quantities{q, 1} '/' quantities{q, 2}], x, fs, diffuse, done);
            if isempty(v), error('no value was returned'); end
            values{q, k} = v;
        catch err
            errors{q, k} = err.message;
        end
    end
end

% JSON written by hand: the same in MATLAB and Octave, with every digit of each value.
if octave
    runtime = ['GNU Octave ' OCTAVE_VERSION];
    package = pkg('list', 'signal');
    packages = ['"signal": ' str(package{1}.version)];
else
    runtime = ['MATLAB ' version];
    package = ver('signal');
    packages = ['"' package.Name '": ' str(package.Version)];
end
f = fopen(output, 'w');
fprintf(f, '{"runtime": %s, "platform": %s, "packages": {%s},\n', str(runtime), str(computer), packages);
for part = {'values', 'errors'}
    fprintf(f, ' "%s": {', part{1});
    metrics = unique(quantities(:, 1), 'stable');
    for m = 1:numel(metrics)
        fprintf(f, '%s"%s": {', sep(m), metrics{m});
        rows = find(strcmp(quantities(:, 1), metrics{m}));
        first = true;
        for k = 1:numel(samples)
            if strcmp(part{1}, 'values'), cells = values(rows, k); else, cells = errors(rows, k); end
            present = ~cellfun(@isempty, cells);
            if ~any(present), continue; end
            fprintf(f, '%s"%s": {', sep(~first + 1), samples{k}.id);
            first = false;
            written = 0;
            for r = find(present)'
                written = written + 1;
                if strcmp(part{1}, 'values')
                    fprintf(f, '%s"%s": %s', sep(written), quantities{rows(r), 2}, num(cells{r}));
                else
                    fprintf(f, '%s"%s": %s', sep(written), quantities{rows(r), 2}, str(cells{r}));
                end
            end
            fprintf(f, '}');
        end
        fprintf(f, '}');
    end
    if strcmp(part{1}, 'values'), fprintf(f, '},\n'); else, fprintf(f, '}}\n'); end
end
fclose(f);
end

function [v, done] = value(quantity, x, fs, diffuse, done)
% One quantity of one sample. SQAT's field is 0 for a free and 1 for a diffuse field.
field = double(diffuse);
ear = 'free-frontal';
if diffuse, ear = 'diffuse'; end
switch quantity
    case 'loudness-zwicker/N'
        out = Loudness_ISO532_1(x, fs, field, 1, 0, false);
        v = out.Loudness;
    case 'loudness-zwicker/N_t'
        [out, done] = model('L', x, fs, field, done);
        v = out.InstantaneousLoudness(:)';
    case 'sharpness/S'
        out = Sharpness_DIN45692(x, fs, 'DIN45692', field, 1, 0, false, false);
        v = out.Sharpness;
    case 'roughness-daniel-weber/R_t'
        [out, done] = model('R', x, fs, field, done);
        v = out.InstantaneousRoughness(:)';
    case 'fluctuation-strength-osses/FS_t'
        [out, done] = model('FS', x, fs, field, done);
        v = out.InstantaneousFluctuationStrength(:)';
    case 'tonality-aures/K_t'
        [out, done] = model('K', x, fs, field, done);
        v = out.InstantaneousTonality(:)';
    case {'psychoacoustic-annoyance/PA', 'psychoacoustic-annoyance--more-2010/PA', ...
          'psychoacoustic-annoyance--di-2016/PA'}
        % The steps of SQAT's PsychoacousticAnnoyance_Zwicker1999 (..._More2010, ..._Di2016), whose ScalarPA this is,
        % with its function for the last one: so the models under the three run once per sample, not three times.
        [L, done] = model('L', x, fs, field, done);
        [S, done] = model('S', x, fs, field, done);
        [R, done] = model('R', x, fs, field, done);
        [FS, done] = model('FS', x, fs, field, done);
        if strcmp(quantity, 'psychoacoustic-annoyance/PA')
            % Of a signal with two or three windows of fluctuation strength, FS5 has as many values
            % (get_exceeded_value.m takes them for channels). The ScalarPA of PsychoacousticAnnoyance_Zwicker1999
            % then has as many, too, where the function used here stops; the functions of the other two stop as well.
            if ~isscalar(FS.FS5), error('ScalarPA has %d values, not one', numel(FS.FS5)); end
            v = PsychoacousticAnnoyance_Zwicker1999_from_percentile(L.N5, S.S5, R.R5, FS.FS5);
        else
            [K, done] = model('K', x, fs, field, done);
            if strcmp(quantity, 'psychoacoustic-annoyance--more-2010/PA')
                v = PsychoacousticAnnoyance_More2010_from_percentile(L.N5, S.S5, R.R5, FS.FS5, K.K5);
            else
                v = PsychoacousticAnnoyance_Di2016_from_percentile(L.N5, S.S5, R.R5, FS.FS5, K.K5);
            end
        end
    case 'epnl/EPNL'
        out = EPNL_FAR_Part36(x, fs);
        v = out.EPNL;
    case 'loudness-ecma-418-2/N'
        out = Loudness_ECMA418_2(x, fs, ear);
        v = out.loudnessPowAvg;
    case 'roughness-ecma-418-2/R'
        out = Roughness_ECMA418_2(x, fs, ear);
        v = out.roughness90Pc;
    case 'tonality-ecma-418-2/T'
        out = Tonality_ECMA418_2(x, fs, ear);
        v = out.tonalityAvg;
end
end

function [out, done] = model(name, x, fs, field, done)
% What one of SQAT's models over time returns for the sample, computed the first time that it is asked for.
if ~isfield(done, name)
    switch name
        case 'L'
            done.L = Loudness_ISO532_1(x, fs, field, 2, 0, false);
        case 'S'
            [L, done] = model('L', x, fs, field, done);
            done.S = Sharpness_DIN45692_from_loudness(L.InstantaneousSpecificLoudness, 'DIN45692', L.time, 0, false);
        case 'R'
            done.R = Roughness_Daniel1997(x, fs, 0, false);
        case 'FS'
            done.FS = FluctuationStrength_Osses2016(x, fs, 1, 0, false);
        case 'K'
            done.K = Tonality_Aures1985(x, fs, field, 0, false);
    end
end
out = done.(name);
end

function s = sep(n)
if n > 1, s = ', '; else, s = ''; end
end

function s = num(x)
% A value that is not finite is written as Python's json module writes it (NaN, Infinity, -Infinity), as the Python
% runners do: the collector then records the sample as one without a value.
x = double(x(:)');
c = arrayfun(@one, x, 'UniformOutput', false);
if isscalar(x)
    s = c{1};
else
    s = ['[' strjoin(c, ', ') ']'];
end
end

function s = one(v)
if isnan(v)
    s = 'NaN';
elseif isinf(v)
    s = 'Infinity';
    if v < 0, s = ['-' s]; end
else
    s = sprintf('%.17g', v);
end
end

function s = str(text)
text = strrep(strrep(char(text), '\', '\\'), '"', '\"');
text = regexprep(text, '[\x00-\x1f]', ' ');
s = ['"' text '"'];
end
