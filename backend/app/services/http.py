import httpx

_transport: httpx.BaseTransport | None = None  # os testes trocam por um MockTransport


def client(**kwargs) -> httpx.Client:
    if _transport:
        kwargs["transport"] = _transport
    return httpx.Client(timeout=15, **kwargs)
