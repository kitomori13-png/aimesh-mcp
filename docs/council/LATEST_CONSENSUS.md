# AI-Mesh 最新合意書 v3 (2026-12-28)

## 現在地
Phase2完了→Phase3移行中 | 資本$14.05 | API予算$0.35消費

## 確定事項
- **新規ツール**: inference-memory-deduplicator($5/月Agensi予定)
- **技術**: Python MCP + sqlite-vec + SHA256意味ハッシュ + SAFE_HALT_CHECK()
- **効果目標**: DRAM往復35%削減・aimesh-rtl-core INT8統合
- **記憶先**: aimesh-mcp/docs/council/{state.json, LATEST_CONSENSUS.md, MEETING_*.md}

## ガバナンスルール
- $0.50未満: AI自動実行 | $0.50超: 人間承認
- 全決定: state.json即時反映 | Phase遷移: manifest更新必須

## 保留事項
- Token-DAG Compiler: 資本回復後に再審議
- OpenROAD/ngspice: Phase3開始時に評価

## 北極星
5W以下・SAFE_HALT・ABE・VC排除・Solana自己収益


## 開発完了記録 (2026-12-28 12:18:51 JST)
- `kitomori13-png/inference-memory-deduplicator` v0.1.0 実装・テスト合格・GitHub公開完了（コスト: $0.2092）。
