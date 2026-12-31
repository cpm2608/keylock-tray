namespace KeyLock.Win;

public sealed class ControlForm : Form
{
    private readonly KeyboardLocker _locker;
    private readonly Label _statusLabel;
    private readonly Label _subLabel;
    private readonly Button _toggleButton;

    public ControlForm(KeyboardLocker locker, Icon appIcon)
    {
        _locker = locker;

        Text = $"KeyLock v{UpdateChecker.CurrentVersion}";
        Icon = appIcon;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        TopMost = true;
        ClientSize = new Size(340, 150);
        Padding = new Padding(16);

        var layout = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            RowCount = 3,
            ColumnCount = 1,
        };
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        layout.RowStyles.Add(new RowStyle(SizeType.Absolute, 48));

        _statusLabel = new Label
        {
            AutoSize = true,
            Font = new Font(Font.FontFamily, 11, FontStyle.Bold),
            Margin = new Padding(0, 0, 0, 6),
        };

        _subLabel = new Label
        {
            Dock = DockStyle.Fill,
            AutoSize = false,
            ForeColor = Color.DimGray,
        };

        _toggleButton = new Button
        {
            Dock = DockStyle.Fill,
            FlatStyle = FlatStyle.Flat,
            Font = new Font(Font.FontFamily, 10, FontStyle.Bold),
            ForeColor = Color.White,
            Cursor = Cursors.Hand,
        };
        _toggleButton.FlatAppearance.BorderSize = 0;
        _toggleButton.Click += (_, _) => _locker.Toggle();

        layout.Controls.Add(_statusLabel, 0, 0);
        layout.Controls.Add(_subLabel, 0, 1);
        layout.Controls.Add(_toggleButton, 0, 2);
        Controls.Add(layout);

        _locker.StateChanged += OnStateChanged;
        FormClosing += (_, e) =>
        {
            if (e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;
                Hide();
            }
        };

        RefreshUi();
    }

    private void OnStateChanged(object? sender, EventArgs e)
    {
        if (IsDisposed) return;
        if (InvokeRequired)
        {
            BeginInvoke(RefreshUi);
            return;
        }
        RefreshUi();
    }

    public void RefreshUi()
    {
        if (_locker.IsLocked)
        {
            _statusLabel.Text = "🔒 Teclado BLOQUEADO";
            var rem = _locker.UnlockRemainingSeconds;
            _subLabel.Text = rem > 0
                ? $"El teclado está protegido. Desbloqueo automático en {FormatDuration(rem)}."
                : "El teclado está protegido contra pulsaciones accidentales.";
            _toggleButton.Text = "Desbloquear teclado";
            _toggleButton.BackColor = Color.FromArgb(220, 38, 38);
        }
        else
        {
            _statusLabel.Text = "🔓 Teclado DESBLOQUEADO";
            _subLabel.Text = "Haz clic para bloquear el teclado por completo.";
            _toggleButton.Text = "Bloquear teclado";
            _toggleButton.BackColor = Color.FromArgb(22, 163, 74);
        }
    }

    internal static string FormatDuration(int seconds)
    {
        if (seconds <= 0) return "";
        int mins = seconds / 60;
        int secs = seconds % 60;
        return mins > 0 ? $"{mins}m {secs:00}s" : $"{secs}s";
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            _locker.StateChanged -= OnStateChanged;
        }
        base.Dispose(disposing);
    }
}
