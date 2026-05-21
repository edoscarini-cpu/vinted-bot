import requests
import logging
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

# Mappa taglie Vinted (ID interni)
TAGLIE_MAP = {
    "XS": "102",
    "S":  "101",
    "M":  "1",
    "L":  "2",
    "XL": "3",
    "XXL": "4",
}

class VintedScraper:
    BASE_URL = "https://www.vinted.it/api/v2/catalog/items"

    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "it-IT,it;q=0.9",
        "Referer": "https://www.vinted.it/",
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)
        self._ottieni_cookie()

    def _ottieni_cookie(self):
        """Visita la homepage per ottenere i cookie di sessione necessari."""
        try:
            self.session.get("https://www.vinted.it", timeout=10)
        except Exception as e:
            logger.warning(f"Impossibile ottenere i cookie: {e}")

    def cerca(self, keyword: str, taglia: Optional[str] = None,
              prezzo_max: Optional[float] = None,
              brand: Optional[str] = None) -> List[Dict]:
        params = {
            "search_text": keyword,
            "catalog_ids": "1206",  # Categoria abbigliamento donna + uomo
            "order": "newest_first",
            "per_page": "20",
        }

        if taglia and taglia in TAGLIE_MAP:
            params["size_ids[]"] = TAGLIE_MAP[taglia]

        if prezzo_max:
            params["price_to"] = str(prezzo_max)

        if brand:
            # Cerca prima l'ID del brand
            brand_id = self._cerca_brand_id(brand)
            if brand_id:
                params["brand_ids[]"] = brand_id

        try:
            resp = self.session.get(self.BASE_URL, params=params, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            return self._parse_annunci(data.get("items", []))
        except requests.exceptions.HTTPError as e:
            if resp.status_code == 401:
                # Cookie scaduto, riprova
                self._ottieni_cookie()
            logger.error(f"Errore HTTP Vinted: {e}")
            return []
        except Exception as e:
            logger.error(f"Errore scraper: {e}")
            return []

    def _cerca_brand_id(self, brand_name: str) -> Optional[str]:
        """Cerca l'ID di un brand tramite l'API di Vinted."""
        try:
            resp = self.session.get(
                "https://www.vinted.it/api/v2/brands",
                params={"q": brand_name, "per_page": "5"},
                timeout=10
            )
            resp.raise_for_status()
            brands = resp.json().get("brands", [])
            if brands:
                return str(brands[0]["id"])
        except Exception as e:
            logger.warning(f"Brand non trovato '{brand_name}': {e}")
        return None

    def _parse_annunci(self, items: list) -> List[Dict]:
        """Estrae i campi utili da ogni annuncio."""
        risultati = []
        for item in items:
            try:
                risultati.append({
                    "id": str(item["id"]),
                    "title": item.get("title", "Senza titolo"),
                    "price": item.get("price", {}).get("amount", "N/D"),
                    "size": item.get("size_title", "N/D"),
                    "brand": item.get("brand_title", "N/D"),
                    "condition": item.get("status", ""),
                    "condition_label": item.get("status_label", "N/D"),
                    "url": f"https://www.vinted.it/items/{item['id']}",
                    "image": (item.get("photos") or [{}])[0].get("url", ""),
                })
            except Exception as e:
                logger.warning(f"Errore parsing annuncio: {e}")
        return risultati
