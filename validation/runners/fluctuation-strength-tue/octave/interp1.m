function varargout = interp1 (varargin)
% MATLAB's interp1 in GNU Octave, for the methods 'spline' and 'pchip' (LISQM, see validation/README.md): as MATLAB
% documents it, they extrapolate unless the call says otherwise, where Octave returns NA outside the table. The rest
% is Octave's own interp1, whose handle is given in a first call: own = @interp1; addpath (...); interp1 (own).
persistent own
if (nargin == 1 && is_function_handle (varargin{1}))
    own = varargin{1};
    return;
end
text = varargin(cellfun (@ischar, varargin));
if (ischar (varargin{end}) && any (ismember (lower (text), {'spline', 'pchip'})) && ~any (strcmpi (text, 'extrap')))
    varargin{end+1} = 'extrap';
end
[varargout{1:max (nargout, 1)}] = own (varargin{:});
end
