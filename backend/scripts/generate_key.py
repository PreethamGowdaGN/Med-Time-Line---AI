"""Print a new FILE_ENCRYPTION_KEY. Store it in your secret manager; losing it makes stored files unreadable."""
from cryptography.fernet import Fernet

print(Fernet.generate_key().decode())
