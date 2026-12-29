function lisqm_samples(inputs, output, quantities, value, toolboxes, workers, longest)
% Runs the adapter of a MATLAB runner on every sample and writes its output as JSON (validation/README.md, "The output
% of an adapter"). It is called from the runner's lisqm_run.m, in MATLAB and in GNU Octave.
%   inputs      folder with manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz)
%   output      the JSON file to write
%   quantities  one row per value: an entry of settings.yaml, and the quantity or the time series that it asks for;
%               a third column, where there is one, is the number of workers for the row
%   value       function of the adapter that returns one of them for one sample:
%                 [v, done] = value(entry, quantity, x, fs, sample, done)
%               x is a column; `sample` is the sample's entry in the manifest (its id, its sound field …); `done`, an
%               empty struct at the start of each sample, keeps what several quantities share
%   toolboxes   the toolboxes to name in the output, as `ver` names their folders ({'signal'})
%   workers     how many samples are run at a time in MATLAB, each in a process of its own (1: one after the other)
%   longest     optional: samples of more than this many seconds are run one after the other, for the memory they need

if nargin < 7, longest = Inf; end
octave = exist('OCTAVE_VERSION', 'builtin') ~= 0;
manifest = jsondecode(fileread(fullfile(inputs, 'manifest.json')));
samples = manifest.samples;
if isstruct(samples), samples = num2cell(samples); end

% Several at a time, the longest first and one by one, so that the processes end together. Octave has no such
% processes: it runs the same loop one sample after the other.
[~, order] = sort(cellfun(@(s) s.duration, samples), 'descend');
samples = samples(order);
if size(quantities, 2) < 3, quantities(:, 3) = {workers}; end
values = cell(size(quantities, 1), numel(samples));  % one row per quantity, one column per sample
errors = values;
for workers = unique([quantities{:, 3}], 'stable')
    rows = find([quantities{:, 3}] == workers);
    alone = octave | workers == 1 | reshape(cellfun(@(s) s.duration, samples) > longest, 1, []);
    for k = find(alone)
        [values(rows, k), errors(rows, k)] = one_sample(inputs, samples{k}, quantities(rows, :), value);
    end
    if all(alone), continue; end
    cluster = parcluster();  % the default: processes on this machine
    cluster.NumWorkers = workers;
    pool = parpool(cluster, workers);
    [v, e] = at_a_time(pool, inputs, samples(~alone), quantities(rows, :), value);
    delete(pool);
    values(rows, ~alone) = [v{:}];
    errors(rows, ~alone) = [e{:}];
end

% JSON written by hand: the same in MATLAB and Octave, with every digit of each value.
if octave, runtime = ['GNU Octave ' OCTAVE_VERSION]; else, runtime = ['MATLAB ' version]; end
packages = '';
for t = 1:numel(toolboxes)
    if octave
        found = pkg('list', toolboxes{t});
        if isempty(found), continue; end
        found = struct('Name', toolboxes{t}, 'Version', found{1}.version);
    else
        found = ver(toolboxes{t});
        if isempty(found), continue; end
    end
    packages = [packages sep(1 + ~isempty(packages)) str(found(1).Name) ': ' str(found(1).Version)]; %#ok<AGROW>
end
f = fopen(output, 'w');
fprintf(f, '{"runtime": %s, "platform": %s, "packages": {%s},\n', str(runtime), str(computer), packages);
for part = {'values', 'errors'}
    fprintf(f, ' "%s": {', part{1});
    entries = unique(quantities(:, 1), 'stable');
    for m = 1:numel(entries)
        fprintf(f, '%s"%s": {', sep(m), entries{m});
        rows = find(strcmp(quantities(:, 1), entries{m}));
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
                if strcmp(part{1}, 'values'), text = num(cells{r}); else, text = str(cells{r}); end
                fprintf(f, '%s"%s": %s', sep(written), quantities{rows(r), 2}, text);
            end
            fprintf(f, '}');
        end
        fprintf(f, '}');
    end
    if strcmp(part{1}, 'values'), fprintf(f, '},\n'); else, fprintf(f, '}}\n'); end
end
fclose(f);
end

function [values, errors] = at_a_time(pool, inputs, samples, quantities, value)
values = cell(1, numel(samples));
errors = values;
one_by_one = parforOptions(pool, 'RangePartitionMethod', 'fixed', 'SubrangeSize', 1);
parfor (k = 1:numel(samples), one_by_one)
    [values{k}, errors{k}] = one_sample(inputs, samples{k}, quantities, value);
end
end

function [values, errors] = one_sample(inputs, s, quantities, value)
% The values of one sample, or the messages of the calls that failed, one row per quantity.
[x, fs] = audioread(fullfile(inputs, s.file));
x = double(x(:));
set(0, 'DefaultFigureVisible', 'off');  % some projects draw a figure at every call
values = cell(size(quantities, 1), 1);
errors = cell(size(quantities, 1), 1);
done = struct();
started = tic;
for q = 1:size(quantities, 1)
    % The manifest limits the metrics that some samples are run for (a JSON list of texts, read as a cell array).
    if isfield(s, 'metrics') && ~any(strcmp(s.metrics, quantities{q, 1})), continue; end
    try
        [v, done] = value(quantities{q, 1}, quantities{q, 2}, x, fs, s, done);
        if isempty(v), error('no value was returned'); end
        if ~isnumeric(v) || ~isreal(v), error('the value is not a real number'); end
        values{q} = v;
    catch err
        errors{q} = err.message;
        if isempty(errors{q}), errors{q} = 'the call failed without a message'; end
        for at = err.stack(1:min(end, 4))'  % for the log: where it failed
            fprintf('%s, %s: %s, line %d\n', s.id, quantities{q, 1}, at.name, at.line);
        end
    end
end
close('all');
fprintf('%s: %.1f s of sound in %.1f s\n', s.id, numel(x) / fs, toc(started));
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
