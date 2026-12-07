Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
petPy = scriptDir & "\hanni_pet.py"
sh.Run "pythonw """ & petPy & """", 0, False
