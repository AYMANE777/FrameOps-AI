param([string]$InputFile, [string]$OutputDirectory, [int]$VoiceIndex = -1)
$ErrorActionPreference = 'Stop'
$parsed = ConvertFrom-Json ([System.IO.File]::ReadAllText($InputFile))
$segments = @($parsed)
$segmentCount = $segments.Count
$synth = New-Object -ComObject SAPI.SpVoice
$voices = $synth.GetVoices()
$english = @()
for ($i = 0; $i -lt $voices.Count; $i++) {
    $voice = $voices.Item($i)
    if ($voice.GetAttribute('Language') -eq '409') { $english += $voice }
}
if ($english.Count -gt 0) { $synth.Voice = $english[[Math]::Max(0, $VoiceIndex) % $english.Count] }
for ($i = 0; $i -lt $segmentCount; $i++) {
    $stream = New-Object -ComObject SAPI.SpFileStream
    try {
        $path = Join-Path $OutputDirectory ("{0:D4}.wav" -f $i)
        $stream.Open($path, 3, $false)
        $synth.AudioOutputStream = $stream
        [void]$synth.Speak([string]$segments[$i], 16)
    } finally {
        $stream.Close()
    }
}
