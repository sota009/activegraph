"""Plain-text timeline and fork diff. Numbers come from object t_plus_seconds."""

from __future__ import annotations

from typing import Any

from activegraph import Runtime


def format_t(seconds: int) -> str:
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if secs:
        return f"T+{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"T+{hours:02d}:{minutes:02d}"


def _objects(rt: Runtime, type_name: str) -> list[Any]:
    return [o for o in rt.graph.all_objects() if o.type == type_name]


def _one(rt: Runtime, type_name: str, **equals: object) -> Any | None:
    for obj in _objects(rt, type_name):
        if all(obj.data.get(k) == v for k, v in equals.items()):
            return obj
    return None


def _request(rt: Runtime) -> Any | None:
    found = _objects(rt, "cross_authority_request")
    return found[0] if found else None


def _eval_t(rt: Runtime) -> int | None:
    ev = _one(rt, "evaluation", judgment="road_reopened")
    if ev is None:
        return None
    return int(ev.data["t_plus_seconds"])


def _wait_seconds(req: Any) -> int | None:
    resolved = req.data.get("resolved_at")
    if resolved is None:
        return None
    return int(resolved) - int(req.data["t_plus_seconds"])


def render_timeline(rt: Runtime, title: str) -> str:
    rows: list[tuple[int, str, str, str]] = []
    for obj in rt.graph.all_objects():
        t = obj.data.get("t_plus_seconds")
        if t is None:
            continue
        actor = str(obj.data.get("actor") or obj.type)
        what = _label(obj)
        rows.append((int(t), actor, obj.type, what))

    req = _request(rt)
    if req is not None and req.data.get("status") == "granted":
        wait = _wait_seconds(req)
        if wait is not None:
            rows.append(
                (
                    int(req.data["resolved_at"]),
                    req.data.get("resolved_by") or "city.duty_officer",
                    "approval",
                    f"承認  (待ち {format_t(wait)} = {wait}s)",
                )
            )

    order = {
        "source": 0,
        "observation": 1,
        "task": 2,
        "cross_authority_request": 3,
        "approval": 4,
        "action": 5,
        "artifact": 6,
        "evaluation": 7,
    }
    rows.sort(key=lambda r: (r[0], order.get(r[2], 50), r[1]))
    lines = [title, ""]
    for t, actor, typ, what in rows:
        marker = ""
        if typ == "cross_authority_request" and "auto_resolved" not in what:
            marker = "  ← ここで停止"
        lines.append(f"{format_t(t):8}  {actor:22}  {typ:24}  {what}{marker}")

    if req is not None and req.data.get("status") == "granted":
        wait = _wait_seconds(req)
        if wait is not None:
            lines.append("")
            lines.append(
                f"承認待ち: {format_t(int(req.data['t_plus_seconds']))} → "
                f"{format_t(int(req.data['resolved_at']))}  ({wait}s)"
            )

    total = _eval_t(rt)
    if total is not None:
        lines.append(f"通行回復: {format_t(total)}  ({total}s)")
    return "\n".join(lines)


def _label(obj: Any) -> str:
    data = obj.data
    typ = obj.type
    if typ == "source":
        return f"通報を受理  {data.get('content', '')}"
    if typ == "observation":
        return f"観測を確定  [{data.get('event_class')}]"
    if typ == "task":
        return str(data.get("title") or "task")
    if typ == "cross_authority_request":
        status = data.get("status")
        route = "auto_resolved" if status == "auto_resolved" else "承認要求"
        return f"{data.get('from_slug')} → {data.get('to_slug')}  {data.get('action_kind')}  {route}"
    if typ == "action":
        return f"{data.get('kind')}  status={data.get('status')}"
    if typ == "artifact":
        return str(data.get("title") or data.get("kind"))
    if typ == "evaluation":
        return str(data.get("judgment"))
    return typ


def render_diff(parent: Runtime, fork: Runtime) -> str:
    lines = [
        "=== FORK DIFF ===",
        "",
        "fork 地点: task の object.created (T+00:02, inclusive)",
        "変更: 市ポリシーに tree_on_wire_contact / de-energize の事前承認を追加",
        "",
    ]
    preq = _request(parent)
    freq = _request(fork)
    if preq is not None and freq is not None:
        lines.append(
            f"cross_authority_request:  "
            f"{preq.data.get('status')} → {freq.data.get('status')}"
        )
        p_wait = _wait_seconds(preq)
        f_wait = _wait_seconds(freq)
        if p_wait is not None:
            lines.append(f"  親の待ち: {p_wait}s  (resolved_at - t_plus_seconds)")
        if f_wait == 0:
            lines.append("  fork の待ち: 0s  (auto_resolved。duty_officer_delay を踏んでいない)")
        lines.append("")

    parent_approvals = [e.type for e in parent.graph.events if e.type.startswith("approval.")]
    fork_approvals = [e.type for e in fork.graph.events if e.type.startswith("approval.")]
    lines.append("承認イベント:")
    lines.append(f"  親のみ: {', '.join(parent_approvals) or '(なし)'}")
    lines.append(f"  fork:   {', '.join(fork_approvals) or '(なし)'}")
    lines.append("")

    lines.append("時刻が早まったオブジェクト (t_plus_seconds):")
    pairs = [
        ("action", {"kind": "de-energize"}),
        ("action", {"kind": "dispatch"}),
        ("artifact", {"kind": "photo"}),
        ("evaluation", {"judgment": "road_reopened"}),
    ]
    for typ, filt in pairs:
        po = _one(parent, typ, **filt)
        fo = _one(fork, typ, **filt)
        if po is None or fo is None:
            continue
        pt = int(po.data["t_plus_seconds"])
        ft = int(fo.data["t_plus_seconds"])
        label = filt.get("kind") or filt.get("judgment") or typ
        lines.append(f"  {label:16}  {format_t(pt)} ({pt}s) → {format_t(ft)} ({ft}s)")

    p_total = _eval_t(parent)
    f_total = _eval_t(fork)
    if p_total is not None and f_total is not None:
        delta = p_total - f_total
        lines.append("")
        lines.append(
            f"総復旧時間: {format_t(p_total)} ({p_total}s) → "
            f"{format_t(f_total)} ({f_total}s)  差 {delta}s"
        )
    return "\n".join(lines)


def render_report(parent: Runtime, fork: Runtime) -> str:
    return "\n\n".join(
        [
            render_timeline(parent, "=== TIMELINE (baseline) ==="),
            render_timeline(fork, "=== TIMELINE (fork, preapproved) ==="),
            render_diff(parent, fork),
        ]
    )
