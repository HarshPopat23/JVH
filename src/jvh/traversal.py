"""Depth-first walks whose suspended parents live on the heap."""


def drive(root):
    """Each frame yields a child generator and receives its return value."""
    stack = [root]
    result = None
    while stack:
        try:
            child = stack[-1].send(result)
        except StopIteration as done:
            stack.pop()
            result = done.value
        else:
            stack.append(child)
            result = None
    return result
