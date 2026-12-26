from dotenv import load_dotenv
from azure.identity import ClientSecretCredential
from azure.keyvault.secrets import SecretClient
import os

load_dotenv()

# --------------------------------------------------
# Key Vault Secret Aliases
#
# Allows applications to use names that differ
# from the actual Key Vault secret names.
#
# Example:
#     DB_HOST -> MYSQL-HOST
# --------------------------------------------------

ENV_ALIASES = {
    "MYSQL-HOST": [
        "MYSQL_HOST",
        "DB_HOST",
    ],
    "MYSQL-USER": [
        "MYSQL_USER",
        "DB_USER",
    ],
    "MYSQL-PASSWORD": [
        "MYSQL_PASSWORD",
        "DB_PASS",
    ],
    "MYSQL-PORT": [
        "MYSQL_PORT",
        "DB_PORT"
    ],
}

# --------------------------------------------------
# Key Vault Authentication
#
# Current implementation uses App Registration
# credentials that already work.
# --------------------------------------------------

credential = ClientSecretCredential(
    tenant_id=os.getenv("TENANT_ID"),
    client_id=os.getenv("CLIENT_ID"),
    client_secret=os.getenv("CLIENT_SECRET")
)

client = SecretClient(
    vault_url=f"https://{os.getenv('KEY_VAULT_NAME')}.vault.azure.net",
    credential=credential
)

_secret_cache = {}


def get_secret(name):
    """
    Read a secret from Key Vault with caching.
    """

    if name not in _secret_cache:
        _secret_cache[name] = client.get_secret(name).value

    return _secret_cache[name]


def load_all_secrets():
    """
    Load all Key Vault secrets into os.environ.

    Example:

        MYSQL-HOST
        MYSQL_HOST
        DB_HOST

    will all contain the same value.

    This preserves compatibility with:
        - Existing Key Vault naming
        - Python-friendly naming
        - Legacy application naming
    """

    try:

        print("Connecting to Key Vault...")

        loaded = 0

        for secret in client.list_properties_of_secrets():

            kv_name = secret.name

            if kv_name is None:
                continue

            #print(f"Loading secret: {kv_name}")

            value = get_secret(kv_name)

            os.environ[kv_name] = value
            os.environ[kv_name.replace("-", "_")] = value

            aliases = ENV_ALIASES.get(kv_name, [])

            for alias in aliases:
                os.environ[alias] = value

            loaded += 1

        return loaded

    except Exception as e:

        raise RuntimeError(
            f"Unable to load Key Vault secrets: {e}"
        )