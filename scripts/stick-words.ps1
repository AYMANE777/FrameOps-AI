param([string]$Srt, [string]$Wave)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
Add-Type -ReferencedAssemblies ([System.Speech.Synthesis.SpeechSynthesizer].Assembly.Location),System.Console -TypeDefinition @"
using System;
using System.Speech.Synthesis;
public class Words {
 public static void Run(string path, string line){
 using(var v=new SpeechSynthesizer()){
 v.SelectVoice("Microsoft Zira Desktop");
 v.SetOutputToWaveFile(path);
 v.SpeakProgress+=(o,e)=>Console.WriteLine("{0} {1} {2}",(long)Math.Round(e.AudioPosition.TotalSeconds*16000),e.CharacterPosition,e.CharacterCount);
 v.Speak(line);
 }
 }
}
"@
# System.Speech reports native sample positions on a 16 kHz clock for Zira.
$lines = Get-Content -LiteralPath $Srt
for ($i=2; $i -lt $lines.Count; $i+=4) {
    [Words]::Run($Wave,$lines[$i])
    Write-Output "end"
}
