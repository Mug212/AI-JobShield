"""Fraud network: postings and the identifiers they share, as a graph."""
from collections import Counter

import networkx as nx
from sqlalchemy import select

from .db import Entity, EntityLink, Posting
from .entities import skeleton
from .scoring import HIGH

FLAG_AT = 55


def neighbours_of(db, entities: list[tuple[str, str]], exclude_id: int | None = None, text: str = "") -> dict:
    """Copies of the same text count once, and never as evidence against themselves."""
    values = {v for _, v in entities}
    skeletons = {skeleton(v) for k, v in entities if k == "domain"}
    if not values:
        return dict(total=0, risky=0, shared=[])
    rows = db.execute(select(Entity.kind, Entity.value, Posting.id, Posting.text_risk, Posting.text)
                      .join(EntityLink, EntityLink.entity_id == Entity.id)
                      .join(Posting, Posting.id == EntityLink.posting_id)
                      .where((Entity.value.in_(values)) | (Entity.kind == "domain"))).all()
    posts, shared = {}, Counter()
    for kind, value, pid, risk, body in rows:
        if pid == exclude_id or body == text:
            continue
        if (kind, value) in entities or (kind == "domain" and skeleton(value) in skeletons):
            posts[body] = risk
            shared[value] += 1
    return dict(total=len(posts), risky=sum(r >= HIGH for r in posts.values()), shared=[v for v, _ in shared.most_common()])


def build(db) -> nx.Graph:
    g = nx.Graph()
    for p in db.execute(select(Posting.id, Posting.title, Posting.company, Posting.risk, Posting.band, Posting.text_risk,
                               Posting.simulated, Posting.sim_label, Posting.created_at)):
        g.add_node(f"p{p.id}", kind="posting", label=p.title, company=p.company, risk=p.risk, band=p.band,
                   text_risk=p.text_risk, simulated=p.simulated, sim_label=p.sim_label, at=p.created_at)
    groups: dict[str, str] = {}
    for pid, eid, kind, value in db.execute(
            select(EntityLink.posting_id, Entity.id, Entity.kind, Entity.value).join(Entity, Entity.id == EntityLink.entity_id)):
        node = f"e{eid}"
        if node not in g:
            g.add_node(node, kind=kind, label=value)
            if kind == "domain":  # connect look-alike domains to each other
                key = skeleton(value)
                if key in groups:
                    g.add_edge(node, groups[key], why="look-alike domain")
                else:
                    groups[key] = node
        g.add_edge(f"p{pid}", node, why=f"uses this {kind}")
    return g


def summarise(g: nx.Graph, nodes: set[str]) -> dict:
    posts = [g.nodes[n] | {"id": n} for n in nodes if g.nodes[n]["kind"] == "posting"]
    ents = sorted(((sum(g.nodes[m]["kind"] == "posting" for m in g[n]), g.nodes[n]["kind"], g.nodes[n]["label"])
                   for n in nodes if g.nodes[n]["kind"] != "posting"), reverse=True)
    companies = {p["company"] for p in posts if p["company"]}
    risky = sum(p["text_risk"] >= HIGH for p in posts) / len(posts)
    # Many employers behind one phone is odd, but a staffing agency does that too, so risky wording dominates.
    score = round(100 * min(1, 0.7 * min(1, risky / 0.6) + 0.15 * min(1, len(companies) / 4)
                            + 0.15 * any(k == "upi" for _, k, _ in ents)))
    first = min(posts, key=lambda p: p["at"])
    return dict(id=min(int(p["id"][1:]) for p in posts), name=ents[0][2] if ents else first["label"], postings=len(posts),
                companies=len(companies), entities=len(ents), score=score, flagged=len(posts) >= 3 and score >= FLAG_AT,
                hidden=sum(p["text_risk"] < HIGH <= p["risk"] for p in posts),
                first_seen=first["at"].isoformat(), last_seen=max(p["at"] for p in posts).isoformat(),
                top=[dict(kind=k, value=v, postings=n) for n, k, v in ents[:6]], simulated=all(p["simulated"] for p in posts))


def clusters(g: nx.Graph) -> list[tuple[dict, set[str]]]:
    out = []
    for comp in nx.connected_components(g):
        if sum(g.nodes[n]["kind"] == "posting" for n in comp) >= 3:
            out.append((summarise(g, comp), comp))
    return sorted(out, key=lambda c: (c[0]["score"], c[0]["postings"]), reverse=True)


def draw(g: nx.Graph, nodes, focus: str | None = None, limit: int = 110) -> dict:
    """Nodes with 0..1 positions, so the browser only has to paint."""
    ranked = sorted(nodes, key=lambda n: (n == focus, g.degree(n)), reverse=True)[:limit]
    sub = g.subgraph(ranked)
    pos = nx.kamada_kawai_layout(sub) if nx.is_connected(sub) and len(sub) > 1 else nx.spring_layout(sub, seed=7)
    xs, ys = [p[0] for p in pos.values()], [p[1] for p in pos.values()]
    sx, sy = (max(xs) - min(xs)) or 1, (max(ys) - min(ys)) or 1
    fields = ("kind", "label", "company", "risk", "band", "text_risk", "simulated")
    return dict(truncated=len(nodes) - len(ranked), focus=focus,
                nodes=[{"id": n, "x": round(float((pos[n][0] - min(xs)) / sx), 4), "y": round(float((pos[n][1] - min(ys)) / sy), 4)}
                       | {k: sub.nodes[n][k] for k in fields if k in sub.nodes[n]} for n in sub],
                edges=[dict(a=a, b=b, why=d["why"]) for a, b, d in sub.edges(data=True)])


def evaluate_simulation(db) -> dict:
    """The simulator knows the truth, so ring detection can be measured rather than claimed."""
    g = build(db)
    sims = [d for _, d in g.nodes(data=True) if d["kind"] == "posting" and d["simulated"]]
    if not sims:
        return {}
    bad = [d for d in sims if d["sim_label"] != "legit"]
    good = [d for d in sims if d["sim_label"] == "legit"]
    rings = {d["sim_label"] for d in bad if d["sim_label"].startswith("ring")}
    found, false_clusters = set(), 0
    for info, comp in clusters(g):
        if info["flagged"]:
            labels = Counter(g.nodes[n]["sim_label"] for n in comp if g.nodes[n]["kind"] == "posting" and g.nodes[n]["simulated"])
            if labels:
                top = labels.most_common(1)[0][0]
                if top.startswith("ring"):
                    found.add(top)
                else:
                    false_clusters += 1
    rate = lambda rows, key: round(sum(d[key] >= HIGH for d in rows) / max(1, len(rows)), 3)
    return dict(postings=len(sims), scams=len(bad), rings=len(rings), rings_found=len(found), false_clusters=false_clusters,
                recall_text=rate(bad, "text_risk"), recall_network=rate(bad, "risk"),
                false_alarm_text=rate(good, "text_risk"), false_alarm_network=rate(good, "risk"))
