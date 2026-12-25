class SMSProvider:
    def __init__(self, api_key: str | None = None):
        self.api_key = api_key
    
    def message(self, recipient: str, message: str):
        # Implement third-party SMS integration here.
        print(f"Sending SMS to {recipient}: {message}")
        return True