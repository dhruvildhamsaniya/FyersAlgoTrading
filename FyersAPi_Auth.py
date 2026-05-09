import os
from dotenv import load_dotenv
from fyers_apiv3 import fyersModel
import webbrowser

# Load environment variables from the config folder
dotenv_path = os.path.join(os.path.dirname(__file__), 'config', '.env')
load_dotenv(dotenv_path)

# Define your Fyers API credentials from environment variables
client_id = os.getenv("FYERS_CLIENT_ID")
secret_key = os.getenv("FYERS_SECRET_KEY")
redirect_uri = os.getenv("FYERS_REDIRECT_URI")

if not all([client_id, secret_key, redirect_uri]):
    print("❌ Error: Missing credentials in config/.env file")
    exit(1)

response_type ="code" 
state = "sample_state"
grant_type = "authorization_code"  


# Create a session object to handle the Fyers API authentication and token generation
session = fyersModel.SessionModel(
    client_id=client_id,
    secret_key=secret_key, 
    redirect_uri=redirect_uri, 
    response_type=response_type, 
    grant_type=grant_type
)

generateTokenUrl = session.generate_authcode()
print(generateTokenUrl)

auth_code = input("Enter the authorization code:" )

# Set the authorization code in the session object
session.set_token(auth_code)

# Generate the access token using the authorization code
response = session.generate_token()

try:
    if "access_token" in response:
        access_token = response['access_token']
        refresh_token = response.get('refresh_token', '')
        print("Access Token: ", access_token)
        print("Refresh Token: ", refresh_token)
        with open("fyers_client_id.txt", 'w') as file:
            file.write(client_id)
        with open("fyers_access_token.txt", 'w') as file:
            file.write(access_token)
        with open("fyers_refresh_token.txt", 'w') as file:
            file.write(refresh_token)
        print("\n✅ Authentication Successful! Tokens saved.")
    else:
        print("\n❌ Fyers API Error! Failed to generate token.")
        print("Raw Response:", response)
        print("Make sure you clicked the new link and didn't copy an old auth_code.")
except Exception as e:
    print("Unexpected error:", str(e))

