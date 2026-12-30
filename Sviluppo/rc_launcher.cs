using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;
[assembly: AssemblyTitle("AI Visual Editor 3")]
[assembly: AssemblyProduct("AI Visual Editor")]
[assembly: AssemblyVersion("3.0.0.0")]
[assembly: AssemblyInformationalVersion("3.0.0")]
class Launcher {
    [STAThread]
    static int Main(string[] args) {
        string root=AppDomain.CurrentDomain.BaseDirectory;
        string exe=Path.Combine(root,@"runtime\pythonw.exe");
        string script=Path.Combine(root,@"app\editor.py");
        try {
            if (!File.Exists(exe)||!File.Exists(script)) throw new IOException("Extract the entire ZIP before starting.");
            var info=new ProcessStartInfo(exe,"-I -B \""+script+"\"");
            info.WorkingDirectory=root;
            info.UseShellExecute=false;
            info.CreateNoWindow=true;
            info.RedirectStandardError=true;
            info.EnvironmentVariables.Remove("QT_PLUGIN_PATH");
            info.EnvironmentVariables.Remove("QT_QPA_PLATFORM_PLUGIN_PATH");
            using(var child=Process.Start(info)) {
                string log=child.StandardError.ReadToEnd();
                child.WaitForExit();
                if (child.ExitCode!=0) throw new Exception("Exit "+child.ExitCode+"\n"+log);
            }
            return 0;
        } catch(Exception e) {
            MessageBox.Show(e.Message,"AI Visual Editor 3.0.0",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}