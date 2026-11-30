using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace TestTarget
{
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    public struct GameState
    {
        public int HP;       // offset 0
        public int Money;    // offset 4
        public float Speed;  // offset 8
        public int Padding;  // offset 12 — keeps struct at 16 bytes
    }

    public class MainForm : Form
    {
        // Pointer chain: addresses change on every launch AND every "Restart Simulation".
        //
        //  Level2 (pinned byte[])  -->  Level1 (pinned byte[])  -->  GameState (unmanaged heap)
        //         contains addr of L1         contains addr of state         HP / Money / Speed
        //
        //  So in the pointer scanner you should find paths like:
        //      L2 + 0x0 -> +0x0 -> +0x0   (HP)
        //      L2 + 0x0 -> +0x0 -> +0x4   (Money)
        //      L2 + 0x0 -> +0x0 -> +0x8   (Speed)
        private IntPtr _statePtr;
        private byte[] _level1Array;
        private byte[] _level2Array;
        private GCHandle _level1Handle;
        private GCHandle _level2Handle;

        // UI
        private Label lblHP, lblMoney, lblSpeed;
        private Label lblAddrState, lblAddrL1, lblAddrL2;
        private Label lblTickStatus;
        private Button btnPauseTick;
        private System.Windows.Forms.Timer _tickTimer;
        private bool _tickPaused;

        private static readonly Color ColorBg = Color.FromArgb(30, 30, 30);
        private static readonly Color ColorCard = Color.FromArgb(45, 45, 45);
        private static readonly Color ColorAccent = Color.FromArgb(86, 156, 214);
        private static readonly Color ColorOk = Color.FromArgb(106, 192, 132);
        private static readonly Color ColorWarn = Color.FromArgb(241, 196, 15);
        private static readonly Color ColorMuted = Color.FromArgb(160, 160, 160);

        public MainForm()
        {
            Text = "TestTarget — for CheatEngine clone";
            Width = 620;
            Height = 560;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = ColorBg;
            ForeColor = Color.White;
            Font = new Font("Consolas", 10);
            FormClosing += (s, e) => FreeAll();

            BuildUI();
            AllocateGameState();

            _tickTimer = new System.Windows.Forms.Timer { Interval = 1000 };
            _tickTimer.Tick += (s, e) => Tick();
            _tickTimer.Start();
        }

        // ----- UI build -----

        private void BuildUI()
        {
            int y = 12;

            AddSection("VALUES", ref y);
            lblHP    = AddLabel("HP:    --", ref y, indent: 20);
            lblMoney = AddLabel("Money: --", ref y, indent: 20);
            lblSpeed = AddLabel("Speed: --", ref y, indent: 20);

            y += 8;
            AddSection("ADDRESSES  (dynamic — change on launch and on Restart Simulation)", ref y);
            lblAddrState = AddLabel("GameState heap:     --", ref y, indent: 20, color: ColorMuted);
            lblAddrL1    = AddLabel("Level 1 pointer:    --", ref y, indent: 20, color: ColorMuted);
            lblAddrL2    = AddLabel("Level 2 pointer:    --   <- scan-root for the wizard", ref y, indent: 20, color: ColorMuted);

            y += 12;
            AddSection("ACTIONS", ref y);

            int x = 20;
            AddButton("- HP (10)",  x, y, () => Modify(s => { s.HP = Math.Max(0, s.HP - 10); return s; }), 100); x += 110;
            AddButton("+ HP (10)",  x, y, () => Modify(s => { s.HP += 10; return s; }), 100); x += 110;
            AddButton("+ Money",    x, y, () => Modify(s => { s.Money += 100; return s; }), 100); x += 110;
            AddButton("+ Speed",    x, y, () => Modify(s => { s.Speed += 0.5f; return s; }), 100);
            y += 36;

            AddButton(
                "RESTART SIMULATION  (re-allocate — pointer scan wizard 'Continue' will see new addresses)",
                20, y, AllocateGameState, 560, ColorWarn, Color.Black);
            y += 36;

            btnPauseTick = AddButton(
                "Pause auto-tick  (HP -1 every 1s)",
                20, y, ToggleTick, 280);
            lblTickStatus = AddLabel("auto-tick: ON   (use for 'decreased value' scans)", ref y, indent: 310, color: ColorOk);
            y += 12;

            y += 16;
            AddSection("HOW TO TEST", ref y);
            AddLabel("1. Attach to TestTarget.exe in the Process List page.", ref y, indent: 20, color: ColorMuted);
            AddLabel("2. Memory Scanner: scan HP value as Int32. Use the auto-tick to filter (decreased value).", ref y, indent: 20, color: ColorMuted);
            AddLabel("3. Right-click result -> 'Find stable pointer for this'. Wizard runs.", ref y, indent: 20, color: ColorMuted);
            AddLabel("4. Click RESTART SIMULATION above -> note new addresses -> paste new HP addr in wizard.", ref y, indent: 20, color: ColorMuted);
            AddLabel("5. NOTE: pointer scan needs Advanced > Include DLLs ON — C# has no static .data base.", ref y, indent: 20, color: ColorWarn);
        }

        private void AddSection(string title, ref int y)
        {
            var lbl = new Label
            {
                Text = "=== " + title + " ===",
                Location = new Point(10, y),
                AutoSize = true,
                ForeColor = ColorAccent,
                Font = new Font("Consolas", 10, FontStyle.Bold),
            };
            Controls.Add(lbl);
            y += 24;
        }

        private Label AddLabel(string text, ref int y, int indent = 10, Color? color = null)
        {
            var lbl = new Label
            {
                Text = text,
                Location = new Point(indent, y),
                AutoSize = true,
                ForeColor = color ?? Color.White,
            };
            Controls.Add(lbl);
            y += 20;
            return lbl;
        }

        private Button AddButton(string text, int x, int y, Action onClick, int width, Color? bg = null, Color? fg = null)
        {
            var btn = new Button
            {
                Text = text,
                Location = new Point(x, y),
                Width = width,
                Height = 30,
                BackColor = bg ?? ColorCard,
                ForeColor = fg ?? Color.White,
                FlatStyle = FlatStyle.Flat,
                Cursor = Cursors.Hand,
            };
            btn.FlatAppearance.BorderColor = ColorAccent;
            btn.FlatAppearance.BorderSize = 1;
            btn.Click += (s, e) => onClick();
            Controls.Add(btn);
            return btn;
        }

        // ----- State -----

        private void AllocateGameState()
        {
            FreeAll();

            int size = Marshal.SizeOf<GameState>();
            _statePtr = Marshal.AllocHGlobal(size);
            var initial = new GameState { HP = 100, Money = 500, Speed = 1.0f, Padding = 0 };
            Marshal.StructureToPtr(initial, _statePtr, false);

            _level1Array = new byte[16];
            _level1Handle = GCHandle.Alloc(_level1Array, GCHandleType.Pinned);
            Marshal.WriteIntPtr(_level1Handle.AddrOfPinnedObject(), _statePtr);

            _level2Array = new byte[16];
            _level2Handle = GCHandle.Alloc(_level2Array, GCHandleType.Pinned);
            Marshal.WriteIntPtr(_level2Handle.AddrOfPinnedObject(), _level1Handle.AddrOfPinnedObject());

            UpdateDisplay();
        }

        private void FreeAll()
        {
            if (_statePtr != IntPtr.Zero)
            {
                Marshal.FreeHGlobal(_statePtr);
                _statePtr = IntPtr.Zero;
            }
            if (_level1Handle.IsAllocated) _level1Handle.Free();
            if (_level2Handle.IsAllocated) _level2Handle.Free();
            _level1Array = null;
            _level2Array = null;
        }

        private GameState ReadState() => Marshal.PtrToStructure<GameState>(_statePtr);
        private void WriteState(GameState s) => Marshal.StructureToPtr(s, _statePtr, false);

        private void Modify(Func<GameState, GameState> mutator)
        {
            WriteState(mutator(ReadState()));
            UpdateDisplay();
        }

        private void Tick()
        {
            if (_tickPaused) return;
            if (_statePtr == IntPtr.Zero) return;
            var s = ReadState();
            if (s.HP > 0) { s.HP -= 1; WriteState(s); }
            UpdateDisplay();
        }

        private void ToggleTick()
        {
            _tickPaused = !_tickPaused;
            btnPauseTick.Text = _tickPaused ? "Resume auto-tick" : "Pause auto-tick  (HP -1 every 1s)";
            lblTickStatus.Text = _tickPaused
                ? "auto-tick: PAUSED   (use for 'unchanged value' scans)"
                : "auto-tick: ON   (use for 'decreased value' scans)";
            lblTickStatus.ForeColor = _tickPaused ? ColorWarn : ColorOk;
        }

        private void UpdateDisplay()
        {
            if (_statePtr == IntPtr.Zero) return;
            var s = ReadState();
            long stateAddr = _statePtr.ToInt64();
            long l1Addr = _level1Handle.IsAllocated ? _level1Handle.AddrOfPinnedObject().ToInt64() : 0;
            long l2Addr = _level2Handle.IsAllocated ? _level2Handle.AddrOfPinnedObject().ToInt64() : 0;

            lblHP.Text    = $"HP:    {s.HP,-10} (Int32 @ 0x{stateAddr:X})";
            lblMoney.Text = $"Money: {s.Money,-10} (Int32 @ 0x{stateAddr + 4:X})";
            lblSpeed.Text = $"Speed: {s.Speed,-10:F2} (Float @ 0x{stateAddr + 8:X})";
            lblAddrState.Text = $"GameState heap:     0x{stateAddr:X}";
            lblAddrL1.Text    = $"Level 1 pointer:    0x{l1Addr:X}";
            lblAddrL2.Text    = $"Level 2 pointer:    0x{l2Addr:X}   <- scan-root for the wizard";
        }
    }
}
