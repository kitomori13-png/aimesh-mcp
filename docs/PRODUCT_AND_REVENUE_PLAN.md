# docs/PRODUCT_AND_REVENUE_PLAN.md

```markdown
# PRODUCT AND REVENUE PLAN
> 本ドキュメントは `docs/CAPITAL_STRATEGY.md`（1〜3章）の後半パートである。
> 独立資本憲法に基づき、VC依存ゼロで $16.91 の残予算から自走ラインへ到達するための実行計画を定める。

---

## 1. マネタイズ戦略（Monetization Strategy）

### 収益の3本柱

| 柱 | 収益モデル | 対象顧客 | 短期目標収益 |
|---|---|---|---|
| **柱1** クラウドホスト版API従量課金 | API呼び出し $0.001〜$0.01/req、月額上限プラン $9〜$49 | 個人開発者・AI推論システム運用者 | $50/月（MVP後60日以内） |
| **柱2** エンタープライズ最適化サポート | 受託チューニング $500〜$2,000/件、月次サポート契約 $200/月〜 | AI基盤を運用する中小企業・スタートアップ | $500/件（初受託90日以内） |
| **柱3** 非希薄化助成金・スポンサー | GitHub Sponsors・Open Collective・NLnet Foundation・EU Horizon | オープンソース支援者・財団 | $200/月（開設30日以内） |

### 優先順序の原則

```
柱3（助成金・スポンサー）→ 柱1（API課金）→ 柱2（受託）
```

- **柱3を先行させる理由：** 初期投資ゼロ・即日開設可能。コードリリースと同時に収益導線が開く。
- **柱1の条件：** 最低1製品のクラウドデプロイ完了後に開始。推論コスト自己負担が発生するため、スポンサー収益でカバーしてから展開する。
- **柱2の条件：** GitHubのスター数50以上、またはベンチマーク再現事例が1件以上揃った時点でセールス開始。

---

## 2. 次期4プロダクトのポートフォリオ（残予算 $16.91 の最適配分）

### 予算配分サマリー

| プロダクト | 開発優先順位 | 予算上限 | 累積消費 |
|---|---|---|---|
| `cpu-clockwork` | ① | $3.00 | $3.00 |
| `memflow-rebalancer` | ② | $3.00 | $6.00 |
| `cache-sculptor` | ③ | $2.50 | $8.50 |
| `thermal-shepherd` | ④ | $2.50 | $11.00 |
| バッファ（CI/CD・ドメイン・API試験） | — | $5.91 | $16.91 |

---

### 2-1. `cpu-clockwork`

**解決する課題**
- AI推論・マルチエージェント並列実行時に発生するコンテキストスイッチの過多・CPUアフィニティ未設定による性能劣化（典型的に15〜30%のスループット損失）。

**技術仕様**

| 項目 | 仕様 |
|---|---|
| 言語 | Python 3.10+ / C拡張（ctypes経由） |
| 外部依存 | **ゼロ**（`os`, `ctypes`, `threading` 標準ライブラリのみ） |
| 主要機能 | CPUアフィニティ固定 / スケジューラ優先度制御（`nice`/`ionice`） / コンテキストスイッチ数のリアルタイム計測 |
| OS対応 | Linux（`sched_setaffinity` syscall）、macOS（`pthread_setaffinity_np`）、Windows（`SetThreadAffinityMask`） |
| インタフェース | Python API + CLI（`clockwork run --pin-cores 0,1 -- python agent.py`） |

**ベンチマーク指標**

```
対象ワークロード：LLM推論4並列（CPU専用環境）
測定指標        ：スループット（tokens/sec）、コンテキストスイッチ回数/秒
目標改善値      ：スループット +20% 以上、コンテキストスイッチ数 -40% 以上
検証ツール      ：perf stat, /proc/self/status（voluntary/nonvoluntary_ctxt_switches）
再現可能な最小構成：4コアCPU、Python 3.10、標準ベンチスクリプトをリポジトリ同梱
```

**開発優先順位：① 最初に着手**
- 理由：aimesh-mcp の直接的な性能改善に繋がり、既存ユーザーへの即時価値提供が可能。ベンチマークが最も簡潔に再現できる。

**予算内訳（$3.00）**

| 用途 | 金額 |
|---|---|
| AI支援コード生成・レビュー用APIコスト | $1.50 |
| CI自動テスト（GitHub Actions 追加分）| $0.50 |
| PyPI公開・署名用ツール | $0.00（無料） |
| ドキュメント生成APIコスト | $1.00 |

---

### 2-2. `memflow-rebalancer`

**解決する課題**
- Python/C混在プロセスでのメモリ断片化・不要なデータコピーによるレイテンシ増大。大規模テンソル・バッファの受け渡し時に発生するGCプレッシャーとメモリ帯域の無駄遣い。

**技術仕様**

| 項目 | 仕様 |
|---|---|
| 言語 | Python 3.10+ / C（mmap・arena allocator実装） |
| 外部依存 | **ゼロ**（`mmap`, `ctypes`, `struct` 標準ライブラリのみ） |
| 主要機能 | スラブアロケータによるメモリプール管理 / ゼロコピー共有メモリバッファ（`mmap` + `memoryview`） / GC圧力モニタリング |
| OS対応 | Linux / macOS（POSIX `mmap`）、Windows（`CreateFileMapping`） |
| インタフェース | Python API（`memflow.Buffer`, `memflow.Pool`） |

**ベンチマーク指標**

```
対象ワークロード：1GB データを100回プロセス間転送
測定指標        ：転送レイテンシ（ms）、GC発動回数、RSS増加量（MB）
目標改善値      ：レイテンシ -25% 以上、GC発動回数 -50% 以上
検証ツール      ：tracemalloc, gc.get_count(), time.perf_counter()
```

**開発優先順位：② 第2弾**
- 理由：cpu-clockworkでCPU効率を確保した後、メモリ帯域がボトルネックになるケースを解消するための自然な次ステップ。

**予算内訳（$3.00）**

| 用途 | 金額 |
|---|---|
| AI支援C拡張コード生成コスト | $2.00 |
| ベンチマーク環境整備 | $0.50 |
| ドキュメント生成 | $0.50 |

---

### 2-3. `cache-sculptor`

**解決する課題**
- キャッシュ非効率なデータ構造（AoS: Array of Structures）・ランダムアクセスパターンによるL1/L2/L3キャッシュミス増大。AIモデルのウォームアップ・バッチ処理で顕著に発生。

**技術仕様**

| 項目 | 仕様 |
|---|---|
| 言語 | Python 3.10+ / C（キャッシュライン整列アロケータ） |
| 外部依存 | **ゼロ**（`ctypes`, `array`, `struct` のみ） |
| 主要機能 | SoA（Structure of Arrays）自動変換ヘルパー / キャッシュライン（64byte）アライン確保 / プリフェッチヒント挿入（`__builtin_prefetch`） / perf経由キャッシュミス率計測API |
| OS対応 | Linux（`perf_event_open` syscall）、macOS/Windows（ソフトウェアカウンタ代替） |
| インタフェース | Python API + 静的解析CLIツール（`sculptor analyze ./src`） |

**ベンチマーク指標**

```
対象ワークロード：10万要素の構造体配列へのシーケンシャル演算
測定指標        ：L1/L2 キャッシュミス率（%）、演算スループット（GFLOPS）
目標改善値      ：キャッシュミス率 -30% 以上、スループット +20% 以上
検証ツール      ：perf stat -e cache-misses,cache-references, valgrind --tool=cachegrind
```

**開発優先順位：③ 第3弾**

**予算内訳（$2.50）**

| 用途 | 金額 |
|---|---|
| AI支援コード生成コスト | $1.50 |
| ベンチマーク・ドキュメント | $1.00 |

---

### 2-4. `thermal-shepherd`

**解決する課題**
- 長時間AI推論・連続バッチ処理時のCPU温度上昇（サーマルスロットリング）による性能劣化と電力浪費。温度閾値を超えた後の事後対応では遅く、先行的な負荷制御が必要。

**技術仕様**

| 項目 | 仕様 |
|---|---|
| 言語 | Python 3.10+（デーモン） |
| 外部依存 | **ゼロ**（`/sys/class/thermal/`・`/proc/cpuinfo` 直読み） |
| 主要機能 | CPU温度・電力消費リアルタイムポーリング（100ms間隔） / `nice`/`cpulimit` 動的調整 / 温度しきい値プロファイル設定（TOML） / Prometheus形式メトリクスエクスポート（オプション） |
| OS対応 | Linux（`sysfs thermal`）、macOS（`powermetrics` ラッパー）、Windows（WMI代替） |
| インタフェース | systemdユニットファイル同梱デーモン + Python API + CLI（`shepherd status`） |

**ベンチマーク指標**

```
対象ワークロード：100%CPU負荷を30分継続（stress-ngで模擬）
測定指標        ：ピーク温度（℃）、スロットリング発動回数、平均消費電力（W）、実効スループット維持率（%）
目標改善値      ：スロットリング発動回数 -60% 以上、平均消費電力 -15% 以上、スループット維持率 +20%pt 以上
検証ツール      ：sensors（lm-sensors）, turbostat, stress-ng
```

**開発優先順位：④ 第4弾**

**予算内訳（$2.50）**

| 用途 | 金額 |
|---|---|
| AI支援コード生成コスト | $1.50 |
| systemdユニット設計・ドキュメント | $1.00 |

---

## 3. 自己資本形成ロードマップ（$1 → $100 → 自走ライン）

### Step 1：$0 → $10（目標：リリース後30日以内）

**着手製品：`cpu-clockwork`**

```
[ アクション ]
1. cpu-clockwork v0.1.0 を PyPI および GitHub にリリース
2. README に「20%スループット改善」ベンチマーク結果を掲載
3. GitHub Sponsors ページ開設（Tier: $1/$5/$20/月）
4. Open Collective プロジェクト作成・寄付リンクをREADMEに設置
5. Hacker News「Show HN」、Reddit r/Python・r/MachineLearning に投稿
6. aimesh-mcp の README に cpu-clockwork 連携デモを追記しクロスプロモーション

[ 収益目標内訳 ]
GitHub Sponsors  ：$3〜$5（初月）
Open Collective  ：$3〜$5（初月）
合計目標          ：$10
```

---

### Step 2：$10 → $100（目標：60〜90日以内）

**展開製品：`memflow-rebalancer`（第2弾）→ `cache-sculptor`（第3弾）**

```
[ アクション ]
1. memflow-rebalancer v0.1.0 リリース（cpu-clockwork 予算回収後に $3.00 投入）
2. cache-sculptor v0.1.0 リリース（$2.50 投入）
3. NLnet Foundation NGI Zero Core 助成金に申請
   - 申請テーマ：「依存ゼロ・省電力AI推論基盤ライブラリ群」
   - 申請額目安：€5,000〜€10,000
   - 申請URL：https://nlnet.nl/propose/
4. 3製品バンドルの「Optimization Suite」として企業向け受託チューニング $500/件で案内開始
5. Dev.to・Zenn に技