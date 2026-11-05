"""Check saved Yandex credentials without blocking the interface."""
from dataclasses import replace

from PySide6.QtCore import QThread, Signal

from muzikalniy_vorishka.sources import yandex


class AccountCheckWorker(QThread):
    checked = Signal(str, str)

    def __init__(self, settings):
        super().__init__()
        self.settings = replace(settings)

    def run(self):
        try:
            from yandex_music.exceptions import UnauthorizedError
            try:
                client = yandex.create_client(self.settings, lambda _message: None)
            except Exception as exc:
                cause = exc
                while cause is not None:
                    if isinstance(cause, UnauthorizedError):
                        self.checked.emit("unauthorized", "Нужно войти заново")
                        return
                    cause = cause.__cause__
                self.checked.emit("unavailable", "Не удалось проверить вход")
                return
            account = getattr(getattr(client, "me", None), "account", None)
            if account is None:
                self.checked.emit("unavailable", "Не удалось подтвердить аккаунт")
                return
            name = getattr(account, "display_name", None) or getattr(account, "login", None)
            self.checked.emit("verified", f"Вход: {name}" if name else "Вход подтверждён")
        except Exception:
            self.checked.emit("unavailable", "Не удалось проверить вход")
