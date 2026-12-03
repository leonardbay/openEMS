function stopped = invoke_openEMS( opts, logfile, silent )
% function stopped = invoke_openEMS( opts, logfile, silent )
%
% internal method to invoke openEMS, use RunOpenEMS instead
%
% stopped: true if openEMS stopped the run early and saved its state, to be
% resumed (--max-seconds, --stop-at: exit code 75)
%
% See also RunOpenEMS
%
% openEMS matlab interface
% -----------------------
% author: Sebastian Held, Thorsten Liebig

if nargin < 1
    error 'specify the xml file to simulate'
end
if nargin < 3
    silent = 0;
end
if (nargin < 2) || isempty(logfile)
    if isunix
        logfile = '/dev/null';
    else
        logfile = 'nul:';
    end
end

filename = mfilename('fullpath');
dir = fileparts( filename );

if isunix
    openEMS_bin = searchBinary('openEMS.sh', ...
    {[dir filesep '..' filesep '..' filesep], ...  % try devel path
     [dir filesep '..' filesep '..' filesep '..' filesep '..' filesep 'bin' filesep]}); % try (default) install path
else % assume windows
    openEMS_bin = searchBinary('openEMS.exe', [dir filesep '..' filesep '..' filesep]);
end

command = ['"' openEMS_bin '"' ' ' opts];

rcfile = '';
if ~silent
    if (isunix && nargin>1)
        % the exit code of a pipe is tee's: openEMS's goes to a file
        rcfile = [tempname() '.rc'];
        command = ['( ' command ' 2>&1; echo $? > "' rcfile '" ) | tee "' logfile '"'];
    end
else
    command = [command ' > "' logfile '" 2>&1'];
end


exitcode = system(command);
% exit code 75 (EX_TEMPFAIL): a run stopped to be resumed, its state saved
stopped = (exitcode == 75);
if ~isempty(rcfile) && exist(rcfile, 'file')
    stopped = (str2double(fileread(rcfile)) == 75);
    delete(rcfile);
end
if (exitcode~=0) && ~stopped
	error(['openEMS binary exited with error-code ' num2str(exitcode)]);
end
