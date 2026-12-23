from typing import Any, List, Optional


class _DLLNode:
    __slots__ = ("data", "prev", "next")

    def __init__(self, data: Any):
        self.data = data
        self.prev: Optional["_DLLNode"] = None
        self.next: Optional["_DLLNode"] = None


class DoublyLinkedList:
    """Custom Doubly Linked List for chronological visit and stock ledgers."""

    def __init__(self):
        self._head: Optional[_DLLNode] = None
        self._tail: Optional[_DLLNode] = None
        self._size: int = 0

    def append(self, data: Any) -> None:
        node = _DLLNode(data)
        if self._tail is None:
            self._head = self._tail = node
        else:
            node.prev = self._tail
            self._tail.next = node
            self._tail = node
        self._size += 1

    def to_list(self, reverse: bool = False) -> List[Any]:
        out: List[Any] = []
        if reverse:
            curr = self._tail
            while curr is not None:
                out.append(curr.data)
                curr = curr.prev
        else:
            curr = self._head
            while curr is not None:
                out.append(curr.data)
                curr = curr.next
        return out

    def clear(self) -> None:
        self._head = self._tail = None
        self._size = 0

    def __len__(self) -> int:
        return self._size
