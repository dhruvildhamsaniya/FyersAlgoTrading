import yaml
from core.fyers_client import FyersClient

with open('config/settings.yaml', 'r') as f:
    config = yaml.safe_load(f)

fyers = FyersClient(config)
res = fyers.get_option_chain('NSE:NIFTY50-INDEX', 1)
data = res.get('data', {})
exp = data.get('expiryData', [])
print('ALL EXPIRIES:', [e.get('date') for e in exp])
opts = data.get('optionsChain', [])
if opts:
    for i in range(min(15, len(opts))):
        o = opts[i]
        strike = o.get("strike_price")
        otype = o.get("option_type")
        symbol = o.get("symbol")
        flag = o.get("expiry_flag")
        print(f'STRIKE: {strike} TYPE: {otype} SYMBOL: {symbol} FLAG: {flag}')
