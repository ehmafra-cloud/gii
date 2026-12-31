// Janela do GII: liga o programa, abre o navegador e desliga tudo ao fechar.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("GII")]
[assembly: AssemblyProduct("GII")]

class Janela : Form
{
    readonly string raiz = AppDomain.CurrentDomain.BaseDirectory;
    readonly Label aviso = new Label();
    readonly Button abrir = new Button();
    readonly System.Windows.Forms.Timer relogio = new System.Windows.Forms.Timer();
    readonly DateTime inicio = DateTime.Now;
    readonly object trava = new object();
    Process servidor;
    StreamWriter registro;
    int porta;
    bool pronto;

    Janela()
    {
        Text = "GII";
        ClientSize = new Size(400, 150);
        FormBorderStyle = FormBorderStyle.FixedSingle;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        Font = new Font("Segoe UI", 10);
        aviso.SetBounds(20, 18, 360, 60);
        aviso.Text = "Abrindo o GII. Na primeira vez, pode levar um minuto.";
        abrir.SetBounds(20, 92, 175, 38);
        abrir.Text = "Abrir no navegador";
        abrir.Enabled = false;
        abrir.Click += delegate { Process.Start(Endereco()); };
        Button fechar = new Button();
        fechar.SetBounds(205, 92, 175, 38);
        fechar.Text = "Encerrar o GII";
        fechar.Click += delegate { Close(); };
        Controls.Add(aviso);
        Controls.Add(abrir);
        Controls.Add(fechar);
        Load += delegate { Ligar(); };
        FormClosing += delegate { Desligar(); };
        relogio.Interval = 700;
        relogio.Tick += delegate { Conferir(); };
    }

    string Endereco() { return "http://localhost:" + porta; }

    static int PortaLivre()
    {
        for (int p = 8501; p < 8551; p++)
        {
            try
            {
                TcpListener teste = new TcpListener(IPAddress.Loopback, p);
                teste.ExclusiveAddressUse = true;
                teste.Start();
                teste.Stop();
                return p;
            }
            catch (SocketException) { }
        }
        throw new Exception("não há porta livre entre 8501 e 8550");
    }

    void Escrever(string linha)
    {
        if (linha == null) return;
        lock (trava) { if (registro != null) registro.WriteLine(linha); }
    }

    void Ligar()
    {
        try
        {
            porta = PortaLivre();
            Directory.CreateDirectory(Path.Combine(raiz, "logs"));
            registro = new StreamWriter(Path.Combine(raiz, "logs", "janela.txt"), false);
            registro.AutoFlush = true;
            ProcessStartInfo dados = new ProcessStartInfo();
            dados.FileName = Path.Combine(raiz, "python", "python.exe");
            dados.Arguments = "-X utf8 -m streamlit run \"src\\gii\\ui\\app.py\""
                + " --server.headless true --server.port " + porta;
            dados.WorkingDirectory = raiz;
            dados.UseShellExecute = false;
            dados.CreateNoWindow = true;
            dados.RedirectStandardOutput = true;
            dados.RedirectStandardError = true;
            // Outro Python instalado no computador não pode interferir.
            dados.EnvironmentVariables.Remove("PYTHONHOME");
            dados.EnvironmentVariables.Remove("PYTHONPATH");
            dados.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
            servidor = new Process();
            servidor.StartInfo = dados;
            servidor.OutputDataReceived += delegate(object o, DataReceivedEventArgs e) { Escrever(e.Data); };
            servidor.ErrorDataReceived += delegate(object o, DataReceivedEventArgs e) { Escrever(e.Data); };
            servidor.Start();
            servidor.BeginOutputReadLine();
            servidor.BeginErrorReadLine();
            relogio.Start();
        }
        catch (Exception erro) { Falhar(erro.Message); }
    }

    void Falhar(string motivo)
    {
        relogio.Stop();
        abrir.Enabled = false;
        aviso.Text = "O GII não abriu: " + motivo + ".\nVeja logs\\janela.txt, na pasta do programa.";
    }

    void Conferir()
    {
        if (servidor.HasExited) { Falhar("o programa parou"); return; }
        if (pronto) return;
        try
        {
            HttpWebRequest pedido = (HttpWebRequest)WebRequest.Create(
                "http://127.0.0.1:" + porta + "/_stcore/health");
            pedido.Proxy = null;
            pedido.Timeout = 500;
            using (pedido.GetResponse()) { }
        }
        catch (WebException)
        {
            if ((DateTime.Now - inicio).TotalMinutes > 4) Falhar("demorou demais");
            return;
        }
        pronto = true;
        aviso.Text = "O GII está aberto no navegador.\nDeixe esta janela aberta enquanto usa.";
        abrir.Enabled = true;
        if (Environment.GetEnvironmentVariable("GII_SEM_NAVEGADOR") == null) Process.Start(Endereco());
    }

    void Desligar()
    {
        relogio.Stop();
        // Só o servidor da tela. Uma atualização em andamento termina sozinha.
        try { if (servidor != null && !servidor.HasExited) servidor.Kill(); }
        catch (InvalidOperationException) { }
        lock (trava) { if (registro != null) { registro.Dispose(); registro = null; } }
    }

    [STAThread]
    static void Main()
    {
        bool primeira;
        using (Mutex unica = new Mutex(true, "GII_janela_unica", out primeira))
        {
            Application.EnableVisualStyles();
            if (!primeira)
            {
                MessageBox.Show("O GII já está aberto. Procure a janela dele na barra de tarefas.", "GII");
                return;
            }
            Application.Run(new Janela());
        }
    }
}
