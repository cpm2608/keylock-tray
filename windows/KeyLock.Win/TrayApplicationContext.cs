namespace KeyLock.Win;

public sealed class TrayApplicationContext : ApplicationContext
{
    private readonly KeyboardLocker _locker;
    private readonly AppConfig _config;
    private readonly NotifyIcon _notifyIcon;
    private readonly Icon _appIcon;
    private readonly Icon _lockedIcon;
    private readonly Icon _unlockedIcon;
    private readonly ToolStripMenuItem _statusItem;
    private readonly ToolStripMenuItem _toggleItem;
    private readonly System.Windows.Forms.Timer _autoUpdateTimer;

    private ControlForm? _controlForm;
    private SettingsForm? _settingsForm;
    private bool _checkingAuto;

    public TrayApplicationContext()
    {
        _config = AppConfig.Load();
        _locker = new KeyboardLocker();
        _appIcon = TrayIcons.CreateAppIcon();
        _lockedIcon = TrayIcons.CreateLockedIcon();
        _unlockedIcon = TrayIcons.CreateUnlockedIcon();

        _statusItem = new ToolStripMenuItem("Estado: DESBLOQUEADO") { Enabled = false };
        _toggleItem = new ToolStripMenuItem("Bloquear teclado");
        _toggleItem.Click += (_, _) => ToggleWithFeedback();

        var timerMenu = new ToolStripMenuItem("Bloquear con temporizador");
        timerMenu.DropDownItems.Add("5 minutos", null, (_, _) => LockWithTimer(5 * 60));
        timerMenu.DropDownItems.Add("15 minutos", null, (_, _) => LockWithTimer(15 * 60));
        timerMenu.DropDownItems.Add("30 minutos", null, (_, _) => LockWithTimer(30 * 60));

        var controlItem = new ToolStripMenuItem("Mostrar ventana de control");
        controlItem.Click += (_, _) => ShowControlWindow();

        var settingsItem = new ToolStripMenuItem("Configuración…");
        settingsItem.Click += (_, _) => ShowSettingsWindow();

        var exitItem = new ToolStripMenuItem("Salir");
        exitItem.Click += (_, _) => ExitApp();

        var menu = new ContextMenuStrip();
        menu.Items.Add(_statusItem);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(_toggleItem);
        menu.Items.Add(timerMenu);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(controlItem);
        menu.Items.Add(settingsItem);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add(exitItem);

        _notifyIcon = new NotifyIcon
        {
            Icon = _unlockedIcon,
            Text = "KeyLock — DESBLOQUEADO (Clic para bloquear)",
            ContextMenuStrip = menu,
            Visible = true,
        };

        // Un solo clic izquierdo bloquea o desbloquea el teclado
        _notifyIcon.MouseClick += (_, e) =>
        {
            if (e.Button == MouseButtons.Left)
            {
                ToggleWithFeedback();
            }
        };

        _locker.StateChanged += (_, _) => UpdateTrayState();
        UpdateTrayState();

        _autoUpdateTimer = new System.Windows.Forms.Timer { Interval = 15_000 };
        _autoUpdateTimer.Tick += async (_, _) =>
        {
            _autoUpdateTimer.Interval = 3_600_000; // Luego revisar cada 1 h
            await MaybeAutoCheckUpdatesAsync();
        };
        _autoUpdateTimer.Start();
    }

    private void ToggleWithFeedback()
    {
        bool wasLocked = _locker.IsLocked;
        bool ok = _locker.Toggle();
        if (!ok)
        {
            _notifyIcon.ShowBalloonTip(2500, "KeyLock", "No se pudo bloquear el teclado.", ToolTipIcon.Warning);
            return;
        }

        if (!wasLocked && _locker.IsLocked)
        {
            _notifyIcon.ShowBalloonTip(2000, "Teclado bloqueado", "Haz clic en el icono de KeyLock para desbloquear.", ToolTipIcon.Info);
        }
        else if (wasLocked && !_locker.IsLocked)
        {
            _notifyIcon.ShowBalloonTip(2000, "Teclado desbloqueado", "Ya puedes escribir normalmente.", ToolTipIcon.Info);
        }
    }

    private void LockWithTimer(int seconds)
    {
        if (_locker.Lock(seconds))
        {
            _notifyIcon.ShowBalloonTip(
                2500,
                "Teclado bloqueado",
                $"Se desbloqueará automáticamente en {seconds / 60} min.",
                ToolTipIcon.Info
            );
        }
    }

    private void UpdateTrayState()
    {
        if (_locker.IsLocked)
        {
            _notifyIcon.Icon = _lockedIcon;
            var rem = _locker.UnlockRemainingSeconds;
            var remStr = rem > 0 ? $" ({ControlForm.FormatDuration(rem)})" : "";
            _notifyIcon.Text = $"KeyLock — BLOQUEADO{remStr}";
            _statusItem.Text = $"Estado: BLOQUEADO{remStr}";
            _toggleItem.Text = "Desbloquear teclado";
        }
        else
        {
            _notifyIcon.Icon = _unlockedIcon;
            _notifyIcon.Text = "KeyLock — DESBLOQUEADO";
            _statusItem.Text = "Estado: DESBLOQUEADO";
            _toggleItem.Text = "Bloquear teclado";
        }
    }

    private void ShowControlWindow()
    {
        if (_controlForm is null || _controlForm.IsDisposed)
        {
            _controlForm = new ControlForm(_locker, _appIcon);
        }
        _controlForm.RefreshUi();
        _controlForm.Show();
        _controlForm.BringToFront();
        _controlForm.Activate();
    }

    private void ShowSettingsWindow()
    {
        if (_settingsForm is null || _settingsForm.IsDisposed)
        {
            _settingsForm = new SettingsForm(_config, _appIcon, ExitApp);
        }
        _settingsForm.Show();
        _settingsForm.BringToFront();
        _settingsForm.Activate();
    }

    private async Task MaybeAutoCheckUpdatesAsync()
    {
        if (!_config.AutoUpdate || _checkingAuto) return;
        long now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        long interval = Math.Max(1, _config.CheckIntervalHours) * 3600L;
        if (now - _config.LastCheckUnix < interval) return;

        _checkingAuto = true;
        try
        {
            var res = await UpdateChecker.CheckAsync();
            if (!res.Ok) return;

            _config.LastCheckUnix = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
            if (res.HasUpdate && _config.LastNotifiedVersion != res.LatestVersion)
            {
                _config.LastNotifiedVersion = res.LatestVersion;
                _notifyIcon.ShowBalloonTip(
                    4000,
                    $"KeyLock v{res.LatestVersion} disponible",
                    "Abre Configuración… desde el icono de la bandeja para actualizar.",
                    ToolTipIcon.Info
                );
            }
            _config.Save();
        }
        finally
        {
            _checkingAuto = false;
        }
    }

    private void ExitApp()
    {
        _autoUpdateTimer.Stop();
        _locker.Unlock();
        _notifyIcon.Visible = false;
        _controlForm?.Dispose();
        _settingsForm?.Dispose();
        ExitThread();
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            _autoUpdateTimer.Dispose();
            _locker.Dispose();
            _notifyIcon.Dispose();
            _appIcon.Dispose();
            _lockedIcon.Dispose();
            _unlockedIcon.Dispose();
        }
        base.Dispose(disposing);
    }
}
