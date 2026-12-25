from notification.notification_channel import NotificationChannel


class SMSNotification(NotificationChannel):
    def __init__(self, provider):
        self.provider = provider

    def format_message(self, message: str):
        return message

    def send_notification(self, recipient: str, message: str, subject: str | None = None):
        formatted_message = self.format_message(message)
        return self.provider.message(recipient, formatted_message)