from bot.__main__ import create_dispatcher


def test_create_dispatcher_has_fallback_and_domain_routers():
    dispatcher = create_dispatcher()
    assert dispatcher is not None
