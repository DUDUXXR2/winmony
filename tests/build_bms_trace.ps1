param([Parameter(Mandatory)][string]$Llvm, [Parameter(Mandatory)][string]$Lab, [switch]$ProfileOwner)
$ErrorActionPreference = 'Stop'
$src = Join-Path $PSScriptRoot '../third_party/droidmony-runtime'
$out = Join-Path $Lab 'runtime-bms-trace'
New-Item -ItemType Directory -Force $out | Out-Null
$flags = '-ffreestanding -fno-stack-protector -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-pic -fno-asynchronous-unwind-tables -mgeneral-regs-only -mno-outline-atomics -O2 -std=c++20'.Split(' ')
$objects = @()
$binary = 'msh-bms-trace'
if ($ProfileOwner) { $flags += '-DWINMONY_PROFILE_OWNER'; $binary = 'msh-bms-owner' }
foreach ($name in 'entry','main','sys','filter','dev','arena','binder','net') {
    $source = "$src/$name.cc"
    if ($name -eq 'sys') { $source = "$PSScriptRoot/../compat/guest_bms_trace.cc" }
    if ($name -eq 'entry') { $source = "$src/entry.S" }
    & "$Llvm/clang.exe" -target aarch64-linux-gnu @flags -c $source -o "$out/$name.o"
    if ($LASTEXITCODE) { throw "Compile failed for $name" }
    $objects += "$out/$name.o"
}
& "$Llvm/ld.lld.exe" -static --image-base=0x2000000000 -z separate-code -o "$out/msh" @objects
if ($LASTEXITCODE) { throw 'Link failed' }
if (!(& "$Llvm/llvm-nm.exe" "$out/msh" | Select-String '^0000002000010000 T rt_entry$')) { throw 'Unexpected stub entry' }
Copy-Item "$out/msh" "$Lab/runtime-probe/$binary"
