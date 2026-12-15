// VoxPop launcher: the Windows tray supervisor described in docs/SPEC.md section 18.
//
// Built by launcher\build.ps1 with the .NET Framework 4.8 csc.exe, so this file is strictly C# 5:
// no string interpolation, no ?., no nameof, no expression-bodied members, no out var, no tuples,
// no auto-property initialisers and no await inside catch/finally blocks.
//
// Lifecycle (tray mode):
//   1. Single instance: a named mutex; a second start signals the first (named event) to open a window.
//   2. A GDI-drawn pixel splash while the engine starts:
//        wsl.exe -d Ubuntu --exec /bin/bash <repo>/engine/run-engine.sh --port 8680 --launcher-stdin
//                --bind-wsl-ip --library <Music>/VoxPop
//      inside a Job Object with KILL_ON_JOB_CLOSE. The first stdin line is a random secret and stdin stays
//      open as a lifeline: if this process dies, Windows ends wsl.exe, the engine sees EOF and shuts down.
//   3. VP_READY -> Windows-side /api/health; if WSL's localhost forwarding is broken, an in-process TCP
//      relay 127.0.0.1:<port> -> <WSL IP>:<port> takes over (byte-level, so the Host header stays valid).
//   4. A one-time nonce, then Chrome (never Edge, never the default browser) as an app window.
//   5. Every 2 s /api/v1/admin/status (tooltip, menu, window-closed detection); every 5 s the Windows RAM.
//   6. Quit chain (SPEC 4.10): VRAM before -> pause (optional) -> shutdown request -> watch the engine's
//      VP_STOPPING drain by its own deadlines (hung dialog, 30 s backstop dialog) -> relay stopped -> settled VRAM
//      -> mutex released -> "Released X.X GB VRAM" receipt. Nothing is ever signalled inside WSL.
//
// --selftest runs the engine part headless against the fake GPU worker with a throwaway home and library
// under /tmp, checks the admin API, the relay and the quit chain, and prints a PASS/FAIL report.

using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Reflection;
using System.Runtime.ExceptionServices;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

[assembly: AssemblyTitle("VoxPop")]
[assembly: AssemblyDescription("Starts the local VoxPop engine (text-to-speech studio) and its window")]
[assembly: AssemblyProduct("VoxPop")]
[assembly: AssemblyVersion("0.0.1.0")]
[assembly: AssemblyFileVersion("0.0.1.0")]

namespace VoxPop.Launcher
{
    // ------------------------------------------------------------------------------------------------
    // Entry point
    // ------------------------------------------------------------------------------------------------

    internal static class Program
    {
        /// <summary>Equals config.VERSION in the engine (a T0 test compares them).</summary>
        internal const string Version = "0.0.1";
        private const string MutexName = @"Local\VoxPop.Launcher";
        private const string OpenEventName = @"Local\VoxPop.Launcher.Open";

