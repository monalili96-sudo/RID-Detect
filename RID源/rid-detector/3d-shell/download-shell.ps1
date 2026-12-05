# T-Display S3 3D 打印壳下载脚本
# 由 WorkBuddy 生成 - 因沙箱无外网，需在用户本机（有网）运行
# 用法：双击 download-shell.bat，或在 PowerShell 中执行
#   powershell -ExecutionPolicy Bypass -File download-shell.ps1

$ErrorActionPreference = 'Continue'
$base = 'https://raw.githubusercontent.com/Xinyuan-LilyGO/T-Display-S3/main/dimensions'
$root = Split-Path -Parent $MyInvocation.MyCommand.Definition
$shellDir = Join-Path $root 'LilyGo-Shell'
New-Item -ItemType Directory -Force -Path $shellDir | Out-Null

# n = 保存到本地的相对路径；u = raw.githubusercontent.com 下载地址
$files = @(
  # === 触控版壳（社区制作，最匹配你的 H589 触控板）===
  @{ n = 'Lilygo_T-DisplayS3_Touch_from Stuttgart.zip'; u = "$base/Lilygo_T-DisplayS3_Touch_from%20Stuttgart.zip" },
  # === LILYGO 官方壳（7 个部件 cova~covg，非触控标准版，可作备选）===
  @{ n = 'LilyGo-Shell\T-Display-s3-cova.stl'; u = "$base/LilyGo-Shell/T-Display-s3-cova.stl" },
  @{ n = 'LilyGo-Shell\T-Display-s3-covb.stl'; u = "$base/LilyGo-Shell/T-Display-s3-covb.stl" },
  @{ n = 'LilyGo-Shell\T-Display-s3-covc.stl'; u = "$base/LilyGo-Shell/T-Display-s3-covc.stl" },
  @{ n = 'LilyGo-Shell\T-Display-s3-covd.stl'; u = "$base/LilyGo-Shell/T-Display-s3-covd.stl" },
  @{ n = 'LilyGo-Shell\T-Display-s3-cove.stl'; u = "$base/LilyGo-Shell/T-Display-s3-cove.stl" },
  @{ n = 'LilyGo-Shell\T-Display-s3-covf.stl'; u = "$base/LilyGo-Shell/T-Display-s3-covf.stl" },
  @{ n = 'LilyGo-Shell\T-Display-s3-covg.stl'; u = "$base/LilyGo-Shell/T-Display-s3-covg.stl" }
)

Write-Host "======================================================"
Write-Host " T-Display S3 3D 壳下载器"
Write-Host " 保存到: $root"
Write-Host "======================================================"

foreach ($f in $files) {
  $dest = Join-Path $root $f.n
  Write-Host ""
  Write-Host ">> $($f.n)"
  try {
    Invoke-WebRequest -Uri $f.u -OutFile $dest -UseBasicParsing -MaximumRedirection 10 -TimeoutSec 120
    $sz = (Get-Item $dest).Length
    if ($sz -gt 0) {
      Write-Host "   OK  -  $sz bytes"
    } else {
      Write-Host "   WARN - 文件大小为 0，可能下载失败"
    }
  } catch {
    Write-Host "   FAILED - $_"
  }
}

Write-Host ""
Write-Host "======================================================"
Write-Host " 完成。文件位于: $root"
Write-Host " 注意：H589 为触控版，优先用 Stuttgart 触控壳 zip；"
Write-Host " 官方 LilyGo-Shell 为普通版，打印前请先核对板型尺寸。"
Write-Host "======================================================"
