#!/usr/bin/env python3
"""RossDesk: lets Double Commander start where the system refuses named pipes (Android refuses them inside RossDesk).

Double Commander always makes a named pipe at start-up, so that a second copy can hand its files to the first, and
stops with "Failed to create named pipe" when it can't. This edits src/platform/unix/upipeserver.pas so that it says
so on stderr and runs on without one instead; every later use of the pipe first checks it is there. Run in the
unpacked Ubuntu source; it stops if the code isn't what it expects."""
import sys
from pathlib import Path

path = Path(sys.argv[1] if len(sys.argv) > 1 else "src/platform/unix/upipeserver.pas")
s = path.read_text()

def swap(old, new):
    global s
    if s.count(old) != 1:
        sys.exit(f"no_pipe_ok: expected one of:\n{old}\nin {path}")
    s = s.replace(old, new)

swap("""  If not FileExists(FFileName) then
    If (fpmkFifo(FFileName, &600)<>0) then
      DoError(SErrFailedToCreatePipe,[FFileName]);
""", """  If not FileExists(FFileName) then
    If (fpmkFifo(FFileName, &600)<>0) then
    begin
      // RossDesk: the system refuses named pipes (Android does); run on without one
      WriteLn(StdErr, 'Double Commander: ', Format(SErrFailedToCreatePipe, [FFileName]), '; running without it');
      FStream:= nil;
      Exit;
    end;
""")
swap("""procedure TPipeServerComm.StopServer;
begin
""", """procedure TPipeServerComm.StopServer;
begin
  if FStream = nil then Exit;  // RossDesk: there was no pipe
""")
swap("""begin
  fpfd_zero(FDS);
  fpfd_set(FStream.Handle,FDS);
""", """begin
  if FStream = nil then Exit(False);  // RossDesk: there is no pipe
  fpfd_zero(FDS);
  fpfd_set(FStream.Handle,FDS);
""")
swap("""begin
  FStream.ReadBuffer(Hdr,SizeOf(Hdr));
""", """begin
  if FStream = nil then Exit;  // RossDesk: there is no pipe
  FStream.ReadBuffer(Hdr,SizeOf(Hdr));
""")
path.write_text(s)
print(f"no_pipe_ok: {path} patched")
