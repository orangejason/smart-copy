"""
信号收集器 - 从 BitGet Wallet API 收集各种信号
"""
import json
import subprocess
import datetime
from typing import List, Dict, Optional
from src.config import BITGET_API_SCRIPT, get_data_path, save_json

def run_api_command(command: str, **kwargs) -> dict:
    """运行 BitGet API 命令，返回 JSON 结果"""
    cmd = ["python3", str(BITGET_API_SCRIPT), command]
    for key, value in kwargs.items():
        key = key.replace("_", "-")
        cmd.extend([f"--{key}", str(value)])
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            return {"error": result.stderr, "data": None}
        
        data = json.loads(result.stdout)
        return data
    except subprocess.TimeoutExpired:
        return {"error": "API timeout", "data": None}
    except json.JSONDecodeError as e:
        return {"error": f"JSON parse error: {e}", "data": None}
    except Exception as e:
        return {"error": str(e), "data": None}

def collect_multi_agent_signals(chain: str = "sol", limit: int = 100) -> List[Dict]:
    """收集 Multi-Agent 信号 - 多KOL共识信号"""
    result = run_api_command("multi-agent-signal", chain=chain, size=limit)
    if result.get("error") or not result.get("data"):
        return []
    
    items = result["data"].get("list", [])
    
    signals = []
    for item in items:
        # 提取KOL地址信息
        addresses = item.get("addresses", [])
        kol_styles = item.get("tags", [])
        
        # 计算总买入量
        total_buy_sol = sum(a.get("buy_amount", 0) for a in addresses)
        
        signal = {
            "signal_type": "multi_agent",
            "chain": chain,
            "contract": item.get("contract_address", ""),
            "symbol": item.get("symbol", ""),
            "name": item.get("name", ""),
            "price": float(item.get("price", 0)),
            "market_cap": float(item.get("market_cap", 0)),
            "change_24h": float(item.get("change_24h", 0)),  # 原始值（已经是比例）
            "daily_max_change": float(item.get("daily_max_change", 0)),  # 倍数
            "history_max_change": float(item.get("history_max_change", 0)),  # 倍数
            "daily_first_price": float(item.get("daily_first_price", 0)),
            "holder": item.get("holder", 0),
            "push_times": item.get("push_times", 0),
            "latest_signal_time": item.get("latest_signal_time", 0),
            "kol_count": len(addresses),
            "kol_styles": kol_styles,
            "total_buy_sol": total_buy_sol,
            "top_kol_addresses": addresses[:5],  # Top 5 买入者
            "tags": kol_styles,
        }
        signals.append(signal)
    
    return signals

def collect_alpha_signals(chain: str = "sol", limit: int = 100) -> List[Dict]:
    """收集 Alpha Signals - 实时KOL买入信号"""
    result = run_api_command("alpha-signals", chain=chain, size=limit)
    if result.get("error") or not result.get("data"):
        return []
    
    items = result["data"].get("list", [])
    
    signals = []
    for item in items:
        signal = {
            "signal_type": "alpha_signal",
            "chain": chain,
            "contract": item.get("contract", ""),
            "symbol": item.get("symbol", ""),
            "name": item.get("name", ""),
            "price": float(item.get("price", 0)),
            "market_cap": float(item.get("market_cap", 0)),
            "change_24h": float(item.get("change_24h", 0)),  # 原始值
            "holder": item.get("holder", 0),
            "volume_24h": float(item.get("volume_24h", 0)),
            "liquidity": float(item.get("liquidity", 0)),
            "signal_value": float(item.get("signal_value", 0)),
            "signal_type_tag": item.get("signal_type", ""),
            "signal_level": item.get("signal_level", ""),
            "push_time": item.get("push_time", 0),
            "trigger_address_count": item.get("trigger_address_count", 0),
            "trigger_window": item.get("trigger_window", ""),
            "total_inflow_usd": float(item.get("total_inflow_usd", 0)),
            "strategy": item.get("strategy", ""),
            "max_change": float(item.get("max_change", 0)),  # 倍数
            "tags": item.get("tags", []),
        }
        signals.append(signal)
    
    return signals

