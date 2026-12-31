using System.Diagnostics;
using System.Net.Http.Headers;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace KeyLock.Win;

public sealed record UpdateCheckResult(
    bool Ok,
    string CurrentVersion,
    string LatestVersion,
    bool HasUpdate,
    string ReleaseUrl,
    string? DownloadUrl,
    string? AssetName,
    string? Error
);

public static class UpdateChecker
{
    public const string Repo = "cpm2608/keylock-tray";
    public const string LatestApiUrl = $"https://api.github.com/repos/{Repo}/releases/latest";
    public const string ReleasesPageUrl = $"https://github.com/{Repo}/releases/latest";
    public const string CurrentVersion = "1.2.1";

    private static readonly HttpClient Http = CreateClient();

    private static HttpClient CreateClient()
    {
        var client = new HttpClient { Timeout = TimeSpan.FromSeconds(15) };
        client.DefaultRequestHeaders.UserAgent.Add(new ProductInfoHeaderValue("KeyLock-Win", CurrentVersion));
        client.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/vnd.github+json"));
        return client;
    }

    public static async Task<UpdateCheckResult> CheckAsync()
    {
        try
        {
            using var resp = await Http.GetAsync(LatestApiUrl).ConfigureAwait(false);
            if (!resp.IsSuccessStatusCode)
            {
                return new UpdateCheckResult(false, CurrentVersion, "", false, ReleasesPageUrl, null, null,
                    $"GitHub respondió con HTTP {(int)resp.StatusCode}.");
            }

            var json = await resp.Content.ReadAsStringAsync().ConfigureAwait(false);
            using var doc = JsonDocument.Parse(json);
            var root = doc.RootElement;

            var tag = root.TryGetProperty("tag_name", out var tagEl) ? (tagEl.GetString() ?? "") : "";
            var latest = tag.Trim().TrimStart('v', 'V');
            var releaseUrl = root.TryGetProperty("html_url", out var urlEl)
                ? (urlEl.GetString() ?? ReleasesPageUrl)
                : ReleasesPageUrl;

            string? dlUrl = null;
            string? assetName = null;
            if (root.TryGetProperty("assets", out var assetsEl) && assetsEl.ValueKind == JsonValueKind.Array)
            {
                string? fallbackUrl = null;
                string? fallbackName = null;
                foreach (var asset in assetsEl.EnumerateArray())
                {
                    var name = asset.TryGetProperty("name", out var nEl) ? (nEl.GetString() ?? "") : "";
                    var bUrl = asset.TryGetProperty("browser_download_url", out var dEl) ? dEl.GetString() : null;
                    if (string.IsNullOrEmpty(bUrl) || !name.EndsWith(".exe", StringComparison.OrdinalIgnoreCase))
                        continue;

                    if (name.Contains("Setup", StringComparison.OrdinalIgnoreCase))
                    {
                        dlUrl = bUrl;
                        assetName = name;
                        break;
                    }
                    fallbackUrl ??= bUrl;
                    fallbackName ??= name;
                }
                if (dlUrl is null)
                {
                    dlUrl = fallbackUrl;
                    assetName = fallbackName;
                }
            }

            return new UpdateCheckResult(
                Ok: true,
                CurrentVersion: CurrentVersion,
                LatestVersion: latest,
                HasUpdate: CompareVersions(latest, CurrentVersion) > 0,
                ReleaseUrl: releaseUrl,
                DownloadUrl: dlUrl,
                AssetName: assetName,
                Error: null
            );
        }
        catch (Exception ex)
        {
            return new UpdateCheckResult(false, CurrentVersion, "", false, ReleasesPageUrl, null, null,
                $"No se pudo conectar con GitHub: {ex.Message}");
        }
    }

    public static async Task<(bool Ok, string? Error)> DownloadAndReplaceAndRestartAsync(
        string downloadUrl,
        string assetName
    )
    {
        try
        {
            var tempDir = Path.Combine(Path.GetTempPath(), $"keylock-update-{Guid.NewGuid():N}");
            Directory.CreateDirectory(tempDir);
            var tempExe = Path.Combine(tempDir, Path.GetFileName(assetName));

            using (var stream = await Http.GetStreamAsync(downloadUrl).ConfigureAwait(false))
            using (var file = File.Create(tempExe))
            {
                await stream.CopyToAsync(file).ConfigureAwait(false);
            }

            var currentExe = Environment.ProcessPath ?? Application.ExecutablePath;
            var pid = Environment.ProcessId;
            var batPath = Path.Combine(tempDir, "apply-update.cmd");
            bool isInstaller = assetName.Contains("Setup", StringComparison.OrdinalIgnoreCase);

            // Espera a que KeyLock cierre, ejecuta el instalador silencioso (o reemplaza el .exe) y borra los temporales.
            var script = isInstaller
                ? $"""
                  @echo off
                  setlocal
                  :waitloop
                  tasklist /FI "PID eq {pid}" 2>NUL | find /I "{pid}" >NUL
                  if "%ERRORLEVEL%"=="0" (
                      timeout /t 1 /nobreak >NUL
                      goto waitloop
                  )
                  "{tempExe}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
                  rmdir /S /Q "{tempDir}"
                  """
                : $"""
                  @echo off
                  setlocal
                  :waitloop
                  tasklist /FI "PID eq {pid}" 2>NUL | find /I "{pid}" >NUL
                  if "%ERRORLEVEL%"=="0" (
                      timeout /t 1 /nobreak >NUL
                      goto waitloop
                  )
                  copy /Y "{tempExe}" "{currentExe}" >NUL
                  start "" "{currentExe}"
                  rmdir /S /Q "{tempDir}"
                  """;

            await File.WriteAllTextAsync(batPath, script).ConfigureAwait(false);

            Process.Start(new ProcessStartInfo
            {
                FileName = "cmd.exe",
                Arguments = $"/c \"{batPath}\"",
                CreateNoWindow = true,
                UseShellExecute = false,
                WindowStyle = ProcessWindowStyle.Hidden,
            });

            return (true, null);
        }
        catch (Exception ex)
        {
            return (false, $"Error descargando o aplicando actualización: {ex.Message}");
        }
    }

    private static int CompareVersions(string a, string b)
    {
        var pa = ParseParts(a);
        var pb = ParseParts(b);
        int len = Math.Max(pa.Length, pb.Length);
        for (int i = 0; i < len; i++)
        {
            int va = i < pa.Length ? pa[i] : 0;
            int vb = i < pb.Length ? pb[i] : 0;
            if (va != vb) return va.CompareTo(vb);
        }
        return 0;
    }

    private static int[] ParseParts(string s)
    {
        var matches = Regex.Matches(s, @"\d+");
        if (matches.Count == 0) return [0];
        return matches.Select(m => int.Parse(m.Value)).ToArray();
    }
}
