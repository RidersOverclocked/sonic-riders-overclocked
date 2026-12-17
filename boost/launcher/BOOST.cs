// BOOST - Builder Of Original Stages & Tracks: Windows launcher.
// Lives in the project folder (next to "boost\boost.py"), starts the BOOST server with the
// installed Python without a console window; the server opens the main window (Edge app window).
// If BOOST already runs, boost.py only opens another window.
// Build: csc /target:winexe /win32icon:boost\launcher\boost.ico /out:BOOST.exe boost\launcher\BOOST.cs
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

static class Boost
{
    [STAThread]
    static void Main()
    {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string script = Path.Combine(dir, "boost", "boost.py");
        if (!File.Exists(script))
        {
            MessageBox.Show("boost\\boost.py nicht gefunden.\nBOOST.exe muss im Projektordner liegen.", "BOOST",
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
            return;
        }
        // boost\python.txt (written by boost.py) names the interpreter with numpy / Pillow
        var candidates = new System.Collections.Generic.List<string>();
        string txt = Path.Combine(dir, "boost", "python.txt");
        if (File.Exists(txt)) candidates.Add(File.ReadAllText(txt).Trim());
        candidates.Add("pythonw.exe"); candidates.Add("pyw.exe");
        foreach (string exe in candidates)
        {
            try
            {
                var psi = new ProcessStartInfo(exe, "\"" + script + "\"")
                {
                    WorkingDirectory = dir, UseShellExecute = false, CreateNoWindow = true
                };
                if (exe == "pyw.exe") psi.Arguments = "-3 \"" + script + "\"";
                Process.Start(psi);
                return;
            }
            catch (System.ComponentModel.Win32Exception) { }
        }
        MessageBox.Show("Python 3 wurde nicht gefunden.\nBitte Python von python.org installieren (mit \"py launcher\").",
                        "BOOST", MessageBoxButtons.OK, MessageBoxIcon.Error);
    }
}
