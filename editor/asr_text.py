"""Local Chinese script normalization; preserve times and manually edited text unless requested."""
from functools import lru_cache


@lru_cache(maxsize=1)
def converter():
    from opencc import OpenCC
    return OpenCC('t2s')


def simplified(text):
    return converter().convert(text)
