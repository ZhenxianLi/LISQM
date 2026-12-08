function lisqm_run(inputs, output, sqat)
% LISQM runner for SQAT (see validation/README.md). In MATLAB:
%   matlab -batch "lisqm_run('INPUTS', 'OUTPUT', 'SQAT')"
% and in GNU Octave:
%   octave --no-gui --eval "lisqm_run('INPUTS', 'OUTPUT', 'SQAT')"
% INPUTS holds manifest.json and the prepared WAV files (sound pressure in Pa, 48 kHz); SQAT is a checkout of SQAT
% at the commit named in runner.yaml. The raw values are written to OUTPUT as JSON.

addpath(sqat);
evalc('startup_SQAT([sqat filesep])');  % SQAT's own set-up of its folders, as its README asks
manifest = jsondecode(fileread(fullfile(inputs, 'manifest.json')));
samples = manifest.samples;
if isstruct(samples), samples = num2cell(samples); end

quantities = {'loudness-zwicker', 'N';  'loudness-zwicker', 'N_t';  'sharpness', 'S'};
values = cell(size(quantities, 1), numel(samples));
errors = cell(size(quantities, 1), numel(samples));
for k = 1:numel(samples)
    s = samples{k};
    [x, fs] = audioread(fullfile(inputs, s.file));
    x = double(x(:));
    for q = 1:size(quantities, 1)
        try
            switch quantities{q, 2}
                case 'N'
                    out = Loudness_ISO532_1(x, fs, 0, 1, 0, false);
                    values{q, k} = out.Loudness;
                case 'N_t'
                    out = Loudness_ISO532_1(x, fs, 0, 2, 0, false);
                    values{q, k} = out.InstantaneousLoudness(:)';
                case 'S'
                    out = Sharpness_DIN45692(x, fs, 'DIN45692', 0, 1, 0, false, false);
                    values{q, k} = out.Sharpness;
            end
        catch err
            errors{q, k} = err.message;
        end
    end
end

% JSON written by hand: the same in MATLAB and Octave, with every digit of each value.
if exist('OCTAVE_VERSION', 'builtin')
    runtime = ['GNU Octave ' OCTAVE_VERSION];
else
    runtime = ['MATLAB ' version];
end
f = fopen(output, 'w');
fprintf(f, '{"runtime": %s, "platform": %s, "packages": {},\n', str(runtime), str(computer));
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
x = double(x(:)');
if any(~isfinite(x)), error('lisqm:notfinite', 'a value is not finite'); end
if isscalar(x)
    s = sprintf('%.17g', x);
else
    s = ['[' strjoin(arrayfun(@(v) sprintf('%.17g', v), x, 'UniformOutput', false), ', ') ']'];
end
end

function s = str(text)
text = strrep(strrep(char(text), '\', '\\'), '"', '\"');
text = regexprep(text, '[\x00-\x1f]', ' ');
s = ['"' text '"'];
end
