from typing import Any, Iterator, List, Optional, Tuple


class _HashNode:
    __slots__ = ("key", "value", "next")

    def __init__(self, key: str, value: Any, nxt: Optional["_HashNode"] = None):
        self.key = key
        self.value = value
        self.next = nxt


class HashTable:
    """Custom Hash Table with separate chaining, FNV-1a hashing, and dynamic resizing."""

    def __init__(self, initial_capacity: int = 32):
        self._capacity = max(8, initial_capacity)
        self._buckets: List[Optional[_HashNode]] = [None] * self._capacity
        self._size = 0

    def _hash(self, key: str) -> int:
        h = 2166136261
        for ch in str(key):
            h ^= ord(ch)
            h = (h * 16777619) & 0xFFFFFFFF
        return h % self._capacity

    def _resize(self, new_capacity: int) -> None:
        old_buckets = self._buckets
        self._capacity = new_capacity
        self._buckets = [None] * self._capacity
        self._size = 0
        for head in old_buckets:
            curr = head
            while curr is not None:
                self.put(curr.key, curr.value)
                curr = curr.next

    def put(self, key: str, value: Any) -> None:
        if (self._size + 1) / self._capacity > 0.75:
            self._resize(self._capacity * 2)
        idx = self._hash(key)
        curr = self._buckets[idx]
        while curr is not None:
            if curr.key == key:
                curr.value = value
                return
            curr = curr.next
        self._buckets[idx] = _HashNode(key, value, self._buckets[idx])
        self._size += 1

    def get(self, key: str, default: Any = None) -> Any:
        idx = self._hash(key)
        curr = self._buckets[idx]
        while curr is not None:
            if curr.key == key:
                return curr.value
            curr = curr.next
        return default

    def contains(self, key: str) -> bool:
        idx = self._hash(key)
        curr = self._buckets[idx]
        while curr is not None:
            if curr.key == key:
                return True
            curr = curr.next
        return False

    def remove(self, key: str) -> bool:
        idx = self._hash(key)
        curr = self._buckets[idx]
        prev = None
        while curr is not None:
            if curr.key == key:
                if prev is None:
                    self._buckets[idx] = curr.next
                else:
                    prev.next = curr.next
                self._size -= 1
                return True
            prev = curr
            curr = curr.next
        return False

    def clear(self) -> None:
        self._buckets = [None] * self._capacity
        self._size = 0

    def keys(self) -> List[str]:
        result: List[str] = []
        for head in self._buckets:
            curr = head
            while curr is not None:
                result.append(curr.key)
                curr = curr.next
        return result

    def values(self) -> List[Any]:
        result: List[Any] = []
        for head in self._buckets:
            curr = head
            while curr is not None:
                result.append(curr.value)
                curr = curr.next
        return result

    def items(self) -> List[Tuple[str, Any]]:
        result: List[Tuple[str, Any]] = []
        for head in self._buckets:
            curr = head
            while curr is not None:
                result.append((curr.key, curr.value))
                curr = curr.next
        return result

    def __len__(self) -> int:
        return self._size

    def __iter__(self) -> Iterator[str]:
        return iter(self.keys())
