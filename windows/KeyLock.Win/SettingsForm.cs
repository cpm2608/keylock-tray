using System.Diagnostics;

namespace KeyLock.Win;

public sealed class SettingsForm : Form
{
    private readonly AppConfig _config;
    private readonly Action _requestExitForUpdate;
    private readonly Label _statusLabel;
    private readonly Button _checkBtn;
    private readonly Button _installBtn;
    private readonly Button _githubBtn;
    private string _releaseUrl = UpdateChecker.ReleasesPageUrl;
    private UpdateCheckResult? _pendingUpdate;

    public SettingsForm(AppConfig config, Icon appIcon, Action requestExitForUpdate)
    {
        _config = config;
        _requestExitForUpdate = requestExitForUpdate;

        Text = "Configuración — KeyLock";
        Icon = appIcon;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        MinimizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(420, 225);
        Padding = new Padding(16);

        var root = new TableLayoutPanel
        {
            Dock = DockStyle.Fill,
            RowCount = 5,
            ColumnCount = 1,
        };
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        root.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        root.RowStyles.Add(new RowStyle(SizeType.AutoSize));

        var header = new Label
        {
            Text = $"KeyLock v{UpdateChecker.CurrentVersion} (Windows 11)",
            Font = new Font(Font.FontFamily, 11, FontStyle.Bold),
            AutoSize = true,
            Margin = new Padding(0, 0, 0, 12),
        };

        var autostartChk = new CheckBox
        {
            Text = "Iniciar al arrancar el sistema",
            AutoSize = true,
            Checked = AppConfig.IsAutostartEnabled(),
            Margin = new Padding(0, 0, 0, 8),
        };
        autostartChk.CheckedChanged += (_, _) => AppConfig.SetAutostartEnabled(autostartChk.Checked);

        var autoUpdateChk = new CheckBox
        {
            Text = "Actualización automática (comprobar cada 24 h)",
            AutoSize = true,
            Checked = _config.AutoUpdate,
            Margin = new Padding(0, 0, 0, 12),
        };
        autoUpdateChk.CheckedChanged += (_, _) =>
        {
            _config.AutoUpdate = autoUpdateChk.Checked;
            _config.Save();
        };

        _statusLabel = new Label
        {
            Text = $"Versión instalada: v{UpdateChecker.CurrentVersion}",
            Dock = DockStyle.Fill,
            ForeColor = Color.DimGray,
        };

        var buttons = new FlowLayoutPanel
        {
            Dock = DockStyle.Fill,
            AutoSize = true,
            FlowDirection = FlowDirection.LeftToRight,
            WrapContents = false,
            Margin = new Padding(0, 8, 0, 0),
        };

        _checkBtn = new Button
        {
            Text = "Buscar actualizaciones",
            AutoSize = true,
            Padding = new Padding(6, 3, 6, 3),
        };
        _checkBtn.Click += async (_, _) => await CheckUpdatesAsync();

        _installBtn = new Button
        {
            Text = "Instalar actualización",
            AutoSize = true,
            Visible = false,
            BackColor = Color.FromArgb(22, 163, 74),
            ForeColor = Color.White,
            FlatStyle = FlatStyle.Flat,
            Padding = new Padding(6, 3, 6, 3),
        };
        _installBtn.FlatAppearance.BorderSize = 0;
        _installBtn.Click += async (_, _) => await InstallUpdateAsync();

        _githubBtn = new Button
        {
            Text = "Ver en GitHub",
            AutoSize = true,
            Padding = new Padding(6, 3, 6, 3),
        };
        _githubBtn.Click += (_, _) =>
        {
            try
            {
                Process.Start(new ProcessStartInfo(_releaseUrl) { UseShellExecute = true });
            }
            catch
            {
            }
        };

        buttons.Controls.Add(_checkBtn);
        buttons.Controls.Add(_installBtn);
        buttons.Controls.Add(_githubBtn);

        root.Controls.Add(header, 0, 0);
        root.Controls.Add(autostartChk, 0, 1);
        root.Controls.Add(autoUpdateChk, 0, 2);
        root.Controls.Add(_statusLabel, 0, 3);
        root.Controls.Add(buttons, 0, 4);

        Controls.Add(root);
    }

    private async Task CheckUpdatesAsync()
    {
        _checkBtn.Enabled = false;
        _installBtn.Visible = false;
        _statusLabel.ForeColor = Color.DimGray;
        _statusLabel.Text = "Buscando actualizaciones en GitHub…";

        var result = await UpdateChecker.CheckAsync();
        _checkBtn.Enabled = true;

        if (!result.Ok)
        {
            _statusLabel.Text = result.Error ?? "No se pudo comprobar actualizaciones.";
            return;
        }

        _config.LastCheckUnix = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        _config.Save();
        _releaseUrl = result.ReleaseUrl;

        if (result.HasUpdate)
        {
            _pendingUpdate = result;
            _statusLabel.ForeColor = Color.FromArgb(22, 101, 52);
            _statusLabel.Text = $"Nueva versión disponible: v{result.LatestVersion} (actual: v{result.CurrentVersion})";
            if (!string.IsNullOrEmpty(result.DownloadUrl) && !string.IsNullOrEmpty(result.AssetName))
            {
                _installBtn.Text = $"Instalar v{result.LatestVersion}";
                _installBtn.Visible = true;
            }
        }
        else
        {
            _pendingUpdate = null;
            _statusLabel.ForeColor = Color.DimGray;
            _statusLabel.Text = $"KeyLock está actualizado (v{result.CurrentVersion}).";
        }
    }

    private async Task InstallUpdateAsync()
    {
        if (_pendingUpdate?.DownloadUrl is null || _pendingUpdate.AssetName is null) return;

        _checkBtn.Enabled = false;
        _installBtn.Enabled = false;
        _statusLabel.ForeColor = Color.DimGray;
        _statusLabel.Text = "Descargando e instalando actualización…";

        var (ok, err) = await UpdateChecker.DownloadAndReplaceAndRestartAsync(
            _pendingUpdate.DownloadUrl,
            _pendingUpdate.AssetName
        );

        if (ok)
        {
            _statusLabel.Text = "Actualización lista. Reiniciando KeyLock…";
            await Task.Delay(400);
            _requestExitForUpdate();
            return;
        }

        _checkBtn.Enabled = true;
        _installBtn.Enabled = true;
        _statusLabel.Text = err ?? "No se pudo instalar la actualización.";
    }
}
