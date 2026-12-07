import json
import os

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_hasher = PasswordHasher()

# Hash de uma senha qualquer, usado quando o usuário não existe. Verificar a
# senha contra ele gasta o mesmo tempo de um login real, então o tempo de
# resposta não revela quais nomes de usuário existem.
_DUMMY_HASH = _hasher.hash("securevault-dummy-password")

KEY_LENGTH = 32  # bytes: AES-256
NONCE_LENGTH = 12  # bytes: tamanho recomendado para o AES-GCM


class DecryptionError(Exception):
    pass


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def burn_password_check(password: str) -> None:
    verify_password(password, _DUMMY_HASH)


def new_salt() -> bytes:
    return os.urandom(16)


def derive_key(password: str, salt: bytes) -> bytes:
    """Deriva a chave do cofre a partir da senha do usuário (Argon2id).

    A chave nunca é gravada: só existe enquanto o usuário tem uma sessão ativa.
    O salt é diferente do usado no hash de login, então o hash guardado no banco
    não serve para chegar à chave.
    """
    return hash_secret_raw(
        secret=password.encode(),
        salt=salt,
        time_cost=3,
        memory_cost=64 * 1024,
        parallelism=4,
        hash_len=KEY_LENGTH,
        type=Type.ID,
    )


def encrypt(key: bytes, data: dict, associated_data: bytes) -> tuple[bytes, bytes]:
    """Cifra um dicionário com AES-256-GCM e devolve (nonce, dados cifrados).

    associated_data não é cifrado, mas é autenticado: o registro só abre com o
    mesmo valor. Usar o id do usuário e da credencial impede que um dado cifrado
    seja copiado para outra linha do banco e aberto lá.
    """
    nonce = os.urandom(NONCE_LENGTH)
    plaintext = json.dumps(data, separators=(",", ":")).encode()
    return nonce, AESGCM(key).encrypt(nonce, plaintext, associated_data)


def decrypt(key: bytes, nonce: bytes, ciphertext: bytes, associated_data: bytes) -> dict:
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, associated_data)
    except InvalidTag as error:
        raise DecryptionError("Credential could not be decrypted") from error
    return json.loads(plaintext)
