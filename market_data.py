from fyers_apiv3 import fyersModel
from datetime import datetime

client_id = open(fyers_client_id.txt,'r').read().strip()
access_token = open(fyers_access_token.txt,'r').read().strip()
# Initialize the FyersModel instance with your client_id, access_token, and enable async mode
fyers = fyersModel.FyersModel(client_id=client_id, token=access_token,is_async=False, log_path=")

target_date = datetime(2026, 4, 16, 11, 0, 0)
timestamp = str(target_date.timestamp())

data = {
    symbol:NSE:TCS-EQ,
    strikecount:1,
    timestamp:",
    greeks:1
}

response = fyers.optionchain(data=data)
print(response)
