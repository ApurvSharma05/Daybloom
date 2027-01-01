using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle("Daybloom")]
[assembly: AssemblyProduct("Daybloom")]
[assembly: AssemblyVersion("1.9.1.0")]

class Launcher {
    static string FindLibrary(string root, string pattern, string marker) {
        if (!Directory.Exists(root)) return null;
        string[] dirs = Directory.GetDirectories(root, pattern);
        Array.Sort(dirs, StringComparer.OrdinalIgnoreCase);
        foreach (string dir in dirs)
            if (File.Exists(Path.Combine(dir, marker))) return dir;
        return null;
    }

    [STAThread]
    static int Main(string[] args) {
        bool check = Array.IndexOf(args, "--self-test") >= 0;
        bool silent = Array.IndexOf(args, "--silent") >= 0;
        string home = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Daybloom");
        try {
            var assembly = Assembly.GetExecutingAssembly();
            if (check) home = Path.Combine(Path.GetTempPath(), "Daybloom-" + Guid.NewGuid().ToString("N").Substring(0, 16));
            // Match config.data_directory for users upgrading in place.
            string previous = Path.Combine(Path.GetDirectoryName(home), "Wellbeing");
            if (!check && !Directory.Exists(home) && Directory.Exists(previous)) home = previous;
            Directory.CreateDirectory(home);
            string runtime = Path.Combine(home, "runtime-" + assembly.ManifestModule.ModuleVersionId.ToString("N"));
            if (!Directory.Exists(runtime)) {
                string staging = Path.Combine(home, "tmp-" + Guid.NewGuid().ToString("N").Substring(0, 24));
                try {
                    using (Stream data = assembly.GetManifestResourceStream("runtime.zip"))
                    using (var archive = new ZipArchive(data, ZipArchiveMode.Read))
                        archive.ExtractToDirectory(staging);
                    try { Directory.Move(staging, runtime); }
                    catch (IOException) {
                        if (!Directory.Exists(runtime)) throw;
                    }
                } finally {
                    if (Directory.Exists(staging)) Directory.Delete(staging, true);
                }
            }
            string options = "-I -B bootstrap.py";
            foreach (string flag in new [] {"--silent", "--no-widget", "--enable-startup", "--self-test"})
                if (Array.IndexOf(args, flag) >= 0) options += " " + flag;
            var info = new ProcessStartInfo(Path.Combine(runtime, "pythonw.exe"), options);
            info.WorkingDirectory = runtime;
            info.UseShellExecute = false;
            info.EnvironmentVariables["DAYBLOOM_LAUNCHER"] = assembly.Location;
            info.EnvironmentVariables["DAYBLOOM_DATA"] = home;
            string tclRoot = Path.Combine(runtime, "tcl");
            string tclLib = FindLibrary(tclRoot, "tcl*", "init.tcl");
            string tkLib = FindLibrary(tclRoot, "tk*", "tk.tcl");
            if (tclLib != null) info.EnvironmentVariables["TCL_LIBRARY"] = tclLib;
            if (tkLib != null) info.EnvironmentVariables["TK_LIBRARY"] = tkLib;
            int code;
            using (var process = Process.Start(info)) {
                process.WaitForExit();
                code = process.ExitCode;
            }
            if (check && code == 0) {
                if (!File.Exists(Path.Combine(home,"verified"))) return 2;
                Directory.Delete(home, true);
            }
            if (code != 0 && !silent && !check)
                MessageBox.Show("See the startup log in " + home, "Daybloom");
            return code;
        } catch (Exception e) {
            try { File.WriteAllText(Path.Combine(home, "launcher.log"), e.ToString()); } catch {}
            if (!silent && !check) MessageBox.Show(e.Message, "Daybloom");
            return 1;
        }
    }
}
