"""
KG Navigation Tools — WebWalker-style tools for traversing the insurance KG.

These tools turn the static KG into a "navigable space" where an agent can:
  - visit_entity(name) -> entity card with attributes, relations, clickable neighbors
  - read_concept(term) -> concept definition and related entities
  - get_relation_path(a, b) -> shortest path between two entities
  - list_entities_by_type(type) -> all entities of a given type (entry points)
"""

import json
import os
from collections import defaultdict, deque
from typing import Any

KG_DIR = "/app/chenlongbin/QA_generate/Graph_Rag/KG"


def _load(file_name: str) -> list[dict]:
    path = os.path.join(KG_DIR, file_name)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class KGTools:
    def __init__(self):
        self.entities: list[dict] = _load("global_entities_v3.json")
        self.attributes: list[dict] = _load("global_attributes_v3.json")
        self.concepts: list[dict] = _load("global_concepts_v3.json")
        self.relations: list[dict] = _load("global_relations_v3.json")
        self.comparisons: list[dict] = _load("global_comparisons_v3.json")

        # Indexes
        self.entity_by_name: dict[str, dict] = {}
        for e in self.entities:
            name = e["name"]
            if name not in self.entity_by_name:
                self.entity_by_name[name] = e

        self.concept_by_term: dict[str, dict] = {}
        for c in self.concepts:
            term = c["term"]
            if term not in self.concept_by_term:
                self.concept_by_term[term] = c
            elif isinstance(c["definition"], list):
                # merge multi-doc definitions
                pass

        # attr index: entity_name -> list of {attribute_name, value}
        self.attrs_by_entity: dict[str, list[dict]] = defaultdict(list)
        for a in self.attributes:
            self.attrs_by_entity[a["entity_name"]].append(a)

        # relation index: head -> list of {type, tail, source_doc, source_chunk}
        self.rels_out: dict[str, list[dict]] = defaultdict(list)
        self.rels_in: dict[str, list[dict]] = defaultdict(list)
        for r in self.relations:
            self.rels_out[r.get("head", r.get("head_entity", ""))].append(r)
            self.rels_in[r.get("tail", r.get("tail_entity", ""))].append(r)

        # adjacency graph for path finding
        self._build_adjacency()

        # Document-level stats
        self.docs = sorted(set(e.get("source_doc", "") for e in self.entities))

    def _build_adjacency(self):
        """Build undirected adjacency for BFS path-finding."""
        self.adj: dict[str, set[str]] = defaultdict(set)
        for r in self.relations:
            h = r.get("head", r.get("head_entity", ""))
            t = r.get("tail", r.get("tail_entity", ""))
            if h and t:
                self.adj[h].add(t)
                self.adj[t].add(h)

    # ── Navigation Tools ──────────────────────────────────────────

    def visit_entity(self, name: str) -> dict[str, Any]:
        """
        Visit an entity in the KG. Returns an "entity card":
          - type, source_doc, source_chunk
          - attributes
          - outgoing relations (each shows relation_type -> neighbor_name)
          - clickable neighbors (entities you can jump to next)
        """
        entity = self.entity_by_name.get(name)
        if not entity:
            return {"error": f"Entity '{name}' not found in KG.", "similar": self._fuzzy_find(name)}

        attrs = self.attrs_by_entity.get(name, [])
        out_rels = self.rels_out.get(name, [])
        in_rels = self.rels_in.get(name, [])

        # "Clickable buttons" = neighbor entities reachable via relations
        neighbors: dict[str, list[str]] = defaultdict(list)
        for r in out_rels:
            tail = r.get("tail", r.get("tail_entity", ""))
            if tail and tail in self.entity_by_name:
                neighbors[r["type"]].append(tail)
        for r in in_rels:
            head = r.get("head", r.get("head_entity", ""))
            if head and head in self.entity_by_name:
                neighbors[f"inverse_{r['type']}"].append(head)

        return {
            "name": name,
            "type": entity.get("type", ""),
            "source_doc": entity.get("source_doc", ""),
            "source_chunk": entity.get("source_chunk", ""),
            "attributes": {a["attribute_name"]: a["value"] for a in attrs},
            "outgoing_relations": [
                {"type": r["type"], "target": r.get("tail", r.get("tail_entity", "")),
                 "source_doc": r.get("source_doc", ""), "source_chunk": r.get("source_chunk", "")}
                for r in out_rels
            ],
            "incoming_relations": [
                {"type": r["type"], "source": r.get("head", r.get("head_entity", "")),
                 "source_doc": r.get("source_doc", ""), "source_chunk": r.get("source_chunk", "")}
                for r in in_rels
            ],
            "clickable_neighbors": dict(neighbors),
            "neighbor_count": sum(len(v) for v in neighbors.values()),
        }

    def read_concept(self, term: str) -> dict[str, Any]:
        """Read a concept definition from the KG."""
        concept = self.concept_by_term.get(term)
        if not concept:
            return {"error": f"Concept '{term}' not found."}
        return {
            "term": term,
            "definition": concept.get("definition", ""),
            "source_doc": concept.get("source_doc", ""),
            "related_entities": concept.get("related_entities", []),
        }

    def get_relation_path(self, entity_a: str, entity_b: str, max_hops: int = 5) -> dict[str, Any]:
        """BFS shortest path between two entities in the KG."""
        if entity_a not in self.entity_by_name:
            return {"error": f"Entity '{entity_a}' not found."}
        if entity_b not in self.entity_by_name:
            return {"error": f"Entity '{entity_b}' not found."}
        if entity_a == entity_b:
            return {"path": [entity_a], "hops": 0, "relations": []}

        visited = {entity_a}
        queue = deque([(entity_a, [entity_a], [])])  # (current, node_path, rel_path)

        while queue:
            current, node_path, rel_path = queue.popleft()
            if len(node_path) > max_hops + 1:
                continue
            for neighbor in self.adj.get(current, set()):
                if neighbor == entity_b:
                    # Find the actual relation between current and neighbor
                    rel_type = "connected"
                    for r in self.rels_out.get(current, []):
                        t = r.get("tail", r.get("tail_entity", ""))
                        if t == neighbor:
                            rel_type = r["type"]
                            break
                    if rel_type == "connected":
                        for r in self.rels_in.get(current, []):
                            h = r.get("head", r.get("head_entity", ""))
                            if h == neighbor:
                                rel_type = f"inverse_{r['type']}"
                                break
                    return {
                        "path": node_path + [entity_b],
                        "hops": len(node_path),
                        "relations": rel_path + [rel_type],
                    }
                if neighbor not in visited:
                    visited.add(neighbor)
                    rel_type = "connected"
                    for r in self.rels_out.get(current, []):
                        t = r.get("tail", r.get("tail_entity", ""))
                        if t == neighbor:
                            rel_type = r["type"]
                            break
                    if rel_type == "connected":
                        for r in self.rels_in.get(current, []):
                            h = r.get("head", r.get("head_entity", ""))
                            if h == neighbor:
                                rel_type = f"inverse_{r['type']}"
                                break
                    queue.append((neighbor, node_path + [neighbor], rel_path + [rel_type]))
        return {"error": f"No path found within {max_hops} hops.", "path": None, "hops": -1}

    def list_entities_by_type(self, entity_type: str) -> list[str]:
        """List all entities of a given type (entry points for exploration)."""
        return sorted([e["name"] for e in self.entities if e.get("type") == entity_type])

    def _fuzzy_find(self, name: str) -> list[str]:
        """Fuzzy search for similar entity names."""
        name_lower = name.lower()
        results = []
        for n in self.entity_by_name:
            if name_lower in n.lower():
                results.append(n)
        return results[:10]

    # ── KG Statistics ─────────────────────────────────────────────

    def get_statistics(self) -> dict[str, Any]:
        """Return KG overview for orientation."""
        entity_types = defaultdict(int)
        for e in self.entities:
            entity_types[e.get("type", "unknown")] += 1
        rel_types = defaultdict(int)
        for r in self.relations:
            rel_types[r["type"]] += 1
        return {
            "total_entities": len(self.entities),
            "entity_types": dict(entity_types),
            "total_relations": len(self.relations),
            "relation_types": dict(rel_types),
            "total_concepts": len(self.concepts),
            "total_attributes": len(self.attributes),
            "total_comparisons": len(self.comparisons),
            "documents": self.docs,
        }

    # ── Path Discovery for QA Generation ──────────────────────────

    def discover_multi_hop_paths(self, min_hops: int = 2, max_hops: int = 4, max_paths: int = 200) -> list[dict]:
        """
        Discover interesting multi-hop paths through the KG.
        Each path is a chain of entities connected by relations of different types.

        A path is "interesting" if:
          - It spans 2+ documents
          - It connects different entity types
          - It has varied relation types along the chain
        """
        paths = []

        # Start from high-value entry points
        entry_types = ["产品", "险种", "机构"]
        starters = [e["name"] for e in self.entities if e.get("type") in entry_types]

        for start in starters:
            visited_paths = set()
            queue = deque([(start, [start], [], {self.entity_by_name[start].get('source_doc', '')})])

            while queue and len(paths) < max_paths:
                current, node_path, rel_path, docs = queue.popleft()
                if len(node_path) > max_hops + 1:
                    continue

                # Record path if it meets interesting criteria
                if len(node_path) >= min_hops + 1 and len(docs) >= 2:
                    path_key = tuple(node_path)
                    if path_key not in visited_paths:
                        visited_paths.add(path_key)
                        paths.append({
                            "entities": node_path,
                            "hops": len(rel_path),
                            "relation_chain": rel_path,
                            "documents": list(docs),
                            "start_type": self.entity_by_name[start].get("type", ""),
                            "end_type": self.entity_by_name[node_path[-1]].get("type", ""),
                        })

                # Explore neighbors
                for rel in self.rels_out.get(current, []):
                    neighbor = rel.get("tail", rel.get("tail_entity", ""))
                    if neighbor in self.entity_by_name and neighbor not in node_path:
                        new_docs = docs | {self.entity_by_name[neighbor].get("source_doc", "")}
                        queue.append((
                            neighbor,
                            node_path + [neighbor],
                            rel_path + [rel["type"]],
                            new_docs,
                        ))

        return paths

    def discover_chain_hop_paths(self, max_paths: int = 50) -> list[dict]:
        """
        Discover chain-hop paths: entity_A -> relation1 -> entity_B -> relation2 -> entity_C
        where B appears in both relation1 (as target) and relation2 (as source).
        These form natural "A leads to B leads to C" question chains.
        """
        chains = []
        for rel1 in self.relations:
            mid = rel1.get("tail", rel1.get("tail_entity", ""))
            # Find relations where mid is the head
            for rel2 in self.rels_out.get(mid, []):
                if rel1["type"] != rel2["type"]:  # require different relation types
                    start = rel1.get("head", rel1.get("head_entity", ""))
                    end = rel2.get("tail", rel2.get("tail_entity", ""))
                    if start in self.entity_by_name and end in self.entity_by_name:
                        docs = set()
                        for r in [rel1, rel2]:
                            for n in [start, mid, end]:
                                e = self.entity_by_name.get(n)
                                if e:
                                    docs.add(e.get("source_doc", ""))
                        if len(docs) >= 2 and len(chains) < max_paths:
                            chains.append({
                                "entities": [start, mid, end],
                                "hops": 2,
                                "relation_chain": [rel1["type"], rel2["type"]],
                                "documents": list(docs),
                            })
        return chains


if __name__ == "__main__":
    kg = KGTools()
    stats = kg.get_statistics()
    print("=== KG Statistics ===")
    for k, v in stats.items():
        print(f"  {k}: {v}")

    print("\n=== Sample visit_entity ===")
    card = kg.visit_entity("2024MSH精选个人全球医疗保险")
    print(json.dumps(card, ensure_ascii=False, indent=2)[:1500])

    print("\n=== Chain-hop paths ===")
    chains = kg.discover_chain_hop_paths(10)
    for c in chains[:5]:
        print(f"  {c['entities'][0]} --{c['relation_chain'][0]}--> {c['entities'][1]} --{c['relation_chain'][1]}--> {c['entities'][2]}")
        print(f"    Docs: {c['documents']}")
