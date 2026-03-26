# models.py
from dataclasses import dataclass

@dataclass
class Patologia:
    id: int | None
    nombre: str
    keywords: str
    resumen: str
    protocolo: str
