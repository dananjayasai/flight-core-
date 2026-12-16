; Shared Inno Setup code for FlightCore's setups (sub-project E0). Each
; setup script includes it with  #include "common.iss".

[Code]
// Runs one install step (a program and its parameters) through cmd.exe so
// everything it prints is appended to LogFile, and returns True when its
// exit code is one of OkCodes (a comma-separated list such as '0' or
// '0,3010'). The log gets a header naming the step and the command first.
// On failure the user is told which step failed and where the log is
// (silent installs skip the message box), and the setup can simply be run
// again to repair the installation.
function RunLogged(const StepName, Exe, Params, LogFile, OkCodes: String): Boolean;
var
  ResultCode: Integer;
  CmdLine: String;
begin
  SaveStringToFile(LogFile, #13#10 + '== ' + StepName + ' ==' + #13#10 +
    '"' + Exe + '" ' + Params + #13#10, True);
  CmdLine := '/c ""' + Exe + '" ' + Params + ' >> "' + LogFile + '" 2>&1"';
  Result := Exec(ExpandConstant('{cmd}'), CmdLine, '', SW_HIDE, ewWaitUntilTerminated, ResultCode)
    and (Pos(',' + IntToStr(ResultCode) + ',', ',' + OkCodes + ',') > 0);
  if Result then
    SaveStringToFile(LogFile, '== ' + StepName + ': OK' + #13#10, True)
  else
  begin
    SaveStringToFile(LogFile, '== ' + StepName + ': FAILED, exit code ' + IntToStr(ResultCode) + #13#10, True);
    Log(StepName + ' failed with exit code ' + IntToStr(ResultCode));
    SuppressibleMsgBox(StepName + ' failed (exit code ' + IntToStr(ResultCode) + ').' + #13#10 +
      'Details are in ' + LogFile + '.' + #13#10 +
      'Run this setup again to repair the installation.', mbError, MB_OK, IDOK);
  end;
end;
