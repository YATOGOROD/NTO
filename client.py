import sys
from urllib.parse import urlsplit
import json

import requests


def read_proxy_url() -> str:
    while True:
        raw = input("Введите URL прокси: ").strip()
        if "://" in raw:
            scheme = raw.split("://", 1)[0].lower()
            if scheme not in ("http", "https"):
                print("Поддерживаются только http:// и https://")
                continue
        else:
            raw = "http://" + raw
        parts = urlsplit(raw)
        try:
            port = parts.port
        except ValueError:
            port = -1

        if (not parts.hostname
                or (port is not None and not 0 < port <= 65535)
                or parts.path not in ("", "/")):
            print("Ошибка: нужен адрес вида http://127.0.0.1:8000")
            continue

        return f"{parts.scheme}://{parts.netloc}"


def main():
    proxy_url = read_proxy_url()

    try:
        resp = requests.post(f"{proxy_url}/handle",
                             json={"message": "PING"},
                             timeout=5)
    except requests.RequestException as e:
        print(f"Не удалось обратиться к прокси {proxy_url}: {e}", flush=True)
        sys.exit(1)

    try:
        data = resp.json()
    except ValueError:
        print(f"Прокси вернул некорректный ответ (HTTP {resp.status_code}): "
              f"{resp.text[:200]}", flush=True)
        sys.exit(1)

    if resp.status_code != 200:
        reason = data.get("error", data) if isinstance(data, dict) else data
        print(f"Прокси вернул ошибку (HTTP {resp.status_code}): {reason}", flush=True)
        sys.exit(1)

    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()