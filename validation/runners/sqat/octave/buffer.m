function y = buffer (x, n, p, opt)
% MATLAB's buffer in GNU Octave, for buffer (x, n, p, 'nodelay') with 0 < p < n and more than p samples in x, and for
% buffer (x, n), whose frames do not overlap (LISQM, see validation/README.md). As MATLAB documents it:
% ceil ((L - p) / (n - p)) frames of n samples, each with p samples of the frame before; the last one is filled up with
% zeros. The buffer of Octave's signal package (1.4.7) returns one frame more, filled up with zeros, for signals of
% some lengths (for frames of 2 s every 0.2 s, those of a multiple of 0.2 s), and stops when the signal is shorter
% than one frame.
if (nargin == 2)
    p = 0;
elseif (nargin ~= 4 || ~strcmp (opt, 'nodelay') || p <= 0)
    error ('buffer: only buffer (x, n) and buffer (x, n, p, ''nodelay'') with p > 0 are defined here');
end
if (p >= n || numel (x) <= p)
    error ('buffer: only frames of more than p samples, of a signal of more than p samples, are defined here');
end
x = x(:);
frames = ceil ((numel (x) - p) / (n - p));
last = n + (frames - 1) * (n - p);
if (last > numel (x)), x(last) = 0; end  % Octave fills the samples between with zeros
y = x((1:n)' + (0:frames-1) * (n - p));
end
