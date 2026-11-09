import json
import re
from pathlib import Path
from typing import List, Dict, Any, Set, Tuple
import networkx as nx
from app.core.config import settings
from app.generation.llm_client import llm_client
from app.generation.prompts import ENTITY_EXTRACTION_SYSTEM_PROMPT

class GraphIndexService:
    def __init__(self):
        self.storage_dir = Path(settings.GRAPH_STORE_DIR)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def _kb_file(self, kb_id: str) -> Path:
        return self.storage_dir / f"graph_{kb_id}.json"

    def _load_graph(self, kb_id: str) -> nx.DiGraph:
        G = nx.DiGraph()
        fpath = self._kb_file(kb_id)
        if not fpath.exists():
            return G
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
                for node in data.get("nodes", []):
                    G.add_node(node["id"], **node.get("attrs", {}))
                for edge in data.get("edges", []):
                    G.add_edge(edge["u"], edge["v"], **edge.get("attrs", {}))
        except Exception:
            pass
        return G

    def _save_graph(self, kb_id: str, G: nx.DiGraph):
        fpath = self._kb_file(kb_id)
        nodes = [{"id": n, "attrs": G.nodes[n]} for n in G.nodes()]
        edges = [{"u": u, "v": v, "attrs": G.edges[u, v]} for u, v in G.edges()]
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump({"nodes": nodes, "edges": edges}, f)

    def _extract_triples_from_chunk(self, text: str) -> List[Dict[str, str]]:
        prompt = f"Text:\n{text}\n\nExtract key entities and relationships as JSON."
        resp = llm_client.generate(
            system_prompt=ENTITY_EXTRACTION_SYSTEM_PROMPT,
            user_prompt=prompt,
            response_format="json",
        )
        try:
            data = json.loads(resp.content)
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                for val in data.values():
                    if isinstance(val, list):
                        return val
        except Exception:
            pass
        
        # Rule-based fallback
        words = re.findall(r"\b[A-Z][a-zA-Z0-9_\-]{2,}\b", text)
        unique = list(dict.fromkeys(words))[:6]
        triples = []
        for i in range(0, len(unique) - 1, 2):
            triples.append({
                "source_entity": unique[i],
                "relationship": "relates_to",
                "target_entity": unique[i+1]
            })
        return triples

    def upsert_chunks(self, kb_id: str, source_id: str, chunks: List[Any]):
        G = self._load_graph(kb_id)

        # Remove existing edges/provenance for this source_id
        edges_to_remove = []
        for u, v, attrs in G.edges(data=True):
            prov = attrs.get("provenance", [])
            prov = [p for p in prov if p.get("source_id") != source_id]
            if not prov:
                edges_to_remove.append((u, v))
            else:
                attrs["provenance"] = prov

        G.remove_edges_from(edges_to_remove)

        for chk in chunks:
            chunk_id = chk.id if hasattr(chk, "id") else chk.get("id", "")
            text = chk.text if hasattr(chk, "text") else chk.get("text", "")

            triples = self._extract_triples_from_chunk(text)
            for t in triples:
                s = str(t.get("source_entity", "")).strip()
                r = str(t.get("relationship", "relates_to")).strip()
                o = str(t.get("target_entity", "")).strip()
                if not s or not o:
                    continue

                # Add nodes
                if not G.has_node(s):
                    G.add_node(s, label=s)
                if not G.has_node(o):
                    G.add_node(o, label=o)

                # Add or update edge with provenance
                prov_entry = {"chunk_id": chunk_id, "source_id": source_id, "snippet": text[:150]}
                if G.has_edge(s, o):
                    prov_list = G.edges[s, o].get("provenance", [])
                    prov_list.append(prov_entry)
                    G.edges[s, o]["provenance"] = prov_list
                    G.edges[s, o]["relationship"] = r
                else:
                    G.add_edge(s, o, relationship=r, provenance=[prov_entry])

        self._save_graph(kb_id, G)

    def traverse(self, kb_id: str, query_entities: List[str], max_depth: int = 2) -> Dict[str, Any]:
        """Perform bounded traversal from matching entities in knowledge graph."""
        G = self._load_graph(kb_id)
        if not G.nodes:
            return {"triples": [], "supporting_chunk_ids": [], "entities": []}

        matched_nodes: Set[str] = set()
        for q_ent in query_entities:
            q_clean = q_ent.lower().strip()
            for node in G.nodes():
                if q_clean in node.lower() or node.lower() in q_clean:
                    matched_nodes.add(node)

        # If no exact match, grab up to 3 highest-degree nodes
        if not matched_nodes and G.nodes:
            matched_nodes = set(sorted(G.nodes, key=lambda n: G.degree(n), reverse=True)[:3])

        traversed_edges = []
        chunk_ids: Set[str] = set()

        for start_node in matched_nodes:
            # Bounded BFS
            visited = {start_node}
            queue = [(start_node, 0)]
            while queue:
                curr, depth = queue.pop(0)
                if depth >= max_depth:
                    continue
                for neighbor in G.successors(curr):
                    edge_data = G.edges[curr, neighbor]
                    r = edge_data.get("relationship", "relates_to")
                    prov = edge_data.get("provenance", [])
                    for p in prov:
                        if p.get("chunk_id"):
                            chunk_ids.add(p["chunk_id"])

                    traversed_edges.append({
                        "source": curr,
                        "relationship": r,
                        "target": neighbor,
                        "provenance": prov,
                    })

                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append((neighbor, depth + 1))

        return {
            "triples": traversed_edges[:20],
            "supporting_chunk_ids": list(chunk_ids),
            "entities": list(matched_nodes),
        }

    def delete_source(self, kb_id: str, source_id: str):
        G = self._load_graph(kb_id)
        edges_to_remove = []
        for u, v, attrs in G.edges(data=True):
            prov = attrs.get("provenance", [])
            prov = [p for p in prov if p.get("source_id") != source_id]
            if not prov:
                edges_to_remove.append((u, v))
            else:
                attrs["provenance"] = prov
        G.remove_edges_from(edges_to_remove)
        self._save_graph(kb_id, G)

    def delete_knowledge_base(self, kb_id: str):
        fpath = self._kb_file(kb_id)
        if fpath.exists():
            fpath.unlink()

graph_index_service = GraphIndexService()
