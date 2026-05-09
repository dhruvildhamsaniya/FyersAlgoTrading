# Import the required module from the fyers_apiv3 package
from fyers_apiv3 import fyersModel
import requests
import hashlib

# Read credentials and token
try:
    with open("fyers_client_id.txt", 'r') as file:
        client_id = file.read().strip()
    with open("fyers_refresh_token.txt", 'r') as file:
        refresh_token = file.read().strip()
    
    # Secret key was defined in FyersAPi_Auth.py
    secret_key = "ZNXCWCVJLK" 
    
    # Generate appIdHash: sha256(client_id + ":" + secret_key)
    app_id_hash = hashlib.sha256(f"{client_id}:{secret_key}".encode()).hexdigest()
except FileNotFoundError as e:
    print(f"Error: Required file not found: {e.filename}")
    exit(1)

url = "https://api-t1.fyers.in/api/v3/validate-refresh-token"
headers = {
    'Content-Type': 'application/json',
}

# Payload for refreshing the token
data = {
    "grant_type": "refresh_token",
    "appIdHash": app_id_hash,
    "refresh_token": refresh_token,
    "pin": "1731"
}

print(f"Requesting token refresh for client: {client_id}")
response = requests.post(url, headers=headers, json=data)

print(f"Status Code: {response.status_code}")
res_json = response.json()
print(f"Response: {res_json}")

if response.status_code == 200 and "access_token" in res_json:
    access_token = res_json["access_token"]
    print("Access Token generated successfully.")
    
    with open("fyers_access_token.txt", 'w') as file:
        file.write(access_token)
    
    # Initialize Fyers Model
    fyers = fyersModel.FyersModel(token=access_token, is_async=False, client_id=client_id, log_path="")
    print("Fyers model initialized.")
else:
    print("Failed to generate access token. Check the error message above.")