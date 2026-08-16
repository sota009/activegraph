# 倒木 × 電線接触 — 複数オーソリティの復旧シナリオ

ActiveGraph の authority は「1つのランタイムが自動承認してよい危険度の天井」。
frame はテナントを隔離するが、またがない。承認者は `approved_by` の文字列1つ。
**足りないのは「独立した権限主体が複数いて、その境界をまたぐ要求そのものをイベントとして残す」層。**

このファイルがデモの中身である。コードはこれを再現する手段にすぎない。
数値は架空で、もっともらしさ以上の精密さは持たない。

検証環境: ActiveGraph 1.10.0。オブジェクト型名 `org_authority` は
v1.9 の `Runtime.authority_ceiling`（天井）と対比するための主体側の語彙。

---

## 登場する権限主体

3組織。中央のオーケストレータはいない。それぞれ独立した behavior として
グラフの変化に反応するだけ。

| id | 役割 | このシナリオで承認できること |
|---|---|---|
| `city` | 市（道路管理者） | 公道上の作業、通行止め、電線接触クラスの de-energize |
| `utility` | 電力会社 | 自社設備の送電操作。市のグラフへは直接書けない |
| `contractor` | 復旧業者 | 倒木除去。通電中は着手しない |

`org_authority` オブジェクトが、自分が承認できるオブジェクト型と事象クラスの
ポリシーを持つ。境界判定はノードではなくエッジ（`relation_behavior`）に置く。

---

## 事象クラスとポリシー

事象クラス: `tree_on_wire_contact`
（倒木が電線に接触し、交差点が通行不可）

要求: 当該区間の `de-energize`（送電停止）

| 実行 | 市のポリシー | 境界の動き |
|---|---|---|
| ベースライン | この事象クラスの de-energize は事前承認なし | ポリシー外 → `ctx.propose_object`。`cross_authority_request` は pending |
| fork | この事象クラスの de-energize は事前承認済み | ポリシー命中 → `graph.add_object` で即実行。同じ request は `auto_resolved` |

`cross_authority_request` は**両方の実行に存在する**。消えるのはオブジェクトではなく、
解決のルート（人間の当直 vs 事前承認ポリシー）だけである。

---

## 時刻の載せ方

イベントの `timestamp` は使わない。`Runtime.fork` は親の `Clock` をコピーしない。

すべてのドメインオブジェクトは `t_plus_seconds`（通報受理を 0 とする整数秒）を持つ。
出力層だけが差を計算する。手計算した「37分」を結果として埋め込まない。

当直の応答遅延は fixture の1項目である。

```
duty_officer_delay_seconds = 2220   # 37分。pending のときだけ踏む
```

fork 側は pending にならないので、この値を読まない。遅延が消えるのは
「fork がこの fixture を踏まない」ことの帰結であって、差を書き込んだ結果ではない。

作業そのものの所要（送電停止、派遣、除去、確認）も fixture。両実行で同じ。

| キー | 秒 | 意味 |
|---|---|---|
| `source_lag_seconds` | 0 | 通報受理 |
| `observation_lag_seconds` | 60 | 観測確定（T+00:01） |
| `task_lag_seconds` | 120 | de-energize 要求 / task 生成（T+00:02） |
| `duty_officer_delay_seconds` | 2220 | 承認待ち。pending のときだけ加算 |
| `deenergize_work_seconds` | 120 | 承認後〜送電停止 |
| `crew_dispatch_seconds` | 180 | 送電停止後〜クルー派遣 |
| `removal_work_seconds` | 4440 | 派遣後〜除去完了（74分） |
| `reopen_confirm_seconds` | 420 | 除去後〜通行回復確認（7分） |

---

## ベースライン（親）

