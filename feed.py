from fyers_apiv3.FyersWebsocket.data_ws import FyersDataSocket

# 1. Read your credentials
client_id = open("fyers_client_id.txt", "r").read().strip()
access_token = open("fyers_access_token.txt", "r").read().strip()

# 2. Define Callback Functions
def on_message(message):
    """Callback for receiving data"""
    print(f"Data: {message}")

def on_error(message):
    """Callback for errors"""
    print(f"Error: {message}")

def on_open():
    """Callback for connection established"""
    print("Connection Opened!")

    # Define what symbols you want to subscribe to
    symbols = ["NSE:NIFTY50-INDEX"]

    # Subscribe to symbols (SymbolData = LTP + Quotes)
    fyers_socket.subscribe(symbols=symbols, data_type="SymbolData")

    # Keep the connection alive
    fyers_socket.keep_running()

def on_close(message):
    """Callback for connection closed"""
    print(f"Connection Closed: {message}")


# 3. Create the WebSocket Instance
fyers_socket = FyersDataSocket(
    access_token=f"{client_id}:{access_token}",  # AppID:AccessToken format
    log_path="",
    litemode=True,
    write_to_file=False,
    reconnect=True,
    on_connect=on_open,
    on_close=on_close,
    on_error=on_error,
    on_message=on_message
)

# 4. Start the connection
fyers_socket.connect()
