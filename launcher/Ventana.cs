// La ventana del launcher, dibujada a mano (GDI+): cabecera con logo e iconos, carrusel, novedades y franja con JUGAR.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace AngelsLauncher
{
    class Ventana : Form
    {
        // ---- colores
        // A juego con el logo de Angels Online Forever: azul noche (ala de angel), carmesi (ala de demonio) y oro (halo).
        static readonly Color CieloArriba = Color.FromArgb(10, 20, 62);
        static readonly Color CieloAbajo = Color.FromArgb(92, 10, 30);
        static readonly Color Rosa = Color.FromArgb(236, 72, 92);
        static readonly Color Oro = Color.FromArgb(255, 205, 96);
        static readonly Color OroOscuro = Color.FromArgb(232, 128, 44);
        static readonly Color TextoSuave = Color.FromArgb(214, 214, 236);
        // Los del emblema (12/11/2026, "que los botones sean tambien fantasiosos"): azul cielo, azul hondo y gema.
        static readonly Color AzulCielo = Color.FromArgb(92, 178, 255);
        static readonly Color AzulHondo = Color.FromArgb(22, 58, 168);
        static readonly Color Gema = Color.FromArgb(120, 220, 255);
        static readonly Color OroClaro = Color.FromArgb(255, 238, 170);

        // ---- zonas
        // 02/12/2026 (launcher 1.1.0), disposicion propia: cabecera con el logo a la izquierda y Discord, web, reparar y
        // carpeta como iconos redondos a la derecha; debajo el carrusel grande a la izquierda y las noticias (con la fecha
        // en una placa) a la derecha; abajo una franja con el estado del servidor, el progreso y JUGAR.
        Rectangle rCerrar, rMinimizar, rJugar, rNoticias, rFilas, rVerTodas, rBanner, rPie, rBarra;
        Rectangle[] rIconos;
        static readonly string[] Iconos = { "discord", "web", "reparar", "carpeta" };
        static readonly string[] NombresIconos = { "DISCORD", "WEB", "REPARAR", "CARPETA" };
        const int AltoCabecera = 220, FilaNoticia = 52, MaxNoticias = 4, Redondo = 50;
        const float SegundosBanner = 5f;

        // ---- estado (lo tocan el hilo de trabajo y el de la ventana: se lee y escribe con lock)
        readonly object cerrojo = new object();
        string estado = "Conectando con el servidor...";
        double progreso = -1;
        bool listo, trabajando, conError;
        string versionServidor = "", versionLocal = "";
        List<Noticia> noticias = new List<Noticia>();
        string sobre = "";                       // boton bajo el raton

        // ---- particulas del fondo
        class Particula { public float X, Y, R, V, Fase, Giro; }
        Bitmap fondo;                            // cabecera + cuerpo, compuesto una sola vez
        readonly List<Particula> particulas = new List<Particula>();
        readonly Random azar = new Random(7);
        readonly System.Windows.Forms.Timer reloj = new System.Windows.Forms.Timer();
        float tiempo;

        // ---- imagenes metidas en el exe (tools/arte_launcher.py), ya escaladas a su tamano en pantalla
        readonly List<Bitmap> banners = new List<Bitmap>();

        public Ventana()
        {
            Text = Config.Titulo;
            ClientSize = new Size(980, 640);
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            DoubleBuffered = true;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint, true);
            BackColor = CieloArriba;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }
            using (var camino = Redondeado(new Rectangle(0, 0, Width, Height), 18))
                Region = new Region(camino);

            rCerrar = new Rectangle(Width - 46, 14, 30, 30);
            rMinimizar = new Rectangle(Width - 84, 14, 30, 30);
            rIconos = new Rectangle[Iconos.Length];
            int x0 = Width - 24 - Iconos.Length * Redondo - (Iconos.Length - 1) * 18;
            for (int i = 0; i < Iconos.Length; i++) rIconos[i] = new Rectangle(x0 + i * (Redondo + 18), 136, Redondo, Redondo);
            rBanner = new Rectangle(24, AltoCabecera + 18, 560, 260);
            rNoticias = new Rectangle(604, AltoCabecera + 18, 352, 260);
            rFilas = new Rectangle(rNoticias.X + 12, rNoticias.Y + 46, rNoticias.Width - 24, MaxNoticias * FilaNoticia);
            rVerTodas = new Rectangle(rNoticias.Right - 104, rNoticias.Y + 12, 90, 22);
            rPie = new Rectangle(24, rBanner.Bottom + 16, Width - 48, Height - rBanner.Bottom - 32);
            rJugar = new Rectangle(rPie.Right - 272, rPie.Y + 12, 260, rPie.Height - 24);
            rBarra = new Rectangle(rPie.X + 18, rPie.Bottom - 28, rJugar.X - rPie.X - 44, 10);
            for (int i = 0; ; i++)
            {
                var b = Recurso("banner" + i + ".jpg", rBanner.Width, rBanner.Height);
                if (b == null) break;
                banners.Add(b);
            }

            for (int i = 0; i < 45; i++) particulas.Add(NuevaParticula(true));
            reloj.Interval = 33;
            reloj.Tick += (s, e) => { Animar(); Invalidate(); };
            reloj.Start();

            Shown += (s, e) => Empezar(false);
        }

        // Una imagen metida en el exe al compilar (AngelsLauncher.<nombre>), escalada a w x h. null si no esta.
        static Bitmap Recurso(string nombre, int w, int h)
        {
            try
            {
                using (var s = typeof(Ventana).Assembly.GetManifestResourceStream("AngelsLauncher." + nombre))
                {
                    if (s == null) return null;
                    using (var img = Image.FromStream(s))
                    {
                        var bmp = new Bitmap(w, h);
                        using (var g = Graphics.FromImage(bmp))
                        {
                            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                            g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                            g.DrawImage(img, new Rectangle(0, 0, w, h));
                        }
                        return bmp;
                    }
                }
            }
            catch (Exception) { return null; }
        }

        void Abrir(string url)
        {
            try { Process.Start(url); }
            catch (Exception) { Avisar("No se pudo abrir " + url, 0); }
        }

        // ------------------------------------------------------------------ trabajo
        void Avisar(string texto, double p)
        {
            lock (cerrojo) { estado = texto; progreso = p; }
        }

        void Empezar(bool reparar)
        {
            lock (cerrojo)
            {
                if (trabajando) return;
                trabajando = true; listo = false; conError = false;
            }
            var hilo = new Thread(() => Trabajar(reparar));
            hilo.IsBackground = true;
            hilo.Start();
        }

        void Trabajar(bool reparar)
        {
            bool puedeJugar = false, error = false;
            try
            {
                if (!Actualizador.HayJuego())
                {
                    Avisar("No encuentro angel.dat: copia el launcher en la carpeta del juego.", 0);
                    error = true;
                    return;
                }
                Avisar("Conectando con el servidor...", -1);
                Manifiesto m;
                try { m = Actualizador.LeerManifiesto(); }
                catch (Exception)
                {
                    Avisar("Sin conexión con el servidor de actualizaciones. Puedes jugar igual.", 0);
                    puedeJugar = true;
                    error = true;
                    return;
                }
                lock (cerrojo) { versionServidor = m.Version; noticias = m.Noticias; }

                if (Actualizador.AutoActualizar(m, Avisar))
                {
                    Avisar("Launcher actualizado. Reiniciando...", 1);
                    Process.Start(Application.ExecutablePath);
                    BeginInvoke((MethodInvoker)Close);
                    return;
                }
                Avisar("Revisando los archivos del juego...", -1);
                Actualizador.RetirarPaksViejos(m);
                if (reparar || Actualizador.HaceFaltaParche(m))
                    Actualizador.InstalarParche(m, Avisar);
                else
                    Actualizador.EscribirVersion(m.Version);
                if (reparar || Actualizador.HaceFaltaJuego(m))
                    Actualizador.InstalarJuego(m, Avisar);
                lock (cerrojo) versionLocal = m.Version;
                Avisar("Todo al día. Listo para jugar.", 1);
                puedeJugar = true;
            }
            catch (Exception e)
            {
                Avisar(e.Message, 0);
                error = true;
            }
            finally
            {
                lock (cerrojo) { trabajando = false; listo = puedeJugar; conError = error; }
            }
        }

        void Jugar()
        {
            try
            {
                Actualizador.LanzarJuego();
                Close();
            }
            catch (Exception e)
            {
                Avisar("No se pudo abrir el juego: " + e.Message, 0);
                lock (cerrojo) conError = true;
            }
        }

        // ------------------------------------------------------------------ raton
        [DllImport("user32.dll")] static extern bool ReleaseCapture();
        [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, int w, int l);

        string BotonEn(Point p)
        {
            if (rCerrar.Contains(p)) return "cerrar";
            if (rMinimizar.Contains(p)) return "minimizar";
            if (rJugar.Contains(p)) return "jugar";
            for (int i = 0; i < rIconos.Length; i++)
                if (rIconos[i].Contains(p)) return Iconos[i];
            if (rVerTodas.Contains(p)) return "vertodas";
            if (rBanner.Contains(p) && banners.Count > 0) return "banner";
            if (rFilas.Contains(p))
            {
                int fila = (p.Y - rFilas.Y) / FilaNoticia, n;
                lock (cerrojo) n = noticias.Count;
                if (fila < n) return "noticia" + fila;
            }
            return "";
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            sobre = BotonEn(e.Location);
            Cursor = sobre.Length > 0 ? Cursors.Hand : Cursors.Default;
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            base.OnMouseLeave(e);
            sobre = "";
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button != MouseButtons.Left) return;
            string b = BotonEn(e.Location);
            bool ocupado, puede;
            lock (cerrojo) { ocupado = trabajando; puede = listo; }
            if (b == "cerrar") Close();
            else if (b == "minimizar") WindowState = FormWindowState.Minimized;
            else if (b == "jugar") { if (puede && !ocupado) Jugar(); }
            else if (b == "reparar") { if (!ocupado) Empezar(true); }
            else if (b == "carpeta") Process.Start("explorer.exe", "\"" + Actualizador.Carpeta + "\"");
            else if (b == "discord") Abrir(Config.Discord);
            else if (b == "web" || b == "vertodas" || b == "banner" || b.StartsWith("noticia")) Abrir(Config.Web);
            else
            {
                // Arrastrar la ventana desde cualquier sitio libre.
                ReleaseCapture();
                SendMessage(Handle, 0xA1, 2, 0);
            }
        }

        // ------------------------------------------------------------------ animacion
        // Petalos de sakura que caen (a juego con la imagen de fondo).
        Particula NuevaParticula(bool cualquierAltura)
        {
            var p = new Particula();
            p.X = (float)(azar.NextDouble() * (Width + 200)) - 100;
            p.Y = cualquierAltura ? (float)(azar.NextDouble() * Height) : -12;
            p.R = (float)(2.6 + azar.NextDouble() * 3.4);
            p.V = (float)(0.45 + azar.NextDouble() * 0.9);
            p.Fase = (float)(azar.NextDouble() * Math.PI * 2);
            p.Giro = (float)(azar.NextDouble() * 360);
            return p;
        }

        void Animar()
        {
            tiempo += 0.033f;
            for (int i = 0; i < particulas.Count; i++)
            {
                var p = particulas[i];
                p.Y += p.V;
                p.X += 0.35f + (float)Math.Sin(tiempo * 1.3 + p.Fase) * 0.6f;
                p.Giro += 1.5f + p.V;
                if (p.Y > Height + 12 || p.X > Width + 20) particulas[i] = NuevaParticula(false);
            }
        }

        // ------------------------------------------------------------------ dibujo
        static GraphicsPath Redondeado(Rectangle r, int radio)
        {
            var g = new GraphicsPath();
            int d = radio * 2;
            g.AddArc(r.X, r.Y, d, d, 180, 90);
            g.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            g.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            g.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            g.CloseFigure();
            return g;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;

            string est, vServ, vLoc; double prog; bool ok, ocupado, fallo; List<Noticia> nots;
            lock (cerrojo)
            {
                est = estado; prog = progreso; ok = listo; ocupado = trabajando; fallo = conError;
                vServ = versionServidor; vLoc = versionLocal; nots = noticias;
            }

            Fondo(g);
            // fondo detras de los botones de la ventana para que se vean sobre la ilustracion
            using (var camino = Redondeado(new Rectangle(rMinimizar.X - 6, rMinimizar.Y - 4, rCerrar.Right - rMinimizar.X + 12, 38), 19))
            using (var b = new SolidBrush(Color.FromArgb(150, 8, 14, 40)))
                g.FillPath(b, camino);
            BotonVentana(g, rMinimizar, "minimizar");
            BotonVentana(g, rCerrar, "cerrar");
            BotonesRedondos(g, ocupado);
            Banner(g);
            PanelNoticias(g, nots);
            Pie(g, vServ, vLoc, ok, ocupado);
            Barra(g, est, prog, fallo);
        }

        // La cabecera (cabecera.jpg: ilustracion + logo) arriba y el cuerpo azul noche debajo, con un filo de oro.
        Bitmap ComponerFondo()
        {
            var bmp = new Bitmap(Width, Height);
            using (var g = Graphics.FromImage(bmp))
            {
                var cuerpo = new Rectangle(0, AltoCabecera, Width, Height - AltoCabecera);
                using (var b = new LinearGradientBrush(cuerpo, Color.FromArgb(14, 26, 64), Color.FromArgb(6, 10, 32), 90f))
                    g.FillRectangle(b, cuerpo);
                using (var b = new LinearGradientBrush(new Rectangle(0, 0, Width, AltoCabecera), CieloArriba, Color.FromArgb(8, 14, 40), 90f))
                    g.FillRectangle(b, 0, 0, Width, AltoCabecera);
                var cab = Recurso("cabecera.jpg", Width, AltoCabecera);
                if (cab != null) { g.DrawImageUnscaled(cab, 0, 0); cab.Dispose(); }
                using (var b = new LinearGradientBrush(new Rectangle(0, AltoCabecera - 1, Width, 2), Color.FromArgb(0, Oro), Oro, 0f))
                {
                    var blend = new ColorBlend(3);
                    blend.Colors = new[] { Color.FromArgb(0, Oro), Color.FromArgb(200, Oro), Color.FromArgb(0, Oro) };
                    blend.Positions = new[] { 0f, .5f, 1f };
                    b.InterpolationColors = blend;
                    g.FillRectangle(b, 0, AltoCabecera - 1, Width, 2);
                }
            }
            return bmp;
        }

        void Fondo(Graphics g)
        {
            if (fondo == null) fondo = ComponerFondo();
            g.DrawImageUnscaled(fondo, 0, 0);
            var antes = g.Transform;
            // destellos dorados que caen y titilan
            using (var bc = new SolidBrush(Color.FromArgb(230, 255, 250, 225)))
                foreach (var p in particulas)
                {
                    float brillo = 0.55f + 0.45f * (float)Math.Sin(tiempo * 3 + p.Fase);
                    float r = p.R * 0.8f;
                    g.TranslateTransform(p.X, p.Y);
                    using (var b = new SolidBrush(Color.FromArgb((int)(70 * brillo), 255, 200, 90)))
                        g.FillEllipse(b, -r * 2, -r * 2, r * 4, r * 4);
                    g.FillEllipse(bc, -r * 0.45f, -r * 0.45f, r * 0.9f, r * 0.9f);
                    g.Transform = antes;
                }
            using (var borde = Redondeado(new Rectangle(0, 0, Width - 1, Height - 1), 18))
            using (var pen = new Pen(Color.FromArgb(90, 255, 255, 255), 1.5f))
                g.DrawPath(pen, borde);
        }

        static void Resplandor(Graphics g, RectangleF r, Color c)
        {
            using (var camino = new GraphicsPath())
            {
                camino.AddEllipse(r);
                using (var b = new PathGradientBrush(camino))
                {
                    b.CenterColor = c;
                    b.SurroundColors = new[] { Color.FromArgb(0, c) };
                    g.FillPath(b, camino);
                }
            }
        }

        static string Espaciado(string s)
        {
            return string.Join(" ", s.ToUpperInvariant().ToCharArray());
        }

        void BotonVentana(Graphics g, Rectangle r, string cual)
        {
            if (sobre == cual)
                using (var b = new SolidBrush(cual == "cerrar" ? Color.FromArgb(200, 220, 60, 90) : Color.FromArgb(60, 255, 255, 255)))
                    g.FillEllipse(b, r);
            using (var pen = new Pen(Color.White, 2f))
            {
                int cx = r.X + r.Width / 2, cy = r.Y + r.Height / 2;
                if (cual == "cerrar")
                {
                    g.DrawLine(pen, cx - 6, cy - 6, cx + 6, cy + 6);
                    g.DrawLine(pen, cx + 6, cy - 6, cx - 6, cy + 6);
                }
                else g.DrawLine(pen, cx - 7, cy + 1, cx + 7, cy + 1);
            }
        }

        // La franja de abajo: estado del servidor y versiones, lo que se esta haciendo y la barra; JUGAR a la derecha.
        void Pie(Graphics g, string vServ, string vLoc, bool ok, bool ocupado)
        {
            using (var camino = Redondeado(rPie, 16))
            {
                using (var b = new SolidBrush(Color.FromArgb(185, 8, 14, 40))) g.FillPath(b, camino);
                using (var pen = new Pen(Color.FromArgb(90, 255, 214, 130))) g.DrawPath(pen, camino);
            }
            Color c; string t;
            if (vServ.Length > 0) { c = Color.FromArgb(80, 230, 110); t = "En línea"; }
            else if (ocupado) { c = Oro; t = "Conectando..."; }
            else { c = Color.FromArgb(255, 96, 96); t = "Sin conexión"; }
            int x = rPie.X + 18, y = rPie.Y + 14;
            using (var f = new Font("Segoe UI", 9.5f, FontStyle.Bold))
            using (var fS = new Font("Segoe UI", 9))
            using (var bS = new SolidBrush(Color.FromArgb(170, 214, 214, 236)))
            using (var bC = new SolidBrush(c))
            {
                Resplandor(g, new RectangleF(x - 5, y + 1, 20, 20), Color.FromArgb(160, c));
                g.FillEllipse(bC, x, y + 6, 10, 10);
                g.DrawString("Servidor " + t, f, bC, x + 15, y);
                float xv = x + 15 + g.MeasureString("Servidor " + t, f).Width + 14;
                string v = "Versión " + (vLoc.Length > 0 ? vLoc : vServ.Length > 0 ? vServ : "--") + "   ·   Launcher " + Config.VersionLauncher;
                g.DrawString(v, fS, bS, xv, y + 1);
            }
            BotonFantasia(g, rJugar, 16, ok && !ocupado, sobre == "jugar" && ok && !ocupado, true);
            using (var f = new Font("Georgia", 22, FontStyle.Bold))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
            {
                bool activo = ok && !ocupado;
                string tj = ocupado ? "ESPERA..." : "J U G A R";
                var rt = new RectangleF(rJugar.X, rJugar.Y + 1, rJugar.Width, rJugar.Height);
                using (var sombra = new SolidBrush(Color.FromArgb(150, 8, 20, 70)))
                    g.DrawString(tj, f, sombra, new RectangleF(rt.X + 1.5f, rt.Y + 2.5f, rt.Width, rt.Height), sf);
                using (var b = new LinearGradientBrush(rJugar, Color.White, activo ? OroClaro : Color.FromArgb(200, 200, 215), 90f))
                    g.DrawString(tj, f, b, rt, sf);
            }
        }

        static readonly string[] Meses = { "ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC" };

        static string PrimeraLinea(string texto)
        {
            foreach (var l in (texto ?? "").Split('\n'))
            {
                string s = l.Trim().TrimStart('#', '*', '-', ' ').Replace("**", "").Trim();
                if (s.Length > 0) return s;
            }
            return "";
        }

        // "2026-12-01" -> ("01", "DIC"); si no tiene ese formato, el texto tal cual arriba.
        static void Placa(string f, out string dia, out string mes)
        {
            f = (f ?? "").Trim();
            int m;
            if (f.Length >= 10 && f[4] == '-' && int.TryParse(f.Substring(5, 2), out m) && m >= 1 && m <= 12)
            { dia = f.Substring(8, 2); mes = Meses[m - 1]; }
            else { dia = f.Length > 5 ? f.Substring(0, 5) : f; mes = ""; }
        }

        void PanelNoticias(Graphics g, List<Noticia> nots)
        {
            using (var camino = Redondeado(rNoticias, 16))
            {
                using (var b = new SolidBrush(Color.FromArgb(180, 10, 18, 48))) g.FillPath(b, camino);
                using (var pen = new Pen(Color.FromArgb(90, 255, 214, 130))) g.DrawPath(pen, camino);
            }
            using (var f = new Font("Georgia", 12, FontStyle.Bold))
            using (var b = new SolidBrush(Oro))
                g.DrawString("Novedades", f, b, rNoticias.X + 16, rNoticias.Y + 12);
            bool enVer = sobre == "vertodas";
            using (var f = new Font("Segoe UI", 8.5f, enVer ? FontStyle.Bold | FontStyle.Underline : FontStyle.Bold))
            using (var b = new SolidBrush(enVer ? Color.White : AzulCielo))
            using (var sf = new StringFormat { Alignment = StringAlignment.Far, LineAlignment = StringAlignment.Center })
                g.DrawString("Ver todas en la web ›", f, b, new RectangleF(rNoticias.X, rVerTodas.Y, rVerTodas.Right - rNoticias.X, rVerTodas.Height), sf);

            if (nots.Count == 0)
                using (var f = new Font("Segoe UI", 10))
                using (var b = new SolidBrush(TextoSuave))
                    g.DrawString("Cargando noticias...", f, b, rFilas.X + 4, rFilas.Y + 6);

            using (var fDia = new Font("Georgia", 13, FontStyle.Bold))
            using (var fMes = new Font("Segoe UI", 7, FontStyle.Bold))
            using (var fTit = new Font("Segoe UI", 10, FontStyle.Bold))
            using (var fTxt = new Font("Segoe UI", 8.5f))
            using (var bTit = new SolidBrush(Color.White))
            using (var bTxt = new SolidBrush(Color.FromArgb(165, 214, 214, 236)))
            using (var bDia = new SolidBrush(Color.FromArgb(40, 24, 8)))
            using (var una = new StringFormat(StringFormatFlags.NoWrap) { Trimming = StringTrimming.EllipsisCharacter })
            using (var centro = new StringFormat { Alignment = StringAlignment.Center })
            {
                for (int i = 0; i < nots.Count && i < MaxNoticias; i++)
                {
                    var n = nots[i];
                    int y = rFilas.Y + i * FilaNoticia;
                    var fila = new Rectangle(rFilas.X, y, rFilas.Width, FilaNoticia - 6);
                    using (var camino = Redondeado(fila, 10))
                    using (var b = new SolidBrush(sobre == "noticia" + i ? Color.FromArgb(70, 92, 178, 255) : Color.FromArgb(28, 255, 255, 255)))
                        g.FillPath(b, camino);
                    // la placa de la fecha, de oro
                    var rp = new Rectangle(fila.X + 6, y + 5, 38, fila.Height - 10);
                    string dia, mes;
                    Placa(n.Fecha, out dia, out mes);
                    using (var camino = Redondeado(rp, 7))
                    using (var b = new LinearGradientBrush(rp, OroClaro, OroOscuro, 90f))
                        g.FillPath(b, camino);
                    g.DrawString(dia, fDia, bDia, new RectangleF(rp.X - 4, rp.Y + 1, rp.Width + 8, 22), centro);
                    g.DrawString(mes, fMes, bDia, new RectangleF(rp.X - 4, rp.Y + 22, rp.Width + 8, 14), centro);
                    float x = rp.Right + 10, ancho = fila.Right - x - 8;
                    g.DrawString(n.Titulo, fTit, bTit, new RectangleF(x, y + 4, ancho, 20), una);
                    g.DrawString(PrimeraLinea(n.Texto), fTxt, bTxt, new RectangleF(x, y + 24, ancho, 18), una);
                }
            }
        }

        // Discord, web, reparar y carpeta: iconos redondos en la cabecera, con su nombre debajo.
        void BotonesRedondos(Graphics g, bool ocupado)
        {
            using (var fN = new Font("Segoe UI", 8, FontStyle.Bold))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center })
                for (int i = 0; i < Iconos.Length; i++)
                {
                    var r = rIconos[i];
                    bool activo = Iconos[i] != "reparar" || !ocupado;
                    bool encima = activo && sobre == Iconos[i];
                    if (encima) Resplandor(g, RectangleF.Inflate(r, 14, 14), Color.FromArgb(120, AzulCielo));
                    using (var b = new LinearGradientBrush(r, encima ? Color.FromArgb(240, 44, 84, 180) : Color.FromArgb(225, 20, 38, 96),
                                                           Color.FromArgb(240, 8, 14, 44), 90f))
                        g.FillEllipse(b, r);
                    using (var b = new LinearGradientBrush(r, activo ? OroClaro : Color.FromArgb(180, 180, 190),
                                                           activo ? OroOscuro : Color.FromArgb(100, 100, 115), 90f))
                    using (var pen = new Pen(b, encima ? 3f : 2f))
                        g.DrawEllipse(pen, r);
                    var antes = g.Transform;
                    float cx = r.X + r.Width / 2f, cy = r.Y + r.Height / 2f;
                    g.TranslateTransform(cx, cy);
                    g.ScaleTransform(0.78f, 0.78f);
                    Icono(g, Iconos[i], 0, 0, activo);
                    g.Transform = antes;
                    var rt = new RectangleF(r.X - 20, r.Bottom + 5, r.Width + 40, 16);
                    using (var sombra = new SolidBrush(Color.FromArgb(200, 4, 8, 24)))
                        g.DrawString(NombresIconos[i], fN, sombra, new RectangleF(rt.X + 1, rt.Y + 1, rt.Width, rt.Height), sf);
                    using (var b = new SolidBrush(activo ? Color.White : Color.FromArgb(150, 200, 200, 215)))
                        g.DrawString(NombresIconos[i], fN, b, rt, sf);
                }
        }

        static void Icono(Graphics g, string cual, float cx, float cy, bool activo)
        {
            Color blanco = activo ? Color.White : Color.FromArgb(150, 150, 165);
            Color oro = activo ? Oro : Color.FromArgb(150, 150, 165);
            if (cual == "discord")
            {
                Color fondo = activo ? Color.FromArgb(88, 101, 242) : Color.FromArgb(90, 92, 110);
                using (var b = new SolidBrush(fondo)) g.FillEllipse(b, cx - 18, cy - 18, 36, 36);
                using (var cara = new GraphicsPath())
                {
                    // la cara del mando: cuerpo redondeado con dos orejas arriba y dos patas abajo
                    cara.AddPolygon(new[] { new PointF(cx - 11, cy - 6), new PointF(cx - 6, cy - 9), new PointF(cx - 4, cy - 7),
                                            new PointF(cx + 4, cy - 7), new PointF(cx + 6, cy - 9), new PointF(cx + 11, cy - 6),
                                            new PointF(cx + 13, cy + 5), new PointF(cx + 8, cy + 9), new PointF(cx + 6, cy + 6),
                                            new PointF(cx - 6, cy + 6), new PointF(cx - 8, cy + 9), new PointF(cx - 13, cy + 5) });
                    using (var b = new SolidBrush(blanco)) g.FillPath(b, cara);
                }
                using (var b = new SolidBrush(fondo))
                {
                    g.FillEllipse(b, cx - 6.5f, cy - 2.5f, 4.5f, 5f);
                    g.FillEllipse(b, cx + 2, cy - 2.5f, 4.5f, 5f);
                }
            }
            else if (cual == "web")
            {
                using (var pen = new Pen(blanco, 2f))
                {
                    g.DrawEllipse(pen, cx - 16, cy - 16, 32, 32);
                    g.DrawEllipse(pen, cx - 7, cy - 16, 14, 32);
                    g.DrawLine(pen, cx - 16, cy, cx + 16, cy);
                    g.DrawLine(pen, cx, cy - 16, cx, cy + 16);
                    g.DrawLine(pen, cx - 13, cy - 8, cx + 13, cy - 8);
                    g.DrawLine(pen, cx - 13, cy + 8, cx + 13, cy + 8);
                }
            }
            else if (cual == "reparar")
            {
                // un engranaje de oro
                var antes = g.Transform;
                using (var b = new SolidBrush(oro))
                {
                    for (int k = 0; k < 8; k++)
                    {
                        g.TranslateTransform(cx, cy);
                        g.RotateTransform(k * 45);
                        g.FillRectangle(b, -3.5f, -17, 7, 8);
                        g.Transform = antes;
                    }
                    g.FillEllipse(b, cx - 12, cy - 12, 24, 24);
                }
                using (var b = new SolidBrush(Color.FromArgb(18, 32, 80))) g.FillEllipse(b, cx - 5, cy - 5, 10, 10);
            }
            else if (cual == "carpeta")
            {
                using (var camino = new GraphicsPath())
                {
                    camino.AddPolygon(new[] { new PointF(cx - 17, cy - 11), new PointF(cx - 6, cy - 11), new PointF(cx - 3, cy - 7),
                                              new PointF(cx + 17, cy - 7), new PointF(cx + 17, cy + 12), new PointF(cx - 17, cy + 12) });
                    var r = new RectangleF(cx - 17, cy - 11, 34, 23);
                    using (var b = new LinearGradientBrush(r, activo ? OroClaro : blanco, oro, 90f)) g.FillPath(b, camino);
                }
                using (var pen = new Pen(Color.FromArgb(activo ? 160 : 80, 120, 70, 20), 1.4f))
                    g.DrawLine(pen, cx - 17, cy - 3, cx + 17, cy - 3);
            }
        }

        // El carrusel: un banner cada SegundosBanner con un fundido al siguiente y los puntos debajo.
        void Banner(Graphics g)
        {
            if (banners.Count == 0) return;
            int n = banners.Count;
            double t = tiempo / SegundosBanner;
            int a = (int)t % n;
            float f = (float)(t - Math.Floor(t));
            float fundido = f > 0.88f ? (f - 0.88f) / 0.12f : 0f;
            using (var camino = Redondeado(rBanner, 12))
            {
                var antes = g.Clip;
                g.SetClip(camino, CombineMode.Intersect);
                g.DrawImageUnscaled(banners[a], rBanner.X, rBanner.Y);
                if (fundido > 0)
                {
                    var cm = new System.Drawing.Imaging.ColorMatrix { Matrix33 = fundido };
                    using (var ia = new System.Drawing.Imaging.ImageAttributes())
                    {
                        ia.SetColorMatrix(cm);
                        var sig = banners[(a + 1) % n];
                        g.DrawImage(sig, rBanner, 0, 0, sig.Width, sig.Height, GraphicsUnit.Pixel, ia);
                    }
                }
                g.Clip = antes;
                using (var pen = new Pen(Color.FromArgb(sobre == "banner" ? 230 : 120, OroClaro), sobre == "banner" ? 2f : 1.2f))
                    g.DrawPath(pen, camino);
            }
            int actual = fundido > 0.5f ? (a + 1) % n : a;
            // los puntos, dentro del banner abajo a la derecha: el actual alargado
            float x0 = rBanner.Right - 18 - (n - 1) * 14 - 22;
            for (int i = 0; i < n; i++)
            {
                float w = i == actual ? 22 : 8;
                using (var camino = new GraphicsPath())
                {
                    camino.AddArc(x0, rBanner.Bottom - 20, 8, 8, 90, 180);
                    camino.AddArc(x0 + w - 8, rBanner.Bottom - 20, 8, 8, 270, 180);
                    camino.CloseFigure();
                    using (var b = new SolidBrush(i == actual ? Oro : Color.FromArgb(150, 255, 255, 255))) g.FillPath(b, camino);
                }
                x0 += w + 6;
            }
        }

        // Un boton de fantasia, a juego con el emblema: cristal azul (cielo arriba, hondo abajo, oscuro el chico), marco
        // de oro doble, una gema en cada punta y un brillo que lo cruza de vez en cuando. Apagado, todo en gris.
        void BotonFantasia(Graphics g, Rectangle r, int radio, bool activo, bool encima, bool grande)
        {
            Color arriba = !activo ? Color.FromArgb(120, 124, 140) : grande ? (encima ? Color.FromArgb(140, 205, 255) : AzulCielo)
                                                                             : Color.FromArgb(encima ? 230 : 200, 40, 74, 160);
            Color abajo = !activo ? Color.FromArgb(70, 72, 90) : grande ? (encima ? Color.FromArgb(40, 90, 210) : AzulHondo)
                                                                         : Color.FromArgb(encima ? 240 : 215, 12, 22, 70);
            if (activo && grande)
                Resplandor(g, new RectangleF(r.X - 34, r.Y - 26, r.Width + 68, r.Height + 52),
                           Color.FromArgb(encima ? 130 : 80, AzulCielo));
            using (var camino = Redondeado(r, radio))
            {
                using (var br = new LinearGradientBrush(r, arriba, abajo, 90f)) g.FillPath(br, camino);
                // el reflejo de cristal de la mitad de arriba
                var brillo = new Rectangle(r.X + 3, r.Y + 2, r.Width - 6, r.Height / 2);
                using (var cb = Redondeado(brillo, Math.Max(4, radio - 3)))
                using (var br = new LinearGradientBrush(brillo, Color.FromArgb(activo ? 95 : 40, 255, 255, 255),
                                                        Color.FromArgb(0, 255, 255, 255), 90f))
                    g.FillPath(br, cb);
                // un destello que cruza el boton cada pocos segundos
                if (activo)
                {
                    double ciclo = (tiempo * (grande ? 0.35 : 0.25) + (r.X % 97) / 97.0) % 1.0;
                    if (ciclo < 0.35)
                    {
                        float x = r.X - 60 + (float)(ciclo / 0.35) * (r.Width + 120);
                        var antes = g.Clip;
                        g.SetClip(camino, CombineMode.Intersect);
                        using (var franja = new GraphicsPath())
                        {
                            franja.AddPolygon(new[] { new PointF(x, r.Bottom), new PointF(x + 24, r.Y),
                                                      new PointF(x + 46, r.Y), new PointF(x + 22, r.Bottom) });
                            using (var b = new SolidBrush(Color.FromArgb(70, 255, 255, 255))) g.FillPath(b, franja);
                        }
                        g.Clip = antes;
                    }
                }
                // marco de oro: el de fuera grueso y otro fino por dentro
                using (var br = new LinearGradientBrush(r, activo ? OroClaro : Color.FromArgb(190, 190, 200),
                                                        activo ? OroOscuro : Color.FromArgb(110, 110, 125), 90f))
                using (var pen = new Pen(br, grande ? 3f : 2f))
                    g.DrawPath(pen, camino);
            }
            var dentro = Rectangle.Inflate(r, grande ? -6 : -4, grande ? -6 : -4);
            using (var camino = Redondeado(dentro, Math.Max(3, radio - 5)))
            using (var pen = new Pen(Color.FromArgb(activo ? 150 : 70, 255, 230, 160), 1f))
                g.DrawPath(pen, camino);
            // las gemas de las puntas, como las del emblema
            float rg = grande ? 9f : 5f;
            Gema4(g, r.X + (grande ? 2 : 1), r.Y + r.Height / 2f, rg, activo, encima);
            Gema4(g, r.Right - (grande ? 2 : 1), r.Y + r.Height / 2f, rg, activo, encima);
        }

        void Gema4(Graphics g, float cx, float cy, float rr, bool activo, bool encima)
        {
            var puntas = new[] { new PointF(cx, cy - rr * 1.35f), new PointF(cx + rr, cy), new PointF(cx, cy + rr * 1.35f),
                                 new PointF(cx - rr, cy) };
            if (activo)
                Resplandor(g, new RectangleF(cx - rr * 2.6f, cy - rr * 2.6f, rr * 5.2f, rr * 5.2f),
                           Color.FromArgb(encima ? 170 : 110, Gema));
            using (var camino = new GraphicsPath())
            {
                camino.AddPolygon(puntas);
                using (var b = new PathGradientBrush(camino))
                {
                    b.CenterColor = activo ? Color.White : Color.FromArgb(220, 220, 230);
                    b.SurroundColors = new[] { activo ? Gema : Color.FromArgb(150, 150, 165), activo ? Color.FromArgb(40, 110, 230) : Color.FromArgb(110, 110, 125),
                                               activo ? Color.FromArgb(20, 60, 170) : Color.FromArgb(90, 90, 105), activo ? Gema : Color.FromArgb(150, 150, 165) };
                    g.FillPath(b, camino);
                }
                using (var pen = new Pen(activo ? Oro : Color.FromArgb(170, 170, 180), rr > 6 ? 2f : 1.4f)) g.DrawPath(pen, camino);
            }
        }

        void Barra(Graphics g, string est, double prog, bool fallo)
        {
            using (var f = new Font("Segoe UI", 10))
            using (var b = new SolidBrush(fallo ? Color.FromArgb(255, 170, 170) : TextoSuave))
                g.DrawString(est, f, b, rBarra.X, rBarra.Y - 24);
            using (var camino = Redondeado(rBarra, 5))
            using (var b = new SolidBrush(Color.FromArgb(45, 255, 255, 255)))
                g.FillPath(b, camino);
            if (prog < 0)
            {
                // sin total conocido: un brillo que va y viene
                float ancho = rBarra.Width * 0.22f;
                float x = rBarra.X + (float)((Math.Sin(tiempo * 2.2) + 1) / 2) * (rBarra.Width - ancho);
                var r = new Rectangle((int)x, rBarra.Y, (int)ancho, rBarra.Height);
                using (var camino = Redondeado(r, 5))
                using (var br = new LinearGradientBrush(r, AzulCielo, Oro, 0f))
                    g.FillPath(br, camino);
            }
            else if (prog > 0)
            {
                var r = new Rectangle(rBarra.X, rBarra.Y, Math.Max(12, (int)(rBarra.Width * Math.Min(1, prog))), rBarra.Height);
                using (var camino = Redondeado(r, 5))
                using (var br = new LinearGradientBrush(new Rectangle(rBarra.X, rBarra.Y, rBarra.Width, rBarra.Height), AzulCielo, Oro, 0f))
                    g.FillPath(br, camino);
                using (var f = new Font("Segoe UI", 10, FontStyle.Bold))
                using (var b = new SolidBrush(Color.White))
                using (var sf = new StringFormat { Alignment = StringAlignment.Far })
                    g.DrawString(((int)(Math.Min(1, prog) * 100)) + "%", f, b,
                                 new RectangleF(rBarra.X, rBarra.Y - 24, rBarra.Width, 22), sf);
            }
        }

        protected override void OnFormClosed(FormClosedEventArgs e)
        {
            reloj.Stop();
            base.OnFormClosed(e);
        }
    }
}
