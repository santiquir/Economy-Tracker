Option Explicit

Dim fso, shell, baseDir, pythonwPath, launcherPath, batPath
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonwPath = fso.BuildPath(baseDir, "venv\Scripts\pythonw.exe")
launcherPath = fso.BuildPath(baseDir, "launcher.py")
batPath = fso.BuildPath(baseDir, "Iniciar_EconomyTracker.bat")

shell.CurrentDirectory = baseDir

If fso.FileExists(pythonwPath) Then
  shell.Run """" & pythonwPath & """ """ & launcherPath & """", 0, False
Else
  shell.Run """" & batPath & """ --instalar", 1, False
End If
