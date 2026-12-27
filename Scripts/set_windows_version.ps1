param([Parameter(Mandatory)][string] $Player)

$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;

public static class ShanhaiFileVersion {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr BeginUpdateResource(string path, bool deleteExisting);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool UpdateResource(IntPtr handle, IntPtr type, IntPtr name, ushort language, byte[] data, uint length);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool EndUpdateResource(IntPtr handle, bool discard);

    private static void Align(BinaryWriter to) {
        while (to.BaseStream.Position % 4 != 0) to.Write((byte)0);
    }

    private static byte[] Block(string key, ushort type, ushort valueLength, byte[] data, params byte[][] children) {
        using (var buffer = new MemoryStream())
        using (var writer = new BinaryWriter(buffer)) {
            writer.Write((ushort)0);
            writer.Write(valueLength);
            writer.Write(type);
            writer.Write(Encoding.Unicode.GetBytes(key + "\0"));
            Align(writer);
            writer.Write(data);
            foreach (var child in children) {
                Align(writer);
                writer.Write(child);
            }
            writer.Seek(0, SeekOrigin.Begin);
            writer.Write((ushort)buffer.Length);
            return buffer.ToArray();
        }
    }

    private static byte[] Text(string key, string value) {
        return Block(key, 1, (ushort)(value.Length + 1), Encoding.Unicode.GetBytes(value + "\0"));
    }

    public static void Write(string path, string title) {
        byte[] table = Block("040904b0", 1, 0, new byte[0],
            Text("CompanyName", "Shanhai Studio"), Text("FileDescription", title),
            Text("FileVersion", "1.1.0.0"), Text("InternalName", "ShanhaiEchoes"),
            Text("OriginalFilename", "ShanhaiEchoes.exe"), Text("ProductName", title),
            Text("ProductVersion", "1.1.0"));
        byte[] fixedData;
        using (var buffer = new MemoryStream())
        using (var writer = new BinaryWriter(buffer)) {
            uint[] fields = { 0xfeef04bd, 0x10000, 0x10001, 0, 0x10001, 0, 0x3f, 0, 0x40004, 1, 0, 0, 0 };
            foreach (uint field in fields) writer.Write(field);
            fixedData = buffer.ToArray();
        }
        byte[] info = Block("VS_VERSION_INFO", 0, (ushort)fixedData.Length, fixedData,
            Block("StringFileInfo", 1, 0, new byte[0], table),
            Block("VarFileInfo", 1, 0, new byte[0], Block("Translation", 0, 4, new byte[] {9, 4, 0xb0, 4})));
        IntPtr update = BeginUpdateResource(path, false);
        if (update == IntPtr.Zero) throw new Win32Exception();
        if (!UpdateResource(update, new IntPtr(16), new IntPtr(1), 1033, info, (uint)info.Length)) {
            var error = new Win32Exception();
            EndUpdateResource(update, true);
            throw error;
        }
        if (!EndUpdateResource(update, false)) throw new Win32Exception();
    }
}
'@

$exe = (Resolve-Path -LiteralPath $Player).Path
$title = -join @(0x5c71,0x6d77,0x56de,0x54cd | ForEach-Object { [char]$_ })
[ShanhaiFileVersion]::Write($exe, $title)
$version = (Get-Item -LiteralPath $exe).VersionInfo
if ($version.ProductName -ne $title -or $version.FileDescription -ne $title -or $version.ProductVersion -ne '1.1.0') {
    throw 'The Windows resource update did not verify.'
}
$version | Select-Object ProductName, FileDescription, CompanyName, ProductVersion, FileVersion