```
t=0      city.observer         通報を受理 → source
                               kind=citizen_report
                               「Oak St と 3rd の交差点、倒木、電線に接触、通行不可」

t=60     city.observer         観測を確定 → observation
                               category=fact, 事象クラス=tree_on_wire_contact
                               source を grounds

t=120    utility.dispatcher    当該区間の de-energize を要求 → task
                               title は送電停止。observation を produces
                               ※ この object.created が fork 地点（inclusive）

         （境界 behavior が再発火する）
         utility → city の cross_authority_request を生成
         ポリシー外 → ctx.propose_object
         request.status = pending
         ここで停止。電力会社は市のグラフに action を直接書けない

t=2340   city（人間の当直）     承認
                               runtime.approve(..., approved_by="city.duty_officer")
                               request.status = granted
                               待ち時間 = 2340 - 120 = duty_officer_delay_seconds

t=2460   utility.dispatcher    de-energize 実行 → action
                               kind=de-energize, status=done

t=2640   contractor.crew       クルー派遣 → action
                               kind=dispatch

t=7080   contractor.crew       除去完了、写真 → artifact
                               kind=photo

t=7500   city.observer         通行回復を確認 → evaluation
                               judgment=road_reopened
```

復旧確認の `t_plus_seconds` は 7500。これが親の総復旧時間である。

---

## fork

地点: `t=120` の **task の `object.created`**。inclusive。

変更は1点だけ。市の `org_authority` ポリシーに
「事象クラス `tree_on_wire_contact` の de-energize は事前承認済み」を足す。

1.10.0 で確認した再発火（`_requeue_unfired`）:

- `at_event` 自身を購読する behavior は **再発火する**
  （その `behavior.started` はカットより後なので、コピーされない）
- カットより前に `behavior.started` が残っているイベントは再発火しない
- `approval.proposed` は task の次なので、fork に pending は引き継がれない

したがって境界 behavior は Diligence と同じ分岐を、fork 上でやり直す。

```
ポリシー命中 → graph.add_object で即実行、request は auto_resolved
ポリシー外   → ctx.propose_object（親の挙動）
```

fork 側の続き（作業 fixture は同じ。当直遅延は踏まない）:

```
t=120    境界が再発火。request.status = auto_resolved
t=240    utility.dispatcher    de-energize 実行 → action
t=420    contractor.crew       クルー派遣 → action
t=4860   contractor.crew       除去完了 → artifact
t=5280   city.observer         通行回復を確認 → evaluation
```

fork の総復旧時間は 5280。差 `7500 - 5280` は出力層がログ上の
`t_plus_seconds` から引く。シナリオに「37分早まった」と結果として書かない。
（上の fork 側時刻は、fixture を適用したときの形を人間が追うための展開であり、
デモ出力にコピーする数字ではない。）

---

## オブジェクト対応

Core 7（activegraph-packs の語彙。ランタイムはベース型を持たない）:

| オブジェクト | 型 | 残すもの |
|---|---|---|
| 通報 | `source` | kind, content, `t_plus_seconds` |
| 観測 | `observation` | text, 事象クラス, `t_plus_seconds` |
| 送電停止の要求 | `task` | title, status, `t_plus_seconds` |
| 送電停止 / 派遣 | `action` | kind, status, `t_plus_seconds` |
| 除去写真 | `artifact` | kind, `t_plus_seconds` |
| 通行回復 | `evaluation` | judgment, subject, `t_plus_seconds` |

このデモのために足す型（2つのみ）:

| 型 | 残すもの |
|---|---|
| `org_authority` | id (`city` / `utility` / `contractor`)、承認できる型、事象クラスのポリシー |
| `cross_authority_request` | from, to, 何を求めるか、どのポリシーで判定したか、`status`（pending / granted / auto_resolved）、`t_plus_seconds`、解決時刻 |

`memory_candidate` は使わない。

関係の目安（境界ロジックはエッジの behavior に置く）:

- `source -[:grounds]-> observation`
- `observation -[:produces]-> task`
- `task -[:requests]-> cross_authority_request`
- `cross_authority_request -[:addressed_to]-> org_authority`（city）
- `action -[:executes]-> task`
- `evaluation -[:evaluates]-> observation`（通行が回復した対象）

---

## 出力がログから導くもの

タイムライン: 誰が・どの `t_plus_seconds` で・何をしたか。
pending で止まった箇所と、その待ち（解決時刻 − 要求時刻）を明示する。

fork diff: 親にだけあるイベント、fork にだけあるイベント、
同じ `cross_authority_request` の status の違い。
最後の1行は両実行の evaluation の `t_plus_seconds` の差。
