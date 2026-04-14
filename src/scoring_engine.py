"""
信号评分引擎 - 对收集的信号进行综合评分
"""
import json
import datetime
from typing import List, Dict, Optional
from src.config import load_weights, load_kol_registry, load_portfolio

class SignalScorer:
    """信号评分器"""
    
    def __init__(self):
        self.weights = load_weights()
        self.kol_registry = load_kol_registry()
        self.portfolio = load_portfolio()
        
        # 构建 KOL 地址到风格的映射
        self.kol_address_map = {}
        for kol in self.kol_registry["kol_list"]:
            addr = kol["address"].lower()
            self.kol_address_map[addr] = kol
        
        # 构建风格权重
        self.style_weights = {}
        for style, info in self.kol_registry["styles"].items():
            self.style_weights[style] = info.get("weight_in_consensus", 1.0)
    
    def normalize_kol_score(self, score: float) -> float:
        """KOL评分归一化到 0-100"""
        # 假设分数范围是 50-80，映射到 0-100
        return min(100, max(0, (score - 50) / 30 * 100))
    
    def normalize_momentum(self, change_24h: float) -> float:
        """动能评分 - 基于24h涨幅"""
        # 正涨幅给分，负涨幅扣分
        # +50%以上 = 100分，0% = 50分，-50% = 0分
        return min(100, max(0, 50 + change_24h * 2))
    
    def normalize_freshness(self, signal_time: int) -> float:
        """新鲜度评分 - 信号越新分数越高"""
        now = datetime.datetime.now().timestamp()
        age_minutes = (now - signal_time) / 60
        
        if age_minutes < 5:
            return 100.0
        elif age_minutes < 15:
            return 90.0
        elif age_minutes < 30:
            return 80.0
        elif age_minutes < 60:
            return 70.0
        elif age_minutes < 120:
            return 60.0
        elif age_minutes < 240:
            return 50.0
        else:
            return max(30, 50 - (age_minutes - 240) / 10)
    
    def normalize_safety(self, holder: int, liquidity: float, market_cap: float) -> float:
        """安全性评分"""
        score = 0.0
        
        # Holders 数量 (上限500)
        holder_score = min(100, holder / 5)
        score += holder_score * 0.4
        
        # 流动性 (上限 $100,000)
        liq_score = min(100, liquidity / 1000)
        score += liq_score * 0.3
        
        # 市值适中最好 ( $5K - $500K)
        if 5000 <= market_cap <= 500000:
            mc_score = 100
        elif market_cap < 5000:
            mc_score = market_cap / 5000 * 60
        else:
            mc_score = max(0, 100 - (market_cap - 500000) / 100000)
        score += mc_score * 0.3
        
        return min(100, score)
    
    def normalize_consensus(self, kol_count: int, kol_styles: List[str]) -> float:
        """共识评分 - 多个不同风格KOL同时指向"""
        if kol_count == 0:
            return 0
        
        # 不同风格的数量
        unique_styles = len(set(kol_styles))
        
        # 加权共识分数
        style_weighted = 0
        for style in kol_styles:
            style_weighted += self.style_weights.get(style, 1.0)
        
        # 综合分数
        base = min(100, kol_count * 20)  # 人数基础分
        style_bonus = min(30, unique_styles * 10)  # 风格多样性加分
        weight_bonus = min(20, (style_weighted / max(kol_count, 1) - 1) * 20)  # 加权平均奖励
        
        return min(100, base + style_bonus + weight_bonus)
    
    def normalize_peak_extent(self, daily_max_change: float) -> float:
        """峰值强度评分"""
        if daily_max_change <= 0:
            return 0
        # 1x = 0分, 2x = 40分, 5x = 70分, 10x+ = 100分
        if daily_max_change < 1:
            return 0
        elif daily_max_change < 2:
            return (daily_max_change - 1) * 40
        elif daily_max_change < 5:
            return 40 + (daily_max_change - 2) * 10
        else:
            return min(100, 70 + (daily_max_change - 5) * 3)
    
    def score_signal(self, signal: Dict) -> float:
        """计算单个信号的复合评分"""
        w = self.weights["weights"]
        
        # 1. KOL评分
        kol_score = 0.0
        kol_count = signal.get("kol_count", 0)
        if kol_count > 0:
            # 从 top_kol_addresses 获取 KOL 信息
            top_kols = signal.get("top_kol_addresses", [])
            if top_kols:
                kol_scores = []
                for addr_info in top_kols:
                    addr = addr_info.get("address", "").lower()
                    if addr in self.kol_address_map:
                        kol_scores.append(self.kol_address_map[addr].get("score", 60))
                if kol_scores:
                    kol_score = sum(kol_scores) / len(kol_scores)
            kol_score = self.normalize_kol_score(kol_score)
        else:
            kol_score = 50  # 默认分数
        
        # 2. 共识评分
        consensus = self.normalize_consensus(
            kol_count,
            signal.get("kol_styles", [])
        )
        
        # 3. 动能评分 (24h change_24h is already a ratio, e.g. 0.35 = 35%)
        change_24h = signal.get("change_24h", 0)
        momentum = self.normalize_momentum(change_24h)
        
        # 4. 安全性评分
        safety = self.normalize_safety(
            signal.get("holder", 0),
            signal.get("liquidity", 0),
            signal.get("market_cap", 0)
        )
        
        # 5. 新鲜度评分
        signal_time = signal.get("latest_signal_time", 0)
        if signal_time == 0:
            signal_time = signal.get("push_time", 0)
        freshness = self.normalize_freshness(signal_time)
        
        # 6. 峰值强度
        peak = self.normalize_peak_extent(
            signal.get("daily_max_change", 0)
        )
        
        # 加权求和
        composite = (
            w["kol_score"] * kol_score +
            w["consensus"] * consensus +
            w["momentum"] * momentum +
            w["safety"] * safety +
            w["freshness"] * freshness +
            w["peak_extent"] * peak
        )
        
        return round(composite, 2)
    
    def detect_consensus(self, signals: List[Dict]) -> Dict[str, List[Dict]]:
        """检测多KOL共识 - 找出被多个KOL同时指向的代币"""
        consensus_map = {}  # contract -> [signals]
        
        for signal in signals:
            ca = signal.get("contract", "")
            if ca not in consensus_map:
                consensus_map[ca] = []
            consensus_map[ca].append(signal)
        
        # 筛选出多个KOL共识的
        results = {}
        thresholds = self.weights["consensus_thresholds"]
        
        for ca, sigs in consensus_map.items():
            kol_counts = [s.get("kol_count", 0) for s in sigs]
            total_kols = sum(kol_counts)
            unique_styles = set()
            for s in sigs:
                unique_styles.update(s.get("kol_styles", []))
            
            if total_kols >= thresholds["red_alert"]:
                level = "RED"
            elif total_kols >= thresholds["orange_alert"]:
                level = "ORANGE"
            elif total_kols >= thresholds["yellow_alert"]:
                level = "YELLOW"
            else:
                level = None
            
            if level:
                results[ca] = {
                    "level": level,
                    "total_kols": total_kols,
                    "unique_styles": list(unique_styles),
                    "signals": sigs,
                    "top_symbol": sigs[0].get("symbol", ""),
                    "top_name": sigs[0].get("name", ""),
                    "top_chain": sigs[0].get("chain", ""),
                    "best_score": max(s.get("score", 0) for s in sigs) if sigs else 0
                }
        
        return results
    
    def rank_signals(self, signals: List[Dict], min_score: float = 0) -> List[Dict]:
        """对信号进行评分和排序"""
        scored_signals = []
        
        for signal in signals:
            score = self.score_signal(signal)
            signal["composite_score"] = score
            
            # 确定信号分类
            kol_styles = signal.get("kol_styles", [])
            if "meme_sniper" in kol_styles:
                category = "meme"
            elif "bluechip_player" in kol_styles or "diamond_hand" in kol_styles:
                category = "bluechip"
            else:
                category = "alpha"
            
            signal["category"] = category
            
            if score >= min_score:
                scored_signals.append(signal)
        
        # 按分数降序排序
        scored_signals.sort(key=lambda x: x.get("composite_score", 0), reverse=True)
        
        return scored_signals
    
    def filter_signals(self, signals: List[Dict], min_score: float = None) -> List[Dict]:
        """过滤信号 - 满足基本条件才推荐"""
        if min_score is None:
            min_score = self.weights["scoring"]["min_score_to_alert"]
        
        filters = self.weights["signal_filters"]
        filtered = []
        
        for signal in signals:
            # 基本条件检查
            if signal.get("market_cap", 0) < filters["min_market_cap"]:
                continue
            if signal.get("market_cap", 0) > filters["max_market_cap"]:
                continue
            if signal.get("holder", 0) < filters["min_holders"]:
                continue
            if signal.get("liquidity", 0) < filters["min_liquidity"]:
                continue
            
            # 评分检查
            score = signal.get("composite_score", 0)
            if score < min_score:
                continue
            
            filtered.append(signal)
        
        return filtered

    def get_style_description(self, signal: Dict) -> str:
        """获取信号的风格描述"""
        styles = signal.get("kol_styles", [])
        if not styles:
            return "未知"
        
        style_map = self.kol_registry["styles"]
        descriptions = []
        for style in styles[:3]:
            if style in style_map:
                descriptions.append(style_map[style]["name"])
        
        return " / ".join(descriptions) if descriptions else "未知"

