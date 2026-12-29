function varargout = disptables(fig, tables, varargin)
% In place of AARAE's Utilities/DataOutput/disptables.m, which fits the figure of an analyser to its tables and
% returns their contents: here only the contents.
contents = struct('RowName', get(tables, {'RowName'}), 'ColumnName', get(tables, {'ColumnName'}), ...
                  'Data', get(tables, {'Data'}));
varargout = {fig, contents};
end
