# Set (or read) the taskbar identity (System.AppUserModel.ID) of a .lnk shortcut.
# Used by tools/shortcut.py so a pinned "Yeep Hub" shortcut and the running Yeep Hub window
# share one taskbar button (and do not merge with other pythonw programs).
#   powershell -NoProfile -ExecutionPolicy Bypass -File set_app_id.ps1 -Lnk "C:\...\Yeep Hub.lnk" -Id Yeep112.YeepHub
#   powershell ... -File set_app_id.ps1 -Lnk "C:\...\Yeep Hub.lnk" -Read
param(
    [Parameter(Mandatory = $true)][string]$Lnk,
    [string]$Id = '',
    [switch]$Read
)
$ErrorActionPreference = 'Stop'
if (-not ('YeepHubLnk' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class YeepHubLnk {
    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint count);
        void GetAt(uint index, out PKEY key);
        void GetValue(ref PKEY key, out PROPVARIANT value);
        void SetValue(ref PKEY key, ref PROPVARIANT value);
        void Commit();
    }

    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct PKEY { public Guid fmtid; public uint pid; }

    [StructLayout(LayoutKind.Explicit, Size = 24)]
    struct PROPVARIANT { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; }

    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    class ShellLink { }

    static PKEY AppId() {
        PKEY k = new PKEY();
        k.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");
        k.pid = 5;
        return k;
    }

    public static void Set(string lnk, string id) {
        object link = new ShellLink();
        try {
            IPersistFile file = (IPersistFile)link;
            file.Load(lnk, 2);
            IPropertyStore store = (IPropertyStore)link;
            PKEY k = AppId();
            PROPVARIANT v = new PROPVARIANT();
            v.vt = 31;
            v.p = Marshal.StringToCoTaskMemUni(id);
            try {
                store.SetValue(ref k, ref v);
                store.Commit();
            } finally {
                Marshal.FreeCoTaskMem(v.p);
            }
            file.Save(lnk, true);
        } finally {
            Marshal.ReleaseComObject(link);
        }
    }

    public static string Get(string lnk) {
        object link = new ShellLink();
        try {
            ((IPersistFile)link).Load(lnk, 0);
            PKEY k = AppId();
            PROPVARIANT v;
            ((IPropertyStore)link).GetValue(ref k, out v);
            return v.vt == 31 ? Marshal.PtrToStringUni(v.p) : "";
        } finally {
            Marshal.ReleaseComObject(link);
        }
    }
}
'@
}
if ($Read) {
    [YeepHubLnk]::Get($Lnk)
} else {
    [YeepHubLnk]::Set($Lnk, $Id)
    "ok"
}
