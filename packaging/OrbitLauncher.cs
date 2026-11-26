using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;

internal static class OrbitLauncher
{
    private static string QuoteArgument(string value)
    {
        var quoted = new StringBuilder("\"");
        int slashes = 0;
        foreach (char ch in value)
        {
            if (ch == '\\') { slashes++; continue; }
            if (ch == '"') { quoted.Append('\\', slashes * 2 + 1); }
            else { quoted.Append('\\', slashes); }
            slashes = 0;
            quoted.Append(ch);
        }
        return quoted.Append('\\', slashes * 2).Append('"').ToString();
    }

    private static void ExtractPayload(string folder)
    {
        var prefix = Path.GetFullPath(folder) + Path.DirectorySeparatorChar;
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("Orbit.zip"))
        using (var zip = new ZipArchive(stream, ZipArchiveMode.Read))
        {
            foreach (var entry in zip.Entries)
            {
                var path = Path.GetFullPath(Path.Combine(folder, entry.FullName));
                if (!path.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("Invalid bundled file path.");
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using (var source = entry.Open())
                using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
                    source.CopyTo(output);
            }
        }
    }

    private static int Main(string[] args)
    {
        var folder = Path.Combine(Path.GetTempPath(), "Elleson-Remote-Orbit-" + Guid.NewGuid().ToString("N"));
        int result = 1;
        try
        {
            if (!Console.IsOutputRedirected) Console.Title = "Elleson Remote - Orbit";
            Directory.CreateDirectory(folder);
            ExtractPayload(folder);
            var arguments = new StringBuilder("-B -X utf8 -u host.py --orbit --port 0");
            foreach (var arg in args) arguments.Append(' ').Append(QuoteArgument(arg));
            var launch = new ProcessStartInfo(Path.Combine(folder, @"runtime-x64\python.exe"), arguments.ToString());
            launch.UseShellExecute = false;
            launch.WorkingDirectory = folder;
            // The host receives Ctrl+C in the same console. Wait for it to stop before cleanup.
            Console.CancelKeyPress += delegate(object sender, ConsoleCancelEventArgs e) { e.Cancel = true; };
            using (var host = Process.Start(launch))
            {
                host.WaitForExit();
                result = host.ExitCode;
            }
        }
        catch (Exception error) { Console.Error.WriteLine("Orbit could not start. " + error.Message); }
        finally
        {
            try { if (Directory.Exists(folder)) Directory.Delete(folder, true); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
        if (result != 0 && !Console.IsInputRedirected)
        {
            Console.Error.WriteLine("Press Enter to close.");
            Console.ReadLine();
        }
        return result;
    }
}
