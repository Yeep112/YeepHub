# Write Yeep Hub's taskbar Jump List (right-click menu): "recent apps" items that run
#   pythonw YeepHub.pyw --open <app id>
# Input is a UTF-8 JSON file (non-ASCII names live there, this file stays ASCII):
#   {"app_id": "...", "category": "...", "items": [{"title","target","args","cwd","icon","desc"}]}
#   powershell -NoProfile -ExecutionPolicy Bypass -File jumplist.ps1 -Spec list.json [-Delete]
param(
    [Parameter(Mandatory = $true)][string]$Spec,
    [switch]$Delete
)
$ErrorActionPreference = 'Stop'
$data = Get-Content -LiteralPath $Spec -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not ('YeepHubJump' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;

public static class YeepHubJump {
    [ComImport, Guid("6332DEBF-87B5-4670-90C0-5E57B408A49E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ICustomDestinationList {
        void SetAppID([MarshalAs(UnmanagedType.LPWStr)] string id);
        [PreserveSig] int BeginList(out uint maxSlots, ref Guid riid, [MarshalAs(UnmanagedType.Interface)] out object removed);
        [PreserveSig] int AppendCategory([MarshalAs(UnmanagedType.LPWStr)] string name, [MarshalAs(UnmanagedType.Interface)] IObjectArray items);
        void AppendKnownCategory(int category);
        [PreserveSig] int AddUserTasks([MarshalAs(UnmanagedType.Interface)] IObjectArray items);
        void CommitList();
        void GetRemovedDestinations(ref Guid riid, [MarshalAs(UnmanagedType.Interface)] out object removed);
        void DeleteList([MarshalAs(UnmanagedType.LPWStr)] string id);
        void AbortList();
    }

    [ComImport, Guid("92CA9DCD-5622-4BBA-A805-5E9F541BD8C9"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IObjectArray {
        void GetCount(out uint count);
        void GetAt(uint index, ref Guid riid, [MarshalAs(UnmanagedType.Interface)] out object obj);
    }

    [ComImport, Guid("5632B1A4-E38A-400A-928A-D4CD63230295"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IObjectCollection {
        void GetCount(out uint count);
        void GetAt(uint index, ref Guid riid, [MarshalAs(UnmanagedType.Interface)] out object obj);
        void AddObject([MarshalAs(UnmanagedType.Interface)] object obj);
        void AddFromArray([MarshalAs(UnmanagedType.Interface)] IObjectArray source);
        void RemoveObjectAt(uint index);
        void Clear();
    }

    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder file, int cch, IntPtr fd, uint flags);
        void GetIDList(out IntPtr pidl);
        void SetIDList(IntPtr pidl);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder name, int cch);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string name);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder dir, int cch);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string dir);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder args, int cch);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string args);
        void GetHotkey(out short key);
        void SetHotkey(short key);
        void GetShowCmd(out int cmd);
        void SetShowCmd(int cmd);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder path, int cch, out int index);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string path, int index);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string rel, uint reserved);
        void Resolve(IntPtr hwnd, uint flags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string file);
    }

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

    [ComImport, Guid("77F10CF0-3DB5-4966-B520-B7C54FD35ED6")] class DestinationList { }
    [ComImport, Guid("2D3468C1-36A7-43B6-AC24-D3F02FD9607A")] class EnumerableObjectCollection { }
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")] class ShellLink { }

    static object MakeLink(string title, string target, string args, string cwd, string icon, string desc) {
        IShellLinkW link = (IShellLinkW)new ShellLink();
        link.SetPath(target);
        link.SetArguments(args);
        if (!String.IsNullOrEmpty(cwd)) link.SetWorkingDirectory(cwd);
        if (!String.IsNullOrEmpty(icon)) link.SetIconLocation(icon, 0);
        if (!String.IsNullOrEmpty(desc)) link.SetDescription(desc);
        IPropertyStore store = (IPropertyStore)link;
        PKEY k = new PKEY();
        k.fmtid = new Guid("F29F85E0-4FF9-1068-AB91-08002B27B3D9");   // System.Title
        k.pid = 2;
        PROPVARIANT v = new PROPVARIANT();
        v.vt = 31;
        v.p = Marshal.StringToCoTaskMemUni(title);
        try {
            store.SetValue(ref k, ref v);
            store.Commit();
        } finally {
            Marshal.FreeCoTaskMem(v.p);
        }
        return link;
    }

    public static string Write(string appId, string category, string[][] items) {
        ICustomDestinationList list = (ICustomDestinationList)new DestinationList();
        list.SetAppID(appId);
        uint slots;
        Guid iid = typeof(IObjectArray).GUID;
        object removed;
        int hr = list.BeginList(out slots, ref iid, out removed);
        if (hr < 0) Marshal.ThrowExceptionForHR(hr);
        IObjectCollection col = (IObjectCollection)new EnumerableObjectCollection();
        foreach (string[] it in items) {
            col.AddObject(MakeLink(it[0], it[1], it[2], it[3], it[4], it[5]));
        }
        string where = "none";
        if (items.Length > 0) {
            hr = list.AppendCategory(category, (IObjectArray)col);
            where = "category";
            if (hr < 0) {
                // "Show recently opened items" is off in Windows settings: use the Tasks section instead
                hr = list.AddUserTasks((IObjectArray)col);
                where = "tasks";
                if (hr < 0) { list.AbortList(); Marshal.ThrowExceptionForHR(hr); }
            }
        }
        list.CommitList();
        return where + " " + items.Length + " slots=" + slots;
    }

    public static void Delete(string appId) {
        ICustomDestinationList list = (ICustomDestinationList)new DestinationList();
        list.DeleteList(appId);
    }
}
'@
}
if ($Delete) {
    [YeepHubJump]::Delete([string]$data.app_id)
    "ok deleted"
    exit 0
}
$rows = New-Object 'System.Collections.Generic.List[string[]]'
foreach ($it in @($data.items)) {
    if ($null -eq $it) { continue }
    $rows.Add([string[]]@([string]$it.title, [string]$it.target, [string]$it.args, [string]$it.cwd, [string]$it.icon, [string]$it.desc))
}
$result = [YeepHubJump]::Write([string]$data.app_id, [string]$data.category, $rows.ToArray())
"ok $result"
