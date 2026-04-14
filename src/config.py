"""
配置加载器
"""
import json
import os
from pathlib import Path

SMART_COPY_HOME = Path.home() / "smart-copy"
CONFIG_DIR = SMART_COPY_HOME / "configs"
DATA_DIR = SMART_COPY_HOME / "data"
LOGS_DIR = SMART_COPY_HOME / "logs"

def load_json(filename):
    path = CONFIG_DIR / filename
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def load_kol_registry():
    return load_json("kol_registry.json")

def load_weights():
    return load_json("weights.json")

def load_portfolio():
    return load_json("portfolio.json")

def save_json(filename, data):
    path = DATA_DIR / filename
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_data_path(subdir, filename):
    d = DATA_DIR / subdir
    d.mkdir(parents=True, exist_ok=True)
    return d / filename

BITGET_API_SCRIPT = Path.home() / ".hermes/skills/bitget-wallet/scripts/bitget-wallet-agent-api.py"
