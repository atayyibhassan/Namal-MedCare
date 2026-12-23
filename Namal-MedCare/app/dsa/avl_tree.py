from typing import Any, List, Optional, Tuple


class _AVLNode:
    __slots__ = ("key", "values", "left", "right", "height")

    def __init__(self, key: Any, value: Any):
        self.key = key
        self.values: List[Any] = [value]
        self.left: Optional["_AVLNode"] = None
        self.right: Optional["_AVLNode"] = None
        self.height: int = 1


class AVLTree:
    """Self-balancing AVL Tree supporting duplicate keys and O(log n) range queries."""

    def __init__(self):
        self._root: Optional[_AVLNode] = None
        self._count: int = 0

    def _height(self, node: Optional[_AVLNode]) -> int:
        return node.height if node else 0

    def _balance(self, node: Optional[_AVLNode]) -> int:
        return (self._height(node.left) - self._height(node.right)) if node else 0

    def _update_height(self, node: _AVLNode) -> None:
        node.height = 1 + max(self._height(node.left), self._height(node.right))

    def _rotate_right(self, y: _AVLNode) -> _AVLNode:
        x = y.left
        t2 = x.right
        x.right = y
        y.left = t2
        self._update_height(y)
        self._update_height(x)
        return x

    def _rotate_left(self, x: _AVLNode) -> _AVLNode:
        y = x.right
        t2 = y.left
        y.left = x
        x.right = t2
        self._update_height(x)
        self._update_height(y)
        return y

    def insert(self, key: Any, value: Any) -> None:
        self._root = self._insert(self._root, key, value)
        self._count += 1

    def _insert(self, node: Optional[_AVLNode], key: Any, value: Any) -> _AVLNode:
        if node is None:
            return _AVLNode(key, value)
        if key < node.key:
            node.left = self._insert(node.left, key, value)
        elif key > node.key:
            node.right = self._insert(node.right, key, value)
        else:
            node.values.append(value)
            return node

        self._update_height(node)
        bal = self._balance(node)

        if bal > 1 and key < node.left.key:
            return self._rotate_right(node)
        if bal < -1 and key > node.right.key:
            return self._rotate_left(node)
        if bal > 1 and key > node.left.key:
            node.left = self._rotate_left(node.left)
            return self._rotate_right(node)
        if bal < -1 and key < node.right.key:
            node.right = self._rotate_right(node.right)
            return self._rotate_left(node)
        return node

    def range_query(self, low: Any, high: Any) -> List[Any]:
        results: List[Any] = []
        self._range_query(self._root, low, high, results)
        return results

    def _range_query(
        self, node: Optional[_AVLNode], low: Any, high: Any, out: List[Any]
    ) -> None:
        if node is None:
            return
        if low < node.key:
            self._range_query(node.left, low, high, out)
        if low <= node.key <= high:
            out.extend(node.values)
        if high > node.key:
            self._range_query(node.right, low, high, out)

    def inorder(self) -> List[Tuple[Any, List[Any]]]:
        out: List[Tuple[Any, List[Any]]] = []
        self._inorder(self._root, out)
        return out

    def _inorder(self, node: Optional[_AVLNode], out: List[Tuple[Any, List[Any]]]) -> None:
        if node is None:
            return
        self._inorder(node.left, out)
        out.append((node.key, list(node.values)))
        self._inorder(node.right, out)

    def clear(self) -> None:
        self._root = None
        self._count = 0

    def __len__(self) -> int:
        return self._count
