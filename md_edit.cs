// Handler for the custom "mdedit:" URL protocol.
// The viewer's "✎ 편집" button links to  mdedit:<percent-encoded abs path> .
// Windows hands this exe the whole string as argv[0]; we strip the scheme,
// URL-decode the path once, and open it in an external editor.
//
// Any web page can open an mdedit: link, so the path is untrusted: only an
// existing .md / .markdown file on a drive letter is accepted (TryGetPath).
//
// Editor: first non-comment line of editor.txt (next to this exe) if present,
// otherwise notepad.exe.

using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;

internal static class MdEdit
{
    private const string Scheme = "mdedit:";

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int MessageBoxW(IntPtr hWnd, string text, string caption, uint type);

    [STAThread]
    private static int Main(string[] args)
    {
        string path, error;
        if (!TryGetPath(args, out path, out error))
        {
            Notify("편집할 파일을 열지 않았습니다.\n" + error);
            return 1;
        }

        string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
        string editor = "notepad.exe";
        try
        {
            string cfg = Path.Combine(exeDir, "editor.txt");
            if (File.Exists(cfg))
            {
                foreach (string line in File.ReadAllLines(cfg))
                {
                    string t = line.Trim();
                    if (t.Length > 0 && !t.StartsWith("#")) { editor = t; break; }
                }
            }
        }
        catch { }

        try { Launch(editor, path); }
        catch
        {
            try { Launch("notepad.exe", path); }
            catch { return 1; }
        }
        return 0;
    }

    // Accepts exactly one argument, mdedit:<percent-encoded path>, naming an
    // existing Markdown file as <drive>:\... . The file system is only touched
    // once the text has passed, so a network path is never contacted.
    private static bool TryGetPath(string[] args, out string path, out string error)
    {
        path = null;
        // A raw quote in the link would split it into several arguments.
        if (args.Length != 1 || !args[0].StartsWith(Scheme, StringComparison.OrdinalIgnoreCase))
        {
            error = "mdedit: 링크 형식이 아닙니다.";
            return false;
        }
        // TrimStart: tolerate mdedit:///path
        string p = Uri.UnescapeDataString(args[0].Substring(Scheme.Length).TrimStart('/'));
        p = p.Replace('/', '\\');

        if (!Regex.IsMatch(p, @"\A[A-Za-z]:\\"))
        {
            error = "드라이브 문자로 시작하는 절대 경로만 열 수 있습니다 (네트워크 경로 불가).";
            return false;
        }
        // A second ':' would name an alternate data stream.
        if (Regex.IsMatch(p.Substring(2), @"[\p{Cc}""<>|?*:]"))
        {
            error = "경로에 쓸 수 없는 문자가 있습니다.";
            return false;
        }
        if (Regex.IsMatch(p, @"\\(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(COM|LPT)[0-9\u00B9\u00B2\u00B3]) *(\.|\\|\z)",
                RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))
        {
            error = "장치 이름은 열 수 없습니다.";
            return false;
        }
        if (!Regex.IsMatch(p, @"\.(md|markdown)\z", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))
        {
            error = ".md / .markdown 파일만 열 수 있습니다.";
            return false;
        }
        if (!File.Exists(p))
        {
            error = "파일이 없습니다: " + p;
            return false;
        }
        path = p;
        error = null;
        return true;
    }

    // No shell. The path cannot contain a quote or end in a backslash (see
    // TryGetPath), so plain quoting keeps it a single argument.
    private static void Launch(string editor, string path)
    {
        Process.Start(new ProcessStartInfo
        {
            FileName = editor,
            Arguments = "\"" + path + "\"",
            UseShellExecute = false,
        });
    }

    private static void Notify(string message)
    {
        const uint iconWarning = 0x30;
        try { MessageBoxW(IntPtr.Zero, message, "MeowD reader", iconWarning); }
        catch (Exception) { Console.Error.WriteLine(message); }
    }
}
