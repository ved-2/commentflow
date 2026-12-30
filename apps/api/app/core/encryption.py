from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def get_fernet() -> Fernet:
    settings = get_settings()

    if not settings.FERNET_KEY:
        raise RuntimeError("FERNET_KEY is not configured")

    return Fernet(settings.FERNET_KEY.encode("utf-8"))


def encrypt_value(value: str) -> str:
    """Encrypt a sensitive value before database storage."""
    if not value:
        raise ValueError("Cannot encrypt an empty value")

    encrypted = get_fernet().encrypt(value.encode("utf-8"))
    return encrypted.decode("utf-8")


def decrypt_value(encrypted_value: str) -> str:
    """Decrypt a previously encrypted value."""
    try:
        decrypted = get_fernet().decrypt(
            encrypted_value.encode("utf-8")
        )
        return decrypted.decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored credential") from exc
