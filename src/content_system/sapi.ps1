param([string]$InputFile, [string]$OutputFile)
$ErrorActionPreference = 'Stop'
$synth = New-Object -ComObject SAPI.SpVoice
$stream = New-Object -ComObject SAPI.SpFileStream
try {
    $voices = $synth.GetVoices()
    for ($i = 0; $i -lt $voices.Count; $i++) {
        $voice = $voices.Item($i)
        if ($voice.GetAttribute('Language') -eq '409') { $synth.Voice = $voice; break }
    }
    $stream.Open($OutputFile, 3, $false)
    $synth.AudioOutputStream = $stream
    [void]$synth.Speak([System.IO.File]::ReadAllText($InputFile))
} finally {
    $stream.Close()
}
