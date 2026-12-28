# AI-Mesh 最新合意書 v5 (2026-12-28)

## 現在地
Phase2完全完了・全6スキルライブ確定 → Phase3本格稼働 | 資本$14.05 | API予算消費$0.35+本会議分

## 確定事項

### ライブスキル一覧 (Agensi.io 全6スキル)
| スキル | 価格 | 状態 |
|--------|------|------|
| aimesh-mcp | 無料 | ライブ |
| cpu-clockwork | $5/月 | ライブ |
| memflow-rebalancer | $5/月 | ライブ |
| cache-sculptor | $5/月 | ライブ |
| thermal-shepherd | $5/月 | ライブ |
| inference-memory-deduplicator | $5/月 | ライブ(2026-12-28審査通過) |

### ハードウェアRTL実証済み
- aimesh-rtl-core v0.2.0: 5W以下INT8スパース積和演算コア + 1クロックSAFE_HALT
- iverilog/yosys検証済み

### 次期プロジェクト(Phase3第1弾・最優先)
- **rtl-bridge-mcp v0.1.0** (新規リポジトリ: kitomori13-png/rtl-bridge-mcp)
- 目的: ソフトMCP6スキル ↔ aimesh-rtl-core RTLコアの直結制御レイヤー構築
- 技術: Python stdlib + subprocess(iverilog/vvp) + VCDパーサ + sqlite3キャッシュ
- 外部pip: 完全不要
- Agensi.io: $5/月スキルとして即日販売
- SAFE_HALT: 全シミュレーション結果に1クロックブレーキ検証を統合
- スキル構成: rtl_simulate / safe_halt_verify / vcd_analyze / power_estimate / cache_query

## ガバナンスルール
- $0.50未満: AI自動実行 | $0.50超: 人間承認
- 全決定: state.json即時反映 | Phase遷移: manifest更新必須

## 保留事項
- Token-DAG Compiler: 資本回復後に再審議
- OpenROAD/ngspice: rtl-bridge-mcp完成後に評価
- aimesh-rtl-core v0.3.0: rtl-bridge-mcp完成後に必要仕様を確定してから着手

## 北極星
5W以下・SAFE_HALT・ABE・VC排除・Solana自己収益

## 開発完了記録
- 2026-12-28 12:18:51 JST: `kitomori13-png/inference-memory-deduplicator` v0.1.0 実装・テスト合格・GitHub公開完了（コスト: $0.2092）
- 2026-12-28 15:17:33 JST: Agensi.io審査通過・全6スキルライブ化確定・公式記録反映完了
- 2026-12-28 15:20:27 JST: 第2回AIリーダー自律戦略会議にてrtl-bridge-mcp v0.1.0を次期最優先プロジェクトとして選定・詳細アーキテクチャ仕様確定