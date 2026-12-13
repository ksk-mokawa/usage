# usage

Claude / Codex / Gemini (agy) / Grok の利用枠を 1 コマンドでまとめて取得し、ターミナルに表示する CLI です。
消費率のバー、リセット時刻、そして「いまどのモデルを使うのがよいか」の判定（おすすめ／注意／非推奨）を出します。
`--json` で同じ内容を機械可読な形で出力できるので、エージェントがモデルを振り分ける判断材料にも使えます。

```
AI 利用枠  2026-12-13 08:36 時点
█ 消費済み  ░ 残り  ┃ 期間の経過位置（█ が ┃ を越えていたら使うペースが速い）

Claude
  週間（全モデル）  ████████████░░░░░░░░┃░░░   50.6% 使用  残り  49.4%  ↻ 12/14(月) 10:00  あと1日1時間
  週間（Fable）     ████████████████████┃██░   95.3% 使用  残り   4.7%  ↻ 12/14(月) 10:00  あと1日1時間

Codex
  週間              ██░┃░░░░░░░░░░░░░░░░░░░░    7.0% 使用  残り  93.0%  ↻ 12/19(土) 11:04  あと6日2時間

おすすめ判定（上にあるものほど優先）
  ✓ おすすめ  Codex                 週間は 7% 使用で余裕あり
  ✓ おすすめ  Claude（Fable 以外）  週間（全モデル）は 51% 使用で余裕あり
  ✗ 非推奨    Claude（Fable）       週間（Fable）が枯渇間近・95% 使用（12/14(月) 10:00 にリセット）
```

## 必要なもの

- macOS と Python 3（標準ライブラリだけで動きます。追加のパッケージは不要です）
- 見たいサービスの CLI にログイン済みであること
  - Claude: Claude Code（キーチェーンの `Claude Code-credentials` を読みます）
  - Codex: `codex`
  - Gemini: `agy`（Antigravity CLI）v1.5.22 以降
  - Grok: `grok`

ログインしていないサービスがあっても、そのサービスだけが「取得できません」になり、ほかは表示されます。

## インストール

PATH の通ったディレクトリに `usage` を置くだけです。

```bash
cp usage ~/.local/bin/usage    # または: ln -s "$PWD/usage" ~/.local/bin/usage
usage --version
```

## 使い方

```bash
usage                 # 4 サービスすべて
usage codex grok      # 指定したサービスだけ（claude / codex / gemini / grok）
usage --json          # JSON で出力
usage --no-cache      # キャッシュを使わず、いま取り直す
usage --cache-ttl 60  # キャッシュの有効時間を秒で指定（既定 300）
usage --timeout 30    # サービスごとの待ち時間を秒で指定（既定 20）
usage --no-color      # 色を付けない（パイプ時と NO_COLOR 指定時は自動で無色）
```

終了コードは、指定したサービスがすべて取得に失敗したときだけ 1 で、それ以外は 0 です。

## 表示の読み方

- バーは 4 サービスとも「消費率」です（Gemini は元データが「残り」なので反転しています）。
- 色は消費率 75% 以上で黄、90% 以上で赤です。
- `┃` は期間がどこまで経過したかの位置です。バーがこれを越えていれば、使うペースが速いと読めます。
- リセット時刻はそのマシンのローカル時刻です。

## おすすめ判定

判定の単位は「利用枠を共有するモデルのまとまり」です。モデルにかかる枠のうち、いちばん厳しいものがそのモデルの判定になります。

| 判定 | 条件 |
|---|---|
| `avoid`（非推奨） | 消費率 90% 以上、上限到達、Codex の利用制限・支出制限、利用枠の取得失敗 |
| `caution`（注意） | 消費率 75% 以上、または 50% 以上使っていて期間の経過より速く減っている |
| `recommended`（おすすめ） | 上記以外 |

しきい値は `usage` 冒頭の定数（`WARN`、`CRIT`、`PACE_MIN_USED`）で変えられます。

## `--json` の構造

```json
{
  "schema": 1,
  "generated_at": "2026-12-13T08:14:44+07:00",
  "recommended": ["codex", "claude"],
  "caution": ["gemini"],
  "avoid": ["claude:fable", "grok"],
  "models": [
    {
      "id": "claude",
      "service": "claude",
      "name": "Claude（Fable 以外）",
      "scope": null,
      "excludes": ["Fable"],
      "status": "recommended",
      "reason": "週間（全モデル）は 50% 使用で余裕あり",
      "used_percent": 50.4,
      "remaining_percent": 49.6,
      "limiting_window": "週間（全モデル）",
      "resets_at": "2026-12-14T10:00:00+07:00",
      "resets_in_seconds": 92600,
      "fetched_at": 1797124443
    }
  ],
  "services": []
}
```

- `id` は枠のまとまりの名前で、モデル名そのものではありません。いま出る id は `claude`、`claude:fable`、`codex`、`gemini`、`grok` です。
- `claude` は、別枠を持つモデル（`excludes` に入るもの。いまは Fable）を含みません。
- `models` と `recommended` の並び順が優先順位です。判定の軽い順、同じ判定の中では残りが多い順に並びます。
- 取得に失敗したサービスは、id がサービス名の 1 件だけになり、`avoid` で `reason` に失敗内容が入ります。
- `services` には、サービスごとの枠の生データ（`rows`）と、キャッシュを使ったかどうか（`cached`）が入ります。

## キャッシュ

- 取得結果を `~/.cache/usage/services.json`（権限 600）に保存し、既定で 5 分間使い回します。
- 保存するのは利用枠の数値だけで、認証トークンは含みません。
- 5 分以内でも、枠のリセット時刻を過ぎたら取り直します。
- 取得失敗は最長 60 秒だけ使い回します。ログインし直した直後に古い失敗が出たら `usage --no-cache` で取り直せます。

## 各サービスの取得方法

| サービス | 取得方法 |
|---|---|
| Claude | キーチェーンの OAuth トークンで `api.anthropic.com/api/oauth/usage` を呼ぶ |
| Codex | `codex app-server` に `account/rateLimits/read` を送る |
| Gemini | `agy usage --json`（自動更新を止め、一時ディレクトリで実行）。「Claude and GPT」の枠は使わないので出しません |
| Grok | 公式の `grok usage --json` を先に試し、対応していないビルドでは xAI の課金 API を呼ぶ |

## 既知の注意点

- **SSH 越しで Claude / Gemini が取れない**: ログインキーチェーンが開けないためです。その SSH セッションで `security unlock-keychain ~/Library/Keychains/login.keychain-db` を実行すると取れるようになります。
- **Grok**: 統合版（2.x、Cursor アカウントでログイン）は公式コマンドで取れます。旧来の 1.x は xAI のトークンで課金 API を呼びますが、このトークンは約 6 時間で切れるので、切れたら `grok` を起動して更新してください。
- **プラン名は表示しません**: Gemini のプランを `agy` から取る手段がないため、4 サービスとも出さないことにしています。

## 秘密情報の扱い

認証トークンは HTTP ヘッダーにだけ使い、画面・ログ・コマンドライン引数・キャッシュには出しません。
HTTP エラー時も応答本文は表示せず、状態コードだけを伝えます。

## テスト

通信なしで、キャッシュの境界条件とおすすめ判定を確かめます。

```bash
python3 tests/test_usage.py
```
