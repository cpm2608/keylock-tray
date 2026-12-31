using System.Runtime.InteropServices;

namespace KeyLock.Win;

internal static class Program
{
    private const string MutexName = @"Local\KeyLockTray_cpm2608";

    [STAThread]
    private static void Main()
    {
        using var mutex = new Mutex(true, MutexName, out bool isNewInstance);
        if (!isNewInstance)
        {
            return;
        }

        ApplicationConfiguration.Initialize();
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
        using var context = new TrayApplicationContext();
        Application.Run(context);
    }
}
