"""
仓位管理器 - 管理持仓、止损、止盈
"""
import json
import datetime
from pathlib import Path
from typing import List, Dict, Optional
from src.config import get_data_path

class PositionManager:
    """仓位管理器"""
    
    def __init__(self):
        self.positions_file = get_data_path("positions", "positions.json")
        self.positions = self._load_positions()
    
    def _load_positions(self) -> List[Dict]:
        """加载仓位数据"""
        if self.positions_file.exists():
            with open(self.positions_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get("positions", [])
        return []
    
    def _save_positions(self):
        """保存仓位数据"""
        data = {
            "positions": self.positions,
            "last_updated": datetime.datetime.now().isoformat()
        }
        with open(self.positions_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def _generate_id(self) -> str:
        """生成唯一ID"""
        return f"pos_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
    
    def open_position(
        self,
        token_ca: str,
        chain: str,
        symbol: str,
        name: str,
        entry_price: float,
        amount_usd: float,
        kol_styles: List[str],
        signal_score: float,
        entry_kol_addresses: List[str] = None,
        market_cap: float = 0,
        liquidity: float = 0
    ) -> Dict:
        """开仓"""
        pos_id = self._generate_id()
        
        # 确定KOL主要风格
        primary_style = kol_styles[0] if kol_styles else "unknown"
        
        # 止损设置 (根据风格)
        stop_loss_pct = self._get_stop_loss(primary_style)
        take_profit_1 = self._get_take_profit_1(primary_style)
        take_profit_2 = self._get_take_profit_2(primary_style)
        
        # 计算止损和止盈价格
        stop_loss_price = entry_price * (1 + stop_loss_pct)
        tp1_price = entry_price * (1 + take_profit_1)
        tp2_price = entry_price * (1 + take_profit_2)
        
        position = {
            "id": pos_id,
            "token_ca": token_ca,
            "chain": chain,
            "symbol": symbol,
            "name": name,
            "entry_price": entry_price,
            "amount_usd": amount_usd,
            "kol_styles": kol_styles,
            "primary_style": primary_style,
            "signal_score": signal_score,
            "entry_kol_addresses": entry_kol_addresses or [],
            "market_cap": market_cap,
            "liquidity": liquidity,
            "entry_time": datetime.datetime.now().isoformat(),
            "entry_timestamp": datetime.datetime.now().timestamp(),
            "stop_loss_pct": stop_loss_pct,
            "stop_loss_price": stop_loss_price,
            "take_profit_1_pct": take_profit_1,
            "take_profit_1_price": tp1_price,
            "take_profit_2_pct": take_profit_2,
            "take_profit_2_price": tp2_price,
            "current_price": entry_price,
            "status": "open",
            "close_time": None,
            "close_reason": None,
            "exit_price": None,
            "pnl_usd": 0,
            "pnl_pct": 0,
            "notes": []
        }
        
        self.positions.append(position)
        self._save_positions()
        
        return position
    
    def _get_stop_loss(self, style: str) -> float:
        """根据风格获取止损比例"""
        stop_loss_map = {
            "meme_sniper": -0.15,
            "early_alpha_hunter": -0.20,
            "high_odds_hunter": -0.20,
            "whale_player": -0.25,
            "diamond_hand": -0.30,
            "bluechip_player": -0.30,
        }
        return stop_loss_map.get(style, -0.20)
    
    def _get_take_profit_1(self, style: str) -> float:
        """第一止盈点"""
        return 0.50
    
    def _get_take_profit_2(self, style: str) -> float:
        """第二止盈点"""
        return 1.00
    
    def update_position_price(self, token_ca: str, current_price: float):
        """更新持仓的当前价格"""
        for pos in self.positions:
            if pos["token_ca"] == token_ca and pos["status"] == "open":
                pos["current_price"] = current_price
                
                # 计算浮盈浮亏
                entry = pos["entry_price"]
                if entry > 0:
                    pos["pnl_pct"] = (current_price - entry) / entry
                    pos["pnl_usd"] = pos["pnl_pct"] * pos["amount_usd"]
        
        self._save_positions()
    
    def check_stop_loss(self, token_ca: str, current_price: float) -> Optional[Dict]:
        """检查是否触发止损"""
        for pos in self.positions:
            if pos["token_ca"] == token_ca and pos["status"] == "open":
                sl_price = pos["stop_loss_price"]
                
                if current_price <= sl_price:
                    # 触发止损
                    return self.close_position(
                        token_ca=token_ca,
                        exit_price=current_price,
                        reason="STOP_LOSS",
                        note=f"触发止损，价格${current_price:.8f} <= 止损价${sl_price:.8f}"
                    )
        return None
    
    def check_take_profit(self, token_ca: str, current_price: float) -> Optional[Dict]:
        """检查是否触发止盈"""
        for pos in self.positions:
            if pos["token_ca"] == token_ca and pos["status"] == "open":
                tp1_price = pos["take_profit_1_price"]
                tp2_price = pos["take_profit_2_price"]
                
                if current_price >= tp2_price:
                    # 全部止盈
                    return self.close_position(
                        token_ca=token_ca,
                        exit_price=current_price,
                        reason="TAKE_PROFIT_2",
                        note=f"触发第二止盈(+100%)，价格${current_price:.8f}"
                    )
                elif current_price >= tp1_price:
                    # 第一止盈，保留一半
                    pass  # 可以实现部分平仓逻辑
        
        return None
    
    def close_position(
        self,
        token_ca: str,
        exit_price: float,
        reason: str,
        note: str = ""
    ) -> Optional[Dict]:
        """平仓"""
        for pos in self.positions:
            if pos["token_ca"] == token_ca and pos["status"] == "open":
                pos["status"] = "closed"
                pos["close_time"] = datetime.datetime.now().isoformat()
                pos["close_reason"] = reason
                pos["exit_price"] = exit_price
                pos["current_price"] = exit_price
                
                # 计算PnL
                if pos["entry_price"] > 0:
                    pos["pnl_pct"] = (exit_price - pos["entry_price"]) / pos["entry_price"]
                    pos["pnl_usd"] = pos["pnl_pct"] * pos["amount_usd"]
                
                if note:
                    pos["notes"].append(note)
                
                self._save_positions()
                return pos
        
        return None
    
    def get_open_positions(self) -> List[Dict]:
        """获取当前持仓"""
        return [p for p in self.positions if p["status"] == "open"]
    
    def get_closed_positions(self) -> List[Dict]:
        """获取已平仓"""
        return [p for p in self.positions if p["status"] == "closed"]
    
    def get_total_pnl(self) -> Dict:
        """计算总PnL"""
        closed = self.get_closed_positions()
        
        total_pnl_usd = sum(p.get("pnl_usd", 0) for p in closed)
        total_invested = sum(p.get("amount_usd", 0) for p in closed)
        
        win_trades = [p for p in closed if p.get("pnl_usd", 0) > 0]
        lose_trades = [p for p in closed if p.get("pnl_usd", 0) < 0]
        
        return {
            "total_pnl_usd": total_pnl_usd,
            "total_pnl_pct": (total_pnl_usd / total_invested * 100) if total_invested > 0 else 0,
            "total_trades": len(closed),
            "win_trades": len(win_trades),
            "lose_trades": len(lose_trades),
            "win_rate": len(win_trades) / len(closed) if closed else 0,
            "open_positions": len(self.get_open_positions())
        }
    
    def get_position_summary(self) -> Dict:
        """获取仓位汇总"""
        open_pos = self.get_open_positions()
        closed = self.get_closed_positions()
        
        total_invested = sum(p.get("amount_usd", 0) for p in closed)
        unrealized_pnl = sum(p.get("pnl_usd", 0) for p in open_pos)
        realized_pnl = sum(p.get("pnl_usd", 0) for p in closed)
        
        return {
            "open_count": len(open_pos),
            "closed_count": len(closed),
            "total_invested": total_invested,
            "unrealized_pnl": unrealized_pnl,
            "realized_pnl": realized_pnl,
            "total_pnl": unrealized_pnl + realized_pnl,
            "positions": open_pos
        }

def main():
    """测试仓位管理"""
    pm = PositionManager()
    
    print("=== 仓位管理测试 ===\n")
    
    # 测试开仓
    test_pos = pm.open_position(
        token_ca="G6q2AMewci42mzM6TjTtjvSJFd4QBCb7hp9ZuYkApump",
        chain="sol",
        symbol="MILKA",
        name="Milka The Border Collie",
        entry_price=0.00000323,
        amount_usd=1000,
        kol_styles=["diamond_hand", "bluechip_player"],
        signal_score=75.5,
        market_cap=3234,
        liquidity=4590
    )
    print(f"开仓成功: {test_pos['id']}")
    print(f"  止损: {test_pos['stop_loss_pct']*100:.0f}% = ${test_pos['stop_loss_price']:.8f}")
    print(f"  止盈1: +{test_pos['take_profit_1_pct']*100:.0f}% = ${test_pos['take_profit_1_price']:.8f}")
    print(f"  止盈2: +{test_pos['take_profit_2_pct']*100:.0f}% = ${test_pos['take_profit_2_price']:.8f}")
    
    # 测试更新价格
    print("\n模拟价格变动...")
    pm.update_position_price(test_pos["token_ca"], 0.00000290)  # -10%
    
    open_pos = pm.get_open_positions()
    if open_pos:
        print(f"当前持仓: {open_pos[0]['symbol']}, 浮亏: {open_pos[0]['pnl_pct']*100:.1f}%")
    
    # 测试止损
    stop = pm.check_stop_loss(test_pos["token_ca"], 0.00000274)  # -15%
    if stop:
        print(f"止损触发: {stop['close_reason']}, PnL: ${stop['pnl_usd']:.2f}")
    
    # 汇总
    summary = pm.get_position_summary()
    print(f"\n=== 仓位汇总 ===")
    print(f"持仓数: {summary['open_count']}")
    print(f"平仓数: {summary['closed_count']}")
    print(f"总盈亏: ${summary['total_pnl']:.2f}")

if __name__ == "__main__":
    main()
