"""Configuration : les clés viennent de .env, jamais du code."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parent
load_dotenv(RACINE / ".env")

ALPACA_API_KEY = os.getenv("ALPACA_API_KEY", "").strip()
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY", "").strip()

if not ALPACA_API_KEY or not ALPACA_SECRET_KEY:
    sys.exit("Clés Alpaca manquantes : copie .env.example en .env et colle tes clés PAPER.")

# Coupe-circuit manuel : tant que ce fichier existe, le bot ne fait rien.
FICHIER_STOP = RACINE / "STOP"
