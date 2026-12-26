// Local development launcher. Starts the current checkout, not a stale frozen snapshot.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

internal static class TableChorusLauncher
{
    [STAThread]
    private static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, ".venv", "Scripts", "pythonw.exe");
        string entry = Path.Combine(root, "main.py");
        bool check = args.Length == 1 && args[0] == "--smoke";
        bool restart = args.Length == 1 && args[0] == "--restart";
        if (args.Length != 0 && !check && !restart)
            return 2;
        try
        {
            if (!File.Exists(python) || !File.Exists(entry))
                throw new FileNotFoundException("缺少项目入口或 Python 环境，请按 README.md 配置。");
            var info = new ProcessStartInfo
            {
                FileName = python,
                Arguments = "\"" + entry + "\"" + (check ? " --smoke" : restart ? " --restart" : ""),
                WorkingDirectory = root,
                UseShellExecute = false,
                CreateNoWindow = true,
                WindowStyle = ProcessWindowStyle.Hidden
            };
            using (var process = Process.Start(info))
            {
                if (process == null) throw new InvalidOperationException("未能启动围谈。");
                if (!check && !restart) return 0;
                process.WaitForExit();
                return process.ExitCode;
            }
        }
        catch (Exception ex)
        {
            if (!check) MessageBox.Show(ex.Message, "围谈 · TableChorus", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
