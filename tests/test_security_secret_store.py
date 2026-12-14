import pytest

from yaa_lite.security.manager import SecurityManager, SecurityError


def test_encrypted_secret_store_round_trip_and_delete(tmp_path):
    manager = SecurityManager(tmp_path)
    manager.setup("synthetic password", "every_launch")
    value = "synthetic-provider-secret"
    manager.save_secret("ai-provider-openai", value)

    path = tmp_path / "secrets" / "ai-provider-openai.yaa"
    encrypted = path.read_bytes()
    assert value.encode("utf-8") not in encrypted
    assert encrypted.startswith(b"YAA2")
    assert manager.load_secret("ai-provider-openai") == value
    assert manager.load_secret("ai-provider-groq") is None
    assert manager.delete_secret("ai-provider-openai") is True
    assert manager.load_secret("ai-provider-openai") is None
    assert manager.delete_secret("ai-provider-openai") is False


def test_secret_store_requires_unlock_and_rejects_unsafe_names(tmp_path):
    locked = SecurityManager(tmp_path)
    with pytest.raises(SecurityError, match="App is locked"):
        locked.save_secret("ai-provider-openai", "secret")

    locked.setup("synthetic password", "every_launch")
    for name in ("", "../escape", "UPPERCASE", "name/child", "x" * 65):
        with pytest.raises(SecurityError, match="Invalid secret name"):
            locked.save_secret(name, "secret")

    with pytest.raises(SecurityError, match="size limit"):
        locked.save_secret("ai-provider-openai", "x" * 8193)


def test_secret_ciphertext_is_bound_to_name_and_profile_key(tmp_path):
    manager = SecurityManager(tmp_path / "one")
    manager.setup("first password", "every_launch")
    manager.save_secret("provider-one", "secret-one")
    blob = (tmp_path / "one" / "secrets" / "provider-one.yaa").read_bytes()

    # Copying ciphertext to another secret name must fail AAD authentication.
    second_path = tmp_path / "one" / "secrets" / "provider-two.yaa"
    second_path.write_bytes(blob)
    with pytest.raises(SecurityError):
        manager.load_secret("provider-two")

    other = SecurityManager(tmp_path / "two")
    other.setup("second password", "every_launch")
    (tmp_path / "two" / "secrets").mkdir()
    (tmp_path / "two" / "secrets" / "provider-one.yaa").write_bytes(blob)
    with pytest.raises(SecurityError):
        other.load_secret("provider-one")


def test_secret_store_rejects_symlinked_store_directory(tmp_path):
    manager = SecurityManager(tmp_path / "profile")
    manager.setup("synthetic password", "every_launch")
    target = tmp_path / "outside"
    target.mkdir()
    store = tmp_path / "profile" / "secrets"
    try:
        store.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlinks are unavailable on this platform")
    with pytest.raises(SecurityError, match="unsafe"):
        manager.save_secret("provider-key", "secret")


def test_secret_store_rejects_oversized_ciphertext_before_reading(tmp_path):
    manager = SecurityManager(tmp_path)
    manager.setup("synthetic password", "every_launch")
    path = tmp_path / "secrets" / "provider-key.yaa"
    path.parent.mkdir()
    path.write_bytes(b"YAA2" + b"x" * 9000)
    with pytest.raises(SecurityError, match="damaged"):
        manager.load_secret("provider-key")


def test_create_only_secret_never_overwrites_concurrent_winner(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    manager = SecurityManager(tmp_path)
    manager.setup('synthetic credential race password')

    def create(i):
        try:
            manager.save_secret('translation-test', str(i), overwrite=False)
            return str(i)
        except SecurityError:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        winners = [value for value in pool.map(create, range(12)) if value is not None]
    assert winners == [manager.load_secret('translation-test')]
    assert len(list((tmp_path / 'secrets').iterdir())) == 1
