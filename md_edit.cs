// Handler for the custom "mdedit:" URL protocol.
// The viewer's "✎ 편집" button links to  mdedit:<percent-encoded abs path> .
// Windows hands this exe the whole string as argv[0]; we strip the scheme,
// URL-decode the path once, and open it in an external editor.
//
// Any web page can open an mdedit: link, so the path is untrusted: only an
// existing .md / .markdown file on a drive letter is accepted (TryGetPath).
//
// Editor: first non-comment line of editor.txt (next to this exe) if present,
// with %VARIABLES% expanded, otherwise notepad.exe. If that editor cannot be
// started we say so and use notepad.exe.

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
        // Windows looks for a bare program name in the current folder before PATH;
        // do not run a notepad.exe from wherever the browser started us.
        Environment.CurrentDirectory = exeDir;
        string editor = null, problem = null;
        try
        {
            string cfg = Path.Combine(exeDir, "editor.txt");
            if (File.Exists(cfg))
            {
                foreach (string line in File.ReadAllLines(cfg))
                {
                    string t = line.Trim();
                    if (t.Length > 0 && !t.StartsWith("#"))
                    {
                        editor = Environment.ExpandEnvironmentVariables(t).Trim('"');
                        break;
                    }
                }
            }
        }
        catch (Exception e) { problem = "editor.txt 를 읽지 못했습니다: " + e.Message; }

        if (editor != null)
        {
            try
            {
                // Windows would run these through cmd.exe.
                if (Regex.IsMatch(editor, @"\.(bat|cmd)[ .]*\z", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))
                    throw new NotSupportedException(".bat / .cmd 대신 실행파일(.exe)을 지정하세요.");
                Launch(editor, path);
                return 0;
            }
            catch (Exception e)
            {
                problem = "editor.txt 의 편집기를 실행하지 못했습니다: " + editor + "\n" + e.Message;
            }
        }

        try { Launch("notepad.exe", path); }
        catch (Exception e)
        {
            Notify((problem == null ? "" : problem + "\n\n") + "메모장도 실행하지 못했습니다: " + e.Message);
            return 1;
        }
        if (problem != null) Notify(problem + "\n\n대신 메모장으로 열었습니다.");
        return 0;
    }

    // Accepts exactly one argument, mdedit:<percent-encoded path>, naming an
    // existing Markdown file as <drive>:\... . The file system is only touched
    // once the text has passed, so a UNC path is never contacted.
    // (A mapped network drive looks like any other drive letter and is accepted.)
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

        if (p.Length == 0)      // the edit button of the viewer's message page
        {
            error = "이 화면에는 편집할 파일이 없습니다.";
            return false;
        }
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
