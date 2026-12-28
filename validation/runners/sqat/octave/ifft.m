function y = ifft (x, varargin)
% MATLAB's ifft (x, 'symmetric') in GNU Octave, which does not have that option (LISQM, see validation/README.md).
% As MATLAB documents it: x is taken as conjugate symmetric, whatever its second half (the negative frequencies)
% holds, and the result is real. Every other call goes to Octave's own ifft.
if (isempty (varargin) || ~ischar (varargin{end}))
    y = builtin ('ifft', x, varargin{:});
    return;
end
if (~strcmp (varargin{end}, 'symmetric') || numel (varargin) > 1 || ~isvector (x))
    error ('ifft: only ifft (x, ''symmetric'') of a vector is defined here');
end
n = numel (x);
k = 2:ceil (n / 2);  % the positive frequencies, below half the sampling rate
x(n + 2 - k) = conj (x(k));
y = real (builtin ('ifft', x));
end
