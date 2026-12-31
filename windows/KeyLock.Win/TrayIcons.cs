using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;

namespace KeyLock.Win;

/// <summary>
/// Genera iconos nítidos de alto contraste para la bandeja del sistema (verde = desbloqueado, rojo = bloqueado).
/// </summary>
public static class TrayIcons
{
    public static Icon CreateAppIcon() => CreateIcon(Color.FromArgb(30, 41, 59), locked: true, accent: Color.FromArgb(14, 165, 233));
    public static Icon CreateLockedIcon() => CreateIcon(Color.FromArgb(220, 38, 38), locked: true, accent: Color.White);
    public static Icon CreateUnlockedIcon() => CreateIcon(Color.FromArgb(22, 163, 74), locked: false, accent: Color.White);

    private static Icon CreateIcon(Color bg, bool locked, Color accent)
    {
        const int size = 64;
        using var bmp = new Bitmap(size, size);
        using var g = Graphics.FromImage(bmp);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.Clear(Color.Transparent);

        // Fondo redondeado
        using (var bgBrush = new SolidBrush(bg))
        using (var path = RoundedRect(new Rectangle(4, 4, 56, 56), 14))
        {
            g.FillPath(bgBrush, path);
        }

        if (locked)
        {
            // Candado cerrado grande y claro
            using var shacklePen = new Pen(accent, 6) { StartCap = LineCap.Round, EndCap = LineCap.Round };
            g.DrawArc(shacklePen, 21, 13, 22, 22, 180, 180);
            g.DrawLine(shacklePen, 21, 24, 21, 30);
            g.DrawLine(shacklePen, 43, 24, 43, 30);

            using var bodyBrush = new SolidBrush(accent);
            using var bodyPath = RoundedRect(new Rectangle(14, 27, 36, 27), 5);
            g.FillPath(bodyBrush, bodyPath);

            using var holeBrush = new SolidBrush(bg);
            g.FillEllipse(holeBrush, 27, 34, 10, 10);
            g.FillRectangle(holeBrush, 29, 40, 6, 8);
        }
        else
        {
            // Candado abierto arriba + teclado abajo
            using var openPen = new Pen(accent, 5) { StartCap = LineCap.Round, EndCap = LineCap.Round };
            g.DrawArc(openPen, 24, 9, 16, 16, 180, 150);
            g.DrawLine(openPen, 24, 17, 24, 26);

            using var kbBrush = new SolidBrush(accent);
            using var kbPath = RoundedRect(new Rectangle(10, 26, 44, 26), 4);
            g.FillPath(kbBrush, kbPath);

            using var keyBrush = new SolidBrush(bg);
            int[] xs = [14, 22, 30, 38];
            foreach (var x in xs)
            {
                g.FillRectangle(keyBrush, x, 31, 6, 5);
            }
            g.FillRectangle(keyBrush, 46, 31, 4, 5);
            g.FillRectangle(keyBrush, 16, 39, 32, 6);
        }

        IntPtr hIcon = bmp.GetHicon();
        try
        {
            using var tmp = Icon.FromHandle(hIcon);
            return (Icon)tmp.Clone();
        }
        finally
        {
            DestroyIcon(hIcon);
        }
    }

    private static GraphicsPath RoundedRect(Rectangle bounds, int radius)
    {
        int d = radius * 2;
        var path = new GraphicsPath();
        path.AddArc(bounds.X, bounds.Y, d, d, 180, 90);
        path.AddArc(bounds.Right - d, bounds.Y, d, d, 270, 90);
        path.AddArc(bounds.Right - d, bounds.Bottom - d, d, d, 0, 90);
        path.AddArc(bounds.X, bounds.Bottom - d, d, d, 90, 90);
        path.CloseFigure();
        return path;
    }

    [DllImport("user32.dll", SetLastError = true)]
    private static extern bool DestroyIcon(IntPtr hIcon);
}