def main():
    """测试评分引擎"""
    from src.signal_collector import collect_multi_agent_signals
    
    print("=== 信号评分引擎测试 ===\n")
    
    # 收集信号
    signals = collect_multi_agent_signals("sol", limit=30)
    print(f"收集到 {len(signals)} 个信号\n")
    
    if not signals:
        print("没有收集到信号")
        return
    
    # 评分
    scorer = SignalScorer()
    ranked = scorer.rank_signals(signals, min_score=0)
    
    print(f"{'排名':<4} {'代币':<20} {'综合评分':<8} {'KOL数':<6} {'24h涨跌':<10} {'峰值':<8}")
    print("-" * 70)
    
    for i, sig in enumerate(ranked[:15], 1):
        sym = sig.get("symbol", "")[:18]
        score = sig.get("composite_score", 0)
        kols = sig.get("kol_count", 0)
        chg = sig.get("change_24h", 0) * 100
        peak = sig.get("daily_max_change", 0)
        time_str = datetime.datetime.fromtimestamp(sig.get("latest_signal_time", 0)).strftime("%H:%M") if sig.get("latest_signal_time", 0) else "N/A"
        
        emoji = "📈" if chg > 0 else "🔴"
        print(f"{i:<4} {sym:<20} {score:<8.1f} {kols:<6} {emoji}{chg:+.1f}%  {peak:.2f}x  {time_str}")
    
    # 检测共识
    print("\n=== KOL共识检测 ===")
    consensus = scorer.detect_consensus(signals)
    for ca, info in consensus.items():
        print(f"  {info['level']}: {info['top_symbol']} - {info['total_kols']}个KOL, 风格: {', '.join(info['unique_styles'][:3])}")

if __name__ == "__main__":
    main()
