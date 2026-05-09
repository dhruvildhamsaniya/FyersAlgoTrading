import yaml
import os
from core.fyers_client import FyersClient

def main():
    with open("config/settings.yaml", "r") as f:
        config = yaml.safe_load(f)

    fyers = FyersClient(config)
    symbols = ["NSE:NIFTY2642124400PE", "NSE:NIFTY2642124350PE"]
    
    print("Checking API quotes for symbols...")
    for sym in symbols:
        try:
            res = fyers.fyers.quotes({"symbols": sym})
            if res and res.get('s') == 'ok':
                data = res.get('d', [{}])[0].get('v', {})
                print(f"✅ {sym}: LTP={data.get('lp', 'N/A')}")
            else:
                print(f"❌ {sym}: FAILED. Error: {res}")
        except Exception as e:
            print(f"⚠️ {sym}: error: {e}")

if __name__ == "__main__":
    main()
