using System.Diagnostics;
using System.Runtime.InteropServices;

namespace KeyLock.Win;

/// <summary>
/// Bloquea por completo las pulsaciones de teclado usando un hook de bajo nivel WH_KEYBOARD_LL.
/// Mantiene el ratón/touchpad completamente activo para poder desbloquear con un clic.
/// </summary>
public sealed class KeyboardLocker : IDisposable
{
    private const int WH_KEYBOARD_LL = 13;
    private const int WM_KEYDOWN = 0x0100;
    private const int WM_KEYUP = 0x0101;
    private const int WM_SYSKEYDOWN = 0x0104;
    private const int WM_SYSKEYUP = 0x0105;

    private delegate IntPtr LowLevelKeyboardProc(int nCode, IntPtr wParam, IntPtr lParam);

    private readonly LowLevelKeyboardProc _proc;
    private IntPtr _hookId = IntPtr.Zero;
    private bool _locked;
    private DateTimeOffset? _unlockAt;
    private readonly System.Windows.Forms.Timer _timer;

    public event EventHandler? StateChanged;

    public bool IsLocked => _locked;

    public int UnlockRemainingSeconds
    {
        get
        {
            if (!_locked || _unlockAt is null) return 0;
            var rem = (_unlockAt.Value - DateTimeOffset.UtcNow).TotalSeconds;
            return rem > 0 ? (int)Math.Ceiling(rem) : 0;
        }
    }

    public KeyboardLocker()
    {
        _proc = HookCallback;
        _timer = new System.Windows.Forms.Timer { Interval = 500 };
        _timer.Tick += (_, _) =>
        {
            if (_locked && _unlockAt is not null && DateTimeOffset.UtcNow >= _unlockAt.Value)
            {
                Unlock();
            }
            else if (_locked && _unlockAt is not null)
            {
                StateChanged?.Invoke(this, EventArgs.Empty);
            }
        };
    }

    public bool Lock(int timeoutSeconds = 0)
    {
        _unlockAt = timeoutSeconds > 0
            ? DateTimeOffset.UtcNow.AddSeconds(timeoutSeconds)
            : null;

        if (_locked)
        {
            _timer.Enabled = _unlockAt is not null;
            StateChanged?.Invoke(this, EventArgs.Empty);
            return true;
        }

        using var curProcess = Process.GetCurrentProcess();
        using var curModule = curProcess.MainModule;
        IntPtr modHandle = curModule?.ModuleName is not null
            ? GetModuleHandle(curModule.ModuleName)
            : IntPtr.Zero;

        _hookId = SetWindowsHookEx(WH_KEYBOARD_LL, _proc, modHandle, 0);
        if (_hookId == IntPtr.Zero)
        {
            _unlockAt = null;
            return false;
        }

        _locked = true;
        _timer.Enabled = _unlockAt is not null;
        StateChanged?.Invoke(this, EventArgs.Empty);
        return true;
    }

    public void Unlock()
    {
        _timer.Stop();
        _unlockAt = null;

        if (_hookId != IntPtr.Zero)
        {
            UnhookWindowsHookEx(_hookId);
            _hookId = IntPtr.Zero;
        }

        if (_locked)
        {
            _locked = false;
            StateChanged?.Invoke(this, EventArgs.Empty);
        }
    }

    public bool Toggle(int timeoutSeconds = 0)
    {
        if (_locked)
        {
            Unlock();
            return true;
        }
        return Lock(timeoutSeconds);
    }

    private IntPtr HookCallback(int nCode, IntPtr wParam, IntPtr lParam)
    {
        if (nCode >= 0 && _locked)
        {
            int msg = wParam.ToInt32();
            if (msg is WM_KEYDOWN or WM_KEYUP or WM_SYSKEYDOWN or WM_SYSKEYUP)
            {
                // Descartar todas las teclas (incluye Win, Alt+Tab, Alt+F4, letras, etc.)
                return (IntPtr)1;
            }
        }
        return CallNextHookEx(_hookId, nCode, wParam, lParam);
    }

    public void Dispose()
    {
        Unlock();
        _timer.Dispose();
    }

    [DllImport("user32.dll", CharSet = CharSet.Auto, SetLastError = true)]
    private static extern IntPtr SetWindowsHookEx(int idHook, LowLevelKeyboardProc lpfn, IntPtr hMod, uint dwThreadId);

    [DllImport("user32.dll", CharSet = CharSet.Auto, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool UnhookWindowsHookEx(IntPtr hhk);

    [DllImport("user32.dll", CharSet = CharSet.Auto, SetLastError = true)]
    private static extern IntPtr CallNextHookEx(IntPtr hhk, int nCode, IntPtr wParam, IntPtr lParam);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr GetModuleHandle(string lpModuleName);
}
