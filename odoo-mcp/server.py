import json
import os
import urllib.request
import urllib.error
from pathlib import Path

from mcp.server.fastmcp import FastMCP


# =========================================================
# KONFIGURASI
# =========================================================

ENV_FILE = Path("/root/odoo-ai/.env")


def load_env_file():
    """
    Membaca variabel dari file .env.
    Tidak menimpa environment variable yang sudah tersedia.
    """
    if not ENV_FILE.exists():
        raise RuntimeError(f"File konfigurasi tidak ditemukan: {ENV_FILE}")

    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)

        key = key.strip()
        value = value.strip()

        # Menghilangkan tanda kutip jika ada
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]

        if key and key not in os.environ:
            os.environ[key] = value


load_env_file()

ODOO_URL = os.getenv("ODOO_URL", "").rstrip("/")
ODOO_API_KEY = os.getenv("ODOO_API_KEY", "")

if not ODOO_URL:
    raise RuntimeError("ODOO_URL belum dikonfigurasi di file .env")

if not ODOO_API_KEY:
    raise RuntimeError("ODOO_API_KEY belum dikonfigurasi di file .env")


# =========================================================
# MCP SERVER
# =========================================================

mcp = FastMCP("odoo")


# =========================================================
# FUNGSI KOMUNIKASI DENGAN ODOO
# =========================================================

def odoo_request(method: str, endpoint: str):
    """
    Mengirim HTTP request ke custom Odoo API.
    """

    url = f"{ODOO_URL}{endpoint}"

    request = urllib.request.Request(
        url=url,
        method=method,
        headers={
            "Authorization": f"Bearer {ODOO_API_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = response.read().decode("utf-8")

            try:
                return json.loads(body)
            except json.JSONDecodeError:
                return {
                    "success": False,
                    "error": "Odoo mengembalikan respons yang bukan JSON",
                    "response": body[:1000],
                }

    except urllib.error.HTTPError as error:
        # Jangan tampilkan token/API key ke output.
        error_body = error.read().decode("utf-8", errors="replace")

        return {
            "success": False,
            "http_status": error.code,
            "error": error_body[:2000],
        }

    except urllib.error.URLError as error:
        return {
            "success": False,
            "error": f"Tidak dapat terhubung ke Odoo: {error.reason}",
        }

    except TimeoutError:
        return {
            "success": False,
            "error": "Koneksi ke Odoo mengalami timeout",
        }


# =========================================================
# MCP TOOL: READ PRODUCTS
# =========================================================

@mcp.tool()
def odoo_get_products() -> str:
    """
    Mengambil daftar produk dari Odoo.

    Gunakan tool ini ketika pengguna ingin melihat,
    mencari informasi, atau memeriksa daftar produk
    yang tersimpan di Odoo.

    Operasi ini hanya membaca data dan tidak mengubah
    informasi apa pun di Odoo.
    """

    result = odoo_request(
        method="GET",
        endpoint="/api/hermes/products",
    )

    return json.dumps(
        result,
        ensure_ascii=False,
        indent=2,
    )


# =========================================================
# MENJALANKAN MCP SERVER
# =========================================================

if __name__ == "__main__":
    mcp.run(transport="stdio")
PY
