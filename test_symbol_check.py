from fyers_apiv3.FyersWebsocket.data_ws import FyersDataSocket
import yaml
from core.fyers_client import FyersClient

with open('config/settings.yaml') as f: cfg = yaml.safe_load(f)
fc = FyersClient(cfg)
res = fc.get_option_chain('NSE:NIFTY50-INDEX', 2)
data = res.get('data', {})
print('EXPIRIES:', [(e['date'], e.get('expiry_flag','?')) for e in data.get('expiryData',[])])
opts = [o for o in data.get('optionsChain',[]) if o.get('option_type') in ('CE','PE')]
if opts:
    for o in opts[:6]: print(f"  API SYMBOL: {o.get('symbol')} | Strike:{o.get('strike_price')}")

client_id = open('fyers_client_id.txt').read().strip()
acc_token = open('fyers_access_token.txt').read().strip()

test_syms = ['NSE:NIFTY50-INDEX']
if opts:
    test_syms.append(opts[0]['symbol'])
    test_syms.append(opts[1]['symbol'])

print(f'\nTesting WS with: {test_syms}')

def on_msg(msg): print(f'DATA: {msg}')
def on_open():
    print('CONNECTED!')
    fws.subscribe(symbols=test_syms, data_type='SymbolData')
    fws.keep_running()
def on_err(e): print(f'ERR: {e}')
def on_close(m): print(f'CLOSED: {m}')

fws = FyersDataSocket(
    access_token=f'{client_id}:{acc_token}',
    log_path='', litemode=True, write_to_file=False, reconnect=False,
    on_connect=on_open, on_close=on_close, on_error=on_err, on_message=on_msg
)
fws.connect()
