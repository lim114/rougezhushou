"""Exact comparison of documentary values, including sequence and scalar types."""


def same(left, right):
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        return (len(left) == len(right)
                and all(type(key) is str for key in right)
                and all(type(key) is str and key in right and same(value, right[key])
                        for key, value in left.items()))
    if type(left) in (list, tuple):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return left == right