        [STAThread]
        private static int Main(string[] args)
        {
            bool selfTest = args.Contains("--selftest");
            if (selfTest)
            {
                ConsoleOutput.AttachToParentIfNeeded();
            }

            LauncherOptions options;
            string error;
            if (!LauncherOptions.TryParse(args, out options, out error))
            {
                string text = error + Environment.NewLine + Environment.NewLine + LauncherOptions.Usage;
                if (selfTest)
                {
                    Console.Out.WriteLine(text);
                }
                else
                {
                    // A winexe has no console: a message box is the only place a usage error can be seen.
                    MessageBox.Show(text, "VoxPop", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
                return 2;
            }

            // Every engine call is a small POST; .NET Framework would otherwise send "Expect: 100-continue"
            // and stall each one for 350 ms waiting for an interim response.
            ServicePointManager.Expect100Continue = false;

            if (options.RenderSplashDir != null)
            {
                using (Icon icon = IconResource.Load())
                {
                    SplashArt.Render(options.RenderSplashDir, icon);
                }
                return 0;
            }
            if (options.SelfTest)
            {
                return SelfTest.Run(options);
            }
            return RunTray(options);
        }

        private static int RunTray(LauncherOptions options)
        {
            // System DPI awareness must be set before any window exists. Without it Windows bitmap-stretches
            // the splash on high-DPI screens and the pixel art turns blurry; with it the splash scales itself
            // by whole multiples and the tray gets the icon frame that matches its real size.
            NativeMethods.SetProcessDPIAware();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            // The event is created (or opened) before the mutex is checked, so a second instance can always
            // signal it, even while the first one is still starting up.
            using (var openEvent = new EventWaitHandle(false, EventResetMode.AutoReset, OpenEventName))
            {
                bool createdNew;
                var mutex = new Mutex(true, MutexName, out createdNew);
                if (!createdNew)
                {
                    mutex.Dispose();
                    // The running instance may only bring its window to the front if we, who own the user's
                    // click, allow it.
                    NativeMethods.AllowSetForegroundWindow(NativeMethods.ASFW_ANY);
                    openEvent.Set();
                    return 0;
                }

                var instance = new SingleInstance(mutex);
                try
                {
                    AppPaths paths = AppPaths.Resolve();
                    Log.Open(paths.LogDir, false);
                    Log.Info("VoxPop launcher " + Application.ProductVersion + " starting (fake=" + options.Fake +
                             ", port=" + options.Port + ", no-browser=" + options.NoBrowser + ")");
                    InstallCrashHandlers();
                    SynchronizationContext.SetSynchronizationContext(new WindowsFormsSynchronizationContext());
                    using (var app = new TrayApp(options, paths, openEvent, instance))
                    {
                        Application.Run(app);
                        Log.Info("Launcher exiting with code " + app.ExitCode);
                        return app.ExitCode;
                    }
                }
                catch (LauncherException ex)
                {
                    Log.Error(ex.Message);
                    MessageBox.Show(ex.Message, "VoxPop", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    return 1;
                }
                finally
                {
                    instance.Release();
                }
            }
        }

        private static void InstallCrashHandlers()
        {
            Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
            Application.ThreadException += delegate(object sender, ThreadExceptionEventArgs e)
            {
                Log.Error("Unhandled UI exception: " + e.Exception);
                Dialogs.Show("VoxPop hit an unexpected error and may not work correctly:" + Environment.NewLine +
                             Environment.NewLine + e.Exception.Message + Environment.NewLine + Environment.NewLine +
                             "Details are in " + Log.FilePath, "VoxPop", MessageBoxButtons.OK, MessageBoxIcon.Error);
            };
            AppDomain.CurrentDomain.UnhandledException += delegate(object sender, UnhandledExceptionEventArgs e)
            {
                Log.Error("Unhandled exception (terminating=" + e.IsTerminating + "): " + e.ExceptionObject);
            };
            TaskScheduler.UnobservedTaskException += delegate(object sender, UnobservedTaskExceptionEventArgs e)
            {
                Log.Error("Unobserved task exception: " + e.Exception);
                e.SetObserved();
            };
        }
    }

    /// <summary>Owns the single-instance mutex and releases it exactly once, on the thread that owns it.</summary>
    internal sealed class SingleInstance
    {
        private Mutex mutex;

        public SingleInstance(Mutex mutex)
        {
            this.mutex = mutex;
        }

        /// <summary>
        /// Called as soon as the engine is down (before the final receipt balloon), so the user can start
        /// VoxPop again without waiting for this process to finish exiting.
        /// </summary>
        public void Release()
        {
            if (mutex == null)
            {
                return;
            }
            mutex.ReleaseMutex();
            mutex.Dispose();
            mutex = null;
        }
    }

    internal sealed class LauncherOptions
    {
        internal const int DefaultPort = 8680;
        internal const int LastPort = 8685;
        /// <summary>The self-test binds this port exactly and never falls back (SPEC 4.8, 1.7).</summary>
        internal const int SelfTestPort = 8694;

        internal const string Usage =
            "Usage: VoxPop.exe [--port N] [--fake] [--no-browser] [--selftest] [--render-splash DIR]\n" +
            "  --port N      the first candidate port, 8680-8685 (default 8680)\n" +
            "  --fake        fake hosts and a throwaway root under /tmp (no model, no GPU)\n" +
            "  --no-browser  start the engine and the tray icon without opening a window\n" +
            "  --selftest    headless check of engine start, admin API, relay and quit chain\n" +
            "                (implies --fake, port 8694); exit code 0 = PASS\n" +
            "  --render-splash DIR  draw the splash into PNGs in DIR and exit (starts nothing)";

        public bool Fake { get; private set; }
        public int Port { get; private set; }
        public bool NoBrowser { get; private set; }
        public bool SelfTest { get; private set; }
        /// <summary>--render-splash: the directory to write the splash PNGs to, else null.</summary>
        public string RenderSplashDir { get; private set; }

        internal static bool TryParse(string[] args, out LauncherOptions options, out string error)
        {
            options = new LauncherOptions();
            options.Port = DefaultPort;
            error = null;
            for (int i = 0; i < args.Length; i++)
            {
                string arg = args[i];
                switch (arg)
                {
                    case "--fake":
                        options.Fake = true;
                        break;
                    case "--no-browser":
                        options.NoBrowser = true;
                        break;
                    case "--selftest":
                        options.SelfTest = true;
                        options.Fake = true; // the self-test never touches the GPU
                        break;
                    case "--render-splash":
                        if (i + 1 >= args.Length)
                        {
                            error = "--render-splash needs a directory.";
                            return false;
                        }
                        options.RenderSplashDir = args[++i];
                        break;
                    case "--port":
                        int port;
                        if (i + 1 >= args.Length)
                        {
                            error = "--port needs a number.";
                            return false;
                        }
                        // The launcher's candidates are the ports from --port up to 8685 (SPEC 4.8).
                        if (!int.TryParse(args[++i], NumberStyles.None, CultureInfo.InvariantCulture, out port) ||
                            port < DefaultPort || port > LastPort)
                        {
                            error = "--port must be a number between " + DefaultPort + " and " + LastPort + ".";
                            return false;
                        }
                        options.Port = port;
                        break;
                    default:
                        error = "Unknown option: " + arg;
                        return false;
                }
            }
            if (options.SelfTest)
            {
                options.Port = SelfTestPort;
            }
            return true;
        }
    }

    /// <summary>An error whose message is written for the user (shown as-is in dialogs and reports).</summary>
    internal sealed class LauncherException : Exception
    {
        public LauncherException(string message) : base(message)
        {
        }

        public LauncherException(string message, Exception inner) : base(message, inner)
        {
        }
    }

    // ------------------------------------------------------------------------------------------------
    // Paths
    // ------------------------------------------------------------------------------------------------

    internal sealed class AppPaths
    {
        internal const string WslDistro = "Ubuntu";

        /// <summary>Repository root (the launcher lives in &lt;repo&gt;\launcher).</summary>
        public string RepoRoot { get; private set; }
        /// <summary>run-engine.sh as seen from inside WSL, e.g. /mnt/c/repos/VoxPop/engine/run-engine.sh.</summary>
        public string EngineScriptWsl { get; private set; }
        /// <summary>%LOCALAPPDATA%\VoxPop: launcher logs and the Chrome profile.</summary>
        public string DataDir { get; private set; }
        public string LogDir { get; private set; }
        public string ChromeProfileDir { get; private set; }
        /// <summary>&lt;Music&gt;\VoxPop, the library root the engine writes takes and exports into.</summary>
        public string LibraryDir { get; private set; }
        public string WslExe { get; private set; }
        public string NvidiaSmiExe { get; private set; }

        /// <summary>The default library as the engine's --default-library argument (forward slashes).</summary>
        public string LibraryArgument
        {
            get { return LibraryDir.Replace('\\', '/'); }
        }

        internal static AppPaths Resolve()
        {
            var p = new AppPaths();
            string exeDir = Path.GetDirectoryName(Assembly.GetEntryAssembly().Location);
            string repo = Path.GetDirectoryName(exeDir);
            if (repo == null || !File.Exists(Path.Combine(repo, "engine", "run-engine.sh")))
            {
                throw new LauncherException(
                    "VoxPop.exe must stay in the launcher folder of the VoxPop repository, but " +
                    "engine\\run-engine.sh was not found next to it (looked in " + (repo ?? exeDir) + ").");
            }
            p.RepoRoot = repo;
            p.EngineScriptWsl = ToWslPath(Path.Combine(repo, "engine", "run-engine.sh"));

            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            if (string.IsNullOrEmpty(local))
            {
                throw new LauncherException("Windows did not report a Local AppData folder for this user.");
            }
            p.DataDir = Path.Combine(local, "VoxPop");
            p.LogDir = Path.Combine(p.DataDir, "logs");
            p.ChromeProfileDir = Path.Combine(p.DataDir, "chrome-profile");

            string music = Environment.GetFolderPath(Environment.SpecialFolder.MyMusic);
            if (string.IsNullOrEmpty(music))
            {
                throw new LauncherException(
                    "Windows did not report a Music folder for this user; VoxPop keeps its library in " +
                    "<Music>\\VoxPop.");
            }
            p.LibraryDir = Path.Combine(music, "VoxPop");

            // Every path must be on a local drive letter (SPEC 4.8): ToWslPath refuses UNC and device paths.
            ToWslPath(p.DataDir);
            ToWslPath(p.LibraryDir);

            // wsl.exe and nvidia-smi.exe only exist in the 64-bit System32. A 32-bit process would be
            // redirected to SysWOW64 and must go through the Sysnative alias instead.
            string windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            string system = Path.Combine(windows,
                Environment.Is64BitOperatingSystem && !Environment.Is64BitProcess ? "Sysnative" : "System32");
            p.WslExe = Path.Combine(system, "wsl.exe");
            p.NvidiaSmiExe = Path.Combine(system, "nvidia-smi.exe");
            return p;
        }

        /// <summary>C:\x\y -> /mnt/c/x/y (the DrvFs mount WSL uses for Windows drives).</summary>
        internal static string ToWslPath(string windowsPath)
        {
            string full = Path.GetFullPath(windowsPath);
            if (full.Length < 3 || !char.IsLetter(full[0]) || full[1] != ':' || full[2] != '\\')
            {
                throw new LauncherException(
                    "VoxPop must live on a local drive (C:\\...) so WSL can reach it, not in " + full + ".");
            }
            string rest = full.Substring(3).Replace('\\', '/').TrimEnd('/');
            string drive = "/mnt/" + char.ToLowerInvariant(full[0]);
            return rest.Length > 0 ? drive + "/" + rest : drive;
        }
    }

    // ------------------------------------------------------------------------------------------------
    // Logging
    // ------------------------------------------------------------------------------------------------

    /// <summary>The launcher log, %LOCALAPPDATA%\VoxPop\logs\launcher-&lt;date&gt;.log.</summary>
    internal static class Log
    {
        private const int KeepDays = 14;
        private static readonly object Gate = new object();
        private static StreamWriter writer;
        private static bool echoToConsole;
        private static bool writeFailed;

        internal static string FilePath { get; private set; }

        /// <summary>The UTC date the launcher started (yyyyMMdd): it names both logs for the whole run.</summary>
        internal static string DateStamp { get; private set; }

        /// <summary>An instant as SPEC 1.3 writes it: UTC, millisecond precision, a trailing Z.</summary>
        internal static string Instant()
        {
            return DateTime.UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'", CultureInfo.InvariantCulture);
        }

        /// <summary>Opens today's log for appending. Throws LauncherException when the folder is not writable.</summary>
        internal static void Open(string logDir, bool echo)
        {
            if (DateStamp == null)
            {
                DateStamp = DateTime.UtcNow.ToString("yyyyMMdd", CultureInfo.InvariantCulture);
            }
            string path = Path.Combine(logDir, "launcher-" + DateStamp + ".log");
            try
            {
                Directory.CreateDirectory(logDir);
                // FileShare.ReadWrite: the user (or "Open logs") can read it while we keep appending.
                var stream = new FileStream(path, FileMode.Append, FileAccess.Write, FileShare.ReadWrite | FileShare.Delete);
                lock (Gate)
                {
                    writer = new StreamWriter(stream, new UTF8Encoding(false));
                    writer.AutoFlush = true;
                    FilePath = path;
                    echoToConsole = echo;
                }
            }
            catch (IOException ex)
            {
                throw new LauncherException("Cannot write the launcher log " + path + ": " + ex.Message, ex);
            }
            catch (UnauthorizedAccessException ex)
            {
                throw new LauncherException("Cannot write the launcher log " + path + ": " + ex.Message, ex);
            }
            PruneOldLogs(logDir);
        }

        internal static void Info(string message)
        {
            Write("INFO", message);
        }

        internal static void Warn(string message)
        {
            Write("WARN", message);
        }

        internal static void Error(string message)
        {
            Write("ERROR", message);
        }

        /// <summary>A block (the self-test report) printed as-is on stdout and logged with a timestamp.</summary>
        internal static void Report(string text)
        {
            Console.Out.WriteLine(text);
            Write("INFO", "Self-test report:" + Environment.NewLine + text, false);
        }

        private static void Write(string level, string message)
        {
            Write(level, message, true);
        }

        private static void Write(string level, string message, bool echo)
        {
            string line = Instant() + " " + level + " launcher: " + message;
            lock (Gate)
            {
                if (echo && echoToConsole)
                {
                    Console.Out.WriteLine(line);
                }
                if (writer == null || writeFailed)
                {
                    return;
                }
                try
                {
                    writer.WriteLine(line);
                }
                catch (IOException ex)
                {
                    // Nowhere left to log to (disk full, volume gone): say so once on the debug channel
                    // (visible with DebugView) instead of throwing into whatever was being logged.
                    writeFailed = true;
                    Trace.WriteLine("VoxPop: launcher log disabled after a write failure: " + ex.Message);
                }
            }
        }

        /// <summary>Deletes launcher and engine logs older than two weeks.</summary>
        private static void PruneOldLogs(string logDir)
        {
            DateTime cutoff = DateTime.UtcNow.AddDays(-KeepDays);
            foreach (string file in Directory.GetFiles(logDir, "*.log"))
            {
                string name = Path.GetFileName(file);
                if (!name.StartsWith("launcher-", StringComparison.OrdinalIgnoreCase) &&
                    !name.StartsWith("engine-", StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                try
                {
                    if (File.GetLastWriteTimeUtc(file) < cutoff)
                    {
                        File.Delete(file);
                        Info("Deleted old log " + name);
                    }
                }
                catch (IOException ex)
                {
                    Warn("Could not delete old log " + name + ": " + ex.Message);
                }
                catch (UnauthorizedAccessException ex)
                {
                    Warn("Could not delete old log " + name + ": " + ex.Message);
                }
            }
        }
    }

    /// <summary>Console plumbing for --selftest in a /target:winexe process.</summary>
    internal static class ConsoleOutput
    {
        /// <summary>
        /// A winexe starts without a console. When the caller redirected stdout (a pipe or a file) Console
        /// already writes there; otherwise borrow the parent's console so a person running the self-test from
        /// cmd or PowerShell sees the report.
        /// </summary>
        internal static void AttachToParentIfNeeded()
        {
            IntPtr handle = NativeMethods.GetStdHandle(NativeMethods.STD_OUTPUT_HANDLE);
            if (handle == IntPtr.Zero || handle == NativeMethods.InvalidHandleValue)
            {
                NativeMethods.AttachConsole(NativeMethods.ATTACH_PARENT_PROCESS);
            }
        }
    }

    // ------------------------------------------------------------------------------------------------
    // Small helpers
    // ------------------------------------------------------------------------------------------------

    internal static class Secrets
    {
        /// <summary>32 bytes from the OS CSPRNG as base64url without padding: 43 characters (SPEC 1.2.3).</summary>
        internal static string NewSecret()
        {
            var data = new byte[32];
            using (var rng = RandomNumberGenerator.Create())
            {
                rng.GetBytes(data);
            }
            return Convert.ToBase64String(data).TrimEnd('=').Replace('+', '-').Replace('/', '_');
        }

        /// <summary>
        /// The launch token the engine derives from the secret (SPEC 5.3.2): the first 16 bytes of
        /// HMAC-SHA256(key = secret, message = "voxpop-launch-token-v1"), base64url without padding.
        /// </summary>
        internal static string LaunchToken(string secret)
        {
            using (var hmac = new HMACSHA256(Encoding.UTF8.GetBytes(secret)))
            {
                byte[] full = hmac.ComputeHash(Encoding.UTF8.GetBytes("voxpop-launch-token-v1"));
                var head = new byte[16];
                Array.Copy(full, head, 16);
                return Convert.ToBase64String(head).TrimEnd('=').Replace('+', '-').Replace('/', '_');
            }
        }

        /// <summary>A random lowercase hex string of 2 * bytes characters from the OS CSPRNG.</summary>
        internal static string NewToken(int bytes)
        {
            var data = new byte[bytes];
            using (var rng = RandomNumberGenerator.Create())
            {
                rng.GetBytes(data);
            }
            var sb = new StringBuilder(bytes * 2);
            foreach (byte b in data)
            {
                sb.Append(b.ToString("x2", CultureInfo.InvariantCulture));
            }
            return sb.ToString();
        }
    }

    internal static class CommandLine
    {
        /// <summary>
        /// Quotes one argument by the MSVC / CommandLineToArgvW rules that wsl.exe and chrome.exe use to split
        /// their command line (backslashes are literal unless they precede a double quote).
        /// </summary>
        internal static string Quote(string arg)
        {
            if (arg.Length > 0 && arg.IndexOfAny(new[] { ' ', '\t', '\n', '\v', '"' }) < 0)
            {
                return arg;
            }
            var sb = new StringBuilder("\"");
            int backslashes = 0;
            foreach (char c in arg)
            {
                if (c == '\\')
                {
                    backslashes++;
                    continue;
                }
                if (c == '"')
                {
                    sb.Append('\\', backslashes * 2 + 1);
                }
                else
                {
                    sb.Append('\\', backslashes);
                }
                sb.Append(c);
                backslashes = 0;
            }
            sb.Append('\\', backslashes * 2);
            sb.Append('"');
            return sb.ToString();
        }

        internal static string Join(IEnumerable<string> args)
        {
            return string.Join(" ", args.Select(Quote));
        }
    }

    /// <summary>JSON via JavaScriptSerializer (System.Web.Extensions), with typed, validating accessors.</summary>
    internal static class Json
    {
        internal static string Serialize(object value)
        {
            return new JavaScriptSerializer().Serialize(value);
        }

        /// <summary>Parses a JSON object. Throws FormatException for anything else.</summary>
        internal static Dictionary<string, object> ParseObject(string text)
        {
            object parsed;
            try
            {
                parsed = new JavaScriptSerializer().DeserializeObject(text);
            }
            catch (ArgumentException ex)
            {
                throw new FormatException("invalid JSON (" + ex.Message + ")", ex);
            }
            catch (InvalidOperationException ex)
            {
                throw new FormatException("invalid JSON (" + ex.Message + ")", ex);
            }
            var dict = parsed as Dictionary<string, object>;
            if (dict == null)
            {
                throw new FormatException("expected a JSON object");
            }
            return dict;
        }

        private static object Require(Dictionary<string, object> d, string key)
        {
            object value;
            if (!d.TryGetValue(key, out value))
            {
                throw new FormatException("missing field '" + key + "'");
            }
            return value;
        }

        internal static Dictionary<string, object> GetObject(Dictionary<string, object> d, string key)
        {
            var value = Require(d, key) as Dictionary<string, object>;
            if (value == null)
            {
                throw new FormatException("field '" + key + "' is not an object");
            }
            return value;
        }

        internal static double GetDouble(Dictionary<string, object> d, string key)
        {
            object value = Require(d, key);
            if (value is int || value is long || value is decimal || value is double)
            {
                return Convert.ToDouble(value, CultureInfo.InvariantCulture);
            }
            throw new FormatException("field '" + key + "' is not a number");
        }

        internal static int GetInt(Dictionary<string, object> d, string key)
        {
            double value = GetDouble(d, key);
            if (value != Math.Floor(value) || value < int.MinValue || value > int.MaxValue)
            {
                throw new FormatException("field '" + key + "' is not an integer");
            }
            return (int)value;
        }

        internal static bool GetBool(Dictionary<string, object> d, string key)
        {
            object value = Require(d, key);
            if (!(value is bool))
            {
                throw new FormatException("field '" + key + "' is not true/false");
            }
            return (bool)value;
        }

        /// <summary>A string field; null when the field is JSON null.</summary>
        internal static string GetString(Dictionary<string, object> d, string key)
        {
            object value = Require(d, key);
            if (value != null && !(value is string))
            {
                throw new FormatException("field '" + key + "' is not a string");
            }
            return (string)value;
        }

        /// <summary>The string field if present, else null (for optional details such as error messages).</summary>
        internal static string TryGetString(Dictionary<string, object> d, string key)
        {
            object value;
            return d.TryGetValue(key, out value) ? value as string : null;
        }

        internal static string[] GetStringArray(Dictionary<string, object> d, string key)
        {
            var items = Require(d, key) as object[];
            if (items == null)
            {
                throw new FormatException("field '" + key + "' is not a list");
            }
            var result = new string[items.Length];
            for (int i = 0; i < items.Length; i++)
            {
                result[i] = items[i] as string;
                if (result[i] == null)
                {
                    throw new FormatException("field '" + key + "' must only contain strings");
                }
            }
            return result;
        }
    }

    internal static class TaskUtil
    {
        /// <summary>For tasks nobody awaits: a failure is logged instead of vanishing as an unobserved exception.</summary>
        internal static void LogFailures(Task task, string what)
        {
            task.ContinueWith(t => Log.Error(what + " failed: " + t.Exception), TaskContinuationOptions.OnlyOnFaulted);
        }
    }

    internal static class TextUtil
    {
        /// <summary>Shortens text to at most max characters (NotifyIcon and balloon fields have hard limits).</summary>
        internal static string Clamp(string text, int max)
        {
            if (text.Length <= max)
            {
                return text;
            }
            return text.Substring(0, max - 1) + "\u2026";
        }

        internal static string Plural(int count, string singular, string plural)
        {
            return count.ToString(CultureInfo.CurrentCulture) + " " + (count == 1 ? singular : plural);
        }

        internal static string Gb(double megabytes)
        {
            return (megabytes / 1024.0).ToString("0.0", CultureInfo.CurrentCulture) + " GB";
        }
    }
    // ------------------------------------------------------------------------------------------------
    // Win32 interop
    // ------------------------------------------------------------------------------------------------

    internal static class NativeMethods
    {
        internal const int ASFW_ANY = -1;
        internal const int ATTACH_PARENT_PROCESS = -1;
        internal const int STD_OUTPUT_HANDLE = -11;
        internal static readonly IntPtr InvalidHandleValue = new IntPtr(-1);
        internal const uint ES_CONTINUOUS = 0x80000000;
        internal const uint ES_SYSTEM_REQUIRED = 0x00000001;
        internal const int SW_RESTORE = 9;
        internal const uint JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000;
        internal const int JobObjectExtendedLimitInformation = 9;
        internal const int HANDLE_FLAG_INHERIT = 0x00000001;
        internal const uint CREATE_SUSPENDED = 0x00000004;
        internal const uint CREATE_UNICODE_ENVIRONMENT = 0x00000400;
        internal const uint CREATE_NO_WINDOW = 0x08000000;
        internal const int STARTF_USESTDHANDLES = 0x00000100;

        [StructLayout(LayoutKind.Sequential)]
        internal struct JOBOBJECT_BASIC_LIMIT_INFORMATION
        {
            public long PerProcessUserTimeLimit;
            public long PerJobUserTimeLimit;
            public uint LimitFlags;
            public UIntPtr MinimumWorkingSetSize;
            public UIntPtr MaximumWorkingSetSize;
            public uint ActiveProcessLimit;
            public UIntPtr Affinity;
            public uint PriorityClass;
            public uint SchedulingClass;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct IO_COUNTERS
        {
            public ulong ReadOperationCount;
            public ulong WriteOperationCount;
            public ulong OtherOperationCount;
            public ulong ReadTransferCount;
            public ulong WriteTransferCount;
            public ulong OtherTransferCount;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        {
            public JOBOBJECT_BASIC_LIMIT_INFORMATION BasicLimitInformation;
            public IO_COUNTERS IoInfo;
            public UIntPtr ProcessMemoryLimit;
            public UIntPtr JobMemoryLimit;
            public UIntPtr PeakProcessMemoryUsed;
            public UIntPtr PeakJobMemoryUsed;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct MEMORYSTATUSEX
        {
            public uint dwLength;
            public uint dwMemoryLoad;
            public ulong ullTotalPhys;
            public ulong ullAvailPhys;
            public ulong ullTotalPageFile;
            public ulong ullAvailPageFile;
            public ulong ullTotalVirtual;
            public ulong ullAvailVirtual;
            public ulong ullAvailExtendedVirtual;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct SECURITY_ATTRIBUTES
        {
            public int nLength;
            public IntPtr lpSecurityDescriptor;
            [MarshalAs(UnmanagedType.Bool)]
            public bool bInheritHandle;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        internal struct STARTUPINFO
        {
            public int cb;
            public string lpReserved;
            public string lpDesktop;
            public string lpTitle;
            public int dwX;
            public int dwY;
            public int dwXSize;
            public int dwYSize;
            public int dwXCountChars;
            public int dwYCountChars;
            public int dwFillAttribute;
            public int dwFlags;
            public short wShowWindow;
            public short cbReserved2;
            public IntPtr lpReserved2;
            public IntPtr hStdInput;
            public IntPtr hStdOutput;
            public IntPtr hStdError;
        }

        [StructLayout(LayoutKind.Sequential)]
        internal struct PROCESS_INFORMATION
        {
            public IntPtr hProcess;
            public IntPtr hThread;
            public int dwProcessId;
            public int dwThreadId;
        }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        internal static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool SetInformationJobObject(IntPtr hJob, int infoClass,
            ref JOBOBJECT_EXTENDED_LIMIT_INFORMATION info, int cbInfoLength);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool CloseHandle(IntPtr handle);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool CreateProcess(string lpApplicationName, StringBuilder lpCommandLine,
            IntPtr lpProcessAttributes, IntPtr lpThreadAttributes, [MarshalAs(UnmanagedType.Bool)] bool bInheritHandles,
            uint dwCreationFlags, IntPtr lpEnvironment, string lpCurrentDirectory, ref STARTUPINFO lpStartupInfo,
            out PROCESS_INFORMATION lpProcessInformation);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool CreatePipe(out SafeFileHandle hReadPipe, out SafeFileHandle hWritePipe,
            ref SECURITY_ATTRIBUTES lpPipeAttributes, int nSize);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool SetHandleInformation(SafeHandle hObject, int dwMask, int dwFlags);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool SetHandleInformation(IntPtr hObject, int dwMask, int dwFlags);

        [DllImport("kernel32.dll", SetLastError = true)]
        internal static extern uint ResumeThread(IntPtr hThread);

        [DllImport("kernel32.dll")]
        internal static extern uint SetThreadExecutionState(uint esFlags);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool GlobalMemoryStatusEx(ref MEMORYSTATUSEX buffer);

        [DllImport("kernel32.dll")]
        internal static extern IntPtr GetStdHandle(int nStdHandle);

        [DllImport("kernel32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool AttachConsole(int dwProcessId);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool SetProcessDPIAware();

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool AllowSetForegroundWindow(int dwProcessId);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool SetForegroundWindow(IntPtr hWnd);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [DllImport("user32.dll")]
        [return: MarshalAs(UnmanagedType.Bool)]
        internal static extern bool IsIconic(IntPtr hWnd);
    }

    /// <summary>
    /// A Job Object with KILL_ON_JOB_CLOSE: every process in it dies when the handle closes, including when
    /// this launcher crashes or ends abnormally (Windows closes the handle then), so wsl.exe can never be orphaned.
    /// </summary>
    internal sealed class JobObject : IDisposable
    {
        private IntPtr handle;

        public JobObject()
        {
            handle = NativeMethods.CreateJobObject(IntPtr.Zero, null);
            if (handle == IntPtr.Zero)
            {
                throw new Win32Exception(Marshal.GetLastWin32Error(), "CreateJobObject failed");
            }
            var info = new NativeMethods.JOBOBJECT_EXTENDED_LIMIT_INFORMATION();
            info.BasicLimitInformation.LimitFlags = NativeMethods.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            if (!NativeMethods.SetInformationJobObject(handle, NativeMethods.JobObjectExtendedLimitInformation, ref info,
                    Marshal.SizeOf(typeof(NativeMethods.JOBOBJECT_EXTENDED_LIMIT_INFORMATION))))
            {
                int error = Marshal.GetLastWin32Error();
                NativeMethods.CloseHandle(handle);
                handle = IntPtr.Zero;
                throw new Win32Exception(error, "SetInformationJobObject(KILL_ON_JOB_CLOSE) failed");
            }
        }

        public void Assign(IntPtr processHandle)
        {
            if (!NativeMethods.AssignProcessToJobObject(handle, processHandle))
            {
                throw new Win32Exception(Marshal.GetLastWin32Error(), "AssignProcessToJobObject failed");
            }
        }

        /// <summary>Closes the job, which terminates every process still in it.</summary>
        public void Dispose()
        {
            IntPtr h = Interlocked.Exchange(ref handle, IntPtr.Zero);
            if (h != IntPtr.Zero)
            {
                NativeMethods.CloseHandle(h);
            }
        }
    }

    // ------------------------------------------------------------------------------------------------
    // The engine process
    // ------------------------------------------------------------------------------------------------

    /// <summary>What the engine reported in its VP_READY line (SPEC 4.4).</summary>
    internal sealed class EngineInfo
    {
        public int Port { get; private set; }
        public int Pid { get; private set; }
        public string[] Ips { get; private set; }
        public string Version { get; private set; }
        /// <summary>The API versions served, e.g. "1.0".</summary>
        public string[] Api { get; private set; }
        public bool Fake { get; private set; }
        public bool DevNoAuth { get; private set; }
        public string Home { get; private set; }
        public string Models { get; private set; }
        public string LeaseDir { get; private set; }
        public string Library { get; private set; }
        /// <summary>The library as a Windows path, or null when it is not on a Windows drive (SPEC 4.8).</summary>
        public string LibraryWin { get; private set; }
        /// <summary>Per-start value that /api/health must repeat; never logged.</summary>
        public string HealthToken { get; private set; }

        /// <summary>Parses the JSON after "VP_READY ". Throws FormatException.</summary>
        internal static EngineInfo Parse(string json)
        {
            Dictionary<string, object> d = Json.ParseObject(json);
            var info = new EngineInfo();
            info.Port = Json.GetInt(d, "port");
            info.Pid = Json.GetInt(d, "pid");
            info.Ips = Json.GetStringArray(d, "ips");
            info.Version = Json.GetString(d, "version") ?? "?";
            info.Api = Json.GetStringArray(d, "api");
            info.Fake = Json.GetBool(d, "fake");
            info.DevNoAuth = Json.GetBool(d, "dev_no_auth");
            info.Home = Json.TryGetString(d, "home");
            info.Models = Json.TryGetString(d, "models");
            info.LeaseDir = Json.TryGetString(d, "lease_dir");
            info.Library = Json.TryGetString(d, "library");
            info.LibraryWin = Json.TryGetString(d, "library_win");
            info.HealthToken = Json.TryGetString(d, "health_token");
            if (info.Port < 1 || info.Port > 65535)
            {
                throw new FormatException("port " + info.Port + " is out of range");
            }
            return info;
        }

        /// <summary>
        /// SPEC 4.8 step 6: what VP_READY must say. Returns null when it is right, else what is wrong.
        /// root is the throwaway root in fake and self-test modes, else null.
        /// </summary>
        internal string Check(bool fakeAsked, FakeRoot root, IList<int> candidates)
        {
            var problems = new List<string>();
            if (Fake != fakeAsked)
            {
                problems.Add("fake is " + Json.Serialize(Fake) + ", asked " + Json.Serialize(fakeAsked));
            }
            if (DevNoAuth)
            {
                problems.Add("dev_no_auth is true");
            }
            if (!Api.Any(v => v.StartsWith("1.", StringComparison.Ordinal)))
            {
                problems.Add("api [" + string.Join(", ", Api) + "] has no 1.x version");
            }
            if (!candidates.Contains(Port))
            {
                problems.Add("port " + Port + " is not one of the candidates [" + string.Join(", ", candidates) + "]");
            }
            if (root != null)
            {
                Mismatch(problems, "home", Home, root.Home);
                Mismatch(problems, "library", Library, root.Library);
                Mismatch(problems, "lease_dir", LeaseDir, root.Lease);
                Mismatch(problems, "models", Models, root.Models);
            }
            return problems.Count == 0 ? null : string.Join("; ", problems);
        }

        private static void Mismatch(List<string> problems, string name, string actual, string expected)
        {
            if (!string.Equals(actual, expected, StringComparison.Ordinal))
            {
                problems.Add(name + " is " + (actual ?? "null") + ", expected " + expected);
            }
        }
    }

    /// <summary>
    /// The throwaway root of --fake and --selftest: /tmp/vp-&lt;purpose&gt;-&lt;8 hex&gt;/ in WSL, with home/, library/,
    /// lease/ and models/ inside (SPEC 1.8.9). The real app home, library, lease and model cache are never named.
    /// </summary>
    internal sealed class FakeRoot
    {
        private static readonly System.Text.RegularExpressions.Regex Safe =
            new System.Text.RegularExpressions.Regex("^/tmp/vp-(launcher-fake|selftest)-[0-9a-f]{8}$");

        private FakeRoot(string path)
        {
            Path = path;
        }

        public string Path { get; private set; }
        public string Home { get { return Path + "/home"; } }
        public string Library { get { return Path + "/library"; } }
        public string Lease { get { return Path + "/lease"; } }
        public string Models { get { return Path + "/models"; } }

        /// <summary>Makes the root and its four folders inside WSL. Throws LauncherException on failure.</summary>
        internal static FakeRoot Create(AppPaths paths, string purpose)
        {
            var root = new FakeRoot("/tmp/vp-" + purpose + "-" + Secrets.NewToken(4));
            string output;
            int code = WslTools.Run(paths,
                new List<string> { "/bin/mkdir", "-p", root.Home, root.Library, root.Lease, root.Models },
                TimeSpan.FromSeconds(30), out output);
            if (code != 0)
            {
                throw new LauncherException("Could not make the throwaway root " + root.Path + " in WSL: " + output);
            }
            return root;
        }

        /// <summary>Removes the root (only a path of the exact /tmp/vp-... shape). Returns null, or what went wrong.</summary>
        internal string Remove(AppPaths paths)
        {
            if (!Safe.IsMatch(Path))
            {
                return "refusing to remove " + Path;
            }
            try
            {
                string output;
                int code = WslTools.Run(paths, new List<string> { "/bin/rm", "-rf", "--", Path }, TimeSpan.FromSeconds(30), out output);
                return code == 0 ? null : "rm -rf " + Path + " exited " + code + ": " + output;
            }
            catch (LauncherException ex)
            {
                return ex.Message;
            }
        }
    }

    /// <summary>SPEC 4.8 step 2: which engine ports Windows can offer. Reads the listener table; never connects.</summary>
    internal static class PortCheck
    {
        /// <summary>
        /// The ports from first to 8685 with no listener on 127.0.0.1, 0.0.0.0 or [::]. busy receives one line
        /// per taken port naming its listener(s).
        /// </summary>
        internal static List<int> Candidates(int first, List<string> busy)
        {
            IPEndPoint[] listeners = IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners();
            return Candidates(first, listeners, busy);
        }

        internal static List<int> Candidates(int first, IEnumerable<IPEndPoint> listeners, List<string> busy)
        {
            var free = new List<int>();
            for (int port = first; port <= LauncherOptions.LastPort; port++)
            {
                List<string> on = listeners
                    .Where(l => l.Port == port && (IPAddress.IsLoopback(l.Address) || l.Address.Equals(IPAddress.Any) ||
                                                   l.Address.Equals(IPAddress.IPv6Any)))
                    .Select(l => l.ToString()).Distinct().ToList();
                if (on.Count == 0)
                {
                    free.Add(port);
                }
                else
                {
                    busy.Add("port " + port + ": listener on " + string.Join(", ", on));
                }
            }
            return free;
        }
    }

    /// <summary>
    /// The engine could not be started. Message is written for the user: the first sentence is chosen by Code
    /// (SPEC 4.8's table), then the detail. Tail is the last engine output.
    /// </summary>
    internal sealed class EngineStartException : Exception
    {
        public EngineStartException(string message, string[] tail) : base(message)
        {
            Tail = tail ?? new string[0];
        }

        public EngineStartException(string message, string[] tail, Exception inner) : base(message, inner)
        {
            Tail = tail ?? new string[0];
        }

        /// <summary>A failure with a cause: code is a VP_ERROR code or one of the launcher's own (see StartFailure).</summary>
        public EngineStartException(string code, string detail, string[] tail) : base(StartFailure.Compose(code, detail))
        {
            Code = code;
            Tail = tail ?? new string[0];
        }

        public string Code { get; private set; }
        public string[] Tail { get; private set; }
    }

    /// <summary>SPEC 4.8's start-failure table: the first sentence of the "VoxPop could not start" dialog.</summary>
    internal static class StartFailure
    {
        /// <summary>The launcher's own causes (the others are the engine's VP_ERROR codes).</summary>
        internal const string NoPort = "no_port";
        internal const string NoProgress = "no_progress";
        internal const string Unreachable = "unreachable";

        internal static string Sentence(string code)
        {
            switch (code)
            {
                case "no_env":
                case "env_mismatch":
                    return "VoxPop's engine environment is missing or out of date. Inside WSL, run: " +
                           "bash /mnt/c/repos/VoxPop/setup/setup-engine.sh control";
                case "engine_running":
                    return "A previous VoxPop engine is still finishing GPU work in WSL. Retry when it has stopped. " +
                           "If it's stuck, restart WSL yourself: VoxPop never does.";
                case "port_in_use":
                case NoPort:
                    return "Every VoxPop port (8680\u20138685) is in use.";
                case "db":
                    return "VoxPop's database couldn't be opened.";
                case "library":
                    return "VoxPop's library folder can't be used.";
                case NoProgress:
                    return "The engine stopped reporting progress while starting.";
                case Unreachable:
                    return "Windows can't reach the engine at 127.0.0.1.";
                default:
                    return "The engine failed to start.";
            }
        }

        internal static string Compose(string code, string detail)
        {
            if (code == Unreachable)
            {
                // The caller writes the whole sentence: it names the real port ("...at 127.0.0.1:8680.").
                return detail;
            }
            string first = Sentence(code);
            bool complete = code == "no_env" || code == "env_mismatch" || code == "engine_running";
            return string.IsNullOrEmpty(detail) || complete ? first : first + " " + detail;
        }
    }

    internal static class EngineCommand
    {
        /// <summary>
        /// The wsl.exe arguments that run run-engine.sh with the launcher protocol switched on (SPEC 4.8 step 4).
        /// ports are the candidates (several = --ports A,B,..); a single exact port (the self-test's) uses --port.
        /// root is the throwaway root in fake and self-test modes, else null.
        /// </summary>
        internal static List<string> Arguments(AppPaths paths, IList<int> ports, bool exactPort, FakeRoot root)
        {
            var args = new List<string> { "-d", AppPaths.WslDistro, "--exec", "/bin/bash", paths.EngineScriptWsl };
            if (exactPort)
            {
                args.Add("--port");
                args.Add(ports[0].ToString(CultureInfo.InvariantCulture));
            }
            else
            {
                args.Add("--ports");
                args.Add(string.Join(",", ports.Select(p => p.ToString(CultureInfo.InvariantCulture))));
            }
            args.Add("--launcher-stdin");
            args.Add("--bind-wsl-ip");
            args.Add("--default-library");
            args.Add(paths.LibraryArgument);
            if (root != null)
            {
                args.Add("--fake");
                args.Add("--home");
                args.Add(root.Home);
                args.Add("--library");
                args.Add(root.Library);
            }
            return args;
        }

        /// <summary>
        /// The child's environment block: the launcher's own, plus WSL_UTF8=1 and WSLENV set to exactly the
        /// variables passed on (SPEC 4.8). Whatever WSLENV the owner has never reaches WSL.
        /// </summary>
        internal static SortedDictionary<string, string> Environment(FakeRoot root)
        {
            var env = new SortedDictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (System.Collections.DictionaryEntry e in System.Environment.GetEnvironmentVariables())
            {
                env[(string)e.Key] = (string)e.Value;
            }
            env["WSL_UTF8"] = "1";
            if (root == null)
            {
                env["WSLENV"] = "";
            }
            else
            {
                env["WSLENV"] = "VOXPOP_GPU_LEASE_DIR/u:VOXPOP_MODELS/u";
                env["VOXPOP_GPU_LEASE_DIR"] = root.Lease;
                env["VOXPOP_MODELS"] = root.Models;
            }
            return env;
        }
    }

    /// <summary>
    /// wsl.exe running the engine. It is created suspended and put into a kill-on-close Job Object before it
    /// runs a single instruction; it gets pipes made here (our ends are not inheritable, so closing our stdin
    /// end really delivers EOF to the engine, and no encoding preamble can sneak in front of the secret); both
    /// output streams are copied to engine-&lt;date&gt;.log while VP_READY / VP_ERROR / VP_EXIT are parsed.
    /// </summary>
    /// <summary>One host the engine reports as hung (VP_STOPPING "hung" list).</summary>
    internal sealed class HungHost
    {
        public string Host { get; set; }
        public string Since { get; set; }
        public double BoundSeconds { get; set; }
    }

    /// <summary>The latest VP_STOPPING line (SPEC 4.7), with the time the launcher received it.</summary>
    internal sealed class StoppingState
    {
        public StoppingState()
        {
            Hung = new List<HungHost>();
        }

        public string Phase { get; set; }
        /// <summary>When the engine expects the current wait to end (UTC), or null.</summary>
        public DateTime? DeadlineAt { get; set; }
        /// <summary>The label of the first GPU section in flight, or null.</summary>
        public string Label { get; set; }
        public List<HungHost> Hung { get; private set; }
        public DateTime ReceivedAt { get; set; }

        internal static DateTime? ParseInstant(object value)
        {
            string text = value as string;
            DateTime parsed;
            if (text != null && DateTime.TryParse(text, CultureInfo.InvariantCulture,
                    DateTimeStyles.AdjustToUniversal | DateTimeStyles.AssumeUniversal, out parsed))
            {
                return parsed;
            }
            return null;
        }

        /// <summary>Parses the JSON after "VP_STOPPING ". Throws FormatException.</summary>
        internal static StoppingState Parse(string json)
        {
            Dictionary<string, object> d = Json.ParseObject(json);
            var state = new StoppingState();
            state.Phase = Json.TryGetString(d, "phase") ?? "";
            object deadline;
            if (d.TryGetValue("deadline_at", out deadline))
            {
                state.DeadlineAt = ParseInstant(deadline);
            }
            object sections;
            if (d.TryGetValue("sections", out sections))
            {
                var list = sections as object[];
                if (list != null && list.Length > 0)
                {
                    var first = list[0] as Dictionary<string, object>;
                    if (first != null)
                    {
                        state.Label = Json.TryGetString(first, "label");
                    }
                }
            }
            object hung;
            if (d.TryGetValue("hung", out hung))
            {
                var list = hung as object[];
                if (list != null)
                {
                    foreach (object item in list)
                    {
                        var entry = item as Dictionary<string, object>;
                        string host = entry == null ? null : Json.TryGetString(entry, "host");
                        if (host == null)
                        {
                            continue;
                        }
                        var h = new HungHost();
                        h.Host = host;
                        h.Since = Json.TryGetString(entry, "since") ?? "";
                        object bound;
                        double seconds;
                        if (entry.TryGetValue("bound_s", out bound) && bound != null &&
                            double.TryParse(Convert.ToString(bound, CultureInfo.InvariantCulture), NumberStyles.Float,
                                CultureInfo.InvariantCulture, out seconds))
                        {
                            h.BoundSeconds = seconds;
                        }
                        state.Hung.Add(h);
                    }
                }
            }
            state.ReceivedAt = DateTime.UtcNow;
            return state;
        }
    }

    internal sealed class EngineProcess : IDisposable
    {
        private const int TailLines = 60;
        private readonly object gate = new object();
        private readonly Queue<string> tail = new Queue<string>();
        private readonly TaskCompletionSource<EngineInfo> ready = new TaskCompletionSource<EngineInfo>();
        private readonly JobObject job;
        private readonly Process process;
        private readonly Stream stdin;
        private readonly Thread stdoutPump;
        private readonly Thread stderrPump;
        private StreamWriter engineLog;
        private bool stdinClosed;
        private string exitReason;
        private bool exitWedged;
        private StoppingState stopping;
        private int exitHandled;
        private readonly Stopwatch sinceProgress = Stopwatch.StartNew();
        private Action<string, string> onStarting;

        /// <summary>Raised once, on a thread-pool thread, after wsl.exe has exited and its output is drained.</summary>
        public event EventHandler Exited;

        private EngineProcess(JobObject job, Process process, Stream stdin, Stream stdout, Stream stderr, StreamWriter engineLog,
                              Action<string, string> starting)
        {
            onStarting = starting;
            this.job = job;
            this.process = process;
            this.stdin = stdin;
            this.engineLog = engineLog;
            stdoutPump = StartPump(stdout, "out");
            stderrPump = StartPump(stderr, "err");
            // Subscribe before enabling events: if wsl.exe is already gone, .NET raises Exited right away.
            process.Exited += OnProcessExited;
            process.EnableRaisingEvents = true;
        }

        /// <summary>Completes with VP_READY, or fails with EngineStartException (VP_ERROR, early exit, bad line).</summary>
        public Task<EngineInfo> Ready
        {
            get { return ready.Task; }
        }

        public bool HasExited
        {
            get { return process.HasExited; }
        }

        /// <summary>wsl.exe's exit code (the engine's own exit code); only valid once HasExited is true.</summary>
        public int ExitCode
        {
            get { return process.ExitCode; }
        }

        /// <summary>The reason from the engine's VP_EXIT line, or null if it never printed one.</summary>
        public string ExitReason
        {
            get
            {
                lock (gate)
                {
                    return exitReason;
                }
            }
        }

        /// <summary>True when the engine's VP_EXIT line said the GPU was left wedged (a WSL restart is needed).</summary>
        public bool Wedged
        {
            get
            {
                lock (gate)
                {
                    return exitWedged;
                }
            }
        }

        /// <summary>The latest VP_STOPPING line, or null if none has arrived.</summary>
        public StoppingState Stopping
        {
            get
            {
                lock (gate)
                {
                    return stopping;
                }
            }
        }

        /// <summary>Time since the engine last showed progress: the start, or the latest VP_STARTING line.</summary>
        public TimeSpan SinceProgress
        {
            get { return sinceProgress.Elapsed; }
        }

        /// <summary>
        /// Starts wsl.exe with the given arguments and environment and writes the secret as the first stdin line.
        /// starting receives (step, message) of each VP_STARTING line, on a pump thread.
        /// </summary>
        internal static EngineProcess Start(string wslExe, IList<string> arguments, string workingDirectory, string secret,
                                            string logDir, IDictionary<string, string> environment, Action<string, string> starting)
        {
            if (!File.Exists(wslExe))
            {
                throw new EngineStartException(
                    "WSL is not installed: " + wslExe + " was not found. VoxPop's engine runs in WSL (Ubuntu).", null);
            }
            string commandLine = CommandLine.Quote(wslExe) + " " + CommandLine.Join(arguments);
            StreamWriter log = OpenEngineLog(logDir);
            log.WriteLine(Log.Instant() + " INFO launcher: " + commandLine);

            // The environment block is made here (WSL_UTF8=1 so wsl.exe's own messages are UTF-8, and the exact
            // WSLENV), not inherited: see EngineCommand.Environment.
            IntPtr envBlock = IntPtr.Zero;

            JobObject job = null;
            SafeFileHandle inRead = null, inWrite = null, outRead = null, outWrite = null, errRead = null, errWrite = null;
            Process process = null;
            EngineProcess engine;
            try
            {
                envBlock = EnvironmentBlock(environment);
                job = new JobObject();
                CreatePipe(out inRead, out inWrite, true);
                CreatePipe(out outRead, out outWrite, false);
                CreatePipe(out errRead, out errWrite, false);

                var si = new NativeMethods.STARTUPINFO();
                si.cb = Marshal.SizeOf(typeof(NativeMethods.STARTUPINFO));
                si.dwFlags = NativeMethods.STARTF_USESTDHANDLES;
                si.hStdInput = inRead.DangerousGetHandle();
                si.hStdOutput = outWrite.DangerousGetHandle();
                si.hStdError = errWrite.DangerousGetHandle();

                NativeMethods.PROCESS_INFORMATION pi;
                if (!NativeMethods.CreateProcess(wslExe, new StringBuilder(commandLine), IntPtr.Zero, IntPtr.Zero, true,
                        NativeMethods.CREATE_SUSPENDED | NativeMethods.CREATE_NO_WINDOW | NativeMethods.CREATE_UNICODE_ENVIRONMENT,
                        envBlock, workingDirectory,
                        ref si, out pi))
                {
                    throw new Win32Exception(Marshal.GetLastWin32Error(), "CreateProcess(" + wslExe + ") failed");
                }
                try
                {
                    // Into the job before it runs, so nothing it starts can escape the kill-on-close guarantee.
                    job.Assign(pi.hProcess);
                    // Safe while suspended: the process cannot exit (and its id cannot be reused) yet. Opening
                    // our own handle now keeps the exit code readable however quickly it exits later.
                    process = Process.GetProcessById(pi.dwProcessId);
                    if (process.Handle == IntPtr.Zero)
                    {
                        throw new Win32Exception("Could not open a handle to wsl.exe");
                    }
                    if (NativeMethods.ResumeThread(pi.hThread) == uint.MaxValue)
                    {
                        throw new Win32Exception(Marshal.GetLastWin32Error(), "ResumeThread failed");
                    }
                }
                catch
                {
                    // No kill (SPEC 3.3): if the job holds it, the job's disposal in the caller ends it; a wsl.exe that
                    // never entered the job and never ran has started nothing in WSL and is left suspended.
                    throw;
                }
                finally
                {
                    NativeMethods.CloseHandle(pi.hThread);
                    NativeMethods.CloseHandle(pi.hProcess);
                }

                // The child holds its own copies now. Ours must go, or our reads would never see EOF after it
                // exits.
                inRead.Dispose();
                outWrite.Dispose();
                errWrite.Dispose();

                engine = new EngineProcess(job, process, new FileStream(inWrite, FileAccess.Write, 1, false),
                    new FileStream(outRead, FileAccess.Read, 4096, false), new FileStream(errRead, FileAccess.Read, 4096, false),
                    log, starting);
            }
            catch (Exception ex)
            {
                if (process != null)
                {
                    process.Dispose();
                }
                foreach (SafeFileHandle h in new[] { inRead, inWrite, outRead, outWrite, errRead, errWrite })
                {
                    if (h != null)
                    {
                        h.Dispose();
                    }
                }
                if (job != null)
                {
                    job.Dispose(); // ends wsl.exe if it got as far as running
                }
                log.WriteLine(Log.Instant() + " ERROR launcher: could not start wsl.exe: " + ex.Message);
                log.Dispose();
                if (ex is Win32Exception || ex is IOException || ex is InvalidOperationException || ex is ArgumentException)
                {
                    throw new EngineStartException("Could not start the engine: " + ex.Message, null, ex);
                }
                throw;
            }

            finally
            {
                if (envBlock != IntPtr.Zero)
                {
                    Marshal.FreeHGlobal(envBlock);
                }
            }

            engine.WriteSecret(secret);
            return engine;
        }

        /// <summary>A UTF-16 environment block (name=value, NUL-separated, double NUL at the end).</summary>
        private static IntPtr EnvironmentBlock(IDictionary<string, string> environment)
        {
            var sb = new StringBuilder();
            foreach (KeyValuePair<string, string> pair in environment)
            {
                sb.Append(pair.Key).Append('=').Append(pair.Value).Append('\0');
            }
            sb.Append('\0');
            return Marshal.StringToHGlobalUni(sb.ToString());
        }

        /// <summary>
        /// Writes the secret line. If wsl.exe died instantly the pipe is already broken: that is logged here and
        /// reported through Ready by the exit handler, which also has the reason wsl.exe printed.
        /// </summary>
        private void WriteSecret(string secret)
        {
            byte[] line = Encoding.ASCII.GetBytes(secret + "\n");
            try
            {
                stdin.Write(line, 0, line.Length);
                stdin.Flush();
            }
            catch (IOException ex)
            {
                AppendLog("---", "could not write the secret to the engine's stdin: " + ex.Message);
            }
        }

        private static void CreatePipe(out SafeFileHandle readEnd, out SafeFileHandle writeEnd, bool parentWrites)
        {
            var sa = new NativeMethods.SECURITY_ATTRIBUTES();
            sa.nLength = Marshal.SizeOf(typeof(NativeMethods.SECURITY_ATTRIBUTES));
            sa.bInheritHandle = true;
            if (!NativeMethods.CreatePipe(out readEnd, out writeEnd, ref sa, 0))
            {
                throw new Win32Exception(Marshal.GetLastWin32Error(), "CreatePipe failed");
            }
            // Only the child's end may be inherited. If wsl.exe inherited our stdin write end it would hold its
            // own stdin open forever and the lifeline EOF could never arrive.
            SafeFileHandle parentEnd = parentWrites ? writeEnd : readEnd;
            if (!NativeMethods.SetHandleInformation(parentEnd, NativeMethods.HANDLE_FLAG_INHERIT, 0))
            {
                throw new Win32Exception(Marshal.GetLastWin32Error(), "SetHandleInformation failed");
            }
        }

        private static StreamWriter OpenEngineLog(string logDir)
        {
            string path = Path.Combine(logDir, "engine-" + (Log.DateStamp ?? DateTime.UtcNow.ToString("yyyyMMdd", CultureInfo.InvariantCulture)) + ".log");
            try
            {
                Directory.CreateDirectory(logDir);
                var stream = new FileStream(path, FileMode.Append, FileAccess.Write, FileShare.ReadWrite | FileShare.Delete);
                var writer = new StreamWriter(stream, new UTF8Encoding(false));
                writer.AutoFlush = true;
                return writer;
            }
            catch (IOException ex)
            {
                throw new EngineStartException("Cannot write the engine log " + path + ": " + ex.Message, null, ex);
            }
            catch (UnauthorizedAccessException ex)
            {
                throw new EngineStartException("Cannot write the engine log " + path + ": " + ex.Message, null, ex);
            }
        }

        private static readonly System.Text.RegularExpressions.Regex HealthToken =
            new System.Text.RegularExpressions.Regex("(\"health_token\"\\s*:\\s*\")[^\"]*(\")");

        /// <summary>The engine's line for the log: the health_token value never reaches the file (SPEC 4.8).</summary>
        internal static string Redact(string line)
        {
            return HealthToken.Replace(line, "$1***$2");
        }

        private Thread StartPump(Stream stream, string tag)
        {
            var thread = new Thread(() => Pump(stream, tag));
            thread.IsBackground = true;
            thread.Name = "engine-std" + tag;
            thread.Start();
            return thread;
        }

        private void Pump(Stream stream, string tag)
        {
            try
            {
                using (var reader = new StreamReader(stream, new UTF8Encoding(false), false, 4096))
                {
                    string line;
                    while ((line = reader.ReadLine()) != null)
                    {
                        // Should wsl.exe ignore WSL_UTF8 (older WSL), its UTF-16 messages still read fine without
                        // the NUL bytes.
                        line = line.Replace("\0", "");
                        AppendLog(tag, line);
                        if (tag == "out")
                        {
                            HandleProtocolLine(line);
                        }
                    }
                }
            }
            catch (IOException ex)
            {
                AppendLog("---", "reading the engine's std" + tag + " failed: " + ex.Message);
            }
        }

        private void HandleProtocolLine(string line)
        {
            if (line.StartsWith("VP_READY ", StringComparison.Ordinal))
            {
                EngineInfo info;
                try
                {
                    info = EngineInfo.Parse(line.Substring(9));
                }
                catch (FormatException ex)
                {
                    ready.TrySetException(new EngineStartException("startup",
                        "The engine said it was ready, but its VP_READY line could not be read (" + ex.Message + ").",
                        Tail()));
                    return;
                }
                ready.TrySetResult(info);
            }
            else if (line.StartsWith("VP_STARTING ", StringComparison.Ordinal))
            {
                // Progress: restarts the 180 s inactivity clock and shows step and message on the splash.
                sinceProgress.Restart();
                try
                {
                    Dictionary<string, object> d = Json.ParseObject(line.Substring(12));
                    Action<string, string> handler = onStarting;
                    if (handler != null)
                    {
                        handler(Json.TryGetString(d, "step") ?? "", Json.TryGetString(d, "message"));
                    }
                }
                catch (FormatException)
                {
                    // A progress line that doesn't parse is still progress; it just has nothing to show.
                }
            }
            else if (line.StartsWith("VP_ERROR ", StringComparison.Ordinal))
            {
                string code = "unknown";
                string message = line.Substring(9);
                try
                {
                    Dictionary<string, object> d = Json.ParseObject(message);
                    code = Json.TryGetString(d, "code") ?? code;
                    message = Json.TryGetString(d, "message") ?? message;
                }
                catch (FormatException)
                {
                    // Not JSON after all: the raw text is still the best description of the failure, so it is
                    // shown as it is.
                }
                ready.TrySetException(new EngineStartException(code, message, Tail()));
            }
            else if (line.StartsWith("VP_STOPPING ", StringComparison.Ordinal))
            {
                try
                {
                    StoppingState state = StoppingState.Parse(line.Substring(12));
                    lock (gate)
                    {
                        stopping = state;
                    }
                }
                catch (FormatException ex)
                {
                    AppendLog("---", "a VP_STOPPING line could not be read: " + ex.Message);
                }
            }
            else if (line.StartsWith("VP_EXIT ", StringComparison.Ordinal))
            {
                string reason = line.Substring(8);
                try
                {
                    Dictionary<string, object> exitInfo = Json.ParseObject(reason);
                    reason = Json.TryGetString(exitInfo, "reason") ?? reason;
                    object wedged;
                    if (exitInfo.TryGetValue("wedged", out wedged) && wedged is bool && (bool)wedged)
                    {
                        lock (gate)
                        {
                            exitWedged = true;
                        }
                    }
                }
                catch (FormatException)
                {
                    // Keep the raw text as the reason; it is only reported, never acted on.
                }
                lock (gate)
                {
                    exitReason = reason;
                }
            }
        }

        private void OnProcessExited(object sender, EventArgs e)
        {
            if (Interlocked.Exchange(ref exitHandled, 1) != 0)
            {
                return;
            }
            // Let the pumps drain what the engine printed last; the reason for an early exit is usually there.
            stdoutPump.Join(TimeSpan.FromSeconds(3));
            stderrPump.Join(TimeSpan.FromSeconds(3));
            int code = process.ExitCode;
            AppendLog("---", "wsl.exe exited with code " + code);
            ready.TrySetException(new EngineStartException("exited",
                "The engine stopped before it was ready (exit code " + code + ").", Tail()));
            EventHandler handler = Exited;
            if (handler != null)
            {
                handler(this, EventArgs.Empty);
            }
        }

        private void AppendLog(string tag, string line)
        {
            line = Redact(line);
            lock (gate)
            {
                tail.Enqueue(line);
                while (tail.Count > TailLines)
                {
                    tail.Dequeue();
                }
                if (engineLog == null)
                {
                    return;
                }
                try
                {
                    engineLog.WriteLine(Log.Instant() + " " + (tag == "---" ? "WARN launcher" : "INFO engine.std" + (tag == "out" ? "out" : "err")) +
                                        ": " + Redact(line));
                }
                catch (IOException ex)
                {
                    engineLog = null;
                    Log.Warn("Engine log disabled after a write failure: " + ex.Message);
                }
            }
        }

        /// <summary>The last lines the engine printed (both streams), oldest first.</summary>
        public string[] Tail()
        {
            lock (gate)
            {
                return tail.ToArray();
            }
        }

        public Task<bool> WaitForExitAsync(TimeSpan timeout)
        {
            return Task.Run(() => process.WaitForExit((int)timeout.TotalMilliseconds));
        }

        /// <summary>Closes the lifeline: the engine treats stdin EOF as "shut down now".</summary>
        public void CloseStdin()
        {
            lock (gate)
            {
                if (stdinClosed)
                {
                    return;
                }
                stdinClosed = true;
            }
            try
            {
                stdin.Dispose();
            }
            catch (IOException ex)
            {
                // Closing a pipe whose reader is gone can report the broken pipe; the end is closed either way.
                AppendLog("---", "closing the engine's stdin reported: " + ex.Message);
            }
        }

        /// <summary>
        /// Closes the Job Object, which ends wsl.exe (a Windows process this launcher started) and nothing
        /// else: no Linux process is signalled (SPEC 3.3).
        /// </summary>
        public void CloseJob()
        {
            job.Dispose();
        }

        public void Dispose()
        {
            CloseStdin();
            job.Dispose();
            stdoutPump.Join(TimeSpan.FromSeconds(2));
            stderrPump.Join(TimeSpan.FromSeconds(2));
            lock (gate)
            {
                if (engineLog != null)
                {
                    engineLog.Dispose();
                    engineLog = null;
                }
            }
            process.Dispose();
        }
    }

    /// <summary>Short helper commands run inside the WSL distro.</summary>
    internal static class WslTools
    {
        /// <summary>
        /// Runs one command in the distro and returns its exit code, with stdout+stderr in output. Throws
        /// LauncherException when wsl.exe cannot be started or does not finish in time.
        /// </summary>
        internal static int Run(AppPaths paths, IList<string> command, TimeSpan timeout, out string output)
        {
            var args = new List<string> { "-d", AppPaths.WslDistro, "--exec" };
            args.AddRange(command);
            var psi = new ProcessStartInfo(paths.WslExe, CommandLine.Join(args));
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardInput = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            psi.StandardOutputEncoding = new UTF8Encoding(false);
            psi.StandardErrorEncoding = new UTF8Encoding(false);
            psi.EnvironmentVariables["WSL_UTF8"] = "1";
            psi.EnvironmentVariables["WSLENV"] = "";
            Process p;
            try
            {
                p = Process.Start(psi);
            }
            catch (Win32Exception ex)
            {
                throw new LauncherException("Could not run wsl.exe: " + ex.Message, ex);
            }
            using (p)
            {
                // These commands never read stdin; EOF keeps wsl.exe from waiting on (or grabbing) a console.
                p.StandardInput.Close();
                Task<string> stdout = p.StandardOutput.ReadToEndAsync();
                Task<string> stderr = p.StandardError.ReadToEndAsync();
                if (!p.WaitForExit((int)timeout.TotalMilliseconds))
                {
                    // Abandoned, never killed (SPEC 3.3): the helper ends by itself.
                    throw new LauncherException("wsl.exe did not finish within " + timeout.TotalSeconds + " s and was left to end: " +
                                                string.Join(" ", command));
                }
                p.WaitForExit(); // lets the asynchronous readers reach EOF
                output = (stdout.Result + stderr.Result).Replace("\0", "").Trim();
                return p.ExitCode;
            }
        }
    }

    internal static class ProcessUtil
    {
        internal static bool HasExitedSafe(Process p)
        {
            try
            {
                return p.HasExited;
            }
            catch (InvalidOperationException)
            {
                return true; // no process is associated any more
            }
            catch (Win32Exception)
            {
                return true; // the handle can no longer be queried: treat it as gone
            }
        }
    }
    // ------------------------------------------------------------------------------------------------
    // Talking to the engine
    // ------------------------------------------------------------------------------------------------

    internal static class Timeouts
    {
        /// <summary>
        /// How long the engine may stay silent before VP_READY; each VP_STARTING line restarts it, so a long
        /// sweep or migration that reports progress is never cut off (SPEC 4.8).
        /// </summary>
        internal static readonly TimeSpan EngineInactivity = TimeSpan.FromSeconds(180);
        /// <summary>How long WSL's localhost forwarding gets before the relay takes over.</summary>
        internal static readonly TimeSpan DirectHealth = TimeSpan.FromSeconds(5);
        internal static readonly TimeSpan RelayHealth = TimeSpan.FromSeconds(10);
        internal static readonly TimeSpan HealthProbe = TimeSpan.FromSeconds(2);
        internal static readonly TimeSpan Request = TimeSpan.FromSeconds(5);
        internal static readonly TimeSpan Status = TimeSpan.FromSeconds(4);
        /// <summary>Unloading waits for the worker to free the models and exit.</summary>
        internal static readonly TimeSpan Unload = TimeSpan.FromSeconds(30);
        /// <summary>SPEC 4.10 step 4 backstop: silence after the last deadline_at before the launcher asks.</summary>
        internal static readonly TimeSpan BackstopAfterDeadline = TimeSpan.FromSeconds(30);
        /// <summary>SPEC 4.10 step 4 backstop: silence after the shutdown request when no VP_STOPPING line came.</summary>
        internal static readonly TimeSpan BackstopNoLine = TimeSpan.FromSeconds(60);
    }

    /// <summary>A failed engine API call. Message is readable; Status is the HTTP status (0 = no response).</summary>
    internal sealed class EngineApiException : Exception
    {
        public EngineApiException(string message, int status) : base(message)
        {
            Status = status;
        }

        public EngineApiException(string message, int status, Exception inner) : base(message, inner)
        {
            Status = status;
        }

        public int Status { get; private set; }
    }

    /// <summary>
    /// The engine's HTTP API as the launcher sees it. Calls always go to http://127.0.0.1:&lt;port&gt; (through
    /// WSL's localhost forwarding or through our relay), because the engine only accepts that Host header.
    /// </summary>
    internal sealed class EngineApi : IDisposable
    {
        private readonly HttpClient http;
        private readonly string hostHeader;

        /// <summary>An API client for the engine listening on 127.0.0.1:port; secret null = no launcher header.</summary>
        public EngineApi(int port, string secret) : this(port, port, secret)
        {
        }

        /// <summary>
        /// Connects to connectPort but names enginePort in the Host header, which is how the self-test drives a
        /// request through a relay on a spare port.
        /// </summary>
        public EngineApi(int connectPort, int enginePort, string secret)
        {
            BaseUrl = "http://127.0.0.1:" + connectPort.ToString(CultureInfo.InvariantCulture);
            hostHeader = connectPort == enginePort ? null : "127.0.0.1:" + enginePort.ToString(CultureInfo.InvariantCulture);
            var handler = new HttpClientHandler();
            handler.UseProxy = false; // a system proxy must never see, or break, loopback calls
            handler.AllowAutoRedirect = false;
            handler.UseCookies = false;
            http = new HttpClient(handler);
            http.Timeout = Timeout.InfiniteTimeSpan; // every call carries its own deadline
            http.DefaultRequestHeaders.ExpectContinue = false;
            Secret = secret;
            if (secret != null)
            {
                http.DefaultRequestHeaders.Add("X-VP-Launcher", secret);
            }
        }

        public string BaseUrl { get; private set; }

        /// <summary>The launcher secret this client sends, or null. Read only by the self-test's log scan.</summary>
        internal string Secret { get; private set; }

        public Task<Dictionary<string, object>> GetAsync(string path, TimeSpan timeout)
        {
            return SendAsync(HttpMethod.Get, path, null, timeout);
        }

        public Task<Dictionary<string, object>> PostAsync(string path, object body, TimeSpan timeout)
        {
            return SendAsync(HttpMethod.Post, path, body ?? new Dictionary<string, object>(), timeout);
        }

        /// <summary>
        /// One GET /api/health (SPEC 4.8 step 7). Returns null when this launch's engine answered (200, app
        /// voxpop, and the token VP_READY gave), otherwise what went wrong. Use a client made without the
        /// launcher secret: the secret goes only to a port that passed this check (SPEC 5.3.2).
        /// </summary>
        public async Task<string> ProbeHealthAsync(TimeSpan timeout, string healthToken, string launchToken)
        {
            Dictionary<string, object> reply;
            try
            {
                reply = await GetAsync("/api/health", timeout).ConfigureAwait(false);
            }
            catch (EngineApiException ex)
            {
                return ex.Message;
            }
            object app;
            if (!reply.TryGetValue("app", out app) || !"voxpop".Equals(app))
            {
                return "something other than VoxPop answered on " + BaseUrl;
            }
            // SPEC 4.8 names health_token (the value VP_READY printed); SPEC 5.3.2 and 6 name launch_token (derived
            // from the secret). Either proves this launch's engine is answering; the tokens are never logged.
            string token = Json.TryGetString(reply, "health_token");
            string launch = Json.TryGetString(reply, "launch_token");
            bool ok = (healthToken != null && token != null && string.Equals(token, healthToken, StringComparison.Ordinal)) ||
                      (launchToken != null && launch != null && string.Equals(launch, launchToken, StringComparison.Ordinal));
            if (!ok)
            {
                return "VoxPop answered on " + BaseUrl + " but not as this launch's engine (token mismatch)";
            }
            return null;
        }

        /// <summary>Probes only that VoxPop answers (the self-test's relay check, which has no token to compare).</summary>
        public async Task<string> ProbeAppAsync(TimeSpan timeout)
        {
            try
            {
                Dictionary<string, object> reply = await GetAsync("/api/health", timeout).ConfigureAwait(false);
                object app;
                return reply.TryGetValue("app", out app) && "voxpop".Equals(app)
                    ? null
                    : "something other than VoxPop answered on " + BaseUrl;
            }
            catch (EngineApiException ex)
            {
                return ex.Message;
            }
        }

        private async Task<Dictionary<string, object>> SendAsync(HttpMethod method, string path, object body, TimeSpan timeout)
        {
            string what = method.Method + " " + path;
            using (var cancel = new CancellationTokenSource(timeout))
            using (var request = new HttpRequestMessage(method, BaseUrl + path))
            {
                if (hostHeader != null)
                {
                    request.Headers.Host = hostHeader;
                }
                if (body != null)
                {
                    request.Content = new StringContent(Json.Serialize(body), Encoding.UTF8, "application/json");
                }
                HttpResponseMessage response;
                try
                {
                    // ResponseContentRead (the default) buffers the body inside this call, so the deadline covers it.
                    response = await http.SendAsync(request, cancel.Token).ConfigureAwait(false);
                }
                catch (OperationCanceledException ex)
                {
                    throw new EngineApiException(what + " got no answer within " + timeout.TotalSeconds + " s", 0, ex);
                }
                catch (HttpRequestException ex)
                {
                    throw new EngineApiException(what + " failed: " + Innermost(ex), 0, ex);
                }
                using (response)
                {
                    int status = (int)response.StatusCode;
                    string text = await response.Content.ReadAsStringAsync().ConfigureAwait(false);
                    Dictionary<string, object> json = null;
                    string parseError = null;
                    try
                    {
                        json = Json.ParseObject(text);
                    }
                    catch (FormatException ex)
                    {
                        parseError = ex.Message;
                    }
                    if (!response.IsSuccessStatusCode)
                    {
                        string detail = json == null ? null : (Json.TryGetString(json, "message") ?? Json.TryGetString(json, "error"));
                        throw new EngineApiException(what + " returned HTTP " + status + (detail != null ? ": " + detail : ""), status);
                    }
                    if (json == null)
                    {
                        throw new EngineApiException(what + " returned a reply that is not a JSON object (" + parseError + ")", status);
                    }
                    return json;
                }
            }
        }

        /// <summary>The most specific message ("No connection could be made ... 127.0.0.1:8680").</summary>
        internal static string Innermost(Exception ex)
        {
            while (ex.InnerException != null)
            {
                ex = ex.InnerException;
            }
            return ex.Message;
        }

        public void Dispose()
        {
            http.Dispose();
        }
    }

    /// <summary>
    /// The fallback for broken WSL localhost forwarding: listens on 127.0.0.1:&lt;listenPort&gt; and copies bytes both
    /// ways to &lt;WSL IP&gt;:&lt;port&gt;. It works at the TCP level, so the Host header (127.0.0.1:port), the session
    /// cookie and the long-lived event stream pass through untouched.
    /// </summary>
    internal sealed class TcpRelay : IDisposable
    {
        private readonly TcpListener listener;
        private readonly object gate = new object();
        private readonly HashSet<TcpClient> connections = new HashSet<TcpClient>();
        private bool stopped;
        private int upstreamFailures;

        private TcpRelay(TcpListener listener, IPEndPoint target)
        {
            this.listener = listener;
            Target = target;
        }

        public IPEndPoint Target { get; private set; }

        public int ListenPort
        {
            get { return ((IPEndPoint)listener.LocalEndpoint).Port; }
        }

        /// <summary>Starts relaying (listenPort 0 = any free port). Throws LauncherException if the port is taken.</summary>
        internal static TcpRelay Start(int listenPort, IPAddress targetAddress, int targetPort)
        {
            var listener = new TcpListener(IPAddress.Loopback, listenPort);
            try
            {
                listener.Start();
            }
            catch (SocketException ex)
            {
                throw new LauncherException("Another program answers on 127.0.0.1:" + listenPort + " (" + ex.Message + ")", ex);
            }
            NoInherit(listener.Server);
            var relay = new TcpRelay(listener, new IPEndPoint(targetAddress, targetPort));
            TaskUtil.LogFailures(Task.Run(() => relay.AcceptLoopAsync()), "The relay's accept loop");
            return relay;
        }

        /// <summary>
        /// Sockets are inheritable by default; a child process (nvidia-smi, a wsl.exe helper) inheriting the
        /// listener would keep the port bound after we close it.
        /// </summary>
        private static void NoInherit(Socket socket)
        {
            if (!NativeMethods.SetHandleInformation(socket.Handle, NativeMethods.HANDLE_FLAG_INHERIT, 0))
            {
                Log.Warn("Relay: could not make a socket non-inheritable (error " + Marshal.GetLastWin32Error() + ")");
            }
        }

        private bool IsStopped
        {
            get
            {
                lock (gate)
                {
                    return stopped;
                }
            }
        }

        private async Task AcceptLoopAsync()
        {
            while (!IsStopped)
            {
                TcpClient client = null;
                bool failed = false;
                try
                {
                    client = await listener.AcceptTcpClientAsync().ConfigureAwait(false);
                }
                catch (ObjectDisposedException)
                {
                    return; // Dispose stopped the listener
                }
                catch (SocketException ex)
                {
                    if (IsStopped)
                    {
                        return;
                    }
                    Log.Warn("Relay: accepting a connection failed: " + ex.Message);
                    failed = true;
                }
                if (failed)
                {
                    await Task.Delay(200).ConfigureAwait(false); // never spin if the listener keeps failing
                    continue;
                }
                TaskUtil.LogFailures(RelayConnectionAsync(client), "A relay connection");
            }
        }

        private async Task RelayConnectionAsync(TcpClient client)
        {
            var upstream = new TcpClient(AddressFamily.InterNetwork);
            lock (gate)
            {
                if (stopped)
                {
                    client.Close();
                    upstream.Close();
                    return;
                }
                connections.Add(client);
                connections.Add(upstream);
            }
            try
            {
                NoInherit(client.Client);
                NoInherit(upstream.Client);
                client.NoDelay = true;
                upstream.NoDelay = true;
                try
                {
                    await upstream.ConnectAsync(Target.Address, Target.Port).ConfigureAwait(false);
                }
                catch (SocketException ex)
                {
                    ReportUpstreamFailure(ex.Message);
                    return;
                }
                await Task.WhenAll(PumpAsync(client, upstream), PumpAsync(upstream, client)).ConfigureAwait(false);
            }
            catch (ObjectDisposedException)
            {
                // The relay was stopped while this connection was being set up.
            }
            finally
            {
                lock (gate)
                {
                    connections.Remove(client);
                    connections.Remove(upstream);
                }
                client.Close();
                upstream.Close();
            }
        }

        private void ReportUpstreamFailure(string message)
        {
            int count = Interlocked.Increment(ref upstreamFailures);
            // The first few in full, then a reminder now and then, so a dead engine cannot flood the log.
            if (count <= 5 || count % 50 == 0)
            {
                Log.Warn("Relay: cannot reach the engine at " + Target + " (" + message + "); failure #" + count);
            }
        }

        private static async Task PumpAsync(TcpClient from, TcpClient to)
        {
            var buffer = new byte[16384];
            try
            {
                NetworkStream source = from.GetStream();
                NetworkStream sink = to.GetStream();
                int read;
                while ((read = await source.ReadAsync(buffer, 0, buffer.Length).ConfigureAwait(false)) > 0)
                {
                    await sink.WriteAsync(buffer, 0, read).ConfigureAwait(false);
                }
                // Pass the half-close on: the other side may still be sending its answer.
                to.Client.Shutdown(SocketShutdown.Send);
            }
            catch (IOException)
            {
                // One side reset the connection (a closed tab, an engine restart): ordinary teardown.
                CloseBoth(from, to);
            }
            catch (SocketException)
            {
                CloseBoth(from, to);
            }
            catch (ObjectDisposedException)
            {
                CloseBoth(from, to);
            }
            catch (InvalidOperationException)
            {
                // GetStream on a socket the other pump already closed.
                CloseBoth(from, to);
            }
        }

        private static void CloseBoth(TcpClient a, TcpClient b)
        {
            a.Close();
            b.Close();
        }

        public void Dispose()
        {
            List<TcpClient> open;
            lock (gate)
            {
                if (stopped)
                {
                    return;
                }
                stopped = true;
                open = connections.ToList();
                connections.Clear();
            }
            listener.Stop();
            foreach (TcpClient c in open)
            {
                c.Close();
            }
        }
    }

    /// <summary>One entry of the status's alerts (SPEC 7.7).</summary>
    internal sealed class AlertItem
    {
        public string Key { get; set; }
        public string Kind { get; set; }
        public string Level { get; set; }
        public string Title { get; set; }
        public string Text { get; set; }

        /// <summary>gpu_wedged always shows, even while a window is open (SPEC 4.9).</summary>
        public bool AlwaysShow
        {
            get { return Kind == "gpu_wedged" || (Key != null && Key.StartsWith("gpu_wedged", StringComparison.Ordinal)); }
        }
    }

    /// <summary>The parts of GET /api/v1/admin/status the launcher acts on.</summary>
    internal sealed class EngineStatus
    {
        public int UiClients { get; private set; }
        public bool Busy { get; private set; }
        public string CloseBehaviour { get; private set; }
        public bool Paused { get; private set; }
        public string PausedReason { get; private set; }
        /// <summary>Work items queued or running.</summary>
        public int JobsLeft { get; private set; }
        /// <summary>The status chip's short wording (at most 63 characters), or null.</summary>
        public string Tooltip { get; private set; }
        /// <summary>Alerts in the order the engine sent them (newest first).</summary>
        public List<AlertItem> Alerts { get; private set; }

        /// <summary>
        /// Throws FormatException naming the first missing or mistyped field. Reads SPEC 6.6's AdminStatus
        /// (tooltip, work, alerts), inside {"status": ...} or bare; SPEC 4.9's older names (summary, queue,
        /// notifications) are accepted as fallbacks.
        /// </summary>
        internal static EngineStatus Parse(Dictionary<string, object> reply)
        {
            Dictionary<string, object> d = reply;
            object inner;
            if (reply.TryGetValue("status", out inner) && inner is Dictionary<string, object>)
            {
                d = (Dictionary<string, object>)inner;
            }
            var s = new EngineStatus();
            s.UiClients = Json.GetInt(d, "ui_clients");
            s.Busy = Json.GetBool(d, "busy");
            s.CloseBehaviour = Json.GetString(d, "close_behaviour") ?? "";
            s.Tooltip = Json.TryGetString(d, "tooltip") ?? Json.TryGetString(d, "summary");
            Dictionary<string, object> work = d.ContainsKey("work") ? Json.GetObject(d, "work") : Json.GetObject(d, "queue");
            s.Paused = Json.GetBool(work, "paused");
            s.PausedReason = Json.TryGetString(work, "paused_reason");
            object left;
            s.JobsLeft = work.TryGetValue("left", out left) && left != null ? Json.GetInt(work, "left") : 0;
            s.Alerts = new List<AlertItem>();
            object list;
            if (!d.TryGetValue("alerts", out list))
            {
                d.TryGetValue("notifications", out list);
            }
            var items = list as System.Collections.IEnumerable;
            if (items != null && !(list is string))
            {
                foreach (object o in items)
                {
                    var a = o as Dictionary<string, object>;
                    if (a == null)
                    {
                        continue;
                    }
                    object id;
                    string key = Json.TryGetString(a, "key");
                    if (key == null && a.TryGetValue("id", out id) && id != null)
                    {
                        key = Convert.ToString(id, CultureInfo.InvariantCulture);
                    }
                    s.Alerts.Add(new AlertItem
                    {
                        Key = key,
                        Kind = Json.TryGetString(a, "kind"),
                        Level = Json.TryGetString(a, "level"),
                        Title = Json.TryGetString(a, "title") ?? "VoxPop",
                        Text = Json.TryGetString(a, "text") ?? Json.TryGetString(a, "message") ?? ""
                    });
                }
            }
            return s;
        }

        /// <summary>The status chip's wording; the launcher's own if the engine sent none.</summary>
        public string Summary()
        {
            if (!string.IsNullOrEmpty(Tooltip))
            {
                return Tooltip;
            }
            return TextUtil.Plural(JobsLeft, "job", "jobs") + " left" + (Paused ? " (paused)" : "");
        }
    }

    // ------------------------------------------------------------------------------------------------
    // Host measurements and Chrome
    // ------------------------------------------------------------------------------------------------

    internal static class Vram
    {
        /// <summary>
        /// VRAM in use on all GPUs (MB) from Windows' own nvidia-smi.exe, which also sees what WSL processes
        /// hold. Null when it is unavailable; the reason is logged.
        /// </summary>
        internal static double? ReadUsedMb(string nvidiaSmi)
        {
            if (!File.Exists(nvidiaSmi))
            {
                Log.Warn("VRAM cannot be measured: " + nvidiaSmi + " not found");
                return null;
            }
            var psi = new ProcessStartInfo(nvidiaSmi, "--query-gpu=memory.used --format=csv,noheader,nounits");
            psi.UseShellExecute = false;
            psi.CreateNoWindow = true;
            psi.RedirectStandardOutput = true;
            psi.RedirectStandardError = true;
            Process p;
            try
            {
                p = Process.Start(psi);
            }
            catch (Win32Exception ex)
            {
                Log.Warn("VRAM cannot be measured: nvidia-smi failed to start: " + ex.Message);
                return null;
            }
            using (p)
            {
                Task<string> stdout = p.StandardOutput.ReadToEndAsync();
                Task<string> stderr = p.StandardError.ReadToEndAsync();
                if (!p.WaitForExit(10000))
                {
                    // Abandoned, never killed (SPEC 3.3).
                    Log.Warn("VRAM cannot be measured: nvidia-smi did not answer within 10 s (left to end)");
                    return null;
                }
                p.WaitForExit();
                if (p.ExitCode != 0)
                {
                    Log.Warn("VRAM cannot be measured: nvidia-smi exited with " + p.ExitCode + ": " + stderr.Result.Trim());
                    return null;
                }
                double total = 0;
                int gpus = 0;
                foreach (string raw in stdout.Result.Split('\n'))
                {
                    string line = raw.Trim();
                    if (line.Length == 0)
                    {
                        continue;
                    }
                    double mb;
                    if (!double.TryParse(line, NumberStyles.Float, CultureInfo.InvariantCulture, out mb))
                    {
                        Log.Warn("VRAM cannot be measured: unexpected nvidia-smi output '" + line + "'");
                        return null;
                    }
                    total += mb;
                    gpus++;
                }
                if (gpus == 0)
                {
                    Log.Warn("VRAM cannot be measured: nvidia-smi listed no GPU");
                    return null;
                }
                return total;
            }
        }

        /// <summary>
        /// The driver takes a moment to hand memory back after a process exits, so read until the value stops
        /// falling (at most ~3 s) and report the lowest reading.
        /// </summary>
        internal static double? ReadSettledMb(string nvidiaSmi)
        {
            double? best = ReadUsedMb(nvidiaSmi);
            for (int i = 0; best.HasValue && i < 6; i++)
            {
                Thread.Sleep(500);
                double? next = ReadUsedMb(nvidiaSmi);
                if (!next.HasValue)
                {
                    break;
                }
                bool settled = next.Value >= best.Value - 16;
                best = Math.Min(best.Value, next.Value);
                if (settled)
                {
                    break;
                }
            }
            return best;
        }
    }

    internal static class HostMemory
    {
        /// <summary>The POST /api/v1/admin/host body: Windows' free and total physical RAM in MB.</summary>
        internal static Dictionary<string, object> Payload()
        {
            var status = new NativeMethods.MEMORYSTATUSEX();
            status.dwLength = (uint)Marshal.SizeOf(typeof(NativeMethods.MEMORYSTATUSEX));
            if (!NativeMethods.GlobalMemoryStatusEx(ref status))
            {
                throw new Win32Exception(Marshal.GetLastWin32Error(), "GlobalMemoryStatusEx failed");
            }
            const ulong mb = 1024 * 1024;
            return new Dictionary<string, object>
            {
                { "win_free_ram_mb", (long)(status.ullAvailPhys / mb) },
                { "win_total_ram_mb", (long)(status.ullTotalPhys / mb) }
            };
        }
    }

    /// <summary>
    /// Finds and starts Google Chrome. Never Edge and never the default-browser handler: the app window relies on
    /// Chrome's --app mode and on a profile of its own.
    /// </summary>
    internal static class Chrome
    {
        private const string AppPathKey = @"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe";

        /// <summary>chrome.exe from App Paths (HKLM, then HKCU), then the standard install folders; null if absent.</summary>
        internal static string Find()
        {
            var candidates = new List<string>();
            foreach (RegistryHive hive in new[] { RegistryHive.LocalMachine, RegistryHive.CurrentUser })
            {
                foreach (RegistryView view in new[] { RegistryView.Registry64, RegistryView.Registry32 })
                {
                    string registered = ReadAppPath(hive, view);
                    if (registered != null)
                    {
                        candidates.Add(registered);
                    }
                }
            }
            foreach (Environment.SpecialFolder folder in new[]
                     {
                         Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.ProgramFilesX86,
                         Environment.SpecialFolder.LocalApplicationData
                     })
            {
                string root = Environment.GetFolderPath(folder);
                if (!string.IsNullOrEmpty(root))
                {
                    candidates.Add(Path.Combine(root, @"Google\Chrome\Application\chrome.exe"));
                }
            }
            foreach (string candidate in candidates)
            {
                if (IsChrome(candidate))
                {
                    return candidate;
                }
            }
            return null;
        }

        private static string ReadAppPath(RegistryHive hive, RegistryView view)
        {
            try
            {
                using (RegistryKey root = RegistryKey.OpenBaseKey(hive, view))
                using (RegistryKey key = root.OpenSubKey(AppPathKey))
                {
                    if (key == null)
                    {
                        return null;
                    }
                    string value = key.GetValue(null) as string;
                    if (string.IsNullOrWhiteSpace(value))
                    {
                        return null;
                    }
                    return Environment.ExpandEnvironmentVariables(value.Trim().Trim('"'));
                }
            }
            catch (System.Security.SecurityException ex)
            {
                Log.Warn("Cannot read " + hive + "\\" + AppPathKey + ": " + ex.Message);
                return null;
            }
            catch (UnauthorizedAccessException ex)
            {
                Log.Warn("Cannot read " + hive + "\\" + AppPathKey + ": " + ex.Message);
                return null;
            }
        }

        private static bool IsChrome(string path)
        {
            try
            {
                return string.Equals(Path.GetFileName(path), "chrome.exe", StringComparison.OrdinalIgnoreCase) &&
                       path.IndexOf(@"\Microsoft\Edge", StringComparison.OrdinalIgnoreCase) < 0 &&
                       File.Exists(path);
            }
            catch (ArgumentException)
            {
                return false; // a malformed registry value is simply not a usable Chrome
            }
        }

        /// <summary>Opens url as a Chrome app window with VoxPop's own profile (the flags of SPEC 18).</summary>
        internal static Process Launch(string chromeExe, string url, string profileDir)
        {
            var args = new[]
            {
                "--app=" + url, "--user-data-dir=" + profileDir, "--no-first-run", "--no-default-browser-check",
                "--window-size=1440,920"
            };
            var psi = new ProcessStartInfo(chromeExe, CommandLine.Join(args));
            // ShellExecute on the exe path (not on the URL) starts exactly this Chrome without handing it any of
            // our inheritable handles, which would otherwise live on inside the browser.
            psi.UseShellExecute = true;
            psi.WorkingDirectory = Path.GetDirectoryName(chromeExe);
            Process p = Process.Start(psi);
            if (p == null)
            {
                throw new LauncherException("Chrome did not start (" + chromeExe + ").");
            }
            return p;
        }
    }

    // ------------------------------------------------------------------------------------------------
    // Engine session: start, health/relay, quit chain
    // ------------------------------------------------------------------------------------------------

    /// <summary>
    /// What the quit chain needs from the UI (SPEC 4.10 step 4). Both are called on the UI thread. With no hooks
    /// (the self-test, a failed start) the chain has no one to ask: it never answers "stop" to a hung host, and
    /// at the backstop it lets the engine finish in WSL.
    /// </summary>
    internal sealed class StopHooks
    {
        /// <summary>Shows the splash line: (status, hint).</summary>
        public Action<string, string> Status;
        /// <summary>
        /// Asks (message, keep text, other text, dismiss) and completes with true when the owner chose the second
        /// button. The default (also closing the dialog) is the first. dismiss closes the dialog.
        /// </summary>
        public Func<string, string, string, CancellationToken, Task<bool>> Ask;
    }

    /// <summary>What the quit chain did and the VRAM it measured around it.</summary>
    internal sealed class StopReport
    {
        public StopReport()
        {
            Problems = new List<string>();
        }

        public double? VramBeforeMb { get; set; }
        public double? VramAfterMb { get; set; }
        /// <summary>How the engine ended: "graceful", "exited" or "left_running" (SPEC 4.10 step 5).</summary>
        public string Method { get; set; }
        /// <summary>The reason from VP_EXIT, or null if the engine never printed one.</summary>
        public string ExitReason { get; set; }
        /// <summary>True when VP_EXIT said the GPU was left wedged.</summary>
        public bool Wedged { get; set; }
        public TimeSpan Duration { get; set; }
        /// <summary>wsl.exe's exit code, which is the engine's own (null if it still runs).</summary>
        public int? ExitCode { get; set; }
        public List<string> Problems { get; private set; }

        public bool Graceful
        {
            get { return Method == "graceful"; }
        }

        /// <summary>The receipt after "VoxPop closed." (SPEC 4.10 step 7).</summary>
        public string Receipt()
        {
            string text;
            if (VramBeforeMb.HasValue && VramAfterMb.HasValue)
            {
                double released = Math.Max(0, VramBeforeMb.Value - VramAfterMb.Value);
                text = "Released " + TextUtil.Gb(released) + " VRAM";
                if (released < 51)
                {
                    text += " (nothing was loaded)";
                }
                text += ".";
            }
            else
            {
                text = "VRAM could not be measured (nvidia-smi unavailable).";
            }
            if (Method == "left_running")
            {
                text += " The engine is still finishing in WSL.";
            }
            if (Wedged)
            {
                text += " The GPU needs a WSL restart, which you run.";
            }
            return text;
        }

        internal static string Mb(double? value)
        {
            return value.HasValue ? value.Value.ToString("0", CultureInfo.InvariantCulture) + " MB" : "n/a";
        }
    }

    /// <summary>A running engine: its process, its API, and the relay when one was needed.</summary>
    internal sealed class EngineSession : IDisposable
    {
        private readonly AppPaths paths;
        private readonly List<string> arguments;
        private TcpRelay relay;

        private EngineSession(AppPaths paths, List<string> arguments, EngineProcess process, EngineInfo info, EngineApi api,
                              TcpRelay relay)
        {
            this.paths = paths;
            this.arguments = arguments;
            this.relay = relay;
            Process = process;
            Info = info;
            Api = api;
        }

        public EngineProcess Process { get; private set; }
        public EngineInfo Info { get; private set; }
        public EngineApi Api { get; private set; }

        /// <summary>The relay's target when Windows reaches the engine through it, else null.</summary>
        public IPEndPoint RelayTarget
        {
            get { return relay == null ? null : relay.Target; }
        }

        /// <summary>
        /// SPEC 4.8 step 2: the ports from first to 8685 that Windows has no listener on. Throws EngineStartException
        /// (cause no_port) naming each listener when none is left. Reads the listener table; never connects.
        /// </summary>
        internal static List<int> PickPorts(int first)
        {
            var busy = new List<string>();
            List<int> ports = PortCheck.Candidates(first, busy);
            if (busy.Count > 0)
            {
                Log.Info("Ports already in use on Windows: " + string.Join("; ", busy));
            }
            if (ports.Count == 0)
            {
                throw new EngineStartException(StartFailure.NoPort, string.Join("; ", busy), null);
            }
            return ports;
        }

        /// <summary>
        /// Steps 3 to 7: the secret, wsl.exe, VP_READY and its checks, then Windows-side health and the relay.
        /// root is the throwaway root (fake and self-test) or null; candidates are the ports passed to the engine.
        /// status receives short splash texts. Throws EngineStartException (after stopping whatever was started) or
        /// OperationCanceledException.
        /// </summary>
        internal static async Task<EngineSession> StartAsync(AppPaths paths, List<string> arguments, IList<int> candidates,
                                                             bool fake, FakeRoot root, SynchronizationContext ui,
                                                             Action<string> status, CancellationToken cancel)
        {
            string secret = Secrets.NewSecret();
            string launchToken = Secrets.LaunchToken(secret);
            status("STARTING ENGINE");
            Log.Info("Starting the engine: wsl.exe " + CommandLine.Join(arguments));
            Action<string, string> starting = delegate(string step, string message)
            {
                string text = TextUtil.Clamp((message ?? step).ToUpperInvariant(), 44);
                Log.Info("Engine step " + step + (message != null ? ": " + message : ""));
                if (ui != null)
                {
                    ui.Post(delegate { status(text); }, null);
                }
                else
                {
                    status(text);
                }
            };
            EngineProcess process = EngineProcess.Start(paths.WslExe, arguments, paths.RepoRoot, secret, paths.LogDir,
                EngineCommand.Environment(root), starting);
            EngineInfo info = null;
            EngineApi probe = null;
            EngineApi api = null;
            TcpRelay relay = null;
            ExceptionDispatchInfo failure;
            try
            {
                info = await WaitReadyAsync(process, cancel);
                Log.Info("VP_READY: port " + info.Port + ", pid " + info.Pid + ", ips [" + string.Join(", ", info.Ips) +
                         "], version " + info.Version + (info.Fake ? ", fake" : ""));
                string wrong = info.Check(fake, root, candidates);
                if (wrong != null)
                {
                    throw new EngineStartException("startup", "VP_READY does not match what was asked: " + wrong + ".",
                        process.Tail());
                }
                status("CONNECTING");
                probe = new EngineApi(info.Port, null); // no secret goes to a port until its health answer checks out
                string problem = await WaitHealthyAsync(probe, info, launchToken, Timeouts.DirectHealth, cancel);
                if (problem != null)
                {
                    Log.Warn("Windows cannot reach the engine at " + probe.BaseUrl + " (" + problem + "); starting the relay");
                    status("STARTING RELAY");
                    relay = StartRelay(info, process);
                    problem = await WaitHealthyAsync(probe, info, launchToken, Timeouts.RelayHealth, cancel);
                    if (problem != null)
                    {
                        throw new EngineStartException(StartFailure.Unreachable, "Windows can't reach the engine at " +
                            probe.BaseUrl.Substring(7) + ", not even through the relay to " + relay.Target + ": " + problem,
                            process.Tail());
                    }
                    Log.Info("Relay 127.0.0.1:" + info.Port + " -> " + relay.Target + " works");
                }
                api = new EngineApi(info.Port, secret);
                probe.Dispose();
                return new EngineSession(paths, arguments, process, info, api, relay);
            }
            catch (Exception ex)
            {
                failure = ExceptionDispatchInfo.Capture(ex);
            }
            // C# 5 cannot await inside a catch block, so the clean-up runs here.
            if (relay != null)
            {
                relay.Dispose();
            }
            if (api != null)
            {
                api.Dispose();
            }
            if (probe != null)
            {
                probe.Dispose();
            }
            process.CloseStdin();
            await DrainAsync(process, null, null, true, new List<string>());
            process.Dispose();
            failure.Throw();
            return null; // not reached: Throw() always throws, which the compiler cannot know
        }

        /// <summary>
        /// Waits for VP_READY with an inactivity timeout: 180 s of silence, restarted by each VP_STARTING line.
        /// </summary>
        private static async Task<EngineInfo> WaitReadyAsync(EngineProcess process, CancellationToken cancel)
        {
            while (true)
            {
                TimeSpan left = Timeouts.EngineInactivity - process.SinceProgress;
                if (left <= TimeSpan.Zero)
                {
                    throw new EngineStartException(StartFailure.NoProgress,
                        "No output for " + Timeouts.EngineInactivity.TotalSeconds + " s.", process.Tail());
                }
                Task first = await Task.WhenAny(process.Ready, Task.Delay(left, cancel));
                if (first == process.Ready)
                {
                    return await process.Ready; // throws EngineStartException for VP_ERROR or an early exit
                }
                cancel.ThrowIfCancellationRequested();
            }
        }

        /// <summary>Probes /api/health until it answers or the window closes: null on success, else the last problem.</summary>
        private static async Task<string> WaitHealthyAsync(EngineApi api, EngineInfo info, string launchToken, TimeSpan window,
                                                           CancellationToken cancel)
        {
            var clock = Stopwatch.StartNew();
            while (true)
            {
                string problem = await api.ProbeHealthAsync(Timeouts.HealthProbe, info.HealthToken, launchToken);
                if (problem == null || clock.Elapsed >= window)
                {
                    return problem;
                }
                await Task.Delay(250, cancel);
            }
        }

        private static TcpRelay StartRelay(EngineInfo info, EngineProcess process)
        {
            IPAddress address = null;
            foreach (string ip in info.Ips)
            {
                IPAddress parsed;
                if (IPAddress.TryParse(ip, out parsed) && parsed.AddressFamily == AddressFamily.InterNetwork)
                {
                    address = parsed;
                    break;
                }
            }
            if (address == null)
            {
                throw new EngineStartException(StartFailure.Unreachable, "Windows can't reach the engine at 127.0.0.1:" +
                                               info.Port + ", and the engine reported no WSL address to relay to (ips: [" +
                                               string.Join(", ", info.Ips) + "]).", process.Tail());
            }
            try
            {
                return TcpRelay.Start(info.Port, address, info.Port);
            }
            catch (LauncherException ex)
            {
                throw new EngineStartException(StartFailure.Unreachable, "Windows can't reach the engine at 127.0.0.1:" +
                                               info.Port + ". " + ex.Message, process.Tail());
            }
        }

        /// <summary>
        /// The quit chain of SPEC 4.10 steps 1 to 6: VRAM before -> POST /api/v1/admin/shutdown (body mode "graceful", or
        /// "session_ending" for reason session_ending; SPEC 5 route table, not 4.10's "reason") -> watch the drain by the engine's own deadlines -> relay stopped -> settled VRAM. Nothing is
        /// ever stopped by force or signalled; the only way a still-running engine is left is the owner's choice at the backstop.
        /// </summary>
        internal async Task<StopReport> StopAsync(string reason, StopHooks hooks)
        {
            var report = new StopReport();
            var clock = Stopwatch.StartNew();
            report.VramBeforeMb = await Task.Run(() => Vram.ReadUsedMb(paths.NvidiaSmiExe));
            bool lifeline = false;
            if (!Process.HasExited)
            {
                try
                {
                    await Api.PostAsync("/api/v1/admin/shutdown", new Dictionary<string, object> { { "mode", reason == "session_ending" ? "session_ending" : "graceful" } },
                        Timeouts.Request);
                    Log.Info("Engine shutdown requested (" + reason + ")");
                }
                catch (EngineApiException ex)
                {
                    // The lifeline asks the same shutdown (SPEC 4.10 step 3).
                    report.Problems.Add("the shutdown request failed: " + ex.Message);
                    Log.Warn("Engine shutdown request failed: " + ex.Message + "; closing stdin instead");
                    lifeline = true;
                }
            }
            report.Method = await DrainAsync(Process, Api, hooks, lifeline, report.Problems);
            if (relay != null)
            {
                relay.Dispose();
                relay = null;
            }
            report.ExitReason = Process.ExitReason;
            report.Wedged = Process.Wedged;
            report.ExitCode = Process.HasExited ? Process.ExitCode : (int?)null;
            report.VramAfterMb = await Task.Run(() => Vram.ReadSettledMb(paths.NvidiaSmiExe));
            report.Duration = clock.Elapsed;
            Log.Info("Engine stopped: " + report.Method + ", exit code " + (report.ExitCode.HasValue ? report.ExitCode.ToString() : "n/a") +
                     ", VP_EXIT " + (report.ExitReason ?? "not printed") + (report.Wedged ? " (wedged)" : "") + ", " +
                     report.Duration.TotalSeconds.ToString("0.0", CultureInfo.InvariantCulture) + " s, VRAM " +
                     StopReport.Mb(report.VramBeforeMb) + " -> " + StopReport.Mb(report.VramAfterMb));
            return report;
        }

        /// <summary>
        /// SPEC 4.10 steps 4 and 5: waits for wsl.exe to exit by the engine's VP_STOPPING deadlines (no fixed
        /// timeout while a deadline_at is ahead), shows the drain, asks the hung and backstop questions, and
        /// returns "graceful", "exited" or "left_running". api may be null (a start that failed).
        /// </summary>
        private static async Task<string> DrainAsync(EngineProcess process, EngineApi api, StopHooks hooks, bool closeStdinNow,
                                                     List<string> problems)
        {
            DateTime from = DateTime.UtcNow;
            DateTime hold = DateTime.MinValue;
            var asked = new HashSet<string>();
            string shown = null;
            if (closeStdinNow)
            {
                process.CloseStdin();
            }
            while (!process.HasExited)
            {
                StoppingState st = process.Stopping;
                string hint = DrainHint(st);
                if (hooks != null && hooks.Status != null && hint != shown)
                {
                    shown = hint;
                    hooks.Status("STOPPING VOXPOP", hint);
                }
                if (st != null)
                {
                    foreach (HungHost h in st.Hung)
                    {
                        if (!asked.Add(h.Host + "|" + h.Since))
                        {
                            continue;
                        }
                        bool stop = await AskAsync(process, hooks,
                            h.Host + " hasn't finished its GPU step after " + Bound(h.BoundSeconds) + ". VoxPop never stops " +
                            "a GPU process in the middle of a step, because that can wedge the card.",
                            "Keep waiting", "Stop it (may need a WSL restart, which you run)");
                        Log.Info("Hung host " + h.Host + ": the owner chose " + (stop ? "stop" : "keep waiting"));
                        if (stop && api != null && !process.HasExited)
                        {
                            await SendDecisionAsync(api, h.Host, "stop");
                        }
                    }
                }
                DateTime last = st != null && st.ReceivedAt > from ? st.ReceivedAt : from;
                DateTime limit = st != null && st.DeadlineAt.HasValue
                    ? st.DeadlineAt.Value + Timeouts.BackstopAfterDeadline
                    : last + Timeouts.BackstopNoLine;
                if (hold > limit)
                {
                    limit = hold;
                }
                if (!process.HasExited && DateTime.UtcNow > limit)
                {
                    Log.Warn("The engine reported no progress by its deadline; closing stdin and asking the owner");
                    process.CloseStdin();
                    bool leave = await AskAsync(process, hooks, "The engine isn't reporting progress.", "Keep waiting",
                        "Close VoxPop and let the engine finish in WSL");
                    if (leave && !process.HasExited)
                    {
                        Log.Warn("Closing the Job Object (wsl.exe only); the engine finishes in WSL by itself");
                        process.CloseJob();
                        if (!await process.WaitForExitAsync(TimeSpan.FromSeconds(5)))
                        {
                            problems.Add("wsl.exe survived the Job Object");
                            Log.Error("wsl.exe is still running after its Job Object was closed");
                        }
                        return "left_running";
                    }
                    hold = DateTime.UtcNow + Timeouts.BackstopAfterDeadline;
                }
                await process.WaitForExitAsync(TimeSpan.FromMilliseconds(250));
            }
            process.CloseStdin();
            return process.ExitReason != null && process.ExitCode == 0 ? "graceful" : "exited";
        }

        /// <summary>
        /// Asks the owner while the engine may exit meanwhile: the dialog is dismissed then. Returns true for the
        /// second button; false (keep waiting) without hooks or a way to ask, for the second button never chosen.
        /// </summary>
        private static async Task<bool> AskAsync(EngineProcess process, StopHooks hooks, string message, string keep, string other)
        {
            if (hooks == null || hooks.Ask == null)
            {
                // Nobody to ask: a hung host is only ever waited for; a silent engine is left to finish in WSL.
                return other.StartsWith("Close VoxPop", StringComparison.Ordinal);
            }
            using (var dismiss = new CancellationTokenSource())
            {
                Task<bool> ask = hooks.Ask(message, keep, other, dismiss.Token);
                while (!ask.IsCompleted && !process.HasExited)
                {
                    await Task.WhenAny(ask, Task.Delay(250));
                }
                if (!ask.IsCompleted)
                {
                    dismiss.Cancel();
                    return false;
                }
                return await ask;
            }
        }

        private static async Task SendDecisionAsync(EngineApi api, string host, string decision)
        {
            try
            {
                await api.PostAsync("/api/v1/hosts/" + Uri.EscapeDataString(host) + "/decision",
                    new Dictionary<string, object> { { "decision", decision } }, Timeouts.Request);
            }
            catch (EngineApiException ex)
            {
                Log.Warn("The hung-host decision (" + decision + ") was not accepted: " + ex.Message);
            }
        }

        private static string Bound(double seconds)
        {
            if (seconds <= 0)
            {
                return "its time limit";
            }
            return seconds < 120 ? Math.Round(seconds).ToString("0", CultureInfo.InvariantCulture) + " s"
                                 : Math.Round(seconds / 60).ToString("0", CultureInfo.InvariantCulture) + " min";
        }

        /// <summary>The splash hint for the latest VP_STOPPING line (SPEC 4.10 step 4).</summary>
        internal static string DrainHint(StoppingState st)
        {
            if (st == null)
            {
                return "";
            }
            switch (st.Phase)
            {
                case "draining":
                    string text = "Finishing the current line" + (string.IsNullOrEmpty(st.Label) ? "" : ": " + st.Label);
                    if (st.DeadlineAt.HasValue)
                    {
                        int left = (int)Math.Max(0, Math.Ceiling((st.DeadlineAt.Value - DateTime.UtcNow).TotalSeconds));
                        text += " (about " + (left / 60) + ":" + (left % 60).ToString("00", CultureInfo.InvariantCulture) + " left)";
                    }
                    return text;
                case "stopping_hosts":
                    return "Unloading models\u2026";
                case "closing":
                    return "Closing\u2026";
                default:
                    return "";
            }
        }

        /// <summary>
        /// For Windows logoff/shutdown, where there is no time for the full chain: the lifeline EOF, a few
        /// seconds, then the Job Object (SPEC 3.3 allows it at session end).
        /// </summary>
        internal void StopNow()
        {
            Process.CloseStdin();
            if (!Process.WaitForExitAsync(TimeSpan.FromSeconds(3)).Result)
            {
                Process.CloseJob();
            }
        }

        public void Dispose()
        {
            if (relay != null)
            {
                relay.Dispose();
                relay = null;
            }
            Api.Dispose();
            Process.Dispose();
        }
    }
    // ------------------------------------------------------------------------------------------------
    // The look: tokens, icon, splash, dialogs (SPEC 4.11, 18.3.5, 18.5.4)
    // ------------------------------------------------------------------------------------------------

    /// <summary>The colours of SPEC 18.3 (graphite surfaces, off-white ink, amber accent, red for errors).</summary>
    internal static class Tokens
    {
        internal static readonly Color Bg = Hex(0x0E0F11);
        internal static readonly Color Surface = Hex(0x15171A);
        internal static readonly Color Raised = Hex(0x1C1F23);
        internal static readonly Color Line = Hex(0x2C3036);
        internal static readonly Color LineStrong = Hex(0x6C727B);
        internal static readonly Color Ink = Hex(0xECEAE5);
        internal static readonly Color Ink2 = Hex(0xA6AAB1);
        internal static readonly Color Ink3 = Hex(0x8E939B);
        internal static readonly Color Amber = Hex(0xF2A93B);
        internal static readonly Color AmberHover = Hex(0xF5B85A);
        internal static readonly Color AmberInk = Hex(0x1A1206);
        internal static readonly Color Fail = Hex(0xF2665F);

        private static Color Hex(int rgb)
        {
            return Color.FromArgb(255, (rgb >> 16) & 0xFF, (rgb >> 8) & 0xFF, rgb & 0xFF);
        }
    }

    internal static class IconResource
    {
        /// <summary>The managed resource build.ps1 embeds (/resource:...,VoxPop.voxpop.ico).</summary>
        internal const string Name = "VoxPop.voxpop.ico";

        /// <summary>The application icon with all its frames; pick a size with new Icon(icon, size).</summary>
        internal static Icon Load()
        {
            using (Stream stream = typeof(IconResource).Assembly.GetManifestResourceStream(Name))
            {
                if (stream == null)
                {
                    throw new LauncherException("This VoxPop.exe was built without its icon resource. " +
                                                "Rebuild it with launcher\\build.ps1.");
                }
                return new Icon(stream);
            }
        }
    }

    /// <summary>
    /// Draws the splash (SPEC 18.5.4) at any scale into any Graphics, so the form and --render-splash share one
    /// painter. All positions are in logical pixels at 96 DPI and are multiplied by the scale.
    /// </summary>
    internal static class SplashArt
    {
        internal const int Width = 480;
        internal const int Height = 200;
        internal const int MaxStatus = 40;
        private const int TrackLeft = 148;
        private const int TrackRight = 452;
        private const int SweepWidth = 72;
        internal const double SweepSeconds = 1.6;

        [DllImport("user32.dll", EntryPoint = "SystemParametersInfoW", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SystemParametersInfo(uint action, uint param, ref int value, uint winIni);

        /// <summary>False when Windows' animation effects are off (SPI_GETCLIENTAREAANIMATION).</summary>
        internal static bool AnimationsOn()
        {
            try
            {
                int on = 1;
                if (SystemParametersInfo(0x1042, 0, ref on, 0))
                {
                    return on != 0;
                }
            }
            catch (Exception)
            {
            }
            return true;
        }

        /// <summary>
        /// The splash's icon art: the ICO's 128 px PNG frame, drawn scaled down (SPEC 18.5.4 names a 96 px frame, but
        /// the ICO has none, so the 128 px frame serves at every scale). System.Drawing.Icon cannot read PNG frames, so
        /// the ICO directory is read here.
        /// </summary>
        internal static Bitmap LoadLogo(Icon icon, double scale)
        {
            using (var stream = new MemoryStream())
            {
                icon.Save(stream); // an Icon built from the resource stream re-saves all its frames
                byte[] ico = stream.ToArray();
                int count = BitConverter.ToUInt16(ico, 4);
                for (int i = 0; i < count; i++)
                {
                    int entry = 6 + i * 16;
                    if (ico[entry] != 128)
                    {
                        continue;
                    }
                    int length = BitConverter.ToInt32(ico, entry + 8);
                    int offset = BitConverter.ToInt32(ico, entry + 12);
                    var png = new byte[length];
                    Array.Copy(ico, offset, png, 0, length);
                    using (var data = new MemoryStream(png))
                    using (var decoded = new Bitmap(data))
                    {
                        return new Bitmap(decoded);
                    }
                }
            }
            using (var frame = new Icon(icon, 48, 48))
            {
                return frame.ToBitmap();
            }
        }

        internal static string ElapsedText(TimeSpan t)
        {
            return ((int)t.TotalMinutes).ToString(CultureInfo.InvariantCulture) + ":" +
                   t.Seconds.ToString("00", CultureInfo.InvariantCulture);
        }

        internal static string Clip(string status)
        {
            status = status ?? "";
            return status.Length <= MaxStatus ? status : status.Substring(0, MaxStatus - 1) + "\u2026";
        }

        /// <param name="sweep">the sweep's position, 0 to 1 of its 1.6 s cycle</param>
        /// <param name="animated">false draws the still track (animation effects off)</param>
        internal static void Paint(Graphics g, double scale, Bitmap logo, string status, string hint, string time,
                                   double sweep, bool animated, bool fake)
        {
            float s = (float)scale;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.PixelOffsetMode = PixelOffsetMode.Half;
            float border = Math.Max(1f, (float)Math.Round(s));

            g.Clear(Tokens.Surface);
            using (var pen = new Pen(Tokens.Line, border))
            {
                g.DrawRectangle(pen, border / 2, border / 2, Width * s - border, Height * s - border);
            }
            if (logo != null)
            {
                g.DrawImage(logo, new RectangleF(28 * s, 52 * s, 96 * s, 96 * s));
            }

            Text(g, "VoxPop", "Segoe UI Semibold", 28, 148, 44, Tokens.Ink, s, false);
            Text(g, "Voice studio", "Segoe UI", 13, 148, 82, Tokens.Ink2, s, false);
            Text(g, Clip(status), "Segoe UI", 14, 148, 116, Tokens.Ink, s, false);
            Text(g, time, "Consolas", 14, 452, 116, Tokens.Ink2, s, true);

            // Progress: a 2 px track with a 72 px amber segment sweeping across it.
            float top = 146 * s, h = 2 * s;
            using (var brush = new SolidBrush(Tokens.Line))
            {
                g.FillRectangle(brush, TrackLeft * s, top, (TrackRight - TrackLeft) * s, h);
            }
            if (animated)
            {
                double span = (TrackRight - TrackLeft) + SweepWidth;
                double left = TrackLeft - SweepWidth + span * sweep;
                double from = Math.Max(left, TrackLeft), to = Math.Min(left + SweepWidth, TrackRight);
                if (to > from)
                {
                    using (var brush = new SolidBrush(Tokens.Amber))
                    {
                        g.FillRectangle(brush, (float)from * s, top, (float)(to - from) * s, h);
                    }
                }
            }
            else
            {
                using (var brush = new SolidBrush(Color.FromArgb(102, Tokens.Amber)))
                {
                    g.FillRectangle(brush, TrackLeft * s, top, (TrackRight - TrackLeft) * s, h);
                }
            }

            Text(g, hint ?? "", "Segoe UI", 12, 28, 172, Tokens.Ink3, s, false);
            Text(g, "Esc to cancel", "Segoe UI", 12, 452, 172, Tokens.Ink3, s, true);

            if (fake)
            {
                const string badge = "Fake workers";
                using (var font = new Font("Segoe UI", 11 * s, FontStyle.Regular, GraphicsUnit.Pixel))
                {
                    SizeF size = g.MeasureString(badge, font, 1000, StringFormat.GenericTypographic);
                    float bw = size.Width + 20 * s, bh = 20 * s;
                    float bx = (Width - 16) * s - bw, by = 16 * s;
                    using (var path = Pill(bx, by, bw, bh))
                    using (var pen = new Pen(Tokens.Line, Math.Max(1f, s)))
                    {
                        pen.DashStyle = DashStyle.Dash;
                        g.DrawPath(pen, path);
                    }
                    using (var brush = new SolidBrush(Tokens.Ink2))
                    {
                        g.DrawString(badge, font, brush, bx + 10 * s, by + (bh - size.Height) / 2,
                                     StringFormat.GenericTypographic);
                    }
                }
            }
        }

        private static GraphicsPath Pill(float x, float y, float w, float h)
        {
            var path = new GraphicsPath();
            path.AddArc(x, y, h, h, 90, 180);
            path.AddArc(x + w - h, y, h, h, 270, 180);
            path.CloseFigure();
            return path;
        }

        /// <summary>Draws one line; (x, top) in logical pixels, x being the right edge when rightAlign.</summary>
        private static void Text(Graphics g, string text, string family, float px, float x, float top, Color color,
                                 float s, bool rightAlign)
        {
            if (string.IsNullOrEmpty(text))
            {
                return;
            }
            using (var font = new Font(family, px * s, FontStyle.Regular, GraphicsUnit.Pixel))
            using (var brush = new SolidBrush(color))
            {
                StringFormat format = StringFormat.GenericTypographic;
                float left = x * s;
                if (rightAlign)
                {
                    left -= g.MeasureString(text, font, 10000, format).Width;
                }
                g.DrawString(text, font, brush, left, top * s, format);
            }
        }

        /// <summary>--render-splash: writes the four review PNGs and returns. Starts nothing.</summary>
        internal static void Render(string dir, Icon icon)
        {
            Directory.CreateDirectory(dir);
            RenderOne(Path.Combine(dir, "splash-100.png"), icon, 1.0, false, true);
            RenderOne(Path.Combine(dir, "splash-150.png"), icon, 1.5, false, true);
            RenderOne(Path.Combine(dir, "splash-fake-100.png"), icon, 1.0, true, true);
            RenderOne(Path.Combine(dir, "splash-reduced-100.png"), icon, 1.0, false, false);
        }

        private static void RenderOne(string file, Icon icon, double scale, bool fake, bool animated)
        {
            using (Bitmap logo = LoadLogo(icon, scale))
            using (var bitmap = new Bitmap((int)Math.Round(Width * scale), (int)Math.Round(Height * scale)))
            {
                bitmap.SetResolution(96f, 96f);
                using (Graphics g = Graphics.FromImage(bitmap))
                {
                    Paint(g, scale, logo, "Starting the engine\u2026",
                          "The first start after a reboot can take a minute", "0:12", 0.4, animated, fake);
                }
                bitmap.Save(file, System.Drawing.Imaging.ImageFormat.Png);
            }
        }
    }

    /// <summary>
    /// The start / restart / quit splash (SPEC 18.5.4): a borderless, centred, anti-aliased panel that scales by the
    /// system DPI. Esc or Alt+F4 asks to cancel.
    /// </summary>
    internal sealed class SplashForm : Form
    {
        private readonly double scale;
        private readonly Bitmap logo;
        private readonly bool fake;
        private readonly bool animated;
        private readonly Stopwatch clock = Stopwatch.StartNew();
        private readonly System.Windows.Forms.Timer animation = new System.Windows.Forms.Timer();
        private string status;
        private string hint;
        private bool closingByApp;

        /// <summary>Raised when the user presses Esc or tries to close the splash.</summary>
        public event EventHandler CancelRequested;

        public SplashForm(Icon icon, bool fake, string status, string hint)
        {
            this.fake = fake;
            this.status = SplashArt.Clip(status);
            this.hint = hint ?? "";
            animated = SplashArt.AnimationsOn();
            Text = "VoxPop";
            Icon = icon;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            ShowInTaskbar = true;
            KeyPreview = true;
            DoubleBuffered = true;
            BackColor = Tokens.Surface;
            using (Graphics screen = Graphics.FromHwnd(IntPtr.Zero))
            {
                scale = Math.Max(1.0, screen.DpiX / 96.0);
            }
            logo = SplashArt.LoadLogo(icon, scale);
            ClientSize = new Size((int)Math.Round(SplashArt.Width * scale), (int)Math.Round(SplashArt.Height * scale));
            // 20 frames a second while the sweep runs; with animation effects off only the timer ticks, each second.
            animation.Interval = animated ? 50 : 1000;
            animation.Tick += delegate { Invalidate(); };
            animation.Start();
        }

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            try
            {
                int round = 2; // DWMWCP_ROUND; the corners stay square if this fails (Windows 10)
                DwmSetWindowAttribute(Handle, 33, ref round, sizeof(int));
            }
            catch (Exception)
            {
            }
        }

        /// <summary>Sentence-case status (at most 40 characters) and an optional one-line hint.</summary>
        public void SetStatus(string newStatus, string newHint)
        {
            status = SplashArt.Clip(newStatus);
            hint = newHint ?? "";
            Invalidate();
        }

        public void RestartClock()
        {
            clock.Restart();
        }

        /// <summary>Closes the splash from code (any other close attempt counts as a cancel request).</summary>
        public void CloseByApp()
        {
            closingByApp = true;
            Close();
        }

        private void RaiseCancel()
        {
            EventHandler handler = CancelRequested;
            if (handler != null)
            {
                handler(this, EventArgs.Empty);
            }
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Escape)
            {
                e.Handled = true;
                RaiseCancel();
            }
            base.OnKeyDown(e);
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (!closingByApp && e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;
                RaiseCancel();
            }
            base.OnFormClosing(e);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            double sweep = (clock.Elapsed.TotalSeconds % SplashArt.SweepSeconds) / SplashArt.SweepSeconds;
            SplashArt.Paint(e.Graphics, scale, logo, status, hint, SplashArt.ElapsedText(clock.Elapsed), sweep,
                            animated, fake);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                animation.Dispose();
                logo.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    internal enum CloseChoice
    {
        KeepRunning,
        PauseAndQuit,
        Reopen
    }

    /// <summary>The close_behaviour = "ask" dialog, shown when the window closes while jobs are still left.</summary>
    internal sealed class AskCloseForm : Form
    {
        private readonly Font font = new Font("Segoe UI", 10F);

        public AskCloseForm(int jobsLeft, Icon icon)
        {
            SuspendLayout();
            AutoScaleDimensions = new SizeF(96F, 96F);
            AutoScaleMode = AutoScaleMode.Dpi;
            Text = "VoxPop";
            Icon = icon;
            Font = font;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            TopMost = true;
            BackColor = Tokens.Raised;
            ForeColor = Tokens.Ink;
            ClientSize = new Size(470, 196);
            // Closing the dialog any other way keeps the work going: the choice that loses nothing.
            Choice = CloseChoice.KeepRunning;

            var message = new Label();
            message.AutoSize = false;
            message.Location = new Point(20, 16);
            message.Size = new Size(430, 116);
            message.Text = "The VoxPop window is closed, but " + TextUtil.Plural(jobsLeft, "job is", "jobs are") +
                           " still waiting or running." + Environment.NewLine + Environment.NewLine +
                           "Keep VoxPop running in the tray until the queue is done, or pause the queue and " +
                           "quit? Paused jobs carry on the next time you start VoxPop.";
            Controls.Add(message);

            Button keep = AddButton("Keep running", CloseChoice.KeepRunning, 20);
            AddButton("Pause and quit", CloseChoice.PauseAndQuit, 170);
            AddButton("Reopen window", CloseChoice.Reopen, 320);
            AcceptButton = keep;
            CancelButton = keep;
            ResumeLayout(false);
        }

        public CloseChoice Choice { get; private set; }

        private Button AddButton(string text, CloseChoice choice, int x)
        {
            var button = new Button();
            button.Text = text;
            button.Location = new Point(x, 144);
            button.Size = new Size(130, 34);
            button.FlatStyle = FlatStyle.Flat;
            bool primary = choice == CloseChoice.KeepRunning;
            button.FlatAppearance.BorderColor = primary ? Tokens.Amber : Tokens.LineStrong;
            button.FlatAppearance.BorderSize = 1;
            button.BackColor = primary ? Tokens.Amber : Tokens.Surface;
            button.ForeColor = primary ? Tokens.AmberInk : Tokens.Ink;
            button.UseVisualStyleBackColor = false;
            button.Click += delegate
            {
                Choice = choice;
                DialogResult = DialogResult.OK;
            };
            Controls.Add(button);
            return button;
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                font.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    /// <summary>
    /// A two-button question for the quit chain (the hung and backstop dialogs). It is not modal, so the chain can
    /// dismiss it if the engine exits meanwhile. The first button is the default; closing the dialog chooses it.
    /// </summary>
    internal sealed class ChoiceForm : Form
    {
        private readonly Font font = new Font("Segoe UI", 10F);
        private bool answered;

        public ChoiceForm(string message, string keepText, string otherText, Icon icon)
        {
            SuspendLayout();
            AutoScaleDimensions = new SizeF(96F, 96F);
            AutoScaleMode = AutoScaleMode.Dpi;
            Text = "VoxPop";
            Icon = icon;
            Font = font;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            TopMost = true;
            BackColor = Tokens.Raised;
            ForeColor = Tokens.Ink;
            ClientSize = new Size(500, 214);

            var label = new Label();
            label.AutoSize = false;
            label.Location = new Point(20, 16);
            label.Size = new Size(460, 108);
            label.Text = message;
            Controls.Add(label);

            Button keep = AddButton(keepText, false, 20, 140);
            AddButton(otherText, true, 170, 310);
            AcceptButton = keep;
            CancelButton = keep;
            ResumeLayout(false);
        }

        /// <summary>Raised once with true when the second button was chosen.</summary>
        public event Action<bool> Answered;

        private Button AddButton(string text, bool other, int x, int width)
        {
            var button = new Button();
            button.Text = text;
            button.Location = new Point(x, 140);
            button.Size = new Size(width, 56);
            button.FlatStyle = FlatStyle.Flat;
            // The first button is the default (amber); the second is the risky one, so only its label is red.
            button.FlatAppearance.BorderColor = other ? Tokens.LineStrong : Tokens.Amber;
            button.FlatAppearance.BorderSize = 1;
            button.BackColor = other ? Tokens.Surface : Tokens.Amber;
            button.ForeColor = other ? Tokens.Fail : Tokens.AmberInk;
            button.UseVisualStyleBackColor = false;
            button.Click += delegate
            {
                Answer(other);
                Close();
            };
            Controls.Add(button);
            return button;
        }

        private void Answer(bool other)
        {
            if (answered)
            {
                return;
            }
            answered = true;
            Action<bool> handler = Answered;
            if (handler != null)
            {
                handler(other);
            }
        }

        protected override void OnFormClosed(FormClosedEventArgs e)
        {
            Answer(false);
            base.OnFormClosed(e);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                font.Dispose();
            }
            base.Dispose(disposing);
        }
    }

    internal static class Dialogs
    {
        /// <summary>
        /// A message box that comes to the front: a tray app has no window of its own, and an ownerless message
        /// box would often open behind whatever the user is looking at.
        /// </summary>
        internal static DialogResult Show(string text, string caption, MessageBoxButtons buttons, MessageBoxIcon icon)
        {
            using (var owner = new Form())
            {
                owner.ShowInTaskbar = false;
                owner.FormBorderStyle = FormBorderStyle.None;
                owner.StartPosition = FormStartPosition.Manual;
                owner.Location = new Point(-32000, -32000);
                owner.Size = new Size(1, 1);
                owner.TopMost = true;
                owner.Show();
                owner.Activate();
                return MessageBox.Show(owner, text, caption, buttons, icon);
            }
        }
    }
    // ------------------------------------------------------------------------------------------------
    // The tray application
    // ------------------------------------------------------------------------------------------------

    /// <summary>
    /// The tray supervisor: owns the engine session, the splash, the tray icon and menu, the status polling, the
    /// window-closed logic and the quit chain. Everything here runs on the UI thread; engine work is awaited,
    /// never blocked on. A start or restart in progress owns the completion of a quit requested meanwhile.
    /// </summary>
    internal sealed class TrayApp : ApplicationContext
    {
        private enum State
        {
            Starting,
            Running,
            Lost,
            Restarting,
            Quitting
        }

        private const string Name = "VoxPop";
        private const string Dash = " \u2014 ";
        private const string FirstStartHint = "FIRST START AFTER A REBOOT CAN TAKE A MINUTE";
        private const int ReceiptMilliseconds = 5000;
        /// <summary>"Window closed" needs this long with no UI connected (SPEC 18).</summary>
        private static readonly TimeSpan WindowClosedAfter = TimeSpan.FromSeconds(5);
        /// <summary>Time a new window gets to load and connect before "never connected" counts as closed.</summary>
        private static readonly TimeSpan WindowConnectGrace = TimeSpan.FromSeconds(30);
        /// <summary>A quick double click on the tray icon must not open two windows.</summary>
        private static readonly TimeSpan ReopenDebounce = TimeSpan.FromSeconds(3);

        private readonly LauncherOptions options;
        private readonly AppPaths paths;
        private readonly SingleInstance instance;
        private readonly SynchronizationContext ui;
        private readonly Icon appIcon;
        private readonly Icon trayImage;
        private readonly NotifyIcon tray;
        private readonly ContextMenuStrip menu;
        private readonly Font boldFont;
        private readonly ToolStripMenuItem statusItem;
        private readonly ToolStripMenuItem openItem;
        private readonly ToolStripMenuItem pauseItem;
        private readonly ToolStripMenuItem unloadItem;
        private readonly ToolStripMenuItem libraryItem;
        private readonly ToolStripMenuItem restartItem;
        private readonly ToolStripMenuItem quitItem;
        private readonly System.Windows.Forms.Timer statusTimer = new System.Windows.Forms.Timer();
        private readonly System.Windows.Forms.Timer hostTimer = new System.Windows.Forms.Timer();
        private readonly RegisteredWaitHandle openWait;

        private State state;
        /// <summary>A start or restart is in progress; it completes any quit requested meanwhile.</summary>
        private bool flowActive;
        /// <summary>The pending quit's options, kept for the flow that completes it.</summary>
        private bool quitPauseFirst;
        private string quitNote;
        private CancellationTokenSource startCancel;
        /// <summary>The throwaway root of --fake, made at the first start and removed after the quit.</summary>
        private FakeRoot fakeRoot;
        private EngineSession session;
        private SplashForm splash;
        private EngineStatus lastStatus;
        private bool statusFailing;
        private bool pollBusy;
        private bool pollCrashLogged;
        private bool hostBusy;
        private bool hostFailing;
        private bool askOpen;
        private bool keepAwake;
        /// <summary>Background mode: the window is closed and the work finishes before VoxPop quits.</summary>
        private bool background;
        private string libraryWin;
        private DateTime lastOpenRequest = DateTime.MinValue;
        private readonly HashSet<string> alertsSeen = new HashSet<string>();
        private int powerEpoch;
        private Process chrome;
        private bool windowOpen;
        private bool uiSeen;
        private DateTime windowOpenedAt;
        private DateTime? zeroClientsSince;

        public TrayApp(LauncherOptions options, AppPaths paths, EventWaitHandle openEvent, SingleInstance instance)
        {
            this.options = options;
            this.paths = paths;
            this.instance = instance;
            ui = SynchronizationContext.Current;
            appIcon = IconResource.Load();
            // SmallIconSize follows the DPI (16, 20, 24, 32 ...), so the tray gets a real frame, not a resample.
            trayImage = new Icon(appIcon, SystemInformation.SmallIconSize);

            menu = new ContextMenuStrip();
            boldFont = new Font(menu.Font, FontStyle.Bold);
            statusItem = new ToolStripMenuItem("Starting\u2026");
            statusItem.Enabled = false;
            menu.Items.Add(statusItem);
            menu.Items.Add(new ToolStripSeparator());
            openItem = AddItem("Open VoxPop", delegate { OpenRequested(); });
            openItem.Font = boldFont;
            pauseItem = AddItem("Pause work", delegate { Run(TogglePauseAsync, "Pausing or resuming the queue"); });
            unloadItem = AddItem("Unload models (free VRAM)", delegate { Run(UnloadAsync, "Unloading the models"); });
            libraryItem = AddItem("Open library folder", delegate { if (libraryWin != null) { OpenFolder(libraryWin); } });
            libraryItem.Enabled = false;
            AddItem("Open logs", delegate { OpenFolder(paths.LogDir); });
            menu.Items.Add(new ToolStripSeparator());
            restartItem = AddItem("Restart engine", delegate { Run(RestartEngineAsync, "Restarting the engine"); });
            quitItem = AddItem("Quit", delegate { Run(QuitFromMenuAsync, "Quitting"); });

            tray = new NotifyIcon();
            tray.Icon = trayImage;
            tray.Text = Name;
            tray.ContextMenuStrip = menu;
            tray.MouseClick += delegate(object sender, MouseEventArgs e)
            {
                if (e.Button == MouseButtons.Left)
                {
                    OpenRequested();
                }
            };
            tray.Visible = true;

            statusTimer.Interval = 2000;
            statusTimer.Tick += OnStatusTimer;
            hostTimer.Interval = 5000;
            hostTimer.Tick += OnHostTimer;

            // A second launcher signals this event; answer on the UI thread.
            openWait = ThreadPool.RegisterWaitForSingleObject(openEvent,
                delegate { ui.Post(delegate { OpenRequested(); }, null); }, null, Timeout.Infinite, false);
            SystemEvents.SessionEnded += OnSessionEnded;
            SystemEvents.PowerModeChanged += OnPowerModeChanged;

            state = State.Starting;
            UpdateTray();
            Run(() => StartEngineAsync(false), "Starting the engine");
        }

        public int ExitCode { get; private set; }

        private ToolStripMenuItem AddItem(string text, EventHandler onClick)
        {
            var item = new ToolStripMenuItem(text);
            item.Click += onClick;
            menu.Items.Add(item);
            return item;
        }

        /// <summary>Runs an async UI action; an unexpected failure is logged and shown, never lost.</summary>
        private async void Run(Func<Task> action, string what)
        {
            try
            {
                await action();
            }
            catch (Exception ex)
            {
                Log.Error(what + " failed: " + ex);
                ShowMessage(what + " failed: " + ex.Message + Environment.NewLine + Environment.NewLine + "Details: " + Log.FilePath,
                    MessageBoxIcon.Error);
            }
        }

        // ---- start, restart, quit ----------------------------------------------------------------------

        private async Task StartEngineAsync(bool restart)
        {
            flowActive = true;
            try
            {
                while (true)
                {
                    state = restart ? State.Restarting : State.Starting;
                    UpdateTray();
                    ShowSplash(restart ? "RESTARTING ENGINE" : "STARTING ENGINE", restart ? "" : FirstStartHint);
                    EngineSession started = null;
                    EngineStartException failure = null;
                    startCancel = new CancellationTokenSource();
                    try
                    {
                        if (options.Fake && fakeRoot == null)
                        {
                            try
                            {
                                fakeRoot = await Task.Run(() => FakeRoot.Create(paths, "launcher-fake"));
                                Log.Info("Fake mode: throwaway root " + fakeRoot.Path);
                            }
                            catch (LauncherException ex)
                            {
                                throw new EngineStartException("startup", ex.Message, null);
                            }
                        }
                        // Step 2 again on every attempt, Retry included: a port may have been taken or freed.
                        List<int> ports = EngineSession.PickPorts(options.Port);
                        List<string> args = EngineCommand.Arguments(paths, ports, false, fakeRoot);
                        started = await EngineSession.StartAsync(paths, args, ports, options.Fake, fakeRoot, ui,
                            SetSplashStatus, startCancel.Token);
                    }
                    catch (EngineStartException ex)
                    {
                        failure = ex;
                    }
                    catch (OperationCanceledException)
                    {
                        // Only a quit request cancels a start; it is finished just below.
                    }
                    finally
                    {
                        startCancel.Dispose();
                        startCancel = null;
                    }

                    if (state == State.Quitting)
                    {
                        // Quit (or Esc on the splash) while starting: stop whatever started, then finish the quit.
                        StopReport report = null;
                        if (started != null)
                        {
                            report = await started.StopAsync("quit", MakeStopHooks());
                            started.Dispose();
                        }
                        await FinishQuitAsync(report, quitNote);
                        return;
                    }
                    if (failure != null)
                    {
                        Log.Error("The engine could not start: " + failure.Message + Environment.NewLine +
                                  string.Join(Environment.NewLine, failure.Tail));
                        CloseSplash();
                        bool retry = AskRetry(failure);
                        if (state == State.Quitting || !retry)
                        {
                            ExitCode = 1;
                            state = State.Quitting;
                            await FinishQuitAsync(null, quitNote ?? "The engine did not start.");
                            return;
                        }
                        restart = false;
                        continue;
                    }

                    AttachSession(started);
                    if (options.NoBrowser)
                    {
                        Notify(Name, "The engine is running at " + started.Api.BaseUrl +
                                     " (--no-browser). Click the tray icon to open the window.", ToolTipIcon.Info);
                    }
                    else
                    {
                        SetSplashStatus("OPENING WINDOW");
                        await OpenWindowAsync();
                    }
                    CloseSplash();
                    if (state == State.Quitting)
                    {
                        // Quit (or Esc) arrived while the window was being opened: this flow still owns it.
                        await CompleteQuitAsync();
                    }
                    return;
                }
            }
            finally
            {
                flowActive = false;
            }
        }

        private bool AskRetry(EngineStartException failure)
        {
            var text = new StringBuilder();
            text.AppendLine(failure.Message);
            string[] tail = failure.Tail;
            if (tail.Length > 0)
            {
                text.AppendLine();
                text.AppendLine("Last engine output:");
                foreach (string line in tail.Skip(Math.Max(0, tail.Length - 15)))
                {
                    text.AppendLine("  " + TextUtil.Clamp(line, 160));
                }
            }
            text.AppendLine();
            text.Append("Logs: " + paths.LogDir);
            return Dialogs.Show(text.ToString(), "VoxPop could not start", MessageBoxButtons.RetryCancel,
                MessageBoxIcon.Error) == DialogResult.Retry;
        }

        private void AttachSession(EngineSession started)
        {
            session = started;
            libraryWin = started.Info.LibraryWin;
            state = State.Running;
            lastStatus = null;
            statusFailing = false;
            started.Process.Exited += delegate { ui.Post(delegate { OnEngineExited(started); }, null); };
            // The engine may have died before the handler was attached; OnEngineExited ignores a second call.
            if (started.Process.HasExited)
            {
                ui.Post(delegate { OnEngineExited(started); }, null);
            }
            statusTimer.Start();
            hostTimer.Start();
            UpdateTray();
            OnStatusTimer(this, EventArgs.Empty);
            OnHostTimer(this, EventArgs.Empty);
        }

        private void OnEngineExited(EngineSession exited)
        {
            if (exited != session || state != State.Running)
            {
                return; // a deliberate stop, or already handled
            }
            session = null;
            state = State.Lost;
            statusTimer.Stop();
            hostTimer.Stop();
            windowOpen = false;
            background = false;
            SetKeepAwake(false);
            string[] tail = exited.Process.Tail();
            Log.Error("The engine stopped unexpectedly (exit code " + exited.Process.ExitCode + ", VP_EXIT " +
                      (exited.Process.ExitReason ?? "not printed") + "). Last output:" + Environment.NewLine +
                      string.Join(Environment.NewLine, tail.Skip(Math.Max(0, tail.Length - 20))));
            exited.Dispose();
            Notify("VoxPop\u2019s engine stopped", "The engine stopped unexpectedly. Choose Restart engine in the tray menu.",
                ToolTipIcon.Warning);
            UpdateTray();
        }

        private async Task RestartEngineAsync()
        {
            if (state == State.Lost)
            {
                await StartEngineAsync(true);
                return;
            }
            if (state != State.Running)
            {
                return;
            }
            flowActive = true;
            try
            {
                Log.Info("Restarting the engine (tray menu)");
                state = State.Restarting;
                statusTimer.Stop();
                hostTimer.Stop();
                windowOpen = false;
                background = false;
                SetKeepAwake(false);
                UpdateTray();
                ShowSplash("RESTARTING ENGINE", "");
                EngineSession current = session;
                session = null;
                StopReport report = await current.StopAsync(state == State.Quitting ? "quit" : "restart", MakeStopHooks());
                current.Dispose();
                if (state == State.Quitting)
                {
                    await FinishQuitAsync(report, quitNote);
                    return;
                }
            }
            finally
            {
                flowActive = false;
            }
            await StartEngineAsync(true);
        }

        /// <summary>The splash lines and questions of the quit chain's drain (SPEC 4.10 step 4).</summary>
        private StopHooks MakeStopHooks()
        {
            var hooks = new StopHooks();
            hooks.Status = delegate(string status, string hint)
            {
                if (splash == null)
                {
                    ShowSplash(status, hint);
                }
                else
                {
                    splash.SetStatus(status, hint);
                }
            };
            hooks.Ask = delegate(string message, string keep, string other, CancellationToken dismiss)
            {
                var answer = new TaskCompletionSource<bool>();
                var form = new ChoiceForm(message, keep, other, appIcon);
                form.Answered += delegate(bool chosenOther) { answer.TrySetResult(chosenOther); };
                dismiss.Register(delegate { ui.Post(delegate { form.Close(); }, null); });
                form.FormClosed += delegate { form.Dispose(); };
                form.Show();
                form.Activate();
                return answer.Task;
            };
            return hooks;
        }

        private async Task QuitFromMenuAsync()
        {
            bool busy = state == State.Running && lastStatus != null && lastStatus.Busy;
            if (busy)
            {
                DialogResult answer = Dialogs.Show(
                    TextUtil.Plural(lastStatus.JobsLeft, "job is", "jobs are") + " still waiting or running." +
                    Environment.NewLine + Environment.NewLine +
                    "Quit anyway? They stay in the queue, paused, until you start VoxPop again.",
                    Name, MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                if (answer != DialogResult.Yes)
                {
                    return;
                }
            }
            await QuitAsync("Quit chosen from the tray menu", busy, null);
        }

        /// <summary>The quit chain, then the "Released X.X GB VRAM" receipt and exit. note prefixes the receipt.</summary>
        private async Task QuitAsync(string reason, bool pauseFirst, string note)
        {
            if (state == State.Quitting)
            {
                return;
            }
            Log.Info("Quitting: " + reason);
            state = State.Quitting;
            quitPauseFirst = pauseFirst;
            quitNote = note;
            SetKeepAwake(true); // the chain may drain a leased section; the PC must not sleep under it (SPEC 4.9)
            statusTimer.Stop();
            hostTimer.Stop();
            UpdateTray();
            if (flowActive)
            {
                // A start or restart is running: it sees the new state at its next step and finishes the quit.
                if (startCancel != null)
                {
                    startCancel.Cancel();
                }
                return;
            }
            await CompleteQuitAsync();
        }

        /// <summary>Stops the attached session (pausing the queue first if asked) and shows the receipt.</summary>
        private async Task CompleteQuitAsync()
        {
            StopReport report = null;
            EngineSession current = session;
            session = null;
            if (current != null)
            {
                if (quitPauseFirst)
                {
                    await PauseQueueAsync(current);
                }
                report = await current.StopAsync("quit", MakeStopHooks());
                current.Dispose();
            }
            await FinishQuitAsync(report, quitNote);
        }

        private static async Task PauseQueueAsync(EngineSession current)
        {
            try
            {
                await current.Api.PostAsync("/api/v1/admin/queue", new Dictionary<string, object> { { "action", "pause" } },
                    Timeouts.Request);
                Log.Info("Queue paused before quitting");
            }
            catch (EngineApiException ex)
            {
                // The jobs are safe either way: the engine brings an interrupted queue back paused.
                Log.Warn("Could not pause the queue before quitting: " + ex.Message);
            }
        }

        private async Task FinishQuitAsync(StopReport report, string note)
        {
            SetKeepAwake(false);
            CloseSplash();
            // The engine is down, so a new launcher may start while the receipt is still on screen.
            try
            {
                instance.Release();
            }
            catch (ApplicationException ex)
            {
                Log.Error("Could not release the single-instance mutex: " + ex.Message);
            }
            string text;
            if (report != null)
            {
                text = (note != null ? note + " " : "") + report.Receipt();
            }
            else
            {
                text = note ?? "The engine was not running.";
            }
            Log.Info("Receipt: " + text);
            UpdateTray();
            Notify("VoxPop closed", text, ToolTipIcon.Info);
            // The balloon disappears with the tray icon, so keep the icon until it has been read.
            await Task.Delay(ReceiptMilliseconds);
            // SPEC 4.10 step 8: fake mode only, and only after a graceful end; otherwise the root is left and logged.
            if (fakeRoot != null)
            {
                if (report != null && report.Graceful)
                {
                    string problem = await Task.Run(() => fakeRoot.Remove(paths));
                    Log.Info(problem == null ? "Removed the throwaway root " + fakeRoot.Path : "Throwaway root not removed: " + problem);
                }
                else
                {
                    Log.Info("Throwaway root left in place (the engine did not end gracefully): " + fakeRoot.Path);
                }
                fakeRoot = null;
            }
            ExitThread();
        }

        /// <summary>
        /// The session is really ending (SessionEnded, not SessionEnding, which another program may still veto).
        /// There is no time for the full chain: lifeline EOF, a moment, then the Job Object, and exit.
        /// </summary>
        private void OnSessionEnded(object sender, SessionEndedEventArgs e)
        {
            Log.Info("Windows is ending the session (" + e.Reason + "); stopping the engine now");
            state = State.Quitting;
            statusTimer.Stop();
            hostTimer.Stop();
            EngineSession current = session;
            session = null;
            if (current != null)
            {
                current.StopNow();
                current.Dispose();
            }
            background = false;
            SetKeepAwake(false);
            ExitThread();
        }

        // ---- the window --------------------------------------------------------------------------------

        private void OpenRequested()
        {
            switch (state)
            {
                case State.Running:
                    Run(OpenWindowAsync, "Opening the window");
                    break;
                case State.Lost:
                    Run(RestartEngineAsync, "Restarting the engine");
                    break;
                case State.Starting:
                case State.Restarting:
                    if (splash != null)
                    {
                        splash.Activate();
                    }
                    break;
                case State.Quitting:
                    Notify(Name, "VoxPop is closing. Start it again in a moment.", ToolTipIcon.Info);
                    break;
            }
        }

        private async Task OpenWindowAsync()
        {
            EngineSession current = session;
            if (state != State.Running || current == null)
            {
                return;
            }
            if (DateTime.UtcNow - lastOpenRequest < ReopenDebounce)
            {
                return; // requests within 3 s of the last are ignored (SPEC 4.9)
            }
            lastOpenRequest = DateTime.UtcNow;
            background = false; // the user is back: no more "finishing in the background"
            if (lastStatus != null && lastStatus.UiClients > 0 && FocusChrome())
            {
                windowOpen = true;
                return;
            }
            string chromeExe = Chrome.Find();
            if (chromeExe == null)
            {
                Log.Error("Google Chrome was not found");
                ShowMessage("VoxPop opens in a Google Chrome app window, but Google Chrome was not found." +
                            Environment.NewLine + Environment.NewLine +
                            "Install Chrome from https://www.google.com/chrome/ and open VoxPop again.",
                    MessageBoxIcon.Error);
                return;
            }
            string nonce = Secrets.NewToken(16);
            try
            {
                await current.Api.PostAsync("/api/v1/admin/nonces", new Dictionary<string, object> { { "nonce", nonce } },
                    Timeouts.Request);
            }
            catch (EngineApiException ex)
            {
                Log.Error("Registering the window nonce failed: " + ex.Message);
                ShowMessage("VoxPop could not open its window: the engine refused the sign-in (" + ex.Message + ").",
                    MessageBoxIcon.Error);
                return;
            }
            if (current != session || state != State.Running)
            {
                return; // the engine stopped while the nonce was being registered
            }
            Process launched;
            try
            {
                launched = Chrome.Launch(chromeExe, current.Api.BaseUrl + "/#k=" + nonce, paths.ChromeProfileDir);
            }
            catch (Win32Exception ex)
            {
                Log.Error("Starting Chrome failed: " + ex.Message);
                ShowMessage("Google Chrome could not be started (" + chromeExe + "): " + ex.Message, MessageBoxIcon.Error);
                return;
            }
            Log.Info("Opened the window: " + chromeExe + " (pid " + launched.Id + ")");
            // With our browser process still alive, the new window opens inside it and this new process exits at
            // once (Chrome hands the URL over), so keep watching the one that lives.
            if (chrome == null || ProcessUtil.HasExitedSafe(chrome))
            {
                if (chrome != null)
                {
                    chrome.Dispose();
                }
                chrome = launched;
            }
            else
            {
                launched.Dispose();
            }
            windowOpen = true;
            uiSeen = false;
            zeroClientsSince = null;
            windowOpenedAt = DateTime.UtcNow;
        }

        private bool FocusChrome()
        {
            if (chrome == null || ProcessUtil.HasExitedSafe(chrome))
            {
                return false;
            }
            IntPtr window;
            try
            {
                chrome.Refresh();
                window = chrome.MainWindowHandle;
            }
            catch (InvalidOperationException)
            {
                return false; // it exited in the meantime
            }
            if (window == IntPtr.Zero)
            {
                return false;
            }
            if (NativeMethods.IsIconic(window))
            {
                NativeMethods.ShowWindow(window, NativeMethods.SW_RESTORE);
            }
            return NativeMethods.SetForegroundWindow(window);
        }

        /// <summary>
        /// Window closed = our Chrome process has exited and no UI has been connected for 5 s (SPEC 18). When Chrome
        /// handed the window to an existing browser and exited at once, the UI connection count alone decides.
        /// </summary>
        private void CheckWindow(EngineStatus status)
        {
            if (!windowOpen)
            {
                return;
            }
            DateTime now = DateTime.UtcNow;
            if (status.UiClients > 0)
            {
                uiSeen = true;
                zeroClientsSince = null;
                return;
            }
            if (!zeroClientsSince.HasValue)
            {
                zeroClientsSince = now;
            }
            bool chromeGone = chrome == null || ProcessUtil.HasExitedSafe(chrome);
            bool settled = uiSeen || now - windowOpenedAt > WindowConnectGrace;
            if (chromeGone && settled && now - zeroClientsSince.Value >= WindowClosedAfter)
            {
                windowOpen = false;
                Log.Info("The window was closed (" + (uiSeen ? "its page disconnected" : "its page never connected") + ")");
                OnWindowClosed(status);
            }
        }

        private void OnWindowClosed(EngineStatus status)
        {
            if (!status.Busy)
            {
                Run(() => QuitAsync("the window was closed and nothing is running", false, null), "Quitting");
                return;
            }
            switch (status.CloseBehaviour)
            {
                case "keep_running":
                    EnterBackground(status);
                    break;
                case "pause_quit":
                    Run(() => QuitAsync("the window was closed (close behaviour: pause and quit)", true,
                        "Queue paused; " + TextUtil.Plural(status.JobsLeft, "job carries", "jobs carry") + " on next time."),
                        "Quitting");
                    break;
                case "ask":
                    AskOnClose(status);
                    break;
                default:
                    // Unknown setting: keep the work going, which is the choice that loses nothing.
                    Log.Warn("Unknown close_behaviour '" + status.CloseBehaviour + "'; keeping the jobs running in the tray");
                    EnterBackground(status);
                    break;
            }
        }

        private void AskOnClose(EngineStatus status)
        {
            if (askOpen)
            {
                return;
            }
            askOpen = true;
            CloseChoice choice;
            try
            {
                using (var dialog = new AskCloseForm(status.JobsLeft, appIcon))
                {
                    dialog.ShowDialog();
                    choice = dialog.Choice;
                }
            }
            finally
            {
                askOpen = false;
            }
            if (state != State.Running)
            {
                return; // the engine stopped, or a quit began, while the dialog was open
            }
            Log.Info("Close dialog: " + choice);
            switch (choice)
            {
                case CloseChoice.KeepRunning:
                    EnterBackground(lastStatus ?? status);
                    break;
                case CloseChoice.PauseAndQuit:
                    Run(() => QuitAsync("the window was closed (chosen: pause and quit)", true,
                        "Queue paused; the jobs carry on next time."), "Quitting");
                    break;
                case CloseChoice.Reopen:
                    Run(OpenWindowAsync, "Reopening the window");
                    break;
            }
        }

        private void EnterBackground(EngineStatus status)
        {
            background = true;
            SetKeepAwake(true);
            Log.Info("The window is closed with " + status.JobsLeft + " work item(s) left: finishing in the background");
            Notify(Name, "Finishing in the background: " + status.Summary() +
                         ". VoxPop quits when the work is done; click the tray icon to reopen it.", ToolTipIcon.Info);
            UpdateTray();
        }

        /// <summary>
        /// Keep-awake (ES_CONTINUOUS | ES_SYSTEM_REQUIRED) follows "busy" and the quit chain (SPEC 4.9). The request
        /// belongs to the calling thread, which is why this only ever runs on the long-lived UI thread.
        /// </summary>
        private void SetKeepAwake(bool on)
        {
            if (on == keepAwake)
            {
                return;
            }
            uint flags = on ? NativeMethods.ES_CONTINUOUS | NativeMethods.ES_SYSTEM_REQUIRED : NativeMethods.ES_CONTINUOUS;
            if (NativeMethods.SetThreadExecutionState(flags) == 0)
            {
                Log.Warn("SetThreadExecutionState failed; the PC may go to sleep during background jobs");
            }
            keepAwake = on;
            Log.Info(on ? "Keeping the PC awake while work runs" : "No longer keeping the PC awake");
        }

        // ---- polling -----------------------------------------------------------------------------------

        private async void OnStatusTimer(object sender, EventArgs e)
        {
            if (pollBusy || state != State.Running)
            {
                return;
            }
            pollBusy = true;
            try
            {
                await PollStatusAsync();
            }
            catch (Exception ex)
            {
                // A bug here would repeat every 2 s: log it once rather than flood the log or the screen.
                if (!pollCrashLogged)
                {
                    pollCrashLogged = true;
                    Log.Error("Status polling failed unexpectedly: " + ex);
                }
            }
            finally
            {
                pollBusy = false;
            }
        }

        private async Task PollStatusAsync()
        {
            EngineSession current = session;
            if (state != State.Running || current == null)
            {
                return;
            }
            EngineStatus status = null;
            string problem = null;
            try
            {
                status = EngineStatus.Parse(await current.Api.GetAsync("/api/v1/admin/status", Timeouts.Status));
            }
            catch (EngineApiException ex)
            {
                problem = ex.Message;
            }
            catch (FormatException ex)
            {
                problem = "unexpected reply from /api/v1/admin/status: " + ex.Message;
            }
            if (current != session || state != State.Running)
            {
                // Stopped or restarted while the request was out (stopping cancels it): nothing to report.
                return;
            }
            if (problem != null)
            {
                MarkStatusFailing(problem);
                return;
            }
            if (statusFailing)
            {
                statusFailing = false;
                Log.Info("The engine answers status requests again");
            }
            lastStatus = status;
            SetKeepAwake(status.Busy);
            UpdateTray();
            ShowAlerts(status);
            CheckWindow(status);
            if (background && !status.Busy)
            {
                string note = status.Paused && status.JobsLeft > 0
                    ? "Work paused" + (status.PausedReason != null ? " (" + status.PausedReason + ")" : "") +
                      "; it waits for next time."
                    : "All work finished.";
                await QuitAsync("the background work is done", false, note);
            }
        }

        /// <summary>
        /// SPEC 7.7: each alert key is shown once per launcher run, as a balloon, only while no window is
        /// connected (the UI notifies otherwise); gpu_wedged always shows. More than two at once become one balloon.
        /// </summary>
        private void ShowAlerts(EngineStatus status)
        {
            var fresh = new List<AlertItem>();
            for (int i = status.Alerts.Count - 1; i >= 0; i--) // the engine lists newest first; show oldest first
            {
                AlertItem a = status.Alerts[i];
                if (a.Key == null || alertsSeen.Contains(a.Key))
                {
                    continue;
                }
                if (status.UiClients > 0 && !a.AlwaysShow)
                {
                    alertsSeen.Add(a.Key); // the window's UI shows it
                    continue;
                }
                alertsSeen.Add(a.Key);
                fresh.Add(a);
            }
            if (fresh.Count > 2)
            {
                Notify(Name, fresh.Count + " notices: open VoxPop to see them", ToolTipIcon.Info);
                return;
            }
            foreach (AlertItem a in fresh)
            {
                ToolTipIcon icon = a.Level == "error" ? ToolTipIcon.Error : a.Level == "warn" ? ToolTipIcon.Warning : ToolTipIcon.Info;
                Notify(a.Title, a.Text, icon);
            }
        }

        // ---- power -------------------------------------------------------------------------------------

        /// <summary>
        /// SPEC 4.9. Suspend is forwarded synchronously (Windows waits only about 2 s), best effort; resume is
        /// retried every 5 s for up to 60 s, since WSL may wake later than Windows.
        /// </summary>
        private void OnPowerModeChanged(object sender, PowerModeChangedEventArgs e)
        {
            if (e.Mode == PowerModes.Suspend)
            {
                powerEpoch++;
                EngineSession current = session;
                if (current == null || state != State.Running)
                {
                    return;
                }
                try
                {
                    current.Api.PostAsync("/api/v1/admin/power", new Dictionary<string, object> { { "event", "suspend" } },
                        TimeSpan.FromSeconds(2)).Wait(TimeSpan.FromSeconds(2));
                    Log.Info("Windows is suspending: told the engine");
                }
                catch (Exception ex)
                {
                    Log.Warn("Windows is suspending; the engine could not be told: " + ex.Message);
                }
            }
            else if (e.Mode == PowerModes.Resume)
            {
                int epoch = ++powerEpoch;
                ui.Post(delegate { Run(() => ForwardResumeAsync(epoch), "Telling the engine Windows resumed"); }, null);
            }
        }

        private async Task ForwardResumeAsync(int epoch)
        {
            DateTime until = DateTime.UtcNow + TimeSpan.FromSeconds(60);
            while (true)
            {
                EngineSession current = session;
                if (epoch != powerEpoch || current == null || state != State.Running)
                {
                    return;
                }
                try
                {
                    await current.Api.PostAsync("/api/v1/admin/power", new Dictionary<string, object> { { "event", "resume" } },
                        Timeouts.Request);
                    Log.Info("Windows resumed: told the engine");
                    return;
                }
                catch (EngineApiException ex)
                {
                    if (DateTime.UtcNow >= until)
                    {
                        Log.Warn("Windows resumed; the engine did not answer within 60 s: " + ex.Message);
                        return;
                    }
                }
                await Task.Delay(TimeSpan.FromSeconds(5));
            }
        }

        private void MarkStatusFailing(string reason)
        {
            if (!statusFailing)
            {
                statusFailing = true;
                Log.Warn("Engine status unavailable: " + reason);
            }
            UpdateTray();
        }

        private async void OnHostTimer(object sender, EventArgs e)
        {
            EngineSession current = session;
            if (hostBusy || state != State.Running || current == null)
            {
                return;
            }
            hostBusy = true;
            string problem = null;
            try
            {
                await current.Api.PostAsync("/api/v1/admin/host", HostMemory.Payload(), Timeouts.Request);
            }
            catch (EngineApiException ex)
            {
                problem = ex.Message;
            }
            catch (Win32Exception ex)
            {
                problem = ex.Message;
            }
            finally
            {
                hostBusy = false;
            }
            if (current != session || state != State.Running)
            {
                return; // the session was stopped while the post was out; a cancelled post is expected then
            }
            if (problem != null && !hostFailing)
            {
                hostFailing = true;
                Log.Warn("Could not send the Windows RAM to the engine: " + problem);
            }
            else if (problem == null && hostFailing)
            {
                hostFailing = false;
                Log.Info("Sending the Windows RAM to the engine works again");
            }
        }

        // ---- menu actions ------------------------------------------------------------------------------

        private async Task TogglePauseAsync()
        {
            EngineSession current = session;
            if (state != State.Running || current == null || lastStatus == null)
            {
                return;
            }
            string action = lastStatus.Paused ? "resume" : "pause";
            try
            {
                await current.Api.PostAsync("/api/v1/admin/queue", new Dictionary<string, object> { { "action", action } },
                    Timeouts.Request);
            }
            catch (EngineApiException ex)
            {
                Log.Warn("Could not " + action + " the queue: " + ex.Message);
                ShowMessage("Could not " + action + " the queue: " + ex.Message, MessageBoxIcon.Warning);
                return;
            }
            Log.Info("Queue " + action + "d from the tray");
            await PollStatusAsync();
        }

        private async Task UnloadAsync()
        {
            EngineSession current = session;
            if (state != State.Running || current == null)
            {
                return;
            }
            try
            {
                await current.Api.PostAsync("/api/v1/admin/unload", null, Timeouts.Unload);
            }
            catch (EngineApiException ex)
            {
                Log.Warn("Could not unload the models: " + ex.Message);
                ShowMessage("Could not unload the models: " + ex.Message, MessageBoxIcon.Warning);
                return;
            }
            Log.Info("Models unloaded from the tray");
            Notify(Name, "Models unloaded: VoxPop's VRAM is free for other apps.", ToolTipIcon.Info);
            await PollStatusAsync();
        }

        private void OpenFolder(string folder)
        {
            try
            {
                Directory.CreateDirectory(folder); // the library folder may not exist before the first take
                var psi = new ProcessStartInfo("explorer.exe", CommandLine.Quote(folder));
                psi.UseShellExecute = true;
                using (Process.Start(psi))
                {
                }
            }
            catch (IOException ex)
            {
                ShowMessage("Could not open " + folder + ": " + ex.Message, MessageBoxIcon.Warning);
            }
            catch (UnauthorizedAccessException ex)
            {
                ShowMessage("Could not open " + folder + ": " + ex.Message, MessageBoxIcon.Warning);
            }
            catch (Win32Exception ex)
            {
                ShowMessage("Could not open " + folder + ": " + ex.Message, MessageBoxIcon.Warning);
            }
        }

        // ---- presentation ------------------------------------------------------------------------------

        private void UpdateTray()
        {
            string line;
            switch (state)
            {
                case State.Starting:
                    line = "starting\u2026";
                    break;
                case State.Restarting:
                    line = "restarting the engine\u2026";
                    break;
                case State.Quitting:
                    line = "stopping\u2026";
                    break;
                case State.Lost:
                    line = "engine stopped";
                    break;
                default:
                    if (statusFailing)
                    {
                        line = "engine not responding";
                    }
                    else if (lastStatus == null)
                    {
                        line = "connecting\u2026";
                    }
                    else
                    {
                        line = lastStatus.Summary();
                    }
                    break;
            }
            // .NET Framework rejects tooltips longer than 63 characters.
            tray.Text = TextUtil.Clamp(Name + Dash + line, 63);
            statusItem.Text = char.ToUpperInvariant(line[0]) + line.Substring(1);
            bool running = state == State.Running;
            openItem.Enabled = running || state == State.Lost;
            pauseItem.Enabled = running && lastStatus != null && !statusFailing;
            pauseItem.Text = lastStatus != null && lastStatus.Paused ? "Resume work" : "Pause work";
            libraryItem.Enabled = libraryWin != null;
            unloadItem.Enabled = running;
            restartItem.Enabled = running || state == State.Lost;
            restartItem.Font = state == State.Lost ? boldFont : menu.Font;
            quitItem.Enabled = state != State.Quitting;
        }

        private void ShowSplash(string status, string hint)
        {
            if (splash == null)
            {
                splash = new SplashForm(appIcon, options.Fake, status, hint);
                splash.CancelRequested += delegate
                {
                    Run(() => QuitAsync("start cancelled from the splash", false, null), "Cancelling the start");
                };
                splash.Show();
                splash.Activate();
            }
            else
            {
                splash.SetStatus(status, hint);
                splash.RestartClock();
            }
        }

        private void SetSplashStatus(string status)
        {
            if (splash != null)
            {
                splash.SetStatus(status, null);
            }
        }

        private void CloseSplash()
        {
            if (splash != null)
            {
                splash.CloseByApp();
                splash.Dispose();
                splash = null;
            }
        }

        private void Notify(string title, string text, ToolTipIcon icon)
        {
            tray.ShowBalloonTip(10000, TextUtil.Clamp(title, 63), TextUtil.Clamp(text, 255), icon);
        }

        private static void ShowMessage(string text, MessageBoxIcon icon)
        {
            Dialogs.Show(text, Name, MessageBoxButtons.OK, icon);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                openWait.Unregister(null);
                SystemEvents.SessionEnded -= OnSessionEnded;
                SystemEvents.PowerModeChanged -= OnPowerModeChanged;
                statusTimer.Dispose();
                hostTimer.Dispose();
                CloseSplash();
                if (session != null)
                {
                    // Normally the quit chain has already stopped it; this is the safety net (EOF + Job Object).
                    session.Dispose();
                    session = null;
                }
                if (chrome != null)
                {
                    chrome.Dispose();
                }
                SetKeepAwake(false);
                tray.Visible = false;
                tray.Dispose();
                menu.Dispose();
                boldFont.Dispose();
                trayImage.Dispose();
                appIcon.Dispose();
            }
            base.Dispose(disposing);
        }
    }
    // ------------------------------------------------------------------------------------------------
    // --selftest
    // ------------------------------------------------------------------------------------------------

    /// <summary>
    /// Headless end-to-end check of everything the launcher does except the tray and Chrome: engine start with the
    /// fake GPU worker and a throwaway home and library under /tmp (the real ones are never touched), VP_READY,
    /// Windows-side health (relay if needed), auth, nonce, admin status, host RAM, the relay itself and the full
    /// quit chain. Prints a PASS/FAIL report to stdout and the launcher log; exit code 0 only if every check passed.
    /// </summary>
    internal static class SelfTest
    {
        private sealed class Check
        {
            public string Name;
            public bool Passed;
            public string Detail;
        }

        internal static int Run(LauncherOptions options)
        {
            var clock = Stopwatch.StartNew();
            var checks = new List<Check>();
            AppPaths paths;
            try
            {
                paths = AppPaths.Resolve();
                Log.Open(paths.LogDir, true);
            }
            catch (LauncherException ex)
            {
                Console.Out.WriteLine("VoxPop launcher self-test" + Environment.NewLine + "RESULT: FAIL - " + ex.Message);
                return 1;
            }
            Log.Info("VoxPop launcher self-test starting (port " + options.Port + ")");
            try
            {
                RunChecksAsync(options, paths, checks).GetAwaiter().GetResult();
            }
            catch (Exception ex)
            {
                // A crash of the self-test itself is a failed check like any other, with its reason.
                Log.Error("The self-test crashed: " + ex);
                Add(checks, "self-test", false, "crashed: " + ex.Message);
            }
            int passed = checks.Count(c => c.Passed);
            bool ok = passed == checks.Count;
            var report = new StringBuilder();
            report.AppendLine("VoxPop launcher self-test");
            foreach (Check c in checks)
            {
                report.AppendLine("  " + (c.Passed ? "PASS" : "FAIL") + "  " + c.Name.PadRight(19) + c.Detail);
            }
            report.Append("RESULT: " + (ok ? "PASS" : "FAIL") + " (" + passed + "/" + checks.Count + " checks) in " +
                          Seconds(clock.Elapsed));
            Log.Report(report.ToString());
            return ok ? 0 : 1;
        }

        private static async Task RunChecksAsync(LauncherOptions options, AppPaths paths, List<Check> checks)
        {
            Add(checks, "paths", true, "repo " + paths.RepoRoot + ", engine " + paths.EngineScriptWsl + ", logs " + paths.LogDir);
            bool wsl = File.Exists(paths.WslExe);
            Add(checks, "wsl.exe", wsl, wsl ? paths.WslExe : paths.WslExe + " not found");
            if (!wsl)
            {
                return;
            }
            string chromeExe = Chrome.Find();
            Add(checks, "chrome", chromeExe != null,
                chromeExe ?? "Google Chrome not found (App Paths, Program Files, LocalAppData); it is not started here");

            // Unique per run, so parallel runs and the real app home (~/.local/share/voxpop) never collide.
            FakeRoot fakeRoot = FakeRoot.Create(paths, "selftest");
            string root = fakeRoot.Path;
            // The self-test binds its port exactly and skips the port pre-check (SPEC 4.8).
            var ports = new List<int> { options.Port };
            List<string> args = EngineCommand.Arguments(paths, ports, true, fakeRoot);
            EngineSession session = null;
            bool stopped = false;
            ExceptionDispatchInfo crash = null;
            try
            {
                var started = Stopwatch.StartNew();
                try
                {
                    session = await EngineSession.StartAsync(paths, args, ports, true, fakeRoot, null,
                        s => Log.Info("[selftest] " + s.ToLowerInvariant()), CancellationToken.None);
                }
                catch (EngineStartException ex)
                {
                    Add(checks, "engine start", false, ex.Message + TailText(ex.Tail));
                }
                if (session != null)
                {
                    EngineInfo info = session.Info;
                    // StartAsync already refused a VP_READY whose roots differ from the throwaway ones; this restates
                    // it, and also proves none of them is the real app home (SPEC 4.12 check 4).
                    string[] roots = { info.Home, info.Library, info.LeaseDir, info.Models };
                    bool rootsOk = roots.All(r => r != null && r.StartsWith(root + "/", StringComparison.Ordinal));
                    Add(checks, "engine start", info.Fake && rootsOk,
                        (rootsOk ? "" : "roots are not all under " + root + " [" + string.Join(", ", roots) + "]; ") +
                        "ready and reachable after " + Seconds(started.Elapsed) + ": port " + info.Port + ", pid " + info.Pid +
                        ", ips [" + string.Join(", ", info.Ips) + "], version " + info.Version +
                        (info.Fake ? ", fake worker" : ", NOT the fake worker"));
                    Add(checks, "windows health", true, session.RelayTarget == null
                        ? "direct: " + session.Api.BaseUrl + "/api/health"
                        : "through the relay to " + session.RelayTarget + " (WSL localhost forwarding is not working)");
                    await CheckAuthAsync(session, checks);
                    string nonce = await CheckNonceAsync(session, checks);
                    await CheckStatusAsync(session, checks);
                    await CheckHostAsync(session, checks);
                    await CheckRelayAsync(session, checks);
                    await CheckPowerAsync(session, checks);
                    StopReport report = await session.StopAsync("quit", null);
                    stopped = true;
                    CheckLogs(paths, session, nonce, checks);
                    Add(checks, "quit chain", report.Graceful && report.ExitCode == 0,
                        report.Method + " in " + Seconds(report.Duration) + ", exit code " +
                        (report.ExitCode.HasValue ? report.ExitCode.ToString() : "n/a") +
                        ", VP_EXIT " + (report.ExitReason ?? "not printed") +
                        ", VRAM " + StopReport.Mb(report.VramBeforeMb) + " -> " + StopReport.Mb(report.VramAfterMb) +
                        (report.Problems.Count > 0 ? "; " + string.Join("; ", report.Problems) : ""));
                    CheckLeftovers(paths, fakeRoot, checks);
                }
            }
            catch (Exception ex)
            {
                crash = ExceptionDispatchInfo.Capture(ex);
            }
            if (session != null)
            {
                if (!stopped)
                {
                    await session.StopAsync("quit", null); // never leave an engine behind, even after a crash above
                }
                session.Dispose();
            }
            Cleanup(paths, root, checks);
            if (crash != null)
            {
                crash.Throw();
            }
        }

        private static async Task CheckAuthAsync(EngineSession session, List<Check> checks)
        {
            using (var anonymous = new EngineApi(session.Info.Port, null))
            {
                try
                {
                    await anonymous.GetAsync("/api/v1/admin/status", Timeouts.Request);
                    Add(checks, "auth required", false, "GET /api/v1/admin/status without the launcher secret was accepted");
                }
                catch (EngineApiException ex)
                {
                    Add(checks, "auth required", ex.Status == 401,
                        ex.Status == 401 ? "401 without the launcher secret" : "expected HTTP 401, got: " + ex.Message);
                }
            }
        }

        private static async Task<string> CheckNonceAsync(EngineSession session, List<Check> checks)
        {
            string nonce = Secrets.NewToken(16);
            try
            {
                await session.Api.PostAsync("/api/v1/admin/nonces",
                    new Dictionary<string, object> { { "nonce", nonce } }, Timeouts.Request);
                Add(checks, "nonce", true, "a one-time window nonce was registered");
            }
            catch (EngineApiException ex)
            {
                Add(checks, "nonce", false, ex.Message);
            }
            return nonce;
        }

        /// <summary>SPEC 4.12 check 11: the suspend and resume events the tray forwards (SPEC 4.9) are accepted.</summary>
        private static async Task CheckPowerAsync(EngineSession session, List<Check> checks)
        {
            try
            {
                foreach (string ev in new[] { "suspend", "resume" })
                {
                    await session.Api.PostAsync("/api/v1/admin/power", new Dictionary<string, object> { { "event", ev } },
                        Timeouts.Request);
                }
                Add(checks, "power", true, "suspend, then resume, accepted");
            }
            catch (EngineApiException ex)
            {
                Add(checks, "power", false, ex.Message);
            }
        }

        /// <summary>
        /// SPEC 4.12 check 12: neither the launcher log nor the engine log holds the secret, the nonce or the health
        /// token. Run after the engine stopped, so both files are complete; it is reported before the quit chain, as in the table.
        /// </summary>
        private static void CheckLogs(AppPaths paths, EngineSession session, string nonce, List<Check> checks)
        {
            var secrets = new Dictionary<string, string>();
            secrets["secret"] = session.Api.Secret;
            secrets["nonce"] = nonce;
            secrets["health token"] = session.Info.HealthToken;
            string stamp = Log.DateStamp;
            var leaks = new List<string>();
            int scanned = 0;
            foreach (string name in new[] { "launcher-" + stamp + ".log", "engine-" + stamp + ".log" })
            {
                string text;
                try
                {
                    using (var fs = new FileStream(Path.Combine(paths.LogDir, name), FileMode.Open, FileAccess.Read,
                        FileShare.ReadWrite | FileShare.Delete))
                    using (var reader = new StreamReader(fs, Encoding.UTF8))
                    {
                        text = reader.ReadToEnd();
                    }
                }
                catch (IOException ex)
                {
                    leaks.Add(name + " unreadable: " + ex.Message);
                    continue;
                }
                scanned++;
                foreach (KeyValuePair<string, string> pair in secrets)
                {
                    if (!string.IsNullOrEmpty(pair.Value) && text.IndexOf(pair.Value, StringComparison.Ordinal) >= 0)
                    {
                        leaks.Add("the " + pair.Key + " is in " + name);
                    }
                }
            }
            Add(checks, "no secrets logged", leaks.Count == 0 && scanned == 2, leaks.Count == 0
                ? "the secret, the nonce and the health token appear in neither log"
                : string.Join("; ", leaks));
        }

        /// <summary>
        /// SPEC 4.12 check 14: no process of the throwaway home remains, listed read-only by the e2e harness's
        /// ui/e2e/wsl-procs.sh (list mode, never --kill). The engine may need a moment to go, so it retries for 10 s.
        /// </summary>
        private static void CheckLeftovers(AppPaths paths, FakeRoot root, List<Check> checks)
        {
            string script = AppPaths.ToWslPath(Path.Combine(paths.RepoRoot, "ui", "e2e", "wsl-procs.sh"));
            string output = "";
            int code = -1;
            try
            {
                for (int i = 0; i < 10; i++)
                {
                    code = WslTools.Run(paths, new List<string> { "/bin/bash", script, root.Home }, TimeSpan.FromSeconds(30), out output);
                    if (code != 0 || output.Length == 0)
                    {
                        break;
                    }
                    Thread.Sleep(1000);
                }
            }
            catch (LauncherException ex)
            {
                Add(checks, "no leftovers", false, ex.Message);
                return;
            }
            Add(checks, "no leftovers", code == 0 && output.Length == 0, code != 0
                ? "wsl-procs.sh exited " + code + ": " + output
                : output.Length == 0 ? "no process of " + root.Home + " remains" : "still running: " + output.Replace("\n", " | "));
        }

        private static async Task CheckStatusAsync(EngineSession session, List<Check> checks)
        {
            try
            {
                EngineStatus status = EngineStatus.Parse(await session.Api.GetAsync("/api/v1/admin/status", Timeouts.Status));
                bool known = status.CloseBehaviour == "keep_running" || status.CloseBehaviour == "pause_quit" ||
                             status.CloseBehaviour == "ask";
                Add(checks, "admin status", known,
                    "ui_clients " + status.UiClients + ", " + status.Summary().Replace("\u00B7", "-") + ", busy " +
                    status.Busy + ", close_behaviour " + status.CloseBehaviour + (known ? "" : " (unknown value)"));
            }
            catch (EngineApiException ex)
            {
                Add(checks, "admin status", false, ex.Message);
            }
            catch (FormatException ex)
            {
                Add(checks, "admin status", false, "unexpected reply: " + ex.Message);
            }
        }

        private static async Task CheckHostAsync(EngineSession session, List<Check> checks)
        {
            try
            {
                Dictionary<string, object> payload = HostMemory.Payload();
                await session.Api.PostAsync("/api/v1/admin/host", payload, Timeouts.Request);
                Add(checks, "host ram", true, "posted " + payload["win_free_ram_mb"] + " MB free of " + payload["win_total_ram_mb"] + " MB");
            }
            catch (EngineApiException ex)
            {
                Add(checks, "host ram", false, ex.Message);
            }
            catch (Win32Exception ex)
            {
                Add(checks, "host ram", false, ex.Message);
            }
        }

        /// <summary>
        /// Exercises the relay even when WSL's forwarding works: a relay on a spare local port, and a health request
        /// through it that names the engine's own port in its Host header, as the browser's would.
        /// </summary>
        private static async Task CheckRelayAsync(EngineSession session, List<Check> checks)
        {
            if (session.RelayTarget != null)
            {
                Add(checks, "relay", true, "already carrying this session (see windows health)");
                return;
            }
            EngineInfo info = session.Info;
            IPAddress address = null;
            foreach (string ip in info.Ips)
            {
                IPAddress parsed;
                if (IPAddress.TryParse(ip, out parsed) && parsed.AddressFamily == AddressFamily.InterNetwork)
                {
                    address = parsed;
                    break;
                }
            }
            if (address == null)
            {
                Add(checks, "relay", false, "the engine reported no IPv4 WSL address (ips: [" + string.Join(", ", info.Ips) + "])");
                return;
            }
            TcpRelay relay;
            try
            {
                relay = TcpRelay.Start(0, address, info.Port);
            }
            catch (LauncherException ex)
            {
                Add(checks, "relay", false, ex.Message);
                return;
            }
            using (relay)
            using (var api = new EngineApi(relay.ListenPort, info.Port, null))
            {
                string problem = await api.ProbeAppAsync(Timeouts.Request);
                Add(checks, "relay", problem == null, problem == null
                    ? "127.0.0.1:" + relay.ListenPort + " -> " + relay.Target + " answered /api/health"
                    : problem);
            }
        }

        private static void Cleanup(AppPaths paths, string root, List<Check> checks)
        {
            try
            {
                string output;
                int code = WslTools.Run(paths, new List<string> { "rm", "-rf", "--", root }, TimeSpan.FromSeconds(30), out output);
                Add(checks, "cleanup", code == 0, code == 0 ? "removed " + root : "rm -rf " + root + " exited " + code + ": " + output);
            }
            catch (LauncherException ex)
            {
                Add(checks, "cleanup", false, ex.Message);
            }
        }

        private static void Add(List<Check> checks, string name, bool passed, string detail)
        {
            var check = new Check();
            check.Name = name;
            check.Passed = passed;
            check.Detail = detail;
            checks.Add(check);
            if (passed)
            {
                Log.Info("[selftest] PASS " + name + ": " + detail);
            }
            else
            {
                Log.Error("[selftest] FAIL " + name + ": " + detail);
            }
        }

        private static string TailText(string[] tail)
        {
            if (tail.Length == 0)
            {
                return "";
            }
            return " | last engine output: " + string.Join(" | ", tail.Skip(Math.Max(0, tail.Length - 8)));
        }

        private static string Seconds(TimeSpan t)
        {
            return t.TotalSeconds.ToString("0.0", CultureInfo.InvariantCulture) + " s";
        }
    }
}
