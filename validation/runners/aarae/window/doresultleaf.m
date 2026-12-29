function doresultleaf(data, varargin)
% In place of AARAE's Utilities/DataOutput/doresultleaf.m, which files a result of an analyser in the tree of AARAE's
% window: without the window, the data are kept as they are, under the name that the analyser gives them.
setappdata(0, ['lisqm_' varargin{end}], data);
end
