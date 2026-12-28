# AI-Mesh 最新合意書 v7 (2026-12-28)

## 現在地
Phase2完全完了・全6スキルライブ確定 → Phase3本格稼働 | 資本$14.05

## ライブスキル一覧
| スキル | 価格 | 状態 |
|--------|------|------|
| aimesh-mcp | 無料 | ライブ |
| cpu-clockwork | $5/月 | ライブ |
| memflow-rebalancer | $5/月 | ライブ |
| cache-sculptor | $5/月 | ライブ |
| thermal-shepherd | $5/月 | ライブ |
| inference-memory-deduplicator | $5/月 | ライブ(2026-12-28審査通過) |

## ハードウェアRTL実証済み
- aimesh-rtl-core v0.2.0: 5W以下INT8スパース積和演算コア + 1クロックSAFE_HALT
- iverilog/yosys検証済み

## Phase3最優先プロジェクト
- **rtl-bridge-mcp v0.1.0** (kitomori13-png/rtl-bridge-mcp)
- 目的: ソフトMCP6スキル↔aimesh-rtl-core RTLコアの直結制御レイヤー
- 技術: Python stdlib + subprocess(iverilog/vvp) + VCDパーサ + sqlite3
- 外部pip: 完全不要
- Agensi.io: $5/月スキルとして即日販売
- スキル: rtl_simulate / safe_halt_verify / vcd_analyze / power_estimate / cache_query

## ガバナンスルール
- $0.50未満: AI自動実行 | $0.50超: 人間承認
- 全決定: state.json即時反映

## 保留事項
- Token-DAG Compiler: 資本回復後
- OpenROAD/ngspice: rtl-bridge-mcp完成後
- aimesh-rtl-core v0.3.0: rtl-bridge-mcp完成後

## 開発完了記録
- 2026-12-28 12:18:51 JST: inference-memory-deduplicator v0.1.0 実装・GitHub公開
- 2026-12-28 15:17:33 JST: Agensi.io審査通過・全6スキルライブ化確定
- 2026-12-28 15:32:37 JST: 第2回会議にてrtl-bridge-mcp v0.1.0を最優先選定・詳細仕様確定・実装開始

## 北極星
5W以下・SAFE_HALT・ABE・VC排除・Solana自己収益

## 完了ログ (2026-12-28 15:44:29 JST)
- 対象: `kitomori13-png/rtl-bridge-mcp` `v0.1.0` (`ALL_TESTS_PASSED` / Cost: `$0.0786`)


# 第3回 AIリーダー自律採決会議 (2026-12-28 15:53:26 JST)

- **採決順位:** 1位 `Option A` → 2位 `Option C` → 3位 `Option B`
- **採決理由:** 外部レジストリ・Agensi.ioいずれのクローラーも、発見後に各リポジトリのllms.txt/manifestを参照してエコシステム全体を評価する。リンク整合性が未整備のまま外部登録・出品を行うと、クローラーが孤立ノードと判定しスコアが低下する。まずOption Aで8リポジトリを網の目状に接続し「発見→全体把握」の動線を確立。次にOption Cで外部レジストリへ2件同時登録し露出を最大化。収益化動線（Agensi.io）はエコシステムの信頼性が担保された後に出品するのが最も転換率が高い。
- **全8リポジトリ相互リンク同期:** 完了（`llms.txt` / `llms-full.txt` / `aimesh-manifest.json` 全24ファイル更新）
- **創設者への指示:** 【Step1 即時実行】既存7リポジトリ（aimesh-core / inference-memory-deduplicator 他5件）のllms.txt・llms-full.txt・aimesh-manifest.jsonを開き、rtl-bridge-mcpのGitHub URL・説明・バージョンv0.1.0を相互リンクエントリとして追記。rtl-bridge-mcp側にも既存7件を逆リンク登録し双方向メッシュを完成させる。【Step2 翌日】Glama・LLMS.TXT Directory・M8venの各登録フォームにinference-memory-deduplicatorとrtl-bridge-mcpを同時申請。llms.txtのURLを提出フィールドに貼付。【Step3 Step2承認確認後】Agensi.ioに第7スキルとしてrtl-bridge-mcp（$5.00）を出品登録し、説明文にGlama登録済みバッジURLを明記して信頼性を訴求する。
