from collections.abc import Iterable, Mapping


class NotificationService:
    """Send notifications through the registered channels."""

    def __init__(self, channels=None, notification_queue=None, preference_repository=None):
        self.channels = channels or {}
        self.notification_queue = notification_queue
        self.preference_repository = preference_repository or {}

    def sendToChannels(self, notification, channels=None):
        """Send independently and return a success report for every channel."""
        channel_items = self._get_channel_items(channels)
        preference = self._get_preference(notification)

        sent = []
        failed = []
        skipped = []
        channel_results = {}

        for channel_name, channel in channel_items:
            if preference is not None and not self._is_enabled(preference, channel_name):
                skipped.append(channel_name)
                channel_results[channel_name] = {
                    "status": "skipped",
                    "success": False,
                    "reason": "channel disabled by user preference",
                }
                continue

            if channel is None:
                failed.append(channel_name)
                channel_results[channel_name] = {
                    "status": "failed",
                    "success": False,
                    "error": "channel is not registered",
                }
                continue

            try:
                result = channel.send_notification(
                    self._get_value(notification, "recipient"),
                    self._get_value(notification, "message"),
                    self._get_value(notification, "subject"),
                )
                sent.append(channel_name)
                channel_results[channel_name] = {
                    "status": "sent",
                    "success": True,
                    "result": result,
                }
            except Exception as exc:
                failed.append(channel_name)
                channel_results[channel_name] = {
                    "status": "failed",
                    "success": False,
                    "error": str(exc),
                }

        return {
            "success": len(failed) == 0,
            "sent": sent,
            "failed": failed,
            "skipped": skipped,
            "channels": channel_results,
        }

    def publish(self, notification, channels=None):
        if self.notification_queue is None:
            raise RuntimeError("No notification queue is configured")
        return self.notification_queue.publish(notification, channels)

    def _get_channel_items(self, channels):
        if channels is None:
            channels = self.channels

        if isinstance(channels, Mapping):
            return [(str(name), channel) for name, channel in channels.items()]

        if isinstance(channels, str):
            channels = [channels]

        if not isinstance(channels, Iterable):
            return []

        items = []
        for name in channels:
            if isinstance(name, str):
                items.append((name, self.channels.get(name)))
            else:
                items.append((name.__class__.__name__.lower(), name))
        return items

    def _get_preference(self, notification):
        recipient = self._get_value(notification, "recipient")
        user_id = self._get_value(notification, "user_id")

        if hasattr(self.preference_repository, "get_preference"):
            if user_id is not None:
                preference = self.preference_repository.get_preference(user_id)
                if preference is not None:
                    return preference
            if recipient is not None:
                return self.preference_repository.get_preference(recipient)

        if isinstance(self.preference_repository, Mapping):
            if recipient is not None and recipient in self.preference_repository:
                return self.preference_repository[recipient]
            if user_id is not None:
                return self.preference_repository.get(user_id)

        return None

    @staticmethod
    def _is_enabled(preference, channel_name):
        if hasattr(preference, "isEnabled"):
            return preference.isEnabled(channel_name)
        if hasattr(preference, "is_enabled"):
            return preference.is_enabled(channel_name)

        enabled_channels = preference.get("enabled_channels") if isinstance(preference, Mapping) else getattr(preference, "enabled_channels", None)
        if enabled_channels is None:
            return True
        return channel_name in enabled_channels

    @staticmethod
    def _get_value(notification, name):
        if isinstance(notification, Mapping):
            return notification.get(name)
        return getattr(notification, name, None)
