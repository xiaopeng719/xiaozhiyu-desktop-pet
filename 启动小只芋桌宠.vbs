Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
dirPath = fso.GetParentFolderName(WScript.ScriptFullName)
scriptPath = dirPath & "\xiaozhiyu_pet.py"
shell.CurrentDirectory = dirPath
shell.Run "pythonw """ & scriptPath & """", 0, False
