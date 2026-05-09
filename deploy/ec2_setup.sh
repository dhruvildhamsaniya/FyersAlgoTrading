#!/bin/bash
# ============================================================
# EC2 Setup Script for Nifty 8-Candle Breakout Trading System
# Target: Ubuntu 22.04 LTS on AWS EC2
# ============================================================

set -e

echo "=========================================="
echo " Trading System EC2 Setup"
echo "=========================================="

# --- System Updates ---
sudo apt update && sudo apt upgrade -y

# --- Python 3.10 + pip ---
sudo apt install -y python3 python3-venv python3-pip git tmux htop

# --- Create project directory ---
PROJECT_DIR="/home/ubuntu/FyersAlgoTrading"
if [ ! -d "$PROJECT_DIR" ]; then
    echo "Creating project directory..."
    mkdir -p $PROJECT_DIR
fi

cd $PROJECT_DIR

# --- Virtual environment ---
echo "Setting up Python virtual environment..."
python3 -m venv .venv
source .venv/bin/activate

# --- Install dependencies ---
echo "Installing Python dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# --- Create necessary directories ---
mkdir -p logs trade_logs config

# --- Timezone (IST) ---
sudo timedatectl set-timezone Asia/Kolkata
echo "Timezone set to: $(timedatectl | grep 'Time zone')"

# --- Create systemd service for auto-restart ---
echo "Creating systemd service..."
sudo tee /etc/systemd/system/algo-trading.service > /dev/null << 'EOF'
[Unit]
Description=Nifty 8-Candle Breakout Trading System
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/FyersAlgoTrading
ExecStart=/home/ubuntu/FyersAlgoTrading/.venv/bin/python main.py
Restart=on-failure
RestartSec=10
StandardOutput=append:/home/ubuntu/FyersAlgoTrading/logs/systemd_stdout.log
StandardError=append:/home/ubuntu/FyersAlgoTrading/logs/systemd_stderr.log

# Environment
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable algo-trading.service

# --- Setup cron jobs ---
echo "Setting up cron jobs..."
CRON_FILE="/tmp/trading_cron"

cat > $CRON_FILE << 'EOF'
# Nifty 8-Candle Breakout Trading System
# Start at 9:10 AM IST (Mon-Fri) — gives 5 min buffer before market
10 9 * * 1-5 cd /home/ubuntu/FyersAlgoTrading && /home/ubuntu/FyersAlgoTrading/.venv/bin/python main.py >> /home/ubuntu/FyersAlgoTrading/logs/cron_output.log 2>&1

# Kill at 3:35 PM IST (Mon-Fri) — safety kill after market close
35 15 * * 1-5 pkill -f "python main.py" || true

# Clean old logs weekly (Sunday midnight)
0 0 * * 0 find /home/ubuntu/FyersAlgoTrading/logs -name "*.log" -mtime +30 -delete

# Clean dense internal Python logs every day at 2:00 AM
0 2 * * * rm -f /home/ubuntu/FyersAlgoTrading/logs/*.log || true

# Truncate permanent systemd/cron logs to 0 bytes every day at 2:00 AM
0 2 * * * truncate -s 0 /home/ubuntu/FyersAlgoTrading/logs/systemd_stdout.log /home/ubuntu/FyersAlgoTrading/logs/systemd_stderr.log /home/ubuntu/FyersAlgoTrading/logs/cron_output.log || true
EOF

crontab $CRON_FILE
rm $CRON_FILE

echo ""
echo "=========================================="
echo " Setup Complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "  1. Copy your project files to $PROJECT_DIR"
echo "  2. Create fyers_client_id.txt and fyers_access_token.txt"
echo "  3. Run: cd $PROJECT_DIR && source .venv/bin/activate"
echo "  4. Run: python FyersAPi_Auth.py  (to generate tokens)"
echo "  5. Run: python main.py  (to start the system)"
echo ""
echo "For auto-start via systemd:"
echo "  sudo systemctl start algo-trading"
echo "  sudo systemctl status algo-trading"
echo ""
