import sqlite3
from typing import List, Dict, Optional

DB_PATH = "vinted_bot.db"

class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._crea_tabelle()

    def _crea_tabelle(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS ricerche (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                keyword     TEXT    NOT NULL,
                taglia      TEXT,
                prezzo_max  REAL,
                brand       TEXT,
                attiva      INTEGER DEFAULT 1,
                creata_il   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS annunci_visti (
                annuncio_id TEXT    NOT NULL,
                ricerca_id  INTEGER NOT NULL,
                visto_il    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (annuncio_id, ricerca_id)
            );
        """)
        self.conn.commit()

    def aggiungi_ricerca(self, user_id: int, keyword: str,
                         taglia: Optional[str], prezzo_max: Optional[float],
                         brand: Optional[str]) -> int:
        cur = self.conn.execute(
            "INSERT INTO ricerche (user_id, keyword, taglia, prezzo_max, brand) VALUES (?,?,?,?,?)",
            (user_id, keyword, taglia, prezzo_max, brand)
        )
        self.conn.commit()
        return cur.lastrowid

    def get_ricerche(self, user_id: int) -> List[Dict]:
        rows = self.conn.execute(
            "SELECT * FROM ricerche WHERE user_id=? AND attiva=1", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_tutte_ricerche(self) -> List[Dict]:
        rows = self.conn.execute(
            "SELECT * FROM ricerche WHERE attiva=1"
        ).fetchall()
        return [dict(r) for r in rows]

    def rimuovi_ricerca(self, search_id: int):
        self.conn.execute(
            "UPDATE ricerche SET attiva=0 WHERE id=?", (search_id,)
        )
        self.conn.commit()

    def annuncio_visto(self, annuncio_id: str, ricerca_id: int) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM annunci_visti WHERE annuncio_id=? AND ricerca_id=?",
            (str(annuncio_id), ricerca_id)
        ).fetchone()
        return row is not None

    def segna_visto(self, annuncio_id: str, ricerca_id: int):
        self.conn.execute(
            "INSERT OR IGNORE INTO annunci_visti (annuncio_id, ricerca_id) VALUES (?,?)",
            (str(annuncio_id), ricerca_id)
        )
        self.conn.commit()
