from scripts.verify_installed import matches_windows_build


def test_installer_boundaries_accept_exactly_one_tauri_marker_difference():
    prefix = b"test data __TAURI_BUNDLE_TYPE_VAR_MSI / __TAURI_BUNDLE_TYPE_VAR_"
    msi = prefix + b"MSI test tail"
    setup = prefix + b"NSS test tail"
    plain = prefix + b"UNK test tail"
    for before in (msi, setup, plain):
        assert matches_windows_build(before, msi, "msi")
        assert matches_windows_build(before, setup, "exe")
        assert not matches_windows_build(before, setup[:-1], "exe")
        assert not matches_windows_build(before, msi[:-1] + b"!", "msi")
    assert not matches_windows_build(msi, setup, "msi")
    assert not matches_windows_build(plain, msi.replace(b"MSI", b"NSS"), "exe")
    assert not matches_windows_build(plain, plain, "exe")
