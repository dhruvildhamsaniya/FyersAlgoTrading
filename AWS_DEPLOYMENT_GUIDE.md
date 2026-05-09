# AWS EC2 Deployment Guide for Fyers Algo Trading

This guide gives you the exact, step-by-step instructions to take your code from your local machine, put it onto an Amazon AWS server (EC2), and have it run automatically every weekday.

---

## Part 1: Launching the AWS Server

1. **Log in to AWS:** Go to the [AWS Management Console](https://aws.amazon.com/console/) and sign in.
2. **Go to EC2:** Search for "EC2" in the top search bar and click it. 
3. **Launch Instance:** Click the orange **Launch instance** button.
4. **Name your Server:** Under "Name and tags", name it something like `Fyers-Algo-Server`.
5. **Choose Operating System (AMI):**  
   - Under "Application and OS Images", select **Ubuntu**.
   - Make sure the dropdown says **Ubuntu Server 22.04 LTS (HVM)**.
6. **Choose Instance Type:**  
   - Select **t2.micro** or **t3.micro** (these are often free tier eligible and fine for a single lightweight script). If you want more power, pick `t3.small`.
7. **Create a Key Pair (CRITICAL STEP):**
   - Under "Key pair (login)", click **Create new key pair**.
   - Name it `fyers-algo-key`.
   - Key pair type: **RSA**.
   - Private key file format: **.pem**.
   - Click **Create key pair**. 
   - *A `.pem` file will instantly download to your computer. DO NOT lose this file. You need it to log in to the server.*
8. **Network Settings:**
   - Under "Network settings", check the boxes for:
     - **Allow SSH traffic from Anywhere (0.0.0.0/0)** (You can restrict to "My IP" later for better security).
9. **Launch:** Leave storage at default (8GB gp3 is fine) and click the orange **Launch instance** button.
10. **Get the IP Address:** 
    - Click on your new instance. In the instance details, copy the **Public IPv4 address** (e.g., `3.109.12.54`).

---

## Part 2: Preparing Your Code for Upload

You don't want to upload your virtual environment (`.venv`), so let's zip just your code.
Open a terminal on your laptop:

```bash
# Go to your project folder
cd /home/dhruvil/Downloads/FyersAlgoTrading

# Zip everything EXCEPT the .venv package folder and cache
zip -r FyersAlgoTrading.zip . -x "*.venv*" -x "*__pycache__*" -x "*.git*"
```

---

## Part 3: Connecting to Your Server & Uploading Code

Now we will use your `.pem` key to talk to the AWS Server. Let's assume your downloaded key is in your `Downloads` folder.

1. **Secure your Key File:** (AWS requires key files to be read-only)
   ```bash
   cd ~/Downloads
   chmod 400 fyers-algo-key.pem
   ```

2. **Upload the Zip File to AWS:**
   Replace `<YOUR_PUBLIC_IP>` with the IP address you copied in Part 1.
   ```bash
   # Make sure you are in Downloads folder where your key is
   scp -i "fyers-algo-key.pem" FyersAlgoTrading.zip ubuntu@<YOUR_PUBLIC_IP>:/home/ubuntu/
   ```

3. **Log in (SSH) to your AWS Server:**
   ```bash
   ssh -i "fyers-algo-key.pem" ubuntu@<YOUR_PUBLIC_IP>
   ```
   *If it asks "Are you sure you want to continue connecting?", type `yes` and press Enter.*

---

## Part 4: Running the Setup Script on AWS

You are now inside your AWS server! Let's unzip the code and run the setup.

```bash
# Unzip the code
sudo apt update && sudo apt install unzip -y
unzip FyersAlgoTrading.zip -d FyersAlgoTrading
rm FyersAlgoTrading.zip

# Go into the directory
cd FyersAlgoTrading

# Run the automated deployment script we created earlier
bash deploy/ec2_setup.sh
```

The script will now automatically:
- Install Python 3.10 and Pip.
- Create a virtual environment and install all requirements.
- Set the timezone to India Standard Time (IST).
- Create background services so the code never stops running.
- Set up automated scheduling to run Monday-Friday.

---

## Part 5: Generating the Fyers Token (Daily Routine)

Because of SEBI rules, you still need to generate the Fyers token once per day on this server. This is the only manual step required!

Every morning (e.g., at 9:00 AM IST) before the market opens:

1. **SSH into the server from your laptop:**
   ```bash
   ssh -i "fyers-algo-key.pem" ubuntu@<YOUR_PUBLIC_IP>
   ```
2. **Go to project and activate environment:**
   ```bash
   cd ~/FyersAlgoTrading
   source .venv/bin/activate
   ```
3. **Run the auth script:**
   ```bash
   python FyersAPi_Auth.py
   ```
   - Click the link, log in in your browser, copy the `auth_code`, and paste it back in your terminal just like you do locally.

---

## Part 6: How the Automation Works Now

Because we ran the deployment script:
- You **do not** need to manually start `python main.py`. 
- Every weekday at **9:10 AM IST**, the AWS server will automatically start `python main.py`.
- Ensure you completed **Part 5** (login) before 9:10 AM, otherwise it will fail to get data.
- At **3:25 PM IST**, the script will square off everything (Hard Exit).
- At **3:35 PM IST**, the AWS server forcibly kills the Python software so you don't use up resources overnight.

**To manually check on it during the day:**
```bash
# Check the Live Status Log
tail -f /home/ubuntu/FyersAlgoTrading/logs/systemd_stdout.log
```
