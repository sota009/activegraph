# オーソリティが複数の組織にまたがるとき、エージェントの承認履歴と反実仮想は誰が持つのか

ActiveGraph の authority は「1つのランタイムが自動承認してよい危険度の天井」。frame はテナントを隔離するが、またがない。承認者は `approved_by` の文字列1つ。**足りないのは「独立した権限主体が複数いて、その境界をまたぐ要求そのものをイベントとして残す」層。**

`org_authority` は v1.9 の天井ではなく、その主体側である。

## 実行

```bash
pip install -e .
python demo.py
```

API キー不要。ネットワーク不要。`activegraph==1.10.0` をピンしている。

## 出力例

```
=== TIMELINE (baseline) ===

T+00:00   city.observer           source                    通報を受理  Oak St と 3rd の交差点、倒木、電線に接触、通行不可
T+00:01   city.observer           observation               観測を確定  [tree_on_wire_contact]
T+00:02   utility.dispatcher      task                      当該区間を de-energize する
T+00:02   authority_boundary      cross_authority_request   utility → city  de-energize  承認要求  ← ここで停止
T+00:39   city.duty_officer       approval                  承認  (待ち T+00:37 = 2220s)
T+00:41   utility.dispatcher      action                    de-energize  status=done
T+00:44   contractor.crew         action                    dispatch  status=done
T+01:58   contractor.crew         artifact                  倒木除去完了
T+02:05   city.observer           evaluation                road_reopened

承認待ち: T+00:02 → T+00:39  (2220s)
通行回復: T+02:05  (7500s)

=== TIMELINE (fork, preapproved) ===

T+00:00   city.observer           source                    通報を受理  Oak St と 3rd の交差点、倒木、電線に接触、通行不可
T+00:01   city.observer           observation               観測を確定  [tree_on_wire_contact]
T+00:02   utility.dispatcher      task                      当該区間を de-energize する
T+00:02   authority_boundary      cross_authority_request   utility → city  de-energize  auto_resolved
T+00:04   utility.dispatcher      action                    de-energize  status=done
T+00:07   contractor.crew         action                    dispatch  status=done
T+01:21   contractor.crew         artifact                  倒木除去完了
T+01:28   city.observer           evaluation                road_reopened
通行回復: T+01:28  (5280s)

=== FORK DIFF ===

fork 地点: task の object.created (T+00:02, inclusive)
変更: 市ポリシーに tree_on_wire_contact / de-energize の事前承認を追加

cross_authority_request:  granted → auto_resolved
  親の待ち: 2220s  (resolved_at - t_plus_seconds)
  fork の待ち: 0s  (auto_resolved。duty_officer_delay を踏んでいない)

承認イベント:
  親のみ: approval.proposed, approval.granted
  fork:   (なし)

時刻が早まったオブジェクト (t_plus_seconds):
  de-energize       T+00:41 (2460s) → T+00:04 (240s)
  dispatch          T+00:44 (2640s) → T+00:07 (420s)
  photo             T+01:58 (7080s) → T+01:21 (4860s)
  road_reopened     T+02:05 (7500s) → T+01:28 (5280s)

総復旧時間: T+02:05 (7500s) → T+01:28 (5280s)  差 2220s
```

差の 2220s は、両実行の `evaluation.t_plus_seconds` を引いたもの。手で埋めた「37分」ではない。

## 設計メモ

`cross_authority_request` を一級オブジェクトにした。境界をまたぐ要求が、pending / granted / auto_resolved のどれで解けたかをイベントとして残さないと、fork しても「誰が承認したか」を比較できない。オブジェクトが消えるより、同じ要求が別ルートで解ける方が正確である。

判定はノードではなく `requests_approval_from` エッジの `relation_behavior` に置いた。ActiveGraph が relation behavior を differentiated primitive としているので、市と電力のあいだのルールは両者のノードに書かない。

3組織にオーケストレータはいない。それぞれグラフの変化に反応するだけである。ただしランタイムは1つ、ログも1本である。それが「監査可能性は誰が持つのか」をコードで見せている。

トランスポートを切った。デフォルトは `FixtureTransport`（記録済みの受け渡し）。`--transport=agentcall` はスタブ。ライブ依存にすると追試が壊れるので、fixture がデフォルトなのは手抜きではなく帰結である。

## 制約

- 通報文も所要時間も架空である
- AgentCall トランスポートは未検証である
- これは ActiveGraph 本家への pack でもフレームワーク変更でもない。`activegraph==1.10.0` の上の自己完結デモである

実トランスポートの候補: https://agent-call.app/
