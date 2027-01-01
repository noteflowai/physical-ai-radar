<div align="center">

<a href="https://noteflowai.github.io/physical-ai-radar/ja/"><img src="assets/banner.ja.svg" width="100%" alt="Physical AI フロンティア・レーダー：Physical AI の最前線を、毎日 8 本、根拠つきで"></a>

# Physical AI フロンティア・レーダー

**Physical AI の最前線を毎日 8 本。8 つの軸に分類し、すべての主張に根拠タグを付け、「なぜ重要か」を中国語・英語・日本語で書きます。**

[![サイトを開く](https://img.shields.io/badge/%E3%82%B5%E3%82%A4%E3%83%88%E3%82%92%E9%96%8B%E3%81%8F-noteflowai.github.io-8b5cf6?style=for-the-badge&logo=github&logoColor=white)](https://noteflowai.github.io/physical-ai-radar/ja/)
[![購読](https://img.shields.io/badge/%E8%B3%BC%E8%AA%AD-Atom%20%C2%B7%20JSON%20Feed-f26522?style=for-the-badge&logo=rss&logoColor=white)](https://noteflowai.github.io/physical-ai-radar/radar/feed.ja.xml)
[![週間まとめ](https://img.shields.io/badge/%E9%80%B1%E9%96%93%E3%81%BE%E3%81%A8%E3%82%81-%E3%82%A2%E3%83%BC%E3%82%AB%E3%82%A4%E3%83%96-34d399?style=for-the-badge&logo=bookstack&logoColor=white)](radar/INDEX.md)

[![last radar](https://img.shields.io/github/last-commit/noteflowai/physical-ai-radar/main?path=radar%2Flatest.json&label=last%20radar&style=flat-square)](radar/INDEX.md)
[![published daily 07:40 SGT](https://img.shields.io/badge/published-daily%2007%3A40%20SGT-7300e5.svg?style=flat-square)](docs/automation.md)
[![CI](https://img.shields.io/github/actions/workflow/status/noteflowai/physical-ai-radar/ci.yml?branch=main&label=CI&style=flat-square)](https://github.com/noteflowai/physical-ai-radar/actions/workflows/ci.yml)
[![stdlib only](https://img.shields.io/badge/deps-Python%20stdlib%20only-3776ab?style=flat-square&logo=python&logoColor=white)](#ローカル実行)
[![code: MIT](https://img.shields.io/badge/code-MIT-blue.svg?style=flat-square)](LICENSE)
[![content: CC BY 4.0](https://img.shields.io/badge/content-CC%20BY%204.0-lightgrey.svg?style=flat-square)](LICENSE-CONTENT)

[中文](README.md) · [English](README.en.md) · **日本語**

</div>

<table>
<tr>
<td width="50%" valign="top">

**🔎 根拠が追跡可能で、単位が混ざらない**<br>
`[O]` 一次情報 · `[R]` 論文/プレプリント · `[M]` メディア/二次情報。ベンダーの自己報告と査読結果を混ぜません。

</td>
<td width="50%" valign="top">

**📏 検証できる数値のみ**<br>
成功率、遅延、Hz、パラメータ数、データ時間を原文の文脈ごと自動抽出。数値のない項目を「ブレイクスルー」として売りません。

</td>
</tr>
<tr>
<td width="50%" valign="top">

**🧭 前瞻的だが曖昧ではない**<br>
自己改善ループ、推論時計算、世界モデルによる評価、実行時安全、規制スケジュール、信頼性の経済性。必ず原典リンクを添えます。

</td>
<td width="50%" valign="top">

**🧪 依存ゼロで再現可能**<br>
Python 標準ライブラリのみ、図は手書き SVG。`python3 -m pairadar --offline` でどのマシンでも同じページを再現できます。

</td>
</tr>
</table>

<p align="center"><a href="https://noteflowai.github.io/physical-ai-radar/ja/"><img src="assets/showcase.ja.webp" width="100%" alt="ランディングページと当日の共有ポスター"></a><br><sub>ランディングページ（左）とワンクリックで作れる当日の共有ポスター（右） · 2026-09-26 撮影</sub></p>

> [!TIP]
> **共有する：** [サイト](https://noteflowai.github.io/physical-ai-radar/ja/)で「共有画像を作成」を押すと、QR コード付きの当日ポスターができます。X、LINE、WeChat にそのまま貼れます。「本日のダイジェストをコピー」で 8 本のタイトルとリンクをテキストにしてチャットへ。
>
> **購読：** [Atom（日本語）](https://noteflowai.github.io/physical-ai-radar/radar/feed.ja.xml) · [JSON Feed（英語）](https://noteflowai.github.io/physical-ai-radar/radar/feed.json)。フィードリーダーに URL を貼るだけで、各項目の軸・根拠区分・主要な数値が届きます。

<!-- RADAR:START -->
### 本日のレーダー · 2027-01-01

`生成時刻: 2026-12-31 23:40 UTC` ｜ `対象期間: 論文 2026-12-25 → 2027-01-01 · ブログ・報道 2026-12-02 → 2027-01-01 · 30 日以内の重複なし (UTC)`

| # | 項目 · 主要数値 |
| :-: | --- |
| 01<br>🔵&nbsp;`R` | **[WeaveWAM: Weaving Public Human and Robotic Data into a Causal World Action Model](https://arxiv.org/abs/2612.48085)**<br>`96.37%`&nbsp; `28.53%`&nbsp; `31.48%`<br><sub>シミュレーションと評価 · arXiv 2612.48085 · 2026‑12‑30</sub> |
| 02<br>🔵&nbsp;`R` | **[AnthroVLA: Towards Human-Like Whole-Body Intelligence](https://arxiv.org/abs/2612.49157)**<br>`50,000 hours`&nbsp; `4,000 hours`&nbsp; `82.5%`<br><sub>データエンジン · arXiv 2612.49157 · 2026‑12‑30</sub> |
| 03<br>🔵&nbsp;`R` | **[TOWER: A Physically Grounded Benchmark for Contact-Rich, Long-Horizon Bimanual Manipulation](https://arxiv.org/abs/2612.47800)**<br>`11.9%`&nbsp; `77.5%`<br><sub>シミュレーションと評価 · arXiv 2612.47800 · 2026‑12‑30</sub> |
| 04<br>🟢&nbsp;`O` | **[agibot-world model on Hugging Face: EgoCraft-4B-Robocasa365-SFT](https://huggingface.co/agibot-world/EgoCraft-4B-Robocasa365-SFT)**<br><sub>基盤モデル · Hugging Face official models · 2026‑12‑31</sub> |
| 05<br>🟢&nbsp;`O` | **[limxdynamics dataset on Hugging Face: tron2-candy (+5 more)](https://huggingface.co/datasets/limxdynamics/tron2-candy)**<br>`5,156 episodes`&nbsp; `19.3 hours`&nbsp; `30 fps`<br><sub>データエンジン · Hugging Face official datasets · 2026‑12‑02</sub> |
| 06<br>🟢&nbsp;`O` | **[AGIBOT and Chimelong Ring In 2027 with Robot-Themed Fireworks and a 600-Drone Show over Hengqin](https://www.agibot.com/news/newsroom/agibot-and-chimelong-ring-in-2027-with-robot-the-2tjbde)**<br><sub>ハードウェアとサプライチェーン · AgiBot News · 2026‑12‑31</sub> |
| 07<br>🟢&nbsp;`O` | **[BoosterRobotics repository on GitHub: BoosterRobotics](https://github.com/BoosterRobotics/BoosterRobotics)**<br><sub>ハードウェアとサプライチェーン · GitHub official accounts · 2026‑12‑30</sub> |
| 08<br>🟡&nbsp;`M` | **[Why Analog Fuel Metering Still Matters in Autonomous Vehicle Engineering](https://roboticsandautomationnews.com/2026/12/30/why-analog-fuel-metering-still-matters-in-autonomous-vehicle-engineering/109547/)**<br><sub>エッジとリアルタイム · Robotics & Automation News · 2026‑12‑30</sub> |

🟢 `O` 公式一次 · 🔵 `R` 論文 · 🟡 `M` 報道

<details><summary><b>重要な理由</b> · 01–08</summary>

1. **WeaveWAM** — `AI 下書き` 世界行動モデルの学習が遠隔操作データだけでは足りないなら、公開された人間・ハンドヘルド・ロボット動画の併用が候補になるが、自己報告の実機値 90.0% / 80.0% は原文で試験条件を確かめてから参考にしたい。
2. **AnthroVLA** — `AI 下書き` ヒューマノイドの移動操作は成功率だけで合否を決めず、動きのぎくしゃく、アクションチャンク間の停止、歩行中の軌道ずれも確認したい。平均成功率 82.5% は著者の自己報告である。
3. **TOWER** — `AI 下書き` 長期の両腕操作を評価するなら、最終結果に加えて部分達成度も記録したい。著者は、隠れていた 11.9%～77.5% の部分達成が明らかになったと報告している。
4. **agibot-world model on Hugging Face** — `AI 下書き` RoboCasa 関連の VLA 実験では確認候補に入るが、ページにあるのはタグ情報が中心のため、性能・学習内容・対応機体を確かめてから計画に組み込みたい。
5. **limxdynamics dataset on Hugging Face** — `AI 下書き` 色指定の受け渡しを扱うデータパイプラインの試行には使える候補だが、tron2-candy は対象タスクが狭いため、他の機体や作業への流用は小規模検証を先に行いたい。
6. **AGIBOT and Chimelong Ring In 2027 with Robot-Themed Fireworks and a 600-Dro…** — `AI 下書き` 年越しイベントの公式告知として扱うのが妥当で、掲載部分には信頼性・価格・納入のデータがなく、機種選定や調達の判断材料にはしにくい。
7. **BoosterRobotics repository on GitHub** — `AI 下書き` Booster のヒューマノイドを検討するなら SDK、T2 の操作、動作学習を調べる入口になる。コードの充実度とライセンスはリポジトリ内で確認したい。
8. **Why Analog Fuel Metering Still Matters in Autonomous Vehicle Engineering** — `AI 下書き` 自律プラットフォームのリアルタイム検証はソフトの制御ループで終わらせず、高地や長時間稼働でも燃料供給が追従するかまで確認したい。業界メディアの主張なので別途裏付けが必要だ。

</details>

**[本日のレーダー ›](radar/daily/2027-01-01.ja.md)** · [週間まとめ ›](radar/weekly/2026-W53.ja.md) · [アーカイブ ›](radar/INDEX.md)

<img src="assets/cadence.ja.svg" width="100%" alt="日次ペース（各回の採択件数）">
<img src="assets/evidence-mix.ja.svg" width="100%" alt="出典構成">
<!-- RADAR:END -->

## よくある情報源との違い

| | **このレーダー** | よくある情報源 |
| --- | --- | --- |
| **更⁠新** | 毎日 07:40 Asia/Singapore、自動 | ニュースレターは週次か不定期 · awesome リストは貢献次第 · arXiv は毎日 |
| **範⁠囲** | 論文 + 公式 + 報道、8 つの軸 | ニュースレターは編集者の選定 · awesome はテーマ別に蓄積 · arXiv は論文のみ全件 |
| **根⁠拠** | 全項目に `O` / `R` / `M` | 通常なし |
| **数⁠値** | 自動抽出、原文の文脈つき | 著者次第、または自分で読む |
| **言⁠語** | 中国語・英語・日本語をそれぞれ書き下ろし | 通常は英語のみ |
| **形⁠式** | Atom × 3 · JSON Feed · `latest.json` | メール · Markdown · arXiv の RSS / API |
| **再⁠現** | ルールと重みはすべてリポジトリに、オフラインで再実行可 | 公開されることは少ない |

ニュースレターの論評や arXiv の網羅性の代わりではありません。朝いちばんに開く 1 ページです。

## 8つの軸

| 軸 | 追跡対象 → 独立させる理由 |
| --- | --- |
| **基盤モデル（VLA / WAM）** | 視覚言語行動モデル、世界行動モデル、公開重み<br>→ 下流タスクの出発点と機体横断の転移可否を決める |
| **データエンジン** | 遠隔操作、一人称人間動画、精査、スケーリング<br>→ 新規タスクあたりのデータコストを決める |
| **学習と自己改善** | RL 事後学習、advantage conditioning、機群規模の循環<br>→ 配備後も方策が強くなれるかを決める |
| **シミュレーションと評価** | sim2real、real-to-sim、閉ループ成功率、評価基盤<br>→ オフライン指標は閉ループ成功率ではない |
| **エッジとリアルタイム** | オンデバイス推論、量子化、非同期推論、制御周期<br>→ 実時間予算を超えるモデルは制御ループに入れない |
| **安全・権限・規制** | セーフティフィルタ、CBF、ISO と規制日程<br>→ 認証の空白期間では、安全は証明書でなく設計に依存する |
| **システムとオーケストレーション** | 長期タスク、オーケストレーター、記憶、方策ルーティング<br>→ 運用対象が単一モデルから能力境界の集合になる |
| **ハードウェアとサプライチェーン** | ヒューマノイド、アクチュエータ、触覚、BOM と生産ライン<br>→ コスト曲線と納入ペースの実際の律速 |

## 読み方

1. **主張より先に根拠タグを見る**。`[R]` の数値は著者の自己報告、`[M]` の出荷台数は媒体間で食い違うことが多く、`[O]` でも「プラットフォーム提供可能」と「顧客が導入済み」は別物です。
2. **形容詞より数値**。各項目は成功率・遅延・データ量を伴うことを目標にしています。数値がなければ、その項目はまだ物語の段階です。
3. **規制は日付で読む**。標準と規制の項目は発効日や段階日を明記し、プロジェクト計画にそのまま転記できます。

## 持ち出す：購読とデータ

すべて GitHub Pages 上の静的ファイルです。アカウントもキーも不要です。

| 用途 | 場所 |
| --- | --- |
| フィードリーダー | [日本語 Atom](https://noteflowai.github.io/physical-ai-radar/radar/feed.ja.xml) · [英語 Atom](https://noteflowai.github.io/physical-ai-radar/radar/feed.xml) · [中国語 Atom](https://noteflowai.github.io/physical-ai-radar/radar/feed.zh.xml) |
| プログラムから当日分 | [`radar/latest.json`](https://noteflowai.github.io/physical-ai-radar/radar/latest.json)：項目ごとの軸・根拠・スコア・数値 |
| JSON Feed | [`radar/feed.json`](https://noteflowai.github.io/physical-ai-radar/radar/feed.json) |
| Slack / Discord / Teams | 上の Atom を購読した RSS ボットで配信できます |

```bash
R=https://noteflowai.github.io/physical-ai-radar/radar
# 本日の 8 本：根拠タグ・軸・タイトル
curl -s $R/latest.json | jq -r '.picked[] | "[\(.evidence)] \(.lane)\t\(.title)"'
# 検証できる数値つきの項目だけ
curl -s $R/latest.json | jq -r '.picked[] | select(.numbers | length > 0) | "\(.numbers | join(", "))\t\(.title)"'
# 直近 10 本（JSON Feed 1.1）
curl -s $R/feed.json | jq -r '.items[:10][] | "\(.date_published[:10])  \(.title)  \(.url)"'
```

コンテンツは [CC BY 4.0](LICENSE-CONTENT) です。転載、ダイジェスト作成、自分のエージェントへの入力も、出典を明記し元の項目にリンクすれば自由です。

## 自動更新の仕組み

```mermaid
flowchart LR
  F["fetch<br/>arXiv + 公式・報道 10 ソース"] --> D["distill<br/>関連性ゲート · 8 軸に分類<br/>数値抽出 · 説明可能なスコア · 上限"]
  D --> R["render<br/>三言語の日報 · README · アーカイブ"]
  D --> S["site<br/>ランディング · 共有ポスター · QR"]
  D --> E["feeds<br/>Atom × 3 · JSON Feed · 週報"]
  R --> C["commit<br/>変更時のみ main へ push"]
  S --> C
  E --> C
  C -. "毎晩" .-> A["エージェントが三言語の解説を起草<br/>別モデルが査読 · テスト合格で統合"]
```

`scripts/publish_daily.sh` は毎日シンガポール時間 07:40（前日 23:40 UTC / 08:40 JST）に、その地域の日付で朝刊を公開します。arXiv の通常の当日公告より早い締切です。21:30 の統合夜間バッチで最新情報の再収集とレーダー分析を行い、本リポジトリと WordPress プラグインを含む専門分野の異なる 5 プロジェクトの機能を開発します。各リポジトリは 1 日に最大 1 つの機能を完成させ、必要に応じてレビュー済みの GPU 実験を実行します。翌 02:30 に未完了の処理を再開します。詳しくは[毎日の機能開発](docs/daily-features.md)を参照してください。

<details>
<summary>各ステップの詳細</summary>

```
scripts/publish_daily.sh（メンテナーのマシン上の cron、07:40 Asia/Singapore / 08:40 JST）
  └─ fetch    arXiv API（cs.RO の6クエリ、API が応答しない日はカテゴリ RSS）+ 公式・報道の Atom/RSS（AWS / NVIDIA / DeepMind / HF / TRI / IEEE / The Robot Report / 雷峰网 / MONOist（日本語。2026-11-17 から停止：robots.txt の応答を規則として読み取れないため））
  └─ distill  関連性ゲート → 8軸に分類 → 定量指標を抽出 → 説明可能なスコア → 軸・ソース・根拠区分ごとの上限で選抜
  └─ charts   手書き SVG：軸分布 / 日次推移 / 根拠構成 / README バナー
  └─ render   三言語の日報 + 3つの README へ注入 + アーカイブ索引と latest.json を更新
  └─ feeds    radar/feed.json（JSON Feed 1.1）+ 各言語の Atom + 今週のまとめ（radar/weekly/）
  └─ site     ランディングページ index.html · en/ · ja/（ダークテーマ、レーダー図、共有ポスターと QR コード）
  └─ commit   変更があるときのみコミットして main に push
```

</details>

## ローカル実行

```bash
git clone https://github.com/noteflowai/physical-ai-radar.git
cd physical-ai-radar

python3 -m pairadar --offline --out /tmp/radar   # 通信なし・別の場所へ出力し、リポジトリは変更しない
python3 -m pairadar --offline                   # 通信なし・日報と README をその場で書き換える
python3 -m pairadar                             # 当日の新規項目を取得
python3 -m unittest discover -s tests           # テスト
```

pip install も仮想環境も不要。Python 3.10 以上で動きます。

`--out` を付けない実行は、三つの README のレーダー区画・`radar/`・`assets/` を
**その場で書き換えます**（日次ジョブの動作そのものです）。まず内容を確認したい
場合は `--out` を使ってください。どちらの場合も実行ログはリポジトリから読むため、
30 日以内の重複除外はそのまま機能します。

<details>
<summary>ディレクトリ構成</summary>

```
data/        sources.json（出典と重み）· taxonomy.json（軸とシグナル）
             glossary.json（三言語 UI と用語）· baseline.json（キュレーション基準）
pairadar/    fetch / distill / charts / banner / render / site / qr / cli —— すべて標準ライブラリ
radar/       daily/YYYY-MM-DD.{zh,en,ja}.md · INDEX.md · latest.json · history.json
assets/      自動生成の SVG 図と README バナー · site.css · site.js · 共有カード og.*.png
             · showcase.*.webp（README 用のサイトとポスターのスクリーンショット、手動で撮影）
docs/        METHODOLOGY.md（方法論・翻訳方針・既知の限界）
```

</details>

## 既知の限界（先に明示します）

- 要約は**抽出型**です。英語原文の抜粋は引用として示し、機械翻訳しません。その上の分析層は**言語ごとに執筆**し、逐語訳は行いません。多くの日はエージェントが下書きし、各行に下書きであることを明記し、記載する数値はその日の公開パージに既に存在するものに限ります。下書きがない言語は軸ごとのテンプレートが補い、注記は付きません。[下書きの査読と主張できないこと](docs/METHODOLOGY.md)。
- 図は**言語ごとに作成**し、ラベルもその言語で記します。SVG テキストなのでグリフは読者のブラウザが描画し、フォントの同梱はありません。長い名称には `data/taxonomy.json` に短缮形を用意し、それでも入らない場合のみ切り詰めます。現在切り詰めされたラベルがないことはテストで担保しています。
- 軸の判定は**キーワード一致**（部分文字列ではなく語単位）であり、分類モデルではありません。汎用ブログの項目は Physical AI のアンカー語（robot、humanoid、VLA、world model など）も含む必要があり、軸には少なくとも1件の一致が必要で、`python3 -m pairadar.lanes` は単一のキーワードで決まった項目（`thin`）や次点と近い項目（`ambiguous`）を示します。誤った軸は**見つけられます**が、防がれてはいません。

## 意図した選択（限界ではありません）

これらは「修正」しません。残りを検証可能にしているのは、この選択そのものです。

- ランキングは**説明可能な重み付き和**であり、学習された関連度ではありません。重みは `data/` にあり、フォークして調整できます。エージェントは新しい重みをプルリクエストとして提案できますが、読めないモデルに置き換えることはできません。
- 出典は公開された機械可読エンドポイントに限定し、本文のスクレイピングや有料壁の回避は行いません。これは約束ではなく**強制**です。下書きと査読のエージェントは `read`・`grep`・`glob` のみを宣言し、シェルもネットワークも持たないため、パイプラインが既に取得・公開したものの上でしか推論できません。その状態はテストで担保しています。
- 唯一の限定的な例外は `page_watch` です。フィードをまったく持たない一次の公式ソース（Figure、1X、Physical Intelligence、Unitree、および `standards_watch` の規格ページ）だけをページとして読み、それもループバックアドレス上のセルフホスト Firecrawl（`127.0.0.1`・`localhost`・`::1`、それ以外のエンドポイントは拒否）経由に限ります。robots.txt を守り、新しく掲載された記事か変更のあったページだけが項目となり、フィードと同じ関連性ゲート・根拠タグ・上限を通ります。ローカルの Firecrawl が動いていなければこの経路はスキップされ、`unavailable` として記録されます。個別ページが読めない場合はそのページの失敗（`page_failed`）として記録し、source repair には回しません。実運用の実行では 1 日 1 件の鮮度記録（`pairadar-page-watch-v1`）を書き、1 ページ以上読めたときだけ `ok`、すべて失敗なら `all-failed`、実行自体のエラーは `error` です。詳細は METHODOLOGY を参照してください。arXiv と各フィードの読み方は変わりません。

## 関連プロジェクト

レーダーは最前線の主張を追跡します。[**Robot Reel**](https://huggingface.co/spaces/glayguo/robot-reel) はその先を担い、主張の一部を検証できる記録に変えます。

レーダーで見つけて、ツールで試す：[Robot Reel](https://github.com/noteflowai/robot-reel) はロボットデータセットを再生 · [EvalArc](https://github.com/noteflowai/evalarc) は評価結果を比較 · [Skills Anywhere](https://github.com/noteflowai/dsh-skills-anywhere) はエージェントスキルを確認して読み込みます。

- [SmolVLA Stress Lab](https://noteflowai.github.io/robot-reel/stress/) — 同一タスクを参照照明・減光・カメラ移動の三条件で回した 30 回の実クローズドループ実行（NVIDIA L40S / CUDA 推論）。対応シード、信頼区間、適用アクション、推論時間を個別に記録
- [Butterfly Lab](https://noteflowai.github.io/robot-reel/chaos/) — 0.05° ずつ異なる初期角の Newton 世界 12 個。軌跡は 3D の時間彫刻になります
- [対応結果データセット](https://huggingface.co/datasets/glayguo/robot-reel-paired-outcomes) — 記録された結果を機械可読な形で

「エッジとリアルタイム性」「シミュレーションと評価」レーンの項目には、あちらで実際に開いて確認できる対照実験がある場合が多いです。

**開示**：両プロジェクトは同じ著者が維持しています。そのためキュレーション基準（`data/baseline.json`）に自分たちの成果物は入れておらず、これらのリンクはここにのみ置いています。

## 貢献

PR を歓迎します：機械可読な新規出典、根拠タグの修正、基準項目の追加、三言語表現の改善。まず [CONTRIBUTING.md](CONTRIBUTING.md) と [docs/METHODOLOGY.md](docs/METHODOLOGY.md) をご覧ください。

## ライセンス

- コード：[MIT](LICENSE)
- コンテンツ（キュレーション文と生成ページ）：[CC BY 4.0](LICENSE-CONTENT)


<div align="center">

**役に立ったら ⭐ Star を。明朝 07:40 Asia/Singapore にまた。** 今日のレーダーを共有： [サイト](https://noteflowai.github.io/physical-ai-radar/ja/) ·
[X に投稿](https://twitter.com/intent/tweet?text=Physical%20AI%20%E3%83%95%E3%83%AD%E3%83%B3%E3%83%86%E3%82%A3%E3%82%A2%E3%83%BB%E3%83%AC%E3%83%BC%E3%83%80%E3%83%BC%EF%BC%9A%E6%AF%8E%E6%97%A5%208%20%E6%9C%AC%E3%80%81%E6%A0%B9%E6%8B%A0%E3%81%A4%E3%81%8D&url=https%3A%2F%2Fgithub.com%2Fnoteflowai%2Fphysical-ai-radar) ·
[LINE で送る](https://social-plugins.line.me/lineit/share?url=https%3A%2F%2Fgithub.com%2Fnoteflowai%2Fphysical-ai-radar)

</div>

---

*本リポジトリは技術観察であり、投資助言・製品保証・安全認証の結論ではありません。論文およびベンダーの主張は自己報告として扱い、引用前に原典を確認してください。*


プロジェクトのリリースと機能更新: [Updates](https://noteflowai.github.io/physical-ai-radar/updates/) · [RSS](https://noteflowai.github.io/physical-ai-radar/updates/feed.xml).
