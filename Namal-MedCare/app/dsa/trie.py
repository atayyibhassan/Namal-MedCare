from typing import Dict, List, Set


class _TrieNode:
    __slots__ = ("children", "record_ids")

    def __init__(self):
        self.children: Dict[str, "_TrieNode"] = {}
        self.record_ids: Set[str] = set()


class Trie:
    """Custom Prefix Trie for fast case-insensitive prefix and token search."""

    def __init__(self):
        self._root = _TrieNode()

    def insert(self, text: str, record_id: str) -> None:
        if not text:
            return
        normalized = text.strip().lower()
        # Index both full string and individual word tokens for flexible matching
        tokens = [normalized] + [t for t in normalized.split() if t]
        for token in tokens:
            node = self._root
            for ch in token:
                if ch not in node.children:
                    node.children[ch] = _TrieNode()
                node = node.children[ch]
            node.record_ids.add(record_id)

    def remove(self, text: str, record_id: str) -> None:
        if not text:
            return
        normalized = text.strip().lower()
        tokens = [normalized] + [t for t in normalized.split() if t]
        for token in tokens:
            node = self._root
            for ch in token:
                if ch not in node.children:
                    node = None
                    break
                node = node.children[ch]
            if node is not None:
                node.record_ids.discard(record_id)

    def search_prefix(self, prefix: str, limit: int = 100) -> List[str]:
        if not prefix:
            return []
        node = self._root
        for ch in prefix.strip().lower():
            if ch not in node.children:
                return []
            node = node.children[ch]
        results: List[str] = []
        seen: Set[str] = set()
        self._collect(node, results, seen, limit)
        return results

    def _collect(
        self, node: _TrieNode, results: List[str], seen: Set[str], limit: int
    ) -> None:
        if len(results) >= limit:
            return
        for rid in node.record_ids:
            if rid not in seen:
                seen.add(rid)
                results.append(rid)
                if len(results) >= limit:
                    return
        for child in node.children.values():
            self._collect(child, results, seen, limit)
            if len(results) >= limit:
                return

    def clear(self) -> None:
        self._root = _TrieNode()
