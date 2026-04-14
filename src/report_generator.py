"""
报告生成器 - 生成每日/每周交易报告
"""
import json
import datetime
from pathlib import Path
from typing import Dict, List
from src.config import get_data_path, load_portfolio

class ReportGenerator:
    """报告生成器"""
    
    def __init__(self):
        self.reports_dir = get_data_path("reports", "")
        self.reports_dir.mkdir(parents=True, exist_ok=True)
    
    def _load_positions(self) -> List[Dict]:
        """加载仓位数据"""
        positions_file = get_data_path("positions", "positions.json")
        if positions_file.exists():
            with open(positions_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return data.get("positions", [])
        return []
    
    def _load_signals_history(self) -> Dict:
        """加载历史信号"""
        signals_file = get_data_path("signals", "latest_signals.json")
        if signals_file.exists():
            with open(signals_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}
    
    def calculate_daily_stats(self) -> Dict:
        """计算每日统计数据"""
        positions = self._load_positions()
        portfolio = load_portfolio()
        
        now = datetime.datetime.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        
        # 当日平仓的仓位
        today_closed = []
        for pos in positions:
            if pos.get("status") == "closed":
                close_time = pos.get("close_time", "")
                if close_time:
                    close_dt = datetime.datetime.fromisoformat(close_time)
                    if close_dt.date() == now.date():
                        today_closed.append(pos)
        
        # 当日开仓的仓位
        today_opened = []
        for pos in positions:
            if pos.get("status") == "open":
                entry_time = pos.get("entry_time", "")
                if entry_time:
                    entry_dt = datetime.datetime.fromisoformat(entry_time)
                    if entry_dt.date() == now.date():
                        today_opened.append(pos)
        
        # 当前持仓
        open_positions = [p for p in positions if p.get("status") == "open"]
        
        # 统计数据
        total_capital = portfolio["total_capital_usd"]
        
        today_pnl = sum(p.get("pnl_usd", 0) for p in today_closed)
        today_invested = sum(p.get("amount_usd", 0) for p in today_closed)
        today_pnl_pct = (today_pnl / today_invested * 100) if today_invested > 0 else 0
        
        all_closed = [p for p in positions if p.get("status") == "closed"]
        total_pnl = sum(p.get("pnl_usd", 0) for p in all_closed)
        total_invested = sum(p.get("amount_usd", 0) for p in all_closed)
        total_pnl_pct = (total_pnl / total_invested * 100) if total_invested > 0 else 0
        
        win_trades = [p for p in all_closed if p.get("pnl_usd", 0) > 0]
        lose_trades = [p for p in all_closed if p.get("pnl_usd", 0) < 0]
        
        # 最佳/最差交易
        all_sorted = sorted(all_closed, key=lambda x: x.get("pnl_usd", 0), reverse=True)
        best_trade = all_sorted[0] if all_sorted else {}
        worst_trade = all_sorted[-1] if all_sorted else {}
        
        # 当前总投资
        invested = sum(p.get("amount_usd", 0) for p in open_positions)
        available = total_capital - invested
        
        return {
            "date": now.date().isoformat(),
            "generated_at": now.isoformat(),
            "total_capital": total_capital,
            "invested": invested,
            "available": available,
            "total_pnl": total_pnl,
            "total_pnl_pct": total_pnl_pct,
            "daily_pnl": today_pnl,
            "daily_pnl_pct": today_pnl_pct,
            "total_trades": len(all_closed),
            "today_trades": len(today_closed),
            "today_opened": len(today_opened),
            "win_trades": len(win_trades),
            "lose_trades": len(lose_trades),
            "win_rate": len(win_trades) / len(all_closed) if all_closed else 0,
            "open_positions": len(open_positions),
            "total_return_pct": total_pnl_pct,
            "best_trade": {
                "symbol": best_trade.get("symbol", "N/A"),
                "name": best_trade.get("name", ""),
                "pnl": best_trade.get("pnl_usd", 0),
                "pnl_pct": best_trade.get("pnl_pct", 0),
                "entry_time": best_trade.get("entry_time", ""),
                "close_time": best_trade.get("close_time", "")
            } if best_trade else {},
            "worst_trade": {
                "symbol": worst_trade.get("symbol", "N/A"),
                "name": worst_trade.get("name", ""),
                "pnl": worst_trade.get("pnl_usd", 0),
                "pnl_pct": worst_trade.get("pnl_pct", 0),
                "entry_time": worst_trade.get("entry_time", ""),
                "close_time": worst_trade.get("close_time", "")
            } if worst_trade else {}
        }
    
    def generate_daily_report(self, save: bool = True) -> Dict:
        """生成每日报告"""
        stats = self.calculate_daily_stats()
        
        # 生成建议
        suggestion = self._generate_suggestion(stats)
        stats["suggestion"] = suggestion
        
        # 保存报告
        if save:
            report_file = self.reports_dir / f"daily_{stats['date']}.json"
            with open(report_file, 'w', encoding='utf-8') as f:
                json.dump(stats, f, ensure_ascii=False, indent=2)
            print(f"报告已保存: {report_file}")
        
        return stats
    
    def _generate_suggestion(self, stats: Dict) -> str:
        """根据统计数据生成建议"""
        suggestions = []
        
        # 胜率建议
        win_rate = stats.get("win_rate", 0) * 100
        if win_rate >= 60:
            suggestions.append("胜率高，继续当前策略")
        elif win_rate >= 40:
            suggestions.append("胜率一般，建议优化KOL选择")
        else:
            suggestions.append("胜率低，建议减少仓位或更换策略")
        
        # 仓位建议
        open_count = stats.get("open_positions", 0)
        if open_count >= 10:
            suggestions.append("仓位较满，考虑减仓")
        elif open_count <= 3:
            suggestions.append("仓位较轻，可适当加仓")
        
        # 盈亏建议
        daily_pnl = stats.get("daily_pnl", 0)
        if daily_pnl > 500:
            suggestions.append("今日盈利不错，适当获利了结")
        elif daily_pnl < -500:
            suggestions.append("今日亏损，控制仓位等待机会")
        
        return "; ".join(suggestions) if suggestions else "继续监控信号"
    
    def generate_weekly_summary(self) -> Dict:
        """生成周报"""
        # 获取最近7天的报告
        reports = []
        for i in range(7):
            date = (datetime.datetime.now() - datetime.timedelta(days=i)).date()
            report_file = self.reports_dir / f"daily_{date.isoformat()}.json"
            if report_file.exists():
                with open(report_file, 'r', encoding='utf-8') as f:
                    reports.append(json.load(f))
        
        if not reports:
            return {"error": "没有历史报告"}
        
        # 汇总
        total_pnl = sum(r.get("daily_pnl", 0) for r in reports)
        total_trades = sum(r.get("total_trades", 0) for r in reports)
        total_wins = sum(r.get("win_trades", 0) for r in reports)
        
        week_summary = {
            "period": f"最近7天",
            "start_date": reports[-1].get("date", ""),
            "end_date": reports[0].get("date", ""),
            "total_pnl": total_pnl,
            "total_trades": total_trades,
            "win_trades": total_wins,
            "win_rate": total_wins / total_trades if total_trades > 0 else 0,
            "daily_reports": reports
        }
        
        return week_summary
    
    def get_open_positions_report(self) -> List[Dict]:
        """获取持仓报告"""
        positions = self._load_positions()
        open_pos = [p for p in positions if p.get("status") == "open"]
        
        reports = []
        for pos in open_pos:
            reports.append({
                "symbol": pos.get("symbol", ""),
                "name": pos.get("name", ""),
                "chain": pos.get("chain", "").upper(),
                "entry_price": pos.get("entry_price", 0),
                "current_price": pos.get("current_price", 0),
                "amount_usd": pos.get("amount_usd", 0),
                "pnl_usd": pos.get("pnl_usd", 0),
                "pnl_pct": pos.get("pnl_pct", 0),
                "entry_time": pos.get("entry_time", ""),
                "primary_style": pos.get("primary_style", ""),
                "stop_loss": pos.get("stop_loss_price", 0),
                "tp1": pos.get("take_profit_1_price", 0),
                "tp2": pos.get("take_profit_2_price", 0)
            })
        
        return reports

def main():
    """测试报告生成"""
    rg = ReportGenerator()
    
    print("=== 报告生成测试 ===\n")
    
    # 生成每日报告
    report = rg.generate_daily_report(save=True)
    
    print(f"\n报告日期: {report.get('date')}")
    print(f"总资金: ${report.get('total_capital', 0):,.2f}")
    print(f"总盈亏: ${report.get('total_pnl', 0):+.2f} ({report.get('total_pnl_pct', 0):+.2f}%)")
    print(f"当日盈亏: ${report.get('daily_pnl', 0):+.2f}")
    print(f"胜率: {report.get('win_rate', 0)*100:.1f}%")
    print(f"当前持仓: {report.get('open_positions', 0)} 个")
    print(f"\n建议: {report.get('suggestion', '')}")
    
    # 持仓报告
    print("\n=== 当前持仓 ===")
    open_pos = rg.get_open_positions_report()
    for pos in open_pos:
        pnl_emoji = "🟢" if pos["pnl_pct"] > 0 else "🔴"
        print(f"{pnl_emoji} {pos['symbol']}: ${pos['pnl_usd']:+.2f} ({pos['pnl_pct']*100:+.1f}%)")

if __name__ == "__main__":
    main()
