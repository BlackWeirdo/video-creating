Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")
AppRoot = FSO.GetParentFolderName(FSO.GetParentFolderName(WScript.ScriptFullName))
WshShell.CurrentDirectory = AppRoot

PyHome = AppRoot & "\runtime\python"
NodeBin = AppRoot & "\runtime\node\node.exe"
FfmpegDir = AppRoot & "\runtime\ffmpeg"
YtDlpBin = AppRoot & "\runtime\yt-dlp\yt-dlp.exe"
UvBin = AppRoot & "\runtime\uv\uv.exe"
VenvCfg = AppRoot & "\.venv\pyvenv.cfg"
PythonW = AppRoot & "\.venv\Scripts\pythonw.exe"
PythonExe = AppRoot & "\.venv\Scripts\python.exe"

Sub WriteUtf8NoBom(filePath, content)
    Dim utf8Stream, binStream
    Set utf8Stream = CreateObject("ADODB.Stream")
    utf8Stream.Type = 2
    utf8Stream.Charset = "utf-8"
    utf8Stream.Open
    utf8Stream.WriteText content
    utf8Stream.Position = 3
    Set binStream = CreateObject("ADODB.Stream")
    binStream.Type = 1
    binStream.Open
    utf8Stream.CopyTo binStream
    binStream.SaveToFile filePath, 2
    binStream.Close
    utf8Stream.Close
End Sub

' Relocate prebuilt offline .venv to current AppRoot\runtime\python without any network calls
If FSO.FolderExists(AppRoot & "\.venv") And FSO.FileExists(PyHome & "\python.exe") Then
    CfgText = "home = " & PyHome & vbCrLf & _
              "implementation = CPython" & vbCrLf & _
              "version_info = 3.11.18" & vbCrLf & _
              "include-system-site-packages = false" & vbCrLf & _
              "prompt = videocreator-v2" & vbCrLf
    WriteUtf8NoBom VenvCfg, CfgText
End If

Set ProcEnv = WshShell.Environment("PROCESS")
If FSO.FileExists(NodeBin) Then
    ProcEnv("VIDEOCREATOR_NODE_BIN") = NodeBin
End If
If FSO.FolderExists(FfmpegDir) Then
    ProcEnv("VIDEOCREATOR_FFMPEG_DIR") = FfmpegDir
End If
If FSO.FileExists(YtDlpBin) Then
    ProcEnv("VIDEOCREATOR_YTDLP_BIN") = YtDlpBin
End If
If FSO.FileExists(UvBin) Then
    ProcEnv("VIDEOCREATOR_UV_BIN") = UvBin
End If
If FSO.FileExists(PythonExe) Then
    ProcEnv("VIDEOCREATOR_PYTHON_BIN") = PythonExe
End If
ProcEnv("VIDEOCREATOR_APP_ROOT") = AppRoot
ProcEnv("PYTHONPATH") = AppRoot & "\src"

BundledPath = FfmpegDir & ";" & AppRoot & "\runtime\node;" & AppRoot & "\runtime\yt-dlp;" & AppRoot & "\runtime\uv;" & PyHome
ExistingPath = ProcEnv("PATH")
If Len(ExistingPath) > 0 Then
    ProcEnv("PATH") = BundledPath & ";" & ExistingPath
Else
    ProcEnv("PATH") = BundledPath
End If

If FSO.FileExists(PythonW) Then
    WshShell.Run """" & PythonW & """ -m videocreator", 1, False
ElseIf FSO.FileExists(PythonExe) Then
    WshShell.Run """" & PythonExe & """ -m videocreator", 0, False
Else
    MsgBox "Khong tim thay moi truong Python dong goi (.venv) tai:" & vbCrLf & AppRoot & vbCrLf & vbCrLf & "Vui long chay lai bo cai VideoCreatorV2Setup.exe.", 16, "Video Creator V2"
End If
