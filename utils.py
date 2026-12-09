
import hashlib
import string

ALPHABET = string.digits + string.ascii_uppercase + string.ascii_lowercase  # 62 chars
BASE = len(ALPHABET)
CODE_LENGTH = 8
MAX_VALUE = BASE**CODE_LENGTH  # 62^8 = 218,340,105,584,896


def encode_fixed(num: int, length: int = CODE_LENGTH) -> str:
    if num < 0:
        raise ValueError("Base62 encodes non-negative integers")
    num %= BASE**length
    chars = []
    for _ in range(length):
        num, rem = divmod(num, BASE)
        chars.append(ALPHABET[rem])
    return "".join(reversed(chars))


def generate_short_id(long_url: str, creator_key: str = "", salt: str = "") -> str:
    payload = f"{creator_key}::{long_url}::{salt}".encode()
    digest_int = int.from_bytes(hashlib.sha256(payload).digest(), "big")
    return encode_fixed(digest_int, CODE_LENGTH)

allowed = {
    "Active" : ["Disabled"],
    "Disabled": ["Active"],
    "Expired" : []
}

def state(change : tuple):
    if change[1] not in allowed[change[0]]:
        return False
    else:
        return True