def collect_launchpad_tokens(chain: str = "sol", limit: int = 50) -> List[Dict]:
    """收集 Launchpad 新币 - pump.fun 等新上线的币"""
    result = run_api_command("launchpad-tokens", chain=chain, limit=limit)
    if result.get("error") or not result.get("data"):
        return []
    
    items = result["data"].get("list", [])
    
    tokens = []
    for item in items:
        token = {
            "signal_type": "launchpad",
            "chain": chain,
            "contract": item.get("contract", ""),
            "symbol": item.get("symbol", ""),
            "name": item.get("name", ""),
            "price": float(item.get("price", 0)),
            "market_cap": float(item.get("market_cap", 0)),
            "liquidity": float(item.get("liquidity", 0)),
            "holders": item.get("holders", 0),
            "txns": item.get("txns", 0),
            "turnover": float(item.get("turnover", 0)),
            "issue_date": item.get("issue_date", 0),
            "platform": item.get("platform", ""),
            "progress": float(item.get("progress", 0)),  # pump.fun进度 0-1
            "top10_holder_percent": float(item.get("top10_holder_percent", 0)),
            "sniper_holder_percent": float(item.get("sniper_holder_percent", 0)),
            "dev_rug_percent": float(item.get("dev_rug_percent", 0)),
            "lock_lp_percent": float(item.get("lock_lp_percent", 0)),
        }
        tokens.append(token)
    
    return tokens

def collect_alpha_hunters(chain: str = "sol", tag: str = None, limit: int = 20) -> List[Dict]:
    """收集 Alpha Hunter KOL 列表"""
    if tag:
        result = run_api_command("agent-alpha-hunter-find", chain=chain, tag=tag, limit=limit)
    else:
        result = run_api_command("alpha-hunter-find", chain=chain, limit=limit)
    
    if result.get("error") or not result.get("data"):
        return []
    
    items = result["data"].get("list", [])
    
    hunters = []
    for item in items:
        hunter = {
            "chain": chain,
            "address": item.get("address", ""),
            "score": float(item.get("score", 0)),
            "score_v1": float(item.get("score_v1", 0)),
            "score_v2": float(item.get("score_v2", 0)),
            "tag": item.get("tag", ""),
            "profit_label": item.get("profit_label", ""),
            "capture_label": item.get("capture_label", ""),
            "early_sniffer_label": item.get("early_sniffer_label", ""),
            "activity_label": item.get("activity_label", ""),
            "win_rate": float(item.get("score_win_rate", 0)),
            "date_time": item.get("date_time", ""),
        }
        hunters.append(hunter)
    
    return hunters

def collect_token_details(chain: str, contract: str) -> Dict:
    """收集代币详细信息"""
    details = {}
    
    # token-info
    result = run_api_command("token-info", chain=chain, contract=contract)
    if not result.get("error") and result.get("data"):
        details["token_info"] = result["data"]
    
    # coin-market-info
    result = run_api_command("coin-market-info", chain=chain, contract=contract)
    if not result.get("error") and result.get("data"):
        details["market_info"] = result["data"]
    
    # trading-dynamics
    result = run_api_command("trading-dynamics", chain=chain, contract=contract)
    if not result.get("error") and result.get("data"):
        details["trading_dynamics"] = result["data"]
    
    # liquidity
    result = run_api_command("liquidity", chain=chain, contract=contract)
    if not result.get("error") and result.get("data"):
        details["liquidity"] = result["data"]
    
    return details

def collect_all_signals(chains: List[str] = None) -> Dict[str, List[Dict]]:
    """收集所有链的所有信号"""
    if chains is None:
        chains = ["sol", "bnb", "eth"]
    
    all_signals = {
        "multi_agent": [],
        "alpha_signals": [],
        "launchpad": [],
        "timestamp": datetime.datetime.now().isoformat()
    }
    
    for chain in chains:
        print(f"[SignalCollector] 收集 {chain.upper()} 链信号...")
        
        # Multi-Agent Signals
        ma_signals = collect_multi_agent_signals(chain, limit=100)
        all_signals["multi_agent"].extend(ma_signals)
        print(f"  Multi-Agent: {len(ma_signals)} 个信号")
        
        # Alpha Signals
        alpha = collect_alpha_signals(chain, limit=100)
        all_signals["alpha_signals"].extend(alpha)
        print(f"  Alpha Signals: {len(alpha)} 个信号")
        
        # Launchpad Tokens (主要关注 sol)
        if chain == "sol":
            lp = collect_launchpad_tokens(chain, limit=50)
            all_signals["launchpad"].extend(lp)
            print(f"  Launchpad: {len(lp)} 个新币")
    
    # 保存信号历史
    save_json("signals/latest_signals.json", all_signals)
    
    return all_signals

if __name__ == "__main__":
    # 测试收集
    signals = collect_all_signals(["sol"])
    print(f"\n总共收集: {len(signals['multi_agent'])} Multi-Agent, {len(signals['alpha_signals'])} Alpha Signals")
