function lisqm_run(inputs, output, source)
% LISQM runner for fluctuation-strength-TUe (see validation/README.md). In MATLAB:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% and in GNU Octave:
%   octave --no-gui --eval "lisqm_run('INPUTS', 'OUTPUT', 'SOURCE')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SOURCE is a checkout of
% fluctuation-strength-TUe at the commit named in runner.yaml. The raw values are written to OUTPUT as JSON.

octave = exist('OCTAVE_VERSION', 'builtin') ~= 0;
if octave
    % Octave's signal package has the functions of MATLAB's Signal Processing Toolbox that the model uses. The folder
    % octave/ has two functions of MATLAB that Octave does otherwise; the code of the project is not changed.
    pkg('load', 'signal');
    own = @interp1;
    warning('off', 'Octave:shadowed-function');
    addpath(fullfile(pwd, 'octave'));
    interp1(own);
end
addpath(source);
here = pwd;
cd(source);
evalc('FS_TUe_start');  % the project's own set-up of its folders, run in its folder as it asks
cd(here);
manifest = jsondecode(fileread(fullfile(inputs, 'manifest.json')));
samples = manifest.samples;
if isstruct(samples), samples = num2cell(samples); end

quantities = {'fluctuation-strength-osses', 'FS_t'};
values = cell(size(quantities, 1), numel(samples));
errors = cell(size(quantities, 1), numel(samples));
for k = 1:numel(samples)
    s = samples{k};
    % The manifest limits the metrics that some samples are run for (a JSON list of texts, read as a cell array).
    if isfield(s, 'metrics') && ~any(strcmp(s.metrics, quantities{1, 1})), continue; end
    [x, fs] = audioread(fullfile(inputs, s.file));
    try
        % The model's own rate (its filter of the envelopes is stored for 44.1 kHz only) and its own scale, in which
        % an amplitude of 1 is 100 dB SPL and 1 Pa therefore 0.5.
        signal = resample(double(x(:)), 44100, fs) / 2;
        % Frames of 2 s, the length that the function's help names as its default; a shorter signal is one frame. The
        % function takes only frames with an even number of samples: of a shorter signal with an odd number, the last
        % one (0.02 ms) is left out.
        N = 2 * min(44100, floor(numel(signal) / 2));
        if N < 2 * 44100, signal = signal(1:N); end
        % Called in the folder of that filter: load() looks for a file in the current folder and on the path, which
        % a folder named private is not on.
        cd(fullfile(source, 'private'));
        v = FluctuationStrength_TUe(signal, 44100, N);
        if isempty(v), error('no value was returned'); end
        values{1, k} = v(:)';
    catch err
        errors{1, k} = err.message;
    end
    cd(here);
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
