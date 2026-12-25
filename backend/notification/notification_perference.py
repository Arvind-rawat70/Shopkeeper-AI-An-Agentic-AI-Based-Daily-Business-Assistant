class NotificationPreference:
    def __init__(self, user_id: str, enabled_channels: list):
        self.user_id = user_id
        self.enabled_channels = enabled_channels

    def isEnabled(self, channel: str):
        return channel in self.enabled_channels