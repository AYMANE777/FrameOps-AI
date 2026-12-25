param(
    [string]$Python = "",
    [switch]$Cpu,
    [ValidateSet("low", "minimal")][string]$MemoryMode = "low",
    [switch]$CpuVae,
    [double]$ReserveVramGb = 0
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$source = Join-Path $root ".local/comfy-source/3345662d7ab15b79fad722a618152b8d3d4dc7a7"
if (-not $Python) {
    $Python = Join-Path $root ".local/comfy-gpu-venv/Scripts/python.exe"
    if (-not (Test-Path -LiteralPath $Python)) {
        $Python = Join-Path $root ".local/comfy-venv/Scripts/python.exe"
    }
}
if (-not (Test-Path -LiteralPath $Python)) {
    throw "ComfyUI Python environment is missing."
}
if (-not (Test-Path -LiteralPath (Join-Path $source "main.py"))) {
    throw "Run install_comfy_source.py first."
}
$arguments = @((Join-Path $source "main.py"), "--listen", "127.0.0.1", "--port", "8188", "--preview-method", "none")
$modelPaths = Join-Path $root "config/z-image-paths.yaml"
if ($env:Z_IMAGE_MODEL_DIR) {
    $modelPaths = Join-Path $root ".local/z-image-paths.yaml"
    $config = @{ cartoon_z = @{ base_path = $env:Z_IMAGE_MODEL_DIR; diffusion_models = "."; text_encoders = "."; vae = "." } }
    $config | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $modelPaths -Encoding UTF8
}
if (Test-Path -LiteralPath $modelPaths) { $arguments += @("--extra-model-paths-config", $modelPaths) }
if ($Cpu) {
    $arguments += "--cpu"
} else {
    & $Python -c "import torch; assert torch.cuda.is_available(), 'CUDA is unavailable'"
    if ($LASTEXITCODE -ne 0) { throw "CUDA PyTorch is required for GPU mode." }
    if ($MemoryMode -eq "minimal") {
        $arguments += "--novram"
    } else {
        $arguments += "--lowvram"
    }
    if ($CpuVae) { $arguments += "--cpu-vae" }
    if ($ReserveVramGb -gt 0) {
        $arguments += @("--reserve-vram", $ReserveVramGb.ToString([Globalization.CultureInfo]::InvariantCulture))
    }
}
& $Python @arguments
exit $LASTEXITCODE
