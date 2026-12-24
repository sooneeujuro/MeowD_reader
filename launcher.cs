// Tiny windowless launcher for the Markdown viewer.
// Explorer can register this .exe as an "Open with" handler for .md.
// It simply runs:  <pythonw>  <its-own-folder>\md_view.py  "<the .md file>"
// so md_view.py stays editable without recompiling this shim.

using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;

internal static class MdViewLauncher
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int MessageBoxW(IntPtr hWnd, string text, string caption, uint type);

    [STAThread]
    private static int Main(string[] args)
    {
        string exeDir = Path.GetDirectoryName(
            Assembly.GetExecutingAssembly().Location);
        string script = Path.Combine(exeDir, "md_view.py");

        var sb = new StringBuilder(Quote(script));
        foreach (string a in args) { sb.Append(' ').Append(Quote(a)); }

        // Explorer starts us in the document's folder, and Windows looks for a
        // bare program name in the current folder before PATH. Leave it, or a
        // pythonw.exe lying next to the document would be run.
        Environment.CurrentDirectory = exeDir;

        // Prefer the windowless launchers so no console window flashes. The
        // bare names are looked up in this program's folder, the system folders
        // and PATH; whichever starts first wins.
        string[] candidates =
        {
            @"C:\Windows\pyw.exe",   // py launcher (windowless), all-users python.org install
            "pythonw.exe",
            "pyw.exe",               // py launcher of a per-user install
        };
        foreach (string launcher in candidates)
        {
            if (launcher.IndexOf('\\') >= 0 && !File.Exists(launcher)) { continue; }
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = launcher,
                    Arguments = sb.ToString(),
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    WorkingDirectory = exeDir,
                });
                return 0;
            }
            catch (Exception) { }   // not installed: try the next one
        }

        Notify("Python 을 찾지 못해 파일을 열 수 없습니다.\n" +
               "python.org 에서 Python 3 를 설치한 뒤 다시 열어주세요 (pyw.exe / pythonw.exe 필요).");
        return 1;
    }

    // Backslashes before a closing quote must be doubled, or "C:\dir\" would
    // swallow the rest of the command line.
    private static string Quote(string arg)
    {
        return "\"" + Regex.Replace(arg, @"(\\*)(""|\z)",
            m => m.Groups[1].Value + m.Groups[1].Value + (m.Groups[2].Length > 0 ? "\\\"" : "")) + "\"";
    }

    private static void Notify(string message)
    {
        const uint iconWarning = 0x30;
        try { MessageBoxW(IntPtr.Zero, message, "MeowD reader", iconWarning); }
        catch (Exception) { Console.Error.WriteLine(message); }
    }
}
