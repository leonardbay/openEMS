function pass = resume_slices(varargin)
%pass = resume_slices(<key>, <value>, ...)
%
% A run in slices through RunOpenEMS: a cavity with a PML wall and a lossy
% block, stopped at timesteps 1, 500 and 1001 of 1505 (--stop-at), each slice
% a process of its own that resumes the state the one before saved
% (--resume), then run to the end. RunOpenEMS has to tell the stopped slices
% from the last one, and every output file has to equal the unbroken run's.
% The tolerance is zero: a resumed run repeats the same arithmetic in the same
% order, so any difference is a fault.
%
% See ts_options for the accepted options.
%
% openEMS testsuite
% -----------------
%
% See also ts_options, RunOpenEMS

% the shared check helpers, also when this test is run on its own
addpath(fullfile(fileparts(fileparts(mfilename('fullpath'))), 'helperscripts'));

opt = ts_options(varargin{:});

NrTS = 1505;
stops = [1 500 1001];

Sim_Path = ts_sim_path(mfilename('fullpath'));
Sim_CSX = 'resume_slices.xml';

FDTD = InitFDTD('NrTS', NrTS, 'EndCriteria', 0);
FDTD = SetGaussExcite(FDTD, 5e9, 4e9);
FDTD = SetBoundaryCond(FDTD, {'PEC','PEC','PEC','PEC','PEC','PML_8'});

CSX = InitCSX();
mesh.x = 0:2:40;
mesh.y = 0:2:20;
mesh.z = 0:2:60;
CSX = DefineRectGrid(CSX, 1e-3, mesh);

CSX = AddMaterial(CSX, 'lossy');
CSX = SetMaterialProperty(CSX, 'lossy', 'Epsilon', 4, 'Kappa', 0.01);
CSX = AddBox(CSX, 'lossy', 1, [0 0 0], [40 20 16]);

CSX = AddExcitation(CSX, 'excite', 0, [0 0 1]);
CSX = AddBox(CSX, 'excite', 0, [20 10 30], [20 10 32]);

CSX = AddProbe(CSX, 'ut1', 0);
CSX = AddBox(CSX, 'ut1', 0, [10 6 10], [10 6 14]);
CSX = AddProbe(CSX, 'ut2', 0);
CSX = AddBox(CSX, 'ut2', 0, [26 14 40], [32 14 40]);
CSX = AddProbe(CSX, 'it1', 1);
CSX = AddBox(CSX, 'it1', 0, [16 6 36], [24 14 36]);
CSX = AddProbe(CSX, 'uf1', 0, 'frequency', [2e9 5e9 8e9]);
CSX = AddBox(CSX, 'uf1', 0, [10 6 10], [10 6 14]);

whole = fullfile(Sim_Path, 'unbroken');
sliced = fullfile(Sim_Path, 'sliced');
mkdir(whole);
mkdir(sliced);
WriteOpenEMS(fullfile(whole, Sim_CSX), FDTD, CSX);
WriteOpenEMS(fullfile(sliced, Sim_CSX), FDTD, CSX);

Settings.Silent = opt.Silent;
Settings.LogFile = fullfile(Sim_Path, 'unbroken.log');
stopped = RunOpenEMS(whole, Sim_CSX, opt.openEMS_opts, Settings);
pass = ts_check('the unbroken run is not stopped', ~stopped);

for n = 1:numel(stops)
    o = sprintf('%s --stop-at=%d', opt.openEMS_opts, stops(n));
    if n > 1
        o = [o ' --resume=checkpoint.oems'];
    end
    Settings.LogFile = fullfile(Sim_Path, sprintf('slice%d.log', n));
    stopped = RunOpenEMS(sliced, Sim_CSX, o, Settings);
    pass = ts_check(sprintf('slice %d stopped at timestep %d', n, stops(n)), stopped) && pass;
end
Settings.LogFile = fullfile(Sim_Path, 'last.log');
stopped = RunOpenEMS(sliced, Sim_CSX, [opt.openEMS_opts ' --resume=checkpoint.oems'], Settings);
pass = ts_check('the last slice runs to the end', ~stopped) && pass;

% every output file, but for the state and the statistics
files = dir(whole);
names = {};
for n = 1:numel(files)
    if ~files(n).isdir && ~any(strcmp(files(n).name, {'checkpoint.oems', 'openEMS_stats.txt', 'openEMS_run_stats.txt'}))
        names{end+1} = files(n).name;
    end
end
pass = ts_check('the probes were written', numel(names) >= 5, '%d files', numel(names)) && pass;
for n = 1:numel(names)
    a = text_lines(fullfile(whole, names{n}));
    if exist(fullfile(sliced, names{n}), 'file')
        b = text_lines(fullfile(sliced, names{n}));
    else
        b = {};
    end
    pass = ts_check(['equal to the unbroken run: ' names{n}], isequal(a, b), '%d and %d lines', numel(a), numel(b)) && pass;
end

pass = ts_finish(opt, mfilename, pass, Sim_Path);
end


function l = text_lines(file)
% the lines of a text file, but for a probe's header line with its date
l = regexp(fileread(file), '\r?\n', 'split');
l = l(cellfun(@isempty, regexp(l, '^%.*by openEMS.*@', 'once')));
end
