from fyers_apiv3 import fyersModel
import os
import json

def main():
    acc_token = open("fyers_access_token.txt", "r").read().strip()
    client_id = open("fyers_client_id.txt", "r").read().strip()
    fyers = fyersModel.FyersModel(client_id=client_id, token=acc_token, is_async=False, log_path="")
    
    # Using Nifty 50 with 1 strike count around ATM
    response = fyers.optionchain({"symbol": "NSE:NIFTY50-INDEX", "strikecount": 1})
    if response.get("s") == "ok":
        data = response["data"]
        expiries = data["expiryData"]
        # Find nearest
        nearest = expiries[0]["expiry"]
        print(f"Fetching chain for {expiries[0]['date']} ({nearest})...")
        
        # Specific chain fetch
        res2 = fyers.optionchain({"symbol": "NSE:NIFTY50-INDEX", "strikecount": 2, "timestamp": nearest})
        if res2.get("s") == "ok":
            opts = res2["data"]["optionsChain"]
            for o in opts:
                print(f"SYMBOL: {o['symbol']} | TYPE: {o.get('option_type', 'SPOT')} | LTP: {o.get('ltp')}")
        else:
            print(f"Specific Chain Error: {res2}")
    else:
        print(f"API Error: {response}")

if __name__ == "__main__":
    main()
