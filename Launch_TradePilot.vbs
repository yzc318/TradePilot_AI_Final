Option Explicit
Dim sh, fs, root, candidate, result, runner, quoted
Set sh = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
root = fs.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = root
sh.Environment("PROCESS").Remove "PYTHONHOME"
sh.Environment("PROCESS").Remove "PYTHONPATH"
quoted = Chr(34) & root & "\launch_gui.pyw" & Chr(34)
runner = ""
On Error Resume Next
For Each candidate In Array("py -3.13", "py -3.11", "py -3.12", "py -3.14", "python")
  Err.Clear
  result = sh.Run(candidate & " -I -c " & Chr(34) & "import sys,tkinter,venv; assert (3,11) <= sys.version_info[:2] <= (3,14)" & Chr(34), 0, True)
  If Err.Number = 0 And result = 0 Then
    runner = candidate
    Exit For
  End If
Next
On Error GoTo 0
If runner = "" Then
  MsgBox "Install Python 3.11 through 3.14 with Tcl/Tk support from python.org, then double-click again.", 48, "TradePilot AI"
  WScript.Quit 1
End If
sh.Run runner & " " & quoted, 0, False
