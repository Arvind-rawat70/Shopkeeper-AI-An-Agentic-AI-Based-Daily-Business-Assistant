try:
    from ..notification_channel import NotificationChannel
except ImportError:
    from notification.notification_channel import NotificationChannel


class EmailNotification(NotificationChannel):
    def __init__(self, provider):
        self.provider = provider

    def format_message(self, message: str):
        return message

    def send_notification(
        self, recipient: str, message: str, subject: str | None = None
    ):
        formatted_message = self.format_message(message)
        return self.provider.send_email(
            recipient,
            subject or "Notification",
            formatted_message,
        )