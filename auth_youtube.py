import os
import pickle

from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def authenticate():
    creds = None

    # اگر توکن وجود دارد، مستقیم لود کن و خارج شو
    if os.path.exists("token.pickle"):
        with open("token.pickle", "rb") as f:
            creds = pickle.load(f)

        if creds and creds.valid:
            print("Already authenticated. Skipping OAuth.")
            return

    # اگر توکن هست ولی expired است → refresh
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())

        with open("token.pickle", "wb") as f:
            pickle.dump(creds, f)

        print("Token refreshed.")
        return

    # فقط اگر هیچ توکن معتبری نیست → OAuth اجرا شود
    flow = InstalledAppFlow.from_client_secrets_file(
        "client_secret.json",
        SCOPES
    )

    creds = flow.run_local_server(port=0)

    with open("token.pickle", "wb") as f:
        pickle.dump(creds, f)

    print("Authentication successful.")
    print("token.pickle saved.")


if __name__ == "__main__":
    authenticate()