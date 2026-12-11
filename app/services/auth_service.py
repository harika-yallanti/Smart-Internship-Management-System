from passlib.context import CryptContext

password_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto"
)

def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password cannot be empty")

    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must not exceed 72 bytes")

    return password_context.hash(password)

def verify_password(
    plain_password: str,
    hashed_password: str
) -> bool:
    if not plain_password or not hashed_password:
        return False

    try:
        return password_context.verify(
            plain_password,
            hashed_password
        )
    except (ValueError, TypeError):
        return False
